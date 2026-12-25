"""Parser for the SGMAI workbooks of the vote abroad in the elections to the
Assembleia da República of 1995 to 2005.

The workbooks of those acts have only the national territory; the vote of the
two constituencies abroad, Europa and Fora da Europa, comes in a file of its
own, in one of two layouts.

**1995.** One sheet without a header. Each row starts with four codes
(constituency, continent, country, consulate), then the name, the turnout
figures each followed by a percentage, and the lists in groups of four cells
(sigla, votes, percentage, seats). The codes say what the row is: all zeros
for the whole vote abroad, a constituency, a continent of the constituency
Fora da Europa, a country, a consulate; ``99 99`` is the rest of the countries
of a continent. The six characters of the four codes are the code of the row.
Nothing in the file says which act it is for.

**1999 to 2005.** A sheet ``TOTAL`` with a block for each constituency (its
total and the seats of each list), and a sheet for each continent, with a row
for the continent, one for each country and, under a country, one for each
consulate that is counted apart. Every row of figures is followed by a row of
percentages, which is not read. The sheets number nothing, so a row gets a
code of the same shape as in 1995: the two characters that sheet gives the
continent, then the position of the country in its sheet and of the consulate
under its country. These codes mean nothing outside the act.

The total of the sheet of Europa repeats the constituency of the sheet
``TOTAL``; it is checked against it and kept once. The year is read from the
title of the sheet ``TOTAL`` and checked. The sheets of polling tables, of
electoral rolls, of remarks and of candidates are not read, and the note of
the source says so.

A constituency or a continent is named without the word that says what it is
("CIRCULO EUROPA", "Círculo da Europa" and "CONTINENTE ÁFRICA" are Europa and
África), so that two sources of one act name it alike. Like every parser here,
this one reports what the source says and nothing more.
"""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zipfile import BadZipFile

from python_calamine import CalamineError, CalamineWorkbook

from eleicoes_pt.cne_mapa_al import normalizar
from eleicoes_pt.model import (
    Parsed,
    ParseError,
    Resultado,
    ResultadoOpcao,
    curto,
    inteiro,
    texto,
)

Row = Sequence[object]
Lista = tuple[str, int, int | None]  # sigla, votes, seats

ORGAO = "AR"
ESTRANGEIRO, CIRCULO, PAIS, CONSULADO = "estrangeiro", "continente", "pais-estrangeiro", "consulado"
# The constituencies, and the two characters the 1995 sheet gives each continent.
CIRCULOS = {"EUROPA": "100000", "FORA DA EUROPA": "200000"}
CONTINENTES = {"EUROPA": "11", "AFRICA": "21", "AMERICA": "22", "ASIA E OCEANIA": "23"}
MAX_LINHAS = 99  # countries of a continent, or consulates of a country

NOTA_SEM_DATA = (
    "A folha não imprime a data nem o ano do ato; a ligação ao ato vem do endereço e da soma de "
    "controlo do ficheiro, no manifesto."
)

_NIVEL_NO_NOME = re.compile(r"(?:C[IÍ]RCULO|CONTINENTE)\s+(?:D[AEO]S?\s+)?(.+)", re.IGNORECASE)
_TITULO_TOTAL = re.compile(r"Legislativas\s+(\d{4})", re.IGNORECASE)
_TITULO_FOLHA = re.compile(r"Legislativas\s+(\d{4})\s*\|\s*(.+)", re.IGNORECASE)
_POR_LER = re.compile(r"Obs\.?|Mesas .+|Cadernos|Candidatos")
_FIXAS_1995 = 12  # four codes, the name, and the turnout figures with their percentages
_GRUPO_1995 = 4
_CABECALHO = ("mesas", "mesas apuradas", "inscritos", "votantes", "em branco", "nulos")
_PRIMEIRA = 2  # first column of the header labels in the sheets of 1999 to 2005
_LISTAS = _PRIMEIRA + len(_CABECALHO)
_INSCRITOS, _VOTANTES, _BRANCOS, _NULOS = 4, 5, 6, 7


def _sem_nivel(name: str, where: str) -> str:
    """Return the name of a constituency or continent without the word for its level."""
    match = _NIVEL_NO_NOME.fullmatch(name)
    if match is None:
        raise ParseError(f"{where}: {curto(name)} does not name a constituency or a continent")
    return match.group(1)


