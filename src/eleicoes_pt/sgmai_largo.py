"""Parser for the SGMAI workbooks that give each option a column of its own.

This is the layout of the presidential elections of every year and, from 2002
on, of the elections to the Assembleia da República, the European Parliament
and the regional assemblies: one sheet per level (districts and regions,
concelhos, freguesias and, in some years, the continents, countries and
consulates abroad), one row per territory, and after the turnout figures one
column per candidate or list, followed by its percentage and sometimes its
seats.

What changes from year to year is read from the sheet itself:

* columns are found by their label; an unknown label before the options is an
  error, so a new column cannot be mistaken for a list. Percentages and
  columns without a label are not read;
* the totals (the whole count, the national territory, abroad, the regions,
  the continents) are recognised by name, because their codes changed with the
  years, and the same row may be printed in several sheets: it is kept once,
  after checking that every copy agrees;
* until 2001 a column "indicador" carries a message code explained at the foot
  of the sheets. A territory that did not exist at the act carries no figures
  and is not a territory of the act; other messages are kept on the row, and
  so is the footnote a name points to;
* codes may be numbers that lost their leading zero, or have two, four or six
  characters according to the level.

The act date is read from the title rows, or the year from the column "ano",
and checked. Like every parser here, this one reports what the source says and
nothing more: it computes no total and decides no winner.
"""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from zipfile import BadZipFile

from python_calamine import CalamineError, CalamineWorkbook

from eleicoes_pt.cne_mapa_al import normalizar
from eleicoes_pt.model import (
    Parsed,
    ParseError,
    Resultado,
    ResultadoOpcao,
    codigo_de,
    inteiro,
    texto,
)

Row = Sequence[object]

ORGAOS = ("PR", "AR", "PE", "ALRAM", "ALRAA")
# Organs of one region: the total of their workbooks is the region.
REGIONAIS = ("ALRAM", "ALRAA")
MESES = {
    "janeiro": 1,
    "fevereiro": 2,
    "março": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}
_DATA = re.compile(r"(\d{1,2})(?:-| de | )([a-zç]+)(?:-| de | )(\d{4})", re.IGNORECASE)
_ANO = re.compile(r"\b(?:19|20)\d{2}\b")
_ATUALIZACAO = re.compile(r"última ac?tualização\s*-?\s*(.*)$", re.IGNORECASE)
_LEGENDA = re.compile(r"(\d{3}) = (.+)")
_NOTA = re.compile(r"\(?([a-z*])\)\s*(.+)")
_SO_MARCADOR = re.compile(r"\(?[a-z*]\)")
_SO_DATA = re.compile(r"\d{1,2} de [a-zç]+ de \d{4}")
_MARCADOR = re.compile(r"^(.*?)(?:\s+\(?|\()([a-z*])\)$")
_CODIGO = re.compile(r"\d{1,6}|\d{4}[0-9A-Z]{2}")
_SUFIXO = re.compile(r"_([dcf])$")

# Levels of the totals, by the name the row prints (accents and case ignored).
AGREGADOS = {
    "RESULTADOS GLOBAIS": "total",
    "TOTAL NO PAIS": "pais",
    "TOTAL DO PAIS": "pais",
    "TOTAL PAIS": "pais",
    "TERRITORIO NACIONAL": "pais",
    "ESTRANGEIRO": "estrangeiro",
    "EUROPA": "continente",
    "FORA DA EUROPA": "continente",
    "AFRICA": "continente",
    "AMERICA": "continente",
    "ASIA E OCEANIA": "continente",
    "CIRCULO ILHAS": "circulo",
    "CIRCULO COMPENSACAO": "circulo",
    "COMPENSACAO": "circulo",
}
_TOTAL_REGIONAL = ("RESULTADOS GLOBAIS", "REGIAO AUTONOMA", "TOTAL")
_REGIOES = ("ACORES", "MADEIRA")
_SO_MANDATOS = "NUMERO DE MANDATOS"
# Levels whose codes are kept as printed: they changed with the years.
_SEM_CODIGO = ("total", "pais", "estrangeiro", "regiao", "circulo")
# Characters the code of a level has when the sheet does not print all six.
_LARGURA = {"distrito": 2, "ilha": 2, "continente": 2, "concelho": 4, "pais-estrangeiro": 4}
_FORMA = {
    "ilha": "distrito",
    "continente": "distrito",
    "pais-estrangeiro": "concelho",
    "consulado": "freguesia",
}
_ACIMA = {"freguesia": ("distrito", "concelho"), "concelho": ("distrito",)}

