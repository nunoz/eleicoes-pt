"""Parser for the CNE table of results of an election to the Assembleia da República.

For every election since 1976 the Comissão Nacional de Eleições publishes an
archive with one table, in two or three spreadsheet formats: the official
results by constituency (*círculo eleitoral*), with electors, voters, blank and
null votes, the votes and seats of every list, and the totals. It is the
definitive count; the emigration constituencies are in it, which the SGMAI
workbooks of the older elections leave out.

Two layouts exist:

* until 2015, one row per constituency and three columns per list (votes,
  percentage, seats), under a header that starts with "Círculos Eleitorais";
* from 2019, one column per constituency and three rows per list, under a
  header that starts with "Círculo".

What the reader takes from the table, and what it does not:

* A dash is how the table prints "nothing". A list with a dash for votes did
  not stand in that constituency and gets no row; a dash in the seats of a list
  that has votes there is zero seats; an empty cell is a figure the table does
  not give.
* The level of a row comes from its name: the two regions, the two emigration
  constituencies, and otherwise a district. The code of a row is the number the
  table gives to the constituency, which is not a territory code.
* Percentages, abstention and valid votes are not read; no total is computed.
* The table of 1976 gives blank and null votes together. The row then has
  neither figure, and the joint figure is kept as a note of the source.
* Lines under the table that name a list give it its ``denominacao``; the
  others are kept as notes, as printed.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from python_calamine import CalamineError, CalamineWorkbook

from eleicoes_pt.cne_mapa_al import normalizar
from eleicoes_pt.model import Parsed, ParseError, Resultado, ResultadoOpcao, inteiro, texto
from eleicoes_pt.sgmai_al import MESES

Row = Sequence[object]

MAX_MEMBER_BYTES = 5_000_000
MAX_MEMBERS = 6
# The table is signed within weeks of the election, also when a vote is repeated.
PRAZO = timedelta(days=90)

CODIGO_TOTAL = "TOTAL"
_REGIOES = frozenset({"ACORES", "RA ACORES", "MADEIRA", "RA MADEIRA"})
_EMIGRACAO = frozenset({"EUROPA", "FORA DA EUROPA"})
_TOTAIS = frozenset({"TOTAL", "TOTAIS"})
_ASSINATURA = "Comissão Nacional de Eleições"
_REJEITADA = "c.r."
_DATA = re.compile(r"(\d{1,2})(?:\.º)? de ([A-Za-zç]+) de (\d{4})")
_ANO = re.compile(r"\b(?:19|20)\d{2}\b")
_SEPARADORES = ("=", " - ", " – ")
_MILHARES = re.compile(r"\d{1,3}(?: \d{3})+")

# Header labels of the figures of a constituency, without accents and in capitals.
_FIGURAS = {
    "INSCRITOS": "inscritos",
    "VOTANTES": "votantes",
    "VOTANTES (VTT)": "votantes",
    "BRANCOS": "brancos",
    "VOTOS BRANCOS": "brancos",
    "NULOS": "nulos",
    "VOTOS NULOS": "nulos",
    "BRANCOS E NULOS": "brancos_e_nulos",
    "NUMERO TOTAL DE MANDATOS": "mandatos",
}
# Rows of the newer layout that are derived from the others and are not read.
_DERIVADAS = frozenset({"ABSTENCAO", "VOTOS VAL EXP (VVE)"})
_OBSERVACOES = "OBS"
_CABECALHOS = ("Círculos Eleitorais", "Círculo")


@dataclass(slots=True)
class Circulo:
    """One constituency, or the totals, as the table prints it."""

    where: str
    codigo: str
    nome: str
    figuras: dict[str, int | None] = field(default_factory=dict[str, int | None])
    mensagem: str | None = None
    listas: dict[str, tuple[int, int | None]] = field(
        default_factory=dict[str, tuple[int, int | None]]
    )


@dataclass(slots=True)
class Quadro:
    """A table read from either layout, before it is turned into rows."""

    circulos: list[Circulo]  # the totals come last
    siglas: list[str]
    titulos: list[str]
    rodape: list[str]
    rejeitadas: list[tuple[str, Circulo]] = field(default_factory=list[tuple[str, Circulo]])


@dataclass(frozen=True, slots=True)
class Grupo:
    """The columns under one header label of the older layout."""

    rotulo: str
    numero: int
    md: int | None


def _cell(row: Row, index: int) -> object:
    return row[index] if index < len(row) else ""


def _numero(cell: object, where: str) -> int | None:
    """Return a count; a dash, like an empty cell, is no figure.

    A count typed as text with spaces between its thousands ("15 526") is read
    as the number it writes.
    """
    text = texto(cell)
    if text == "-":
        return None
    if _MILHARES.fullmatch(text):
        return int(text.replace(" ", ""))
    return inteiro(cell, where)


def _lista(votos: object, md: object, where: str) -> tuple[int, int | None] | None:
    """Return the votes and seats of a list in a constituency, or None if it did not stand."""
    votes = _numero(votos, where)
    if votes is None:
        if _numero(md, where):
            raise ParseError(f"{where}: seats for a list without votes")
        return None
    return votes, 0 if texto(md) == "-" else _numero(md, where)


def _letra(index: int) -> str:
    """Return the spreadsheet name of a column."""
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(ord("A") + rest) + name
    return name


def _linhas_de_texto(rows: Sequence[Row]) -> list[str]:
    return [line for row in rows if (line := " ".join(t for c in row if (t := texto(c))))]


# ------------------------------------------------------------ older layout


def _grupo(rotulo: str, span: range, sub: Row, dados: Sequence[Row], where: str) -> Grupo:
    """Find the count and seats columns under one label.

    Some tables keep leftover columns inside a group, labelled or not; they
    must be empty, or the layout is not the expected one.
    """
    labels = {c: texto(_cell(sub, c)).lower() for c in span}
    filled = {c for c in span if any(texto(_cell(row, c)) for row in dados)}
    counts = [c for c in span if labels[c] == "número"]
    if not counts and labels[span[0]] == "":
        counts = [span[0]]
    seats = [c for c in span if labels[c] == "md"]
    if len(seats) > 1:
        seats = [c for c in seats if c in filled] or seats[:1]
    if len(counts) != 1 or len(seats) > 1:
        raise ParseError(f"{where}: cannot tell the columns of {rotulo!r}")
    known = {counts[0], *seats, *(c for c in span if labels[c] == "percentagem")}
    stray = sorted(filled - known)
    if stray or any(labels[c] not in ("", "número", "percentagem", "md") for c in span):
        raise ParseError(f"{where}: unexpected columns under {rotulo!r}")
    return Grupo(rotulo, counts[0], seats[0] if seats else None)


def _grupos(header: Row, sub: Row, dados: Sequence[Row], where: str) -> list[Grupo]:
    starts = [c for c, cell in enumerate(header) if texto(cell)]
    width = max(len(row) for row in (header, sub, *dados))
    ends = [*starts[2:], width]
    return [
        _grupo(texto(header[start]), range(start, end), sub, dados, where)
        for start, end in zip(starts[1:], ends, strict=True)
    ]


def _circulo_da_linha(row: Row, grupos: Sequence[Grupo], where: str) -> Circulo:
    first, nome = texto(_cell(row, 0)), texto(_cell(row, 1))
    if normalizar(first) in _TOTAIS and not nome:
        circulo = Circulo(where, CODIGO_TOTAL, first)
    else:
        numero = inteiro(_cell(row, 0), where)
        if numero is None or not nome:
            raise ParseError(f"{where}: expected a constituency or the totals, found {first!r}")
        circulo = Circulo(where, str(numero), nome)
    for grupo in grupos:
        key = normalizar(grupo.rotulo)
        if key in _FIGURAS:
            circulo.figuras[_FIGURAS[key]] = _numero(_cell(row, grupo.numero), where)
        elif key == _OBSERVACOES:
            circulo.mensagem = texto(_cell(row, grupo.numero)) or None
        elif grupo.md is None:
            raise ParseError(f"{where}: the list {grupo.rotulo!r} has no seats column")
        else:
            found = _lista(_cell(row, grupo.numero), _cell(row, grupo.md), where)
            if found is not None:
                circulo.listas[grupo.rotulo] = found
    return circulo


def _por_linha(rows: Sequence[Row], at: int, origem: str) -> Quadro:
    """Read the layout with one row per constituency; ``at`` is its header row."""
    end = next(
        (i for i in range(at + 2, len(rows)) if normalizar(texto(_cell(rows[i], 0))) in _TOTAIS),
        None,
    )
    if end is None:
        raise ParseError(f"{origem}: no row of totals")
    dados = rows[at + 2 : end + 1]
    grupos = _grupos(rows[at], rows[at + 1], dados, f"{origem}!{at + 1}")
    siglas = [g.rotulo for g in grupos if normalizar(g.rotulo) not in (*_FIGURAS, _OBSERVACOES)]
    circulos = [
        _circulo_da_linha(row, grupos, f"{origem}!{number}")
        for number, row in enumerate(dados, start=at + 3)
        if any(texto(cell) for cell in row)
    ]
    return Quadro(circulos, siglas, _linhas_de_texto(rows[:at]), _linhas_de_texto(rows[end + 1 :]))


# ------------------------------------------------------------ newer layout


def _colunas(numbers: Row, names: Row, origem: str, margem: int) -> dict[int, Circulo]:
    """Return the constituency of each column, and the totals."""
    found: dict[int, Circulo] = {}
    for c in range(2, max(len(numbers), len(names))):
        number, name = texto(_cell(numbers, c)), texto(_cell(names, c))
        where = f"{origem}!{_letra(c + margem)}"
        if not number and not name:
            continue
        if normalizar(number or name) in _TOTAIS and not (number and name):
            found[c] = Circulo(where, CODIGO_TOTAL, number or name)
            continue
        numero = inteiro(_cell(numbers, c), where)
        if numero is None or not name:
            raise ParseError(f"{where}: expected a constituency, found {number!r} {name!r}")
        found[c] = Circulo(where, str(numero), name)
    return found


def _corpo(rows: Sequence[Row], first: int) -> Iterator[tuple[int, str, str, Row]]:
    """Yield the rows of the table: number, label carried down, kind of figure, cells."""
    label = ""
    for number, row in enumerate(rows[first:], start=first + 1):
        if not any(texto(cell) for cell in row):
            return
        label = texto(_cell(row, 0)) or label
        yield number, label, texto(_cell(row, 1)).lower(), row


def _papel(label: str, kind: str, where: str) -> tuple[str, str] | None:
    """Say which figure a row of the table holds; None for a row that is not read."""
    key = normalizar(label)
    if key in _FIGURAS and kind in ("", "número"):
        return "figuras", _FIGURAS[key]
    if key in _FIGURAS or key in _DERIVADAS or kind.startswith("%"):
        return None
    if kind in ("número", "md"):
        return ("votos" if kind == "número" else "mandatos"), label
    raise ParseError(f"{where}: unexpected row {label!r} {kind!r}")


def _preencher(circulo: Circulo, c: int, tabelas: dict[str, dict[str, Row]]) -> list[str]:
    """Fill a constituency from its column; return the lists marked as rejected there."""
    circulo.figuras = {
        name: _numero(_cell(row, c), circulo.where) for name, row in tabelas["figuras"].items()
    }
    rejected: list[str] = []
    for sigla, row in tabelas["votos"].items():
        cell = _cell(row, c)
        if texto(cell).lower() == _REJEITADA:
            rejected.append(sigla)
            cell = ""
        found = _lista(cell, _cell(tabelas["mandatos"][sigla], c), f"{circulo.where} {sigla}")
        if found is not None:
            circulo.listas[sigla] = found
    return rejected


def _por_coluna(rows: Sequence[Row], at: int, origem: str, margem: int) -> Quadro:
    """Read the layout with one column per constituency; ``at`` is its header row.

    ``margem`` is the number of sheet columns before the table.
    """
    colunas = _colunas(rows[at], rows[at + 1], origem, margem)
    tabelas: dict[str, dict[str, Row]] = {"figuras": {}, "votos": {}, "mandatos": {}}
    last = at + 2
    for number, label, kind, row in _corpo(rows, at + 2):
        last = number
        papel = _papel(label, kind, f"{origem}!{number}")
        if papel is None:
            continue
        if papel[1] in tabelas[papel[0]]:
            raise ParseError(f"{origem}!{number}: the row {label!r} {kind!r} is repeated")
        tabelas[papel[0]][papel[1]] = row
    if set(tabelas["votos"]) != set(tabelas["mandatos"]):
        raise ParseError(f"{origem}: lists without votes or without seats")
    quadro = Quadro(
        list(colunas.values()),
        list(tabelas["votos"]),
        _linhas_de_texto(rows[:at]),
        _linhas_de_texto(rows[last:]),
    )
    for c, circulo in colunas.items():
        quadro.rejeitadas.extend((sigla, circulo) for sigla in _preencher(circulo, c, tabelas))
    return quadro


# ------------------------------------------------------------ rows


def _datas(line: str) -> list[date]:
    return [
        date(int(year), MESES[month.lower()], int(day))
        for day, month, year in _DATA.findall(line)
        if month.lower() in MESES
    ]


def conferir_data(quadro: Quadro, data_ato: date, origem: str) -> None:
    """Check that the table is the one of the act.

    The older tables give the date of the election in their title; some newer
    ones only the year, and the others nothing but the date on which the CNE
    signed them.
    """
    dates = [found for line in quadro.titulos for found in _datas(line)]
    years = {int(year) for line in quadro.titulos for year in _ANO.findall(line)}
    signed = [d for line in quadro.rodape if line.startswith(_ASSINATURA) for d in _datas(line)]
    if dates:
        good = data_ato in dates
    elif years:
        good = years == {data_ato.year}
    elif signed:
        good = data_ato <= signed[0] <= data_ato + PRAZO
    else:
        raise ParseError(f"{origem}: neither the title nor the signature gives a date")
    if not good:
        raise ParseError(f"{origem}: the table is not the one of {data_ato.isoformat()}")


def _entrada(line: str) -> tuple[str, str]:
    """Split a line under the table into the sigla it explains and its name."""
    cuts = [(line.find(mark), len(mark)) for mark in _SEPARADORES if mark in line]
    if not cuts:
        return "", ""
    at, size = min(cuts)
    return line[:at].strip(), line[at + size :].strip()


def _legenda(quadro: Quadro) -> tuple[dict[str, str], list[str]]:
    """Return the names the table gives to its lists, and its other lines."""
    nomes: dict[str, str] = {}
    outras: list[str] = []
    for line in quadro.rodape:
        sigla, nome = _entrada(line)
        if sigla in quadro.siglas and nome and sigla not in nomes:
            nomes[sigla] = nome
        elif not line.startswith(_ASSINATURA):
            outras.append(line)
    return nomes, outras


def _nivel(circulo: Circulo) -> str:
    if circulo.codigo == CODIGO_TOTAL:
        return "total"
    key = normalizar(circulo.nome)
    if key in _REGIOES:
        return "regiao"
    return "continente" if key in _EMIGRACAO else "distrito"


def _notas(quadro: Quadro, outras: Sequence[str]) -> dict[str, str]:
    notas = {"apuramento": "definitivo"}
    for number, line in enumerate(outras, start=1):
        notas[f"nota rodapé {number}"] = line
    for sigla, circulo in quadro.rejeitadas:
        notas[f"nota c.r. {sigla} {circulo.codigo}"] = (
            f"O quadro assinala «c.r.» (candidatura rejeitada) na lista {sigla}, "
            f"no círculo {circulo.nome}."
        )
    for circulo in quadro.circulos:
        juntos = circulo.figuras.get("brancos_e_nulos")
        if juntos is not None:
            notas[f"nota brancos e nulos {circulo.codigo}"] = (
                f"{circulo.nome}: {juntos} votos brancos e nulos, que o quadro não separa."
            )
    return notas


def parse_quadro(
    rows: Sequence[Row], *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Turn the table into rows. ``origem`` is where the table came from."""
    header = next(
        (
            (i, c)
            for i, row in enumerate(rows[:-1])
            for c, cell in enumerate(row)
            if texto(cell) in _CABECALHOS
        ),
        None,
    )
    if header is None:
        raise ParseError(f"{origem}: no header row starting with 'Círculos Eleitorais'")
    at, margem = header
    por_linha = texto(rows[at][margem]) == _CABECALHOS[0]
    rows = [row[margem:] for row in rows]
    quadro = _por_linha(rows, at, origem) if por_linha else _por_coluna(rows, at, origem, margem)
    conferir_data(quadro, data_ato, origem)
    if [c.codigo for c in quadro.circulos].count(CODIGO_TOTAL) != 1:
        raise ParseError(f"{origem}: expected the totals once")
    if len(set(quadro.siglas)) != len(quadro.siglas):
        raise ParseError(f"{origem}: a list is in the table twice")
    nomes, outras = _legenda(quadro)
    parsed = Parsed(notas=_notas(quadro, outras))
    for circulo in quadro.circulos:
        nivel = _nivel(circulo)
        figuras = circulo.figuras
        if figuras.get("inscritos") is None or figuras.get("votantes") is None:
            raise ParseError(f"{circulo.where}: no electors or no voters")
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=circulo.codigo,
                nivel=nivel,
                nome=circulo.nome,
                nome_pai=None,
                inscritos=figuras["inscritos"],
                votantes=figuras["votantes"],
                brancos=figuras.get("brancos"),
                nulos=figuras.get("nulos"),
                mandatos=figuras.get("mandatos"),
                mensagem=circulo.mensagem,
                fonte_local=circulo.where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id,
                orgao,
                circulo.codigo,
                nivel,
                sigla,
                nomes.get(sigla),
                votos,
                md,
                circulo.where,
            )
            for sigla, (votos, md) in circulo.listas.items()
        )
    return parsed


