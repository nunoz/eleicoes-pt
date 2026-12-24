"""Parser for the SGMAI workbooks of the Assembleia Constituinte and of the
Assembleia da República from 1975 to 1999.

One sheet holds every level. Each row says what it is in the column
"Div Admin": ``P`` the national total, ``R`` an autonomous region, ``D`` a
district, ``C`` a concelho, ``F`` a freguesia. The lists follow in groups of
four columns ("Sigla n", "Votos n", "%", "Mand n").

The same list of territories is printed for every act, and the column "Msg"
says what happened to each one. The codes are explained at the foot of the
sheet; a row whose code says the territory did not exist at the act carries no
figures and is not a territory of the act. The other messages are kept on the
row, in the words of the sheet.

The workbooks print no date. The only thing inside the file that identifies
the act is the name of the sheet, which ends in the last two digits of the
year; it is checked against the act.

Seats are allotted by constituency, so they are read on the national, regional
and district rows. On concelho and freguesia rows the seat columns are filled
with zeros, which are not seats: a zero or an empty cell there is read as "not
published", anything else is an error.

Like every parser here, this one reports what the source says and nothing more.
"""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from zipfile import BadZipFile

from python_calamine import CalamineError, CalamineWorkbook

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

ORGAOS = ("AC", "AR")
NIVEIS = {"P": "pais", "R": "regiao", "D": "distrito", "C": "concelho", "F": "freguesia"}
# Levels at which the seat columns mean seats.
COM_MANDATOS = ("pais", "regiao", "distrito")
# Message codes: a normal row, and a territory that did not exist at the act.
NORMAL, INEXISTENTE = "000", "500"

_FIXAS = (
    "código",
    "div admin",
    "denominação",
    "msg",
    "t conc",
    "t freg",
    "t mand",
    "inscritos",
    "votantes",
    "%",
    "brancos",
    "%",
    "nulos",
    "%",
)
_GRUPO = ("sigla {n}", "votos {n}", "%", "mand {n}")
_LEGENDA = re.compile(r"(\d{3}) - (.+)")
_FOLHA = re.compile(r"[A-Za-z]+(\d{2})")
_INSCRITOS, _VOTANTES, _BRANCOS, _NULOS, _MANDATOS = 7, 8, 10, 12, 6


def _label(cell: object) -> str:
    return texto(cell).lower()


def grupos_de(header_row: Row, origem: str) -> int:
    """Check the header row and return the number of list groups it has."""
    header = [_label(cell) for cell in header_row]
    while header and not header[-1]:
        header.pop()
    if tuple(header[: len(_FIXAS)]) != _FIXAS:
        raise ParseError(f"{origem}: unexpected header {header[: len(_FIXAS)]}")
    rest = header[len(_FIXAS) :]
    if not rest or len(rest) % len(_GRUPO):
        raise ParseError(f"{origem}: {len(rest)} list columns are not groups of four")
    groups = len(rest) // len(_GRUPO)
    expected = [label.format(n=n) for n in range(1, groups + 1) for label in _GRUPO]
    if rest != expected:
        raise ParseError(f"{origem}: unexpected list columns {rest[:8]}")
    return groups


def _legenda(rows: Sequence[Row], origem: str) -> dict[str, str]:
    """Return the message codes explained at the foot of the sheet."""
    found: dict[str, str] = {}
    for offset, row in enumerate(rows, start=1):
        if texto(row[0]) if row else "":
            continue
        filled = [texto(cell) for cell in row if texto(cell)]
        if not filled:
            continue
        match = _LEGENDA.fullmatch(filled[0]) if len(filled) == 1 else None
        if match is None:
            raise ParseError(f"{origem}!{offset}: row without a code: {filled!r}")
        if found.setdefault(match.group(1), match.group(2)) != match.group(2):
            raise ParseError(f"{origem}!{offset}: message {match.group(1)} explained twice")
    return found


def _codigo(cell: object, nivel: str, where: str) -> str:
    """Return the code of a row, checked against the level the row says it is."""
    codigo = codigo_de(cell, where)
    shape = "freguesia"
    if codigo.endswith("0000"):
        shape = "distrito"
    elif codigo.endswith("00"):
        shape = "concelho"
    expected = "distrito" if nivel in COM_MANDATOS else nivel
    if shape != expected:
        raise ParseError(f"{where}: {codigo} is not a {nivel} code")
    return codigo


def _mensagem(cell: object) -> str:
    """Return the message code of a row; an empty cell is a row without a message.

    The 1999 workbook leaves the cell empty on some rows and stores the code as
    a number on others.
    """
    if isinstance(cell, float) and cell.is_integer():
        return f"{int(cell):03d}"
    return texto(cell) or NORMAL


def _mandatos(cell: object, nivel: str, where: str) -> int | None:
    seats = inteiro(cell, where)
    if nivel in COM_MANDATOS:
        return seats
    if seats:
        raise ParseError(f"{where}: {seats} seats printed on a {nivel} row")
    return None