_FIGURA = {
    "inscritos": "inscritos",
    "inscr": "inscritos",
    "votantes": "votantes",
    "votos": "votantes",
    "brancos": "brancos",
    "em_branco": "brancos",
    "em branco": "brancos",
    "nulos": "nulos",
}
_FIGURAS = ("inscritos", "votantes", "brancos", "nulos")
_MANDATOS = {"mandatos", "mand", "tot_mand", "total de mandatos"}
_CODIGOS = {"código", "cod_stape", "codigo stape"}
_ANOS = {"ano", "data eleição"}
# Labels of columns that are neither a figure kept nor an option.
_IGNORADAS = {
    "tot_conc",
    "tot_freg",
    "nº conc",
    "nº freg",
    "concelhos",
    "freguesias",
    "consulados",
    "concelhos apurados",
    "freguesias apuradas",
    "total de concelhos",
    "total de freguesias",
    "total de consulados",
    "total de países",
    "total de mesas",
    "votos validamente expressos",
    "votantes voto eletrónico",
    "votantes voto tradicional",
}
_CONHECIDAS = set(_FIGURA) | _MANDATOS | _ANOS | _IGNORADAS | {"indicador"}
# Label of the sheet that repeats a whole workbook in the layout of 1975 to 1999.
_FOLHA_UNICA = "div_admin"
# Text at the foot of the sheets that says nothing about a territory; so does
# the contact address of the service, which is not kept.
_SEM_INTERESSE = (
    "PERCENTAGEM DE VOTOS DOS CANDIDATOS",
    "INDICADOR",
    "WWW ",
    "LISTAS POR ORDEM ALFABETICA",
    "STAPE",
    "AV D CARLOS I",
    "1249 104 LISBOA",
)
# Messages with a meaning for the parser, as the sheets word them.
_SEM_MENSAGEM, _INEXISTENTE = "SEM MENSAGEM", "NAO EXISTIA NA DATA DA ELEICAO"


def _label(cell: object) -> str:
    return texto(cell).lower()


def _inteiro(cell: object, where: str) -> int | None:
    """Return the count in a cell; a dash, like an empty cell, is no value."""
    return None if texto(cell) == "-" else inteiro(cell, where)


def _e_mandatos(label: str) -> bool:
    """Tell a seats column; one workbook labels one of them "mandatos 8"."""
    return label in _MANDATOS or label.startswith("mandatos ")


def _percentagem(label: str) -> bool:
    return not label or label.startswith(("%", "perc"))


def nivel_da_folha(name: str) -> str:
    """Return the level a sheet holds, from its name."""
    plain = normalizar(name)
    for marker, nivel in (
        ("FREGUESI", "freguesia"),
        ("CONCELHO", "concelho"),
        ("CONSULADO", "consulado"),
        ("CONTINENTE", "continente"),
        ("DISTRITO", "distrito"),
        ("GLOBAIS", "global"),
        ("GLOBAL", "global"),
        ("CIRCULO", "ilha"),
        ("REGIAO", "global"),
        ("ELEICOES", "global"),
        ("PAIS", "pais-estrangeiro"),
    ):
        if marker in plain:
            return nivel
    suffix = _SUFIXO.search(name.strip().lower())
    if suffix:
        return {"d": "distrito", "c": "concelho", "f": "freguesia"}[suffix.group(1)]
    raise ParseError(f"unexpected sheet name {name!r}")


@dataclass(frozen=True, slots=True)
class Opcao:
    """The columns of one candidate or list."""

    nome: str
    votos: int
    mandatos: int | None


@dataclass(frozen=True, slots=True)
class Layout:
    """Where the columns of a sheet are, found by label in its header row."""

    width: int
    codigo: int | None
    nome: int
    ano: int | None
    indicador: int | None
    mandatos: int | None  # seats of the row, over every option
    figuras: dict[str, int]
    opcoes: tuple[Opcao, ...]


def _e_cabecalho(row: Row) -> bool:
    labels = {_label(cell) for cell in row}
    return "nulos" in labels and bool(labels & {"inscritos", "inscr"})