def _vazia(row: Row) -> bool:
    return not any(texto(cell) for cell in row)


def _celula(row: Row, index: int) -> object:
    return row[index] if index < len(row) else ""


# --- 1995 ---------------------------------------------------------------------


def _digitos(cell: object, width: int, where: str) -> str:
    """Return one of the four codes of a row: digits, as text of a fixed width."""
    if isinstance(cell, float) and cell.is_integer() and cell >= 0:
        cell = f"{int(cell):0{width}d}"
    text = texto(cell)
    if len(text) != width or not text.isascii() or not text.isdecimal():
        raise ParseError(f"{where}: {curto(cell)} is not a code of {width} digits")
    return text


def _nivel_1995(circulo: str, continente: str, pais: str, consulado: str, where: str) -> str:
    """Return the level the four codes of a row say it is."""
    lower = (continente, pais, consulado)
    if circulo == "0":
        expected, nivel = ("0", "00", "00"), ESTRANGEIRO
    elif continente == "0" or pais == "00":
        expected, nivel = (continente, "00", "00"), CIRCULO
    elif pais == "99":
        expected, nivel = (continente, "99", "99"), PAIS  # the rest of the countries
    elif consulado == "00":
        return PAIS
    else:
        return CONSULADO
    if lower != expected:
        raise ParseError(f"{where}: unexpected codes {circulo} {continente} {pais} {consulado}")
    return nivel


def _listas_1995(cells: Row, nivel: str, constituency: bool, where: str) -> list[Lista]:
    rest = list(cells[_FIXAS_1995:])
    found: list[Lista] = []
    siglas: set[str] = set()
    for start in range(0, len(rest), _GRUPO_1995):
        if not any(texto(cell) for cell in rest[start : start + _GRUPO_1995]):
            continue  # a list that did not stand in this constituency
        sigla = texto(rest[start])
        votos = inteiro(_celula(rest, start + 1), where)
        seats = inteiro(_celula(rest, start + 3), where)
        if not sigla or votos is None:
            raise ParseError(f"{where}: a group of list cells without its sigla or its votes")
        if sigla in siglas:
            raise ParseError(f"{where}: list {sigla!r} appears twice")
        if seats is not None and not constituency:
            raise ParseError(f"{where}: seats printed on a {nivel} row")
        siglas.add(sigla)
        found.append((sigla, votos, seats))
    if not found:
        raise ParseError(f"{where}: a row without lists")
    return found


def parse_folha_1995(rows: Sequence[Row], *, ato_id: str, orgao: str, origem: str) -> Parsed:
    """Parse the single sheet of the 1995 layout. ``origem`` names the file and sheet."""
    if orgao != ORGAO:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    parsed = Parsed(notas={"nota data": NOTA_SEM_DATA})
    seen: set[str] = set()
    for offset, row in enumerate(rows, start=1):
        where = f"{origem}!{offset}"
        if _vazia(row):
            continue
        if len(row) < _FIXAS_1995 + 2:
            raise ParseError(f"{where}: a row of {len(row)} cells")
        codes = [_digitos(row[i], width, where) for i, width in enumerate((1, 1, 2, 2))]
        nivel = _nivel_1995(*codes, where=where)
        codigo = "".join(codes)
        if codigo in seen:
            raise ParseError(f"{where}: code {codigo} appears twice")
        seen.add(codigo)
        nome = texto(row[4])
        if not nome:
            raise ParseError(f"{where}: a row without a name")
        constituency = nivel == ESTRANGEIRO or (nivel == CIRCULO and codes[1] == "0")
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=codigo,
                nivel=nivel,
                nome=_sem_nivel(nome, where) if nivel == CIRCULO else nome,
                nome_pai=None,
                inscritos=inteiro(row[5], where),
                votantes=inteiro(row[6], where),
                brancos=inteiro(row[8], where),
                nulos=inteiro(row[10], where),
                mandatos=None,
                mensagem=None,
                fonte_local=where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(ato_id, orgao, codigo, nivel, sigla, None, votos, seats, where)
            for sigla, votos, seats in _listas_1995(row, nivel, constituency, where)
        )
    if not parsed.resultados:
        raise ParseError(f"{origem}: no data rows")
    return parsed