# ------------------------------------------------------------ archive


def _folha(path: Path, where: str) -> Sequence[Row]:
    """Return the rows of the only sheet of the workbook that has any content."""
    try:
        book = CalamineWorkbook.from_path(str(path))
        sheets = [
            book.get_sheet_by_name(name).to_python(skip_empty_area=False)
            for name in book.sheet_names
        ]
    except (CalamineError, zipfile.BadZipFile, OSError) as error:
        raise ParseError(f"{where}: cannot open the table: {error}") from error
    filled = [rows for rows in sheets if any(texto(cell) for row in rows for cell in row)]
    if len(filled) != 1:
        raise ParseError(f"{where} has {len(filled)} sheets with content, expected one")
    return filled[0]


def read_archive(
    path: Path, *, ato_id: str, data_ato: date, orgao: str, origem: str, workdir: Path
) -> Parsed:
    """Read and parse the CNE archive. ``origem`` is its manifest path.

    The archive holds the same table in several formats; the OpenDocument copy
    is preferred. The member is written to ``workdir`` under a fixed name and
    read up to a size cap, whatever size the archive declares for it.
    """
    try:
        with zipfile.ZipFile(path) as archive:
            members = [m for m in archive.infolist() if not m.is_dir()]
            if len(members) > MAX_MEMBERS:
                raise ParseError(f"{origem}: {len(members)} members, more than expected")
            chosen = next(
                (
                    (member, suffix)
                    for suffix in (".ods", ".xlsx", ".xls")
                    for member in members
                    if member.filename.lower().endswith(suffix)
                ),
                None,
            )
            if chosen is None:
                raise ParseError(f"{origem}: no spreadsheet in the archive")
            member, suffix = chosen
            with archive.open(member) as stream:
                content = stream.read(MAX_MEMBER_BYTES + 1)
    except zipfile.BadZipFile as error:
        raise ParseError(f"{origem}: not a readable ZIP archive ({error})") from error
    if len(content) > MAX_MEMBER_BYTES:
        raise ParseError(f"{origem}: {member.filename} is larger than {MAX_MEMBER_BYTES} bytes")
    target = workdir / f"quadro{suffix}"
    target.write_bytes(content)
    where = f"{origem}:{member.filename}"
    return parse_quadro(
        _folha(target, where), ato_id=ato_id, data_ato=data_ato, orgao=orgao, origem=where
    )