def _fixas(header: Sequence[str], first: int, origem: str) -> dict[str, int]:
    """Return the columns read before the options, by what they hold."""
    found: dict[str, int] = {}
    for index in range(first, len(header)):
        label = header[index]
        name = _FIGURA.get(label)
        if _e_mandatos(label):
            name = "mandatos"
        elif label in _ANOS:
            name = "ano"
        elif label == "indicador":
            name = label
        if name is None:
            if not _percentagem(label) and label not in _IGNORADAS:
                raise ParseError(f"{origem}: unknown column {label!r}")
        elif found.setdefault(name, index) != index:
            raise ParseError(f"{origem}: column {label!r} appears twice")
        if name == "nulos":
            break
    missing = [name for name in _FIGURAS if name not in found]
    if missing:
        raise ParseError(f"{origem}: no column {missing}")
    return found


def _opcoes(header_row: Row, start: int, origem: str) -> tuple[int | None, tuple[Opcao, ...]]:
    """Return the column of the seats of the row and the columns of each option."""
    total: int | None = None
    opcoes: list[Opcao] = []
    for index in range(start, len(header_row)):
        label = _label(header_row[index])
        if _percentagem(label) or label in _IGNORADAS:
            continue
        if not _e_mandatos(label):
            name = texto(header_row[index])
            if name in {opcao.nome for opcao in opcoes}:
                raise ParseError(f"{origem}: option {name!r} appears twice")
            opcoes.append(Opcao(name, index, None))
        elif not opcoes and total is None:
            total = index
        elif opcoes and opcoes[-1].mandatos is None:
            opcoes[-1] = replace(opcoes[-1], mandatos=index)
        else:
            raise ParseError(f"{origem}: a seats column that belongs to no option")
    if not opcoes:
        raise ParseError(f"{origem}: no option columns in the header")
    return total, tuple(opcoes)


def layout_de(header_row: Row, origem: str) -> Layout:
    """Locate the columns of a sheet from its header row.

    The columns before the first known label are codes and names: the row is
    identified by the last code and named by the last of those columns.
    """
    header = [_label(cell) for cell in header_row]
    first = next((i for i, label in enumerate(header) if label in _CONHECIDAS), 0)
    codes = [index for index in range(first) if header[index] in _CODIGOS]
    if first == 0 or header[first - 1] in _CODIGOS:
        raise ParseError(f"{origem}: the header has no column for the name of the territory")
    fixas = _fixas(header, first, origem)
    total, opcoes = _opcoes(header_row, fixas["nulos"] + 1, origem)
    if total is not None and "mandatos" in fixas:
        raise ParseError(f"{origem}: two columns for the seats of the row")
    return Layout(
        width=len(header),
        codigo=codes[-1] if codes else None,
        nome=first - 1,
        ano=fixas.get("ano"),
        indicador=fixas.get("indicador"),
        mandatos=fixas.get("mandatos", total),
        figuras={name: fixas[name] for name in _FIGURAS},
        opcoes=opcoes,
    )


def datas_do_titulo(rows: Sequence[Row]) -> tuple[set[date], set[int]]:
    """Return the dates and the years the title rows give for the act.

    The row that cites the order approving the count carries the date of the
    order, not of the act, and is not read.
    """
    dates: set[date] = set()
    years: set[int] = set()
    for row in rows:
        for cell in row:
            text = texto(cell)
            if "despacho" in text.lower():
                continue
            for day, month, year in _DATA.findall(text):
                if month.lower() in MESES:
                    dates.add(date(int(year), MESES[month.lower()], int(day)))
            if "ELEIÇ" in text.upper():
                years.update(int(year) for year in _ANO.findall(text))
    return dates, years


def _forma(codigo: str) -> str:
    """Return the level the shape of a six-character code stands for."""
    if codigo.endswith("0000"):
        return "distrito"
    return "concelho" if codigo.endswith("00") else "freguesia"


def _em_texto(cell: object) -> str:
    return str(int(cell)) if isinstance(cell, float) and cell.is_integer() else texto(cell)


def _nivel(sheet_nivel: str, nome: str, cell: object, orgao: str) -> str:
    """Return the level of a row: the totals go by name, the rest by the sheet.

    One workbook (the second round of 1986) repeats the districts and the
    concelhos in the sheet of the freguesias: a code of a higher level than the
    sheet is read at its own level.
    """
    plain = normalizar(nome)
    if orgao in REGIONAIS and plain.startswith(_TOTAL_REGIONAL):
        return "regiao"
    if plain in AGREGADOS:
        return AGREGADOS[plain]
    nivel = "distrito" if sheet_nivel == "global" else sheet_nivel
    text = _em_texto(cell)
    if len(text) == 6 and _forma(text) in _ACIMA.get(nivel, ()):
        nivel = _forma(text)
    if nivel == "distrito" and plain.endswith(_REGIOES):
        return "regiao"
    return nivel