def _listas(
    cells: Sequence[object], groups: int, nivel: str, where: str
) -> list[tuple[str, int, int | None]]:
    """Return (sigla, votes, seats) of each list a row fills."""
    found: list[tuple[str, int, int | None]] = []
    siglas: set[str] = set()
    for group in range(groups):
        start = len(_FIXAS) + group * len(_GRUPO)
        sigla = texto(cells[start])
        votos = inteiro(cells[start + 1], where)
        seats = _mandatos(cells[start + 3], nivel, where)
        if not sigla:
            if votos or seats:
                raise ParseError(f"{where}: votes without a list name in group {group + 1}")
            continue
        if votos is None:
            raise ParseError(f"{where}: list {sigla!r} without votes")
        if sigla in siglas:
            raise ParseError(f"{where}: list {sigla!r} appears twice")
        siglas.add(sigla)
        found.append((sigla, votos, seats))
    return found


def _vazia(cells: Sequence[object]) -> bool:
    """Tell whether a row prints no figure at all after its message."""
    return all(texto(cell) in ("", "0", "0.0") for cell in cells[4:])


def _nivel_e_mensagem(
    cells: Sequence[object], legenda: dict[str, str], where: str
) -> tuple[str, str | None] | None:
    """Return the level and the message of a row; None for a territory that did not exist."""
    tipo, mensagem = texto(cells[1]), _mensagem(cells[3])
    if tipo not in NIVEIS:
        raise ParseError(f"{where}: unknown row type {tipo!r}")
    if mensagem == NORMAL:
        return NIVEIS[tipo], None
    if mensagem not in legenda:
        raise ParseError(f"{where}: unknown message {mensagem!r}")
    if mensagem != INEXISTENTE:
        return NIVEIS[tipo], legenda[mensagem]
    if not _vazia(cells):
        raise ParseError(f"{where}: figures on a territory that did not exist")
    return None


def parse_sheet(rows: Sequence[Row], *, ato_id: str, orgao: str, origem: str) -> Parsed:
    """Parse the rows of the sheet. ``origem`` names the file and sheet."""
    if orgao not in ORGAOS:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    if not rows:
        raise ParseError(f"{origem}: empty sheet")
    groups = grupos_de(rows[0], origem)
    width = len(_FIXAS) + groups * len(_GRUPO)
    legenda = _legenda(rows[1:], origem)
    if INEXISTENTE not in legenda:
        raise ParseError(f"{origem}: message {INEXISTENTE} is not explained in the sheet")

    parsed = Parsed(notas={f"mensagem {code}": text for code, text in sorted(legenda.items())})
    seen: set[tuple[str, str]] = set()
    for offset, row in enumerate(rows[1:], start=2):  # 1-based sheet row
        where = f"{origem}!{offset}"
        cells = list(row) + [""] * (width - len(row))
        if not texto(cells[0]):
            continue  # blank row or legend, read above
        found = _nivel_e_mensagem(cells, legenda, where)
        if found is None:
            continue  # the territory did not exist at the act
        nivel, mensagem = found
        codigo = _codigo(cells[0], nivel, where)
        if (nivel, codigo) in seen:
            raise ParseError(f"{where}: code {codigo} appears twice")
        seen.add((nivel, codigo))
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=codigo,
                nivel=nivel,
                nome=texto(cells[2]),
                nome_pai=None,
                inscritos=inteiro(cells[_INSCRITOS], where),
                votantes=inteiro(cells[_VOTANTES], where),
                brancos=inteiro(cells[_BRANCOS], where),
                nulos=inteiro(cells[_NULOS], where),
                mandatos=_mandatos(cells[_MANDATOS], nivel, where),
                mensagem=mensagem,
                fonte_local=where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id=ato_id,
                orgao=orgao,
                codigo=codigo,
                nivel=nivel,
                sigla=sigla,
                denominacao=None,
                votos=votos,
                mandatos=seats,
                fonte_local=where,
            )
            for sigla, votos, seats in _listas(cells, groups, nivel, where)
        )
    if not parsed.resultados:
        raise ParseError(f"{origem}: no data rows")
    return parsed


def read_workbook(path: Path, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Read the single sheet of one workbook; ``origem`` is its path under ``data/raw``."""
    try:
        # Opened from its bytes, so that the format is told from the content and
        # not from the name of the file.
        book = CalamineWorkbook.from_filelike(io.BytesIO(path.read_bytes()))
    except (CalamineError, BadZipFile, OSError) as error:
        raise ParseError(f"{origem}: cannot open the workbook: {error}") from error
    filled = [name for name in book.sheet_names if book.get_sheet_by_name(name).to_python()]
    if len(filled) != 1:
        raise ParseError(f"{origem}: expected one sheet with data, found {filled}")
    match = _FOLHA.fullmatch(filled[0])
    if match is None:
        raise ParseError(f"{origem}: unexpected sheet name {filled[0]!r}")
    if int(match.group(1)) != data_ato.year % 100:
        raise ParseError(f"{origem}: the sheet {filled[0]!r} is not for {data_ato.year}")
    rows = book.get_sheet_by_name(filled[0]).to_python()
    return parse_sheet(rows, ato_id=ato_id, orgao=orgao, origem=f"{origem}#{filled[0]}")