# --- 1999 to 2005 ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Linha:
    """The figures of one row of the sheets of 1999 to 2005."""

    inscritos: int | None
    votantes: int | None
    brancos: int | None
    nulos: int | None
    votos: tuple[int, ...]


def _siglas(row: Row, where: str) -> tuple[str, ...]:
    """Check a header row and return the lists it names, in order."""
    labels = tuple(texto(_celula(row, _PRIMEIRA + i)).lower() for i in range(len(_CABECALHO)))
    if labels != _CABECALHO or any(texto(cell) for cell in row[:_PRIMEIRA]):
        raise ParseError(f"{where}: unexpected header {[curto(c) for c in row[:_LISTAS]]}")
    siglas = [texto(cell) for cell in row[_LISTAS:]]
    while siglas and not siglas[-1]:
        siglas.pop()
    if not siglas or "" in siglas or len(set(siglas)) != len(siglas):
        raise ParseError(f"{where}: unexpected list columns {[curto(s) for s in siglas]}")
    return tuple(siglas)


def _figuras(row: Row, siglas: Sequence[str], where: str) -> _Linha:
    votes: list[int] = []
    for index in range(len(siglas)):
        found = inteiro(_celula(row, _LISTAS + index), where)
        if found is None:
            raise ParseError(f"{where}: list {siglas[index]!r} without votes")
        votes.append(found)
    if any(texto(cell) for cell in row[_LISTAS + len(siglas) :]):
        raise ParseError(f"{where}: figures beyond the last list")
    return _Linha(
        inteiro(_celula(row, _INSCRITOS), where),
        inteiro(_celula(row, _VOTANTES), where),
        inteiro(_celula(row, _BRANCOS), where),
        inteiro(_celula(row, _NULOS), where),
        tuple(votes),
    )


def _percentagens(row: Row, where: str) -> None:
    """Check that a row without a name is the row of percentages of the one above."""
    for cell in row:
        if texto(cell) and not (isinstance(cell, (int, float)) and 0 <= cell <= 1):
            raise ParseError(f"{where}: {curto(cell)} on a row without a name")


def _juntar(
    parsed: Parsed,
    figuras: _Linha,
    siglas: Sequence[str],
    seats: Sequence[int | None],
    *,
    ato_id: str,
    codigo: str,
    nivel: str,
    nome: str,
    where: str,
) -> None:
    parsed.resultados.append(
        Resultado(
            ato_id=ato_id,
            orgao=ORGAO,
            codigo=codigo,
            nivel=nivel,
            nome=nome,
            nome_pai=None,
            inscritos=figuras.inscritos,
            votantes=figuras.votantes,
            brancos=figuras.brancos,
            nulos=figuras.nulos,
            mandatos=None,
            mensagem=None,
            fonte_local=where,
        )
    )
    parsed.opcoes.extend(
        ResultadoOpcao(ato_id, ORGAO, codigo, nivel, sigla, None, votos, mandatos, where)
        for sigla, votos, mandatos in zip(siglas, figuras.votos, seats, strict=True)
    )


@dataclass(frozen=True, slots=True)
class _Circulo:
    """A constituency as the sheet ``TOTAL`` gives it."""

    siglas: tuple[str, ...]
    figuras: _Linha


def _bloco(
    rows: Sequence[Row], start: int, origem: str
) -> tuple[tuple[str, ...], _Linha, int, list[int | None]]:
    """Read the header, the total and the seats of the block that starts at ``start``."""
    filled = [i for i in range(start + 1, len(rows)) if not _vazia(rows[i])]
    if len(filled) < 4:
        raise ParseError(f"{origem}!{start + 1}: a constituency without its rows")
    header, total, percent, mandates = filled[:4]
    siglas = _siglas(rows[header], f"{origem}!{header + 1}")
    if texto(_celula(rows[total], 1)) != "Total":
        raise ParseError(f"{origem}!{total + 1}: expected the total of the constituency")
    figuras = _figuras(rows[total], siglas, f"{origem}!{total + 1}")
    _percentagens(rows[percent], f"{origem}!{percent + 1}")
    where = f"{origem}!{mandates + 1}"
    if texto(_celula(rows[mandates], 1)) != "Mandatos":
        raise ParseError(f"{where}: expected the seats of the constituency")
    seats = [inteiro(_celula(rows[mandates], _LISTAS + i), where) for i in range(len(siglas))]
    return siglas, figuras, total, seats