def _codigo(cell: object, nivel: str, where: str, truncado: bool = False) -> str:
    """Return the code of a row; six characters long below the totals.

    ``truncado`` says the sheet prints its concelhos without the last zero.
    """
    text = _em_texto(cell)
    if nivel in _SEM_CODIGO:
        return text
    width = _LARGURA.get(nivel)
    if width is not None and len(text) in (width - 1, width):
        text = text.zfill(width).ljust(6, "0")
    elif truncado and nivel == "concelho" and len(text) == 5:
        text = f"{text}0"
    codigo = codigo_de(text, where)
    if _forma(codigo) != _FORMA.get(nivel, nivel):
        raise ParseError(f"{where}: {codigo} is not a {nivel} code")
    return codigo


def _e_codigo(cell: object) -> bool:
    if isinstance(cell, float):
        return cell.is_integer()
    return bool(_CODIGO.fullmatch(texto(cell).upper()))


def _nome(cell: object) -> tuple[str, str | None]:
    """Split the name of a row from the "=" and the footnote marker that may follow it."""
    text = texto(cell).removesuffix("=").strip()
    marked = _MARCADOR.fullmatch(text)
    if marked and marked.group(1):
        return marked.group(1), marked.group(2)
    return text, None


@dataclass(slots=True)
class _Linha:
    """A row as read, before its message code and footnote are explained."""

    resultado: Resultado
    opcoes: list[ResultadoOpcao]
    indicador: str
    marcador: str | None
    aviso: str | None = None  # text the row prints where its figures should be


@dataclass(slots=True)
class Folha:
    """What one sheet gives: rows, message codes, footnotes and what was left unread."""

    linhas: list[_Linha] = field(default_factory=list)
    legenda: dict[str, str] = field(default_factory=dict)
    notas: dict[str, str] = field(default_factory=dict)
    atualizado: str | None = None
    provisorio: bool = False
    por_ler: list[str] = field(default_factory=list)
    com_ano: bool = False
    ultima_nota: str | None = None


def _nota_de_rodape(folha: Folha, text: str, where: str) -> bool:
    """Read a message code or a footnote; False if the text is neither."""
    code, note = _LEGENDA.fullmatch(text), _NOTA.fullmatch(text)
    if code:
        if folha.legenda.setdefault(code.group(1), code.group(2)) != code.group(2):
            raise ParseError(f"{where}: message {code.group(1)} explained twice")
    elif note:
        if folha.notas.setdefault(note.group(1), note.group(2)) != note.group(2):
            raise ParseError(f"{where}: footnote {note.group(1)} explained twice")
        folha.ultima_nota = note.group(1)
    return bool(code or note)


def _rodape(folha: Folha, cells: Sequence[object], where: str) -> None:
    """Read a row that is not a territory: a message code, a footnote, the update date."""
    texts = list(dict.fromkeys(texto(cell) for cell in cells if texto(cell)))
    if len(texts) > 1 and _SO_MARCADOR.fullmatch(texts[0]):
        texts = [" ".join(texts)]
    for text in texts:
        update = _ATUALIZACAO.search(text)
        if update:
            folha.atualizado = update.group(1).strip()
        elif folha.atualizado == "" and _SO_DATA.fullmatch(text):
            folha.atualizado = text  # the date, on the row under its label
        elif normalizar(text).startswith("ESCRUTINIO PROVIS"):
            folha.provisorio = True
        elif _nota_de_rodape(folha, text, where):
            continue
        elif "@" not in text and not normalizar(text).startswith(_SEM_INTERESSE):
            raise ParseError(f"{where}: row without a code: {text!r}")


def _ano(cell: object, data_ato: date, where: str) -> bool:
    """Check the year or date a row gives for the act; False if it gives none."""
    if isinstance(cell, date):
        if cell != data_ato:
            raise ParseError(f"{where}: the row is for {cell}, expected {data_ato}")
        return True
    text = _em_texto(cell)
    if not text:
        return False
    if text[:4] != str(data_ato.year):
        raise ParseError(f"{where}: the row is for {text!r}, expected {data_ato.year}")
    return True


def _mandatos_da_linha(folha: Folha, cells: Sequence[object], layout: Layout, where: str) -> None:
    """Read a row that only gives the seats of each option of the total above it."""
    if not folha.linhas or folha.linhas[-1].resultado.nivel != "regiao":
        raise ParseError(f"{where}: seats without the total they belong to")
    linha = folha.linhas[-1]
    seats = {opcao.nome: _inteiro(cells[opcao.votos], where) for opcao in layout.opcoes}
    linha.opcoes = [replace(option, mandatos=seats[option.sigla]) for option in linha.opcoes]


def _dados(
    cells: Sequence[object], layout: Layout, base: Resultado, where: str
) -> tuple[Resultado, list[ResultadoOpcao]]:
    """Read the figures and the options of a row."""
    figures = {name: _inteiro(cells[column], where) for name, column in layout.figuras.items()}
    resultado = replace(
        base,
        inscritos=figures["inscritos"],
        votantes=figures["votantes"],
        brancos=figures["brancos"],
        nulos=figures["nulos"],
        mandatos=_inteiro(cells[layout.mandatos], where) if layout.mandatos is not None else None,
    )
    opcoes: list[ResultadoOpcao] = []
    for opcao in layout.opcoes:
        votos = _inteiro(cells[opcao.votos], where)
        seats = _inteiro(cells[opcao.mandatos], where) if opcao.mandatos is not None else None
        if votos is None and seats is None:
            continue
        opcoes.append(
            ResultadoOpcao(
                ato_id=base.ato_id,
                orgao=base.orgao,
                codigo=base.codigo,
                nivel=base.nivel,
                sigla=opcao.nome,
                denominacao=None,
                votos=votos,
                mandatos=seats,
                fonte_local=where,
            )
        )
    return resultado, opcoes


def _aviso(cells: list[object], layout: Layout) -> str | None:
    """Take out of a row the text printed where its figures should be, and return it."""
    column = layout.figuras["inscritos"]
    text = texto(cells[column])
    if not text or not any(character.isalpha() for character in text):
        return None
    cells[column] = ""
    return text.strip("«» ")


def _so_nome(cells: Sequence[object], layout: Layout) -> bool:
    """Tell a row that gives a code and a name and nothing else."""
    kept = (layout.codigo, layout.nome)
    return not any(texto(cell) for index, cell in enumerate(cells) if index not in kept)


@dataclass(frozen=True, slots=True)
class _Contexto:
    ato_id: str
    data_ato: date
    orgao: str
    sheet_nivel: str
    truncado: bool


def _sem_ultimo_zero(rows: Sequence[Row], layout: Layout) -> bool:
    """Tell a sheet that prints six-character codes without their last zero.

    A number that lost its leading zero also has five characters; a text of
    five characters that starts with a zero did not lose it, so in that sheet
    what is missing is the end of every code of five characters.
    """
    if layout.codigo is None:
        return False
    codes = (row[layout.codigo] for row in rows if len(row) > layout.codigo)
    return any(
        isinstance(code, str) and len(code.strip()) == 5 and code[0] == "0" for code in codes
    )


def _e_territorio(code: object, nome: str, orgao: str) -> bool:
    """Tell a row of a territory from a footer: by its code, or by the name of a total."""
    if _e_codigo(code):
        return True
    plain = normalizar(nome)
    named = plain in AGREGADOS or (orgao in REGIONAIS and plain.startswith(_TOTAL_REGIONAL))
    return texto(code) == "" and named


def _sem_figuras(
    folha: Folha, cells: Sequence[object], nome: str, code: object, where: str
) -> None:
    """Deal with a coded row that is not a territory with figures, or raise."""
    if not nome:
        # A total printed out of its columns cannot be read by label.
        if not any(normalizar(texto(cell)) in AGREGADOS for cell in cells):
            raise ParseError(f"{where}: row without a name")
        folha.por_ler.append(where)
    elif folha.ultima_nota is None:
        raise ParseError(f"{where}: {nome!r} has no figures")
    else:
        # The territories a footnote lists, one per row, under it.
        folha.notas[folha.ultima_nota] += f"; {_em_texto(code)} {nome}"