def _folha_total(
    rows: Sequence[Row], parsed: Parsed, *, ato_id: str, data_ato: date, origem: str
) -> dict[str, _Circulo]:
    """Read the sheet ``TOTAL``: the year, and a block for each constituency."""
    years = [
        int(match.group(1))
        for row in rows
        if (match := _TITULO_TOTAL.fullmatch(texto(_celula(row, 1))))
    ]
    if years != [data_ato.year]:
        raise ParseError(f"{origem}: the sheet is for {years}, expected {data_ato.year}")
    found: dict[str, _Circulo] = {}
    for index, row in enumerate(rows):
        cell = _celula(row, 1)
        where = f"{origem}!{index + 1}"
        if isinstance(cell, (date, datetime)):
            day = cell.date() if isinstance(cell, datetime) else cell
            parsed.notas["nota data"] = (
                f"A folha TOTAL imprime no fim a data {day.isoformat()}, sem dizer a que se refere."
            )
            continue
        title = texto(cell)
        if not title.lower().startswith(("círculo", "circulo")):
            continue
        nome = _sem_nivel(title, where)
        codigo = CIRCULOS.get(normalizar(nome))
        if codigo is None or normalizar(nome) in found:
            raise ParseError(f"{where}: unexpected constituency {curto(title)}")
        siglas, figuras, total, seats = _bloco(rows, index, origem)
        found[normalizar(nome)] = _Circulo(siglas, figuras)
        _juntar(
            parsed,
            figuras,
            siglas,
            seats,
            ato_id=ato_id,
            codigo=codigo,
            nivel=CIRCULO,
            nome=nome,
            where=f"{origem}!{total + 1}",
        )
    if set(found) != set(CIRCULOS):
        raise ParseError(f"{origem}: expected the two constituencies, found {sorted(found)}")
    return found


def _titulo_continente(
    rows: Sequence[Row], parsed: Parsed, *, data_ato: date, origem: str
) -> tuple[str, str] | None:
    """Return the name and the code prefix of the continent of a sheet; None if it has none."""
    title = _TITULO_FOLHA.fullmatch(texto(_celula(rows[0], 0))) if rows else None
    if title is None:
        return None
    nome = texto(title.group(2))
    prefix = CONTINENTES.get(normalizar(nome))
    if prefix is None:
        raise ParseError(f"{origem}!1: unexpected continent {curto(nome)}")
    if int(title.group(1)) != data_ato.year:
        parsed.notas[f"nota título {nome}"] = (
            f"O título da folha diz {title.group(1)} e o ato é de {data_ato.year}; as listas e o "
            "total são os que a folha TOTAL dá ao círculo."
        )
    return nome, prefix


def _linhas_com_dados(rows: Sequence[Row], circulo: _Circulo, origem: str) -> list[int]:
    """Check the header of a continent sheet; return the rows under it that are not empty."""
    filled = [i for i in range(1, len(rows)) if not _vazia(rows[i])]
    if not filled or _siglas(rows[filled[0]], f"{origem}!{filled[0] + 1}") != circulo.siglas:
        raise ParseError(f"{origem}: the lists are not those of the constituency in TOTAL")
    return filled[1:]


@dataclass(slots=True)
class _Contagem:
    """Where a continent sheet is: its total seen, the country and the consulate reached."""

    prefix: str
    nome: str
    total: bool = False
    country: int = 0
    consulate: int = 0

    def classificar(self, first: str, second: str, where: str) -> tuple[str, str, str]:
        """Return the code, the level and the name of a row of figures."""
        if first == "Total":
            if self.total or second or self.country:
                raise ParseError(f"{where}: unexpected total")
            self.total = True
            return f"{self.prefix}0000", CIRCULO, self.nome
        if first and second:
            raise ParseError(f"{where}: a row with two names")
        if first:
            self.country, self.consulate = self.country + 1, 0
        elif not self.country:
            raise ParseError(f"{where}: a consulate before any country")
        else:
            self.consulate += 1
        if max(self.country, self.consulate) > MAX_LINHAS:
            raise ParseError(f"{where}: more rows than the codes can number")
        if first:
            return f"{self.prefix}{self.country:02d}00", PAIS, first
        return f"{self.prefix}{self.country:02d}{self.consulate:02d}", CONSULADO, second

    def verificar(self, origem: str) -> None:
        if not self.total or not self.country:
            raise ParseError(f"{origem}: a continent without its total or without countries")