def _linha(folha: Folha, cells: list[object], layout: Layout, ctx: _Contexto, where: str) -> None:
    """Read one row under a header: a territory, a seats row or a footer."""
    nome, marcador = _nome(cells[layout.nome])
    code = cells[layout.codigo] if layout.codigo is not None else ""
    if normalizar(nome) == _SO_MANDATOS:
        _mandatos_da_linha(folha, cells, layout, where)
        return
    if not _e_territorio(code, nome, ctx.orgao):
        _rodape(folha, cells, where)
        return
    aviso = _aviso(cells, layout)
    if not nome or (aviso is None and _so_nome(cells, layout)):
        _sem_figuras(folha, cells, nome, code, where)
        return
    if layout.ano is not None and _ano(cells[layout.ano], ctx.data_ato, where):
        folha.com_ano = True
    nivel = _nivel(ctx.sheet_nivel, nome, code, ctx.orgao)
    base = Resultado(
        ato_id=ctx.ato_id,
        orgao=ctx.orgao,
        codigo=_codigo(code, nivel, where, ctx.truncado),
        nivel=nivel,
        nome=nome,
        nome_pai=None,
        inscritos=None,
        votantes=None,
        brancos=None,
        nulos=None,
        mandatos=None,
        mensagem=None,
        fonte_local=where,
    )
    resultado, opcoes = _dados(cells, layout, base, where)
    indicador = _em_texto(cells[layout.indicador]) if layout.indicador is not None else ""
    folha.linhas.append(
        _Linha(resultado, opcoes, indicador.zfill(3) if indicador else "", marcador, aviso)
    )


def ler_folha(
    rows: Sequence[Row], *, ato_id: str, data_ato: date, orgao: str, sheet_nivel: str, origem: str
) -> Folha:
    """Read the rows of one sheet, as printed: messages and footnotes are explained later."""
    if orgao not in ORGAOS:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    start = next((i for i, row in enumerate(rows) if _e_cabecalho(row)), None)
    if start is None:
        raise ParseError(f"{origem}: no header row")
    layout = layout_de(rows[start], f"{origem}!{start + 1}")
    truncado = sheet_nivel == "concelho" and _sem_ultimo_zero(rows[start + 1 :], layout)
    ctx = _Contexto(ato_id, data_ato, orgao, sheet_nivel, truncado)
    folha = Folha()
    for offset, row in enumerate(rows[start + 1 :], start=start + 2):  # 1-based sheet row
        where = f"{origem}!{offset}"
        if _e_cabecalho(row):
            layout = layout_de(row, where)  # some sheets start again for the rows abroad
            continue
        cells = list(row) + [""] * (layout.width - len(row))
        if any(texto(cell) for cell in cells):
            _linha(folha, cells, layout, ctx, where)
    if not folha.linhas:
        raise ParseError(f"{origem}: no data rows")
    return folha


def _mensagem(linha: _Linha, folha: Folha, legenda: dict[str, str]) -> tuple[bool, str | None]:
    """Return whether the territory existed at the act, and the message of its row."""
    where = linha.resultado.fonte_local
    parts: list[str] = []
    if linha.indicador:
        if linha.indicador not in legenda:
            raise ParseError(f"{where}: unknown message {linha.indicador!r}")
        plain = normalizar(legenda[linha.indicador])
        if plain == _INEXISTENTE:
            row = linha.resultado
            figures = [row.inscritos, row.votantes, row.brancos, row.nulos]
            if any(figures) or any(option.votos for option in linha.opcoes):
                raise ParseError(f"{where}: figures on a territory that did not exist")
            return False, None
        if plain != _SEM_MENSAGEM:
            parts.append(legenda[linha.indicador])
    if linha.marcador is not None:
        if linha.marcador not in folha.notas:
            raise ParseError(f"{where}: footnote {linha.marcador!r} is not explained")
        parts.append(folha.notas[linha.marcador])
    if linha.aviso is not None:
        parts.append(linha.aviso)
    return True, "; ".join(parts) or None


def _notas_da_folha(parsed: Parsed, name: str, folha: Folha) -> None:
    """Keep what a sheet says besides its rows; a marker reused by another sheet is named."""
    for marker, text in folha.notas.items():
        key = f"nota {marker})"
        if parsed.notas.setdefault(key, text) != text:
            parsed.notas[f"{key} {name}"] = text
    if folha.atualizado:
        parsed.notas["atualizado"] = folha.atualizado
    if folha.por_ler:
        parsed.notas[f"por ler {name}"] = ", ".join(folha.por_ler)


def _juntar(folhas: dict[str, Folha], origem: str) -> Parsed:
    """Put the sheets together: explain messages and footnotes, drop what did not exist."""
    parsed = Parsed()
    legenda: dict[str, str] = {}
    for name, folha in folhas.items():
        for code, text in folha.legenda.items():
            if legenda.setdefault(code, text) != text:
                raise ParseError(f"{origem}#{name}: message {code} explained twice")
    for name, folha in folhas.items():
        for linha in folha.linhas:
            existed, mensagem = _mensagem(linha, folha, legenda)
            if existed:
                parsed.resultados.append(replace(linha.resultado, mensagem=mensagem))
                parsed.opcoes.extend(linha.opcoes)
        _notas_da_folha(parsed, name, folha)
    parsed.notas.update({f"mensagem {code}": text for code, text in sorted(legenda.items())})
    return parsed


_COMPARADAS = ("inscritos", "votantes", "brancos", "nulos")
_TOTAIS = ("total", "pais", "estrangeiro", "regiao")


def _diferencas(kept: Resultado, row: Resultado, votes: dict[str, dict[str, int | None]]) -> str:
    """Return what two copies of a row disagree on; empty if they agree."""
    figures = [
        name
        for name in _COMPARADAS
        if None not in (getattr(kept, name), getattr(row, name))
        and getattr(kept, name) != getattr(row, name)
    ]
    if not figures and votes.get(kept.fonte_local) != votes.get(row.fonte_local):
        figures = ["votes"]
    return ", ".join(figures)


def _sem_repetidos(parsed: Parsed, origem: str) -> Parsed:
    """Keep one copy of a row that the workbook prints in several sheets.

    A total closes several sheets, under codes that differ from sheet to
    sheet, so the totals are matched by level and name; other rows by level and
    code. The copies must agree on every figure both print and on the votes of
    each option; a workbook that contradicts itself is an error.

    One workbook (2015) closes the sheets of the national territory with a row
    called "Resultados Globais" that repeats, figure by figure, the total of
    the national territory and not the whole count: that row is a copy of the
    national total under another name, and is noted.
    """
    votes: dict[str, dict[str, int | None]] = {}
    for option in parsed.opcoes:
        votes.setdefault(option.fonte_local, {})[option.sigla] = option.votos
    first: dict[tuple[str, str], Resultado] = {}
    dropped: set[str] = set()
    renamed: list[str] = []
    for row in parsed.resultados:
        key = (row.nivel, row.codigo)
        if row.nivel in _TOTAIS:
            # The total of a regional act is the region, whatever the row calls it.
            regional = row.orgao in REGIONAIS and row.nivel == "regiao"
            key = (row.nivel, "" if regional else normalizar(row.nome))
        kept = first.setdefault(key, row)
        if kept is row:
            continue
        differences = _diferencas(kept, row, votes)
        if differences:
            national = next((r for (level, _), r in first.items() if level == "pais"), None)
            if row.nivel != "total" or national is None or _diferencas(national, row, votes):
                raise ParseError(
                    f"{origem}: the rows at {kept.fonte_local} and {row.fonte_local} differ "
                    f"({differences})"
                )
            renamed.append(row.fonte_local.removeprefix(f"{origem}#"))
        dropped.add(row.fonte_local)
    notas = dict(parsed.notas)
    if renamed:
        notas["total nacional com o nome do total global"] = ", ".join(renamed)
    return Parsed(
        resultados=[row for row in parsed.resultados if row.fonte_local not in dropped],
        opcoes=[option for option in parsed.opcoes if option.fonte_local not in dropped],
        notas=notas,
    )


def _titulos(rows: Sequence[Row]) -> Sequence[Row]:
    start = next((i for i, row in enumerate(rows) if _e_cabecalho(row)), 0)
    return rows[:start]


def _verificar_data(
    sheets: dict[str, Sequence[Row]], folhas: dict[str, Folha], data_ato: date, origem: str
) -> bool:
    """Check the act the workbook says it is for; return whether the count is provisional."""
    dates: set[date] = set()
    years: set[int] = set()
    title = ""
    for rows in sheets.values():
        found = datas_do_titulo(_titulos(rows))
        dates |= found[0]
        years |= found[1]
        title += " ".join(texto(cell) for row in _titulos(rows) for cell in row).lower()
    if dates - {data_ato} or years - {data_ato.year}:
        given = sorted(str(day) for day in dates) or sorted(years)
        raise ParseError(f"{origem}: the file is for {given}, expected {data_ato}")
    if not (dates or years or any(folha.com_ano for folha in folhas.values())):
        raise ParseError(f"{origem}: nothing in the file says which act it is for")
    return "provis" in title or any(folha.provisorio for folha in folhas.values())