def _folha_continente(
    rows: Sequence[Row],
    parsed: Parsed,
    circulos: dict[str, _Circulo],
    *,
    ato_id: str,
    data_ato: date,
    origem: str,
) -> str | None:
    """Read the sheet of one continent; return its name, or None if it is not one."""
    found = _titulo_continente(rows, parsed, data_ato=data_ato, origem=origem)
    if found is None:
        return None
    nome, prefix = found
    europe = prefix == CONTINENTES["EUROPA"]
    circulo = circulos["EUROPA" if europe else "FORA DA EUROPA"]
    siglas, none = circulo.siglas, [None] * len(circulo.siglas)
    conta = _Contagem(prefix, nome)
    for index in _linhas_com_dados(rows, circulo, origem):
        row, where = rows[index], f"{origem}!{index + 1}"
        first, second = texto(_celula(row, 0)), texto(_celula(row, 1))
        if not first and not second:
            _percentagens(row, where)
            continue
        figuras = _figuras(row, siglas, where)
        codigo, nivel, name = conta.classificar(first, second, where)
        if europe and nivel == CIRCULO:
            # The same row as the constituency in TOTAL: checked, kept once.
            if figuras != circulo.figuras:
                raise ParseError(f"{where}: differs from the constituency in TOTAL")
            continue
        _juntar(
            parsed,
            figuras,
            siglas,
            none,
            ato_id=ato_id,
            codigo=codigo,
            nivel=nivel,
            nome=name,
            where=where,
        )
    conta.verificar(origem)
    return nome


def parse_folhas(
    sheets: dict[str, Sequence[Row]], *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Parse the sheets of the layout of 1999 to 2005, given by name."""
    if orgao != ORGAO:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    if "TOTAL" not in sheets:
        raise ParseError(f"{origem}: no sheet TOTAL")
    parsed = Parsed()
    circulos = _folha_total(
        sheets["TOTAL"], parsed, ato_id=ato_id, data_ato=data_ato, origem=f"{origem}#TOTAL"
    )
    continents: list[str] = []
    unread: list[str] = []
    for name, rows in sheets.items():
        if name == "TOTAL":
            continue
        found = _folha_continente(
            rows, parsed, circulos, ato_id=ato_id, data_ato=data_ato, origem=f"{origem}#{name}"
        )
        if found is not None:
            continents.append(normalizar(found))
        elif _POR_LER.fullmatch(name):
            unread.append(name)
        else:
            raise ParseError(f"{origem}: unexpected sheet {curto(name)}")
    if sorted(continents) != sorted(CONTINENTES):
        raise ParseError(f"{origem}: expected a sheet for each continent, found {continents}")
    if unread:
        parsed.notas["nota folhas por ler"] = (
            "Folhas do ficheiro que não foram lidas (mesas de voto, cadernos eleitorais, "
            "observações e candidatos): " + ", ".join(unread) + "."
        )
    return parsed


def read_workbook(path: Path, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Read one workbook of the vote abroad; ``origem`` is its path under ``data/raw``."""
    try:
        # Opened from its bytes, so that the format is told from the content and
        # not from the name of the file.
        book = CalamineWorkbook.from_filelike(io.BytesIO(path.read_bytes()))
    except (CalamineError, BadZipFile, OSError) as error:
        raise ParseError(f"{origem}: cannot open the workbook: {error}") from error
    sheets: dict[str, Sequence[Row]] = {}
    for name in book.sheet_names:
        # Rows and columns keep their place in the sheet: the columns are read by position.
        rows = book.get_sheet_by_name(name).to_python(skip_empty_area=False)
        if rows:
            sheets[name] = rows
    if "TOTAL" in sheets:
        return parse_folhas(sheets, ato_id=ato_id, data_ato=data_ato, orgao=orgao, origem=origem)
    if len(sheets) != 1:
        raise ParseError(f"{origem}: expected one sheet with data, found {sorted(sheets)}")
    ((name, rows),) = sheets.items()
    return parse_folha_1995(rows, ato_id=ato_id, orgao=orgao, origem=f"{origem}#{name}")