def _com_titulo(sheets: dict[str, Sequence[Row]], titulo: str) -> list[str]:
    """Return the sheets whose title rows carry ``titulo``, whatever its case and accents."""
    wanted = normalizar(titulo)
    return [
        name
        for name, rows in sheets.items()
        if wanted in normalizar(" ".join(texto(cell) for row in _titulos(rows) for cell in row))
    ]


def read_sheets_com_titulo(
    sheets: dict[str, Sequence[Row]],
    *,
    titulo: str,
    ato_id: str,
    data_ato: date,
    orgao: str,
    origem: str,
) -> Parsed:
    """Parse only the sheets of a workbook whose title carries ``titulo``.

    The workbook of a repeated vote brings the sheets of the first vote along,
    under their own title: those belong to the other workbook, and the note of
    the source names them.
    """
    kept = _com_titulo(sheets, titulo)
    if not kept:
        raise ParseError(f"{origem}: no sheet has {titulo!r} in its title")
    parsed = read_sheets(
        {name: sheets[name] for name in kept},
        ato_id=ato_id,
        data_ato=data_ato,
        orgao=orgao,
        origem=origem,
    )
    outras = [name for name in sheets if name not in kept]
    if outras:
        parsed.notas["nota folhas de outra votação"] = (
            f"Só foram lidas as folhas cujo título diz «{titulo}». As outras têm o título da "
            "votação anterior e não foram lidas deste ficheiro: " + ", ".join(outras) + "."
        )
    return parsed


def read_sheets(
    sheets: dict[str, Sequence[Row]], *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Parse the sheets of one workbook, given by name."""
    folhas: dict[str, Folha] = {}
    seen: dict[str, str] = {}
    unread: list[str] = []
    for name, rows in sheets.items():
        if any(_FOLHA_UNICA in {_label(cell) for cell in row} for row in rows[:6]):
            unread.append(name)  # the same figures in the layout of another parser
            continue
        try:
            nivel = nivel_da_folha(name)
        except ParseError as error:
            raise ParseError(f"{origem}: {error}") from error
        if seen.setdefault(nivel, name) != name:
            raise ParseError(f"{origem}: two sheets for the level {nivel!r}")
        folhas[name] = ler_folha(
            rows,
            ato_id=ato_id,
            data_ato=data_ato,
            orgao=orgao,
            sheet_nivel=nivel,
            origem=f"{origem}#{name}",
        )
    if not folhas:
        raise ParseError(f"{origem}: no sheet with data")
    read = {name: sheets[name] for name in folhas}
    provisional = _verificar_data(read, folhas, data_ato, origem)
    parsed = _juntar(folhas, origem)
    if provisional:
        parsed.notas["apuramento"] = "provisorio"
    if unread:
        parsed.notas["folhas por ler"] = ", ".join(unread)
    return _sem_repetidos(parsed, origem)


def read_workbook(
    path: Path,
    *,
    ato_id: str,
    data_ato: date,
    orgao: str,
    origem: str,
    so_titulo: str | None = None,
) -> Parsed:
    """Read the sheets of one workbook; ``origem`` is its path under ``data/raw``.

    With ``so_titulo``, only the sheets whose title carries that text.
    """
    try:
        book = CalamineWorkbook.from_filelike(io.BytesIO(path.read_bytes()))
    except (CalamineError, BadZipFile, OSError) as error:
        raise ParseError(f"{origem}: cannot open the workbook: {error}") from error
    sheets: dict[str, Sequence[Row]] = {}
    for name in book.sheet_names:
        rows = book.get_sheet_by_name(name).to_python()
        if rows:
            sheets[name] = rows
    if so_titulo is None:
        return read_sheets(sheets, ato_id=ato_id, data_ato=data_ato, orgao=orgao, origem=origem)
    return read_sheets_com_titulo(
        sheets, titulo=so_titulo, ato_id=ato_id, data_ato=data_ato, orgao=orgao, origem=origem
    )
