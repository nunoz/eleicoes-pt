"""Parser for the SGMAI local-election workbooks (autárquicas).

One workbook per act and organ (CM, AM or AF). From 1976 to 2021 it has three
sheets: district or region, concelho and freguesia. Every sheet has the same
shape:

    row: title with the act date        "ELEIÇÃO PARA AS AUTARQUIAS LOCAIS »» 01-outubro-2017"
    row: "Escrutínio provisório"
    row: legal reference
    row: header                         código | name | ... | opção N | votos N | ... | mandatos N
    rows: one territory each
    row: optional footer                "SGMAI-AE, última atualização - 17 de outubro de 2021"

The 2025 workbooks have a single sheet with the same columns after a leading
"tipo" column that names the level of each row, and codes of two, four or six
characters according to the level.

Column labels changed between years ("votantes" in 2017, "votos" in 2021), so
columns are located by label, never by position. The option groups are sparse:
a territory fills only the groups of the lists that stood there.

The codes of the aggregate rows changed too: the national total is 230000 in
1976, 000000 in 2001, 500000 since 2009 and 8100 in 2025, and 210000 is the
district of Ponta Delgada in 1976 and the Açores from 1979 to 1997. Those rows
are therefore recognised by their name, and keep their code as printed.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from python_calamine import CalamineWorkbook

from eleicoes_pt.model import (
    CODIGO,
    ORGAOS_LOCAIS,
    Parsed,
    ParseError,
    Resultado,
    ResultadoOpcao,
    codigo_de,
    inteiro,
    texto,
)

Row = Sequence[object]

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
_DATA = re.compile(r"(\d{1,2})-([A-Za-zçÇ]+)-(\d{4})")
_OPCAO = re.compile(r"opção (\d+)")
_ATUALIZACAO = re.compile(r"última atualização\s*-?\s*(.*)$", re.IGNORECASE)
_SO_DATA = re.compile(r"\d{1,2} de [a-zç]+ de \d{4}")

# Names of the aggregate rows of the district sheet, lower case.
PAIS = {"território nacional", "portugal"}
REGIOES = {"açores", "madeira"}
_AGREGADO = re.compile(r"\d{2}|\d{4}|\d{6}")
_ENDERECO = re.compile(r"www\.[a-z0-9.]+")
# Level named by the "tipo" column of the single-sheet layout.
TIPOS = {
    "território nacional": "pais",
    "distrito/ra": "distrito",
    "concelho": "concelho",
    "freguesia": "freguesia",
}


def _label(cell: object) -> str:
    return texto(cell).lower()


def data_do_titulo(rows: Sequence[Row], where: str) -> date:
    """Return the act date printed in the title rows above the header."""
    for row in rows:
        for cell in row:
            found = _DATA.search(texto(cell))
            if found and "ELEIÇ" in texto(cell).upper():
                day, month, year = found.groups()
                if month.lower() not in MESES:
                    raise ParseError(f"{where}: unknown month {month!r}")
                return date(int(year), MESES[month.lower()], int(day))
    raise ParseError(f"{where}: no act date found in the title")


def _nivel(sheet_nivel: str, nome: str) -> str:
    """Return the level of a row: aggregate rows go by name.

    The national total closes the district sheet and, in 2009, the other two
    sheets as well; the regions only appear in the district sheet.
    """
    lowered = nome.lower()
    if lowered in PAIS:
        return "pais"
    if sheet_nivel == "distrito" and lowered in REGIOES:
        return "regiao"
    return sheet_nivel


def _codigo(cell: object, nivel: str, width: int | None, where: str) -> str:
    """Return the code of a row, six characters long below the aggregate rows.

    ``width`` is the number of characters the layout prints at this level (two
    for a district, four for a concelho) when it does not print all six.
    """
    if nivel in ("pais", "regiao"):
        # Kept as printed: these codes changed with the years and identify nothing.
        text = str(int(cell)) if isinstance(cell, float) and cell.is_integer() else texto(cell)
        if not _AGREGADO.fullmatch(text):
            raise ParseError(f"{where}: {cell!r} is not the code of an aggregate row")
        return text
    if width is not None:
        text = texto(cell)
        if len(text) != width or not text.isdecimal():
            raise ParseError(f"{where}: {cell!r} is not a {nivel} code of {width} characters")
        cell = text.ljust(6, "0")
    codigo = codigo_de(cell, where)
    is_concelho = codigo.endswith("00") and not codigo.endswith("0000")
    if nivel == "distrito" and not codigo.endswith("0000"):
        raise ParseError(f"{where}: {codigo} is not a district code")
    if nivel == "concelho" and not is_concelho:
        raise ParseError(f"{where}: {codigo} is not a concelho code")
    if nivel == "freguesia" and codigo.endswith("00"):
        raise ParseError(f"{where}: {codigo} is not a freguesia code")
    return codigo


@dataclass(frozen=True, slots=True)
class Layout:
    """Where the columns of a sheet are, found by label in its header row."""

    width: int
    tipo: int | None  # column naming the level of each row (single-sheet layout)
    codigo: int
    nome: int
    inscritos: int
    votantes: int
    brancos: int
    nulos: int
    mandatos: int | None
    mensagem: int | None
    # Each option group: the column of the sigla, of its votes and of its seats.
    groups: tuple[tuple[int, int, int | None], ...]


def layout_de(header_row: Row, origem: str) -> Layout:
    """Locate the columns of a sheet from its header row."""
    header = [_label(cell) for cell in header_row]
    option_columns = [i for i, label in enumerate(header) if _OPCAO.fullmatch(label)]
    if not option_columns:
        raise ParseError(f"{origem}: no option columns in the header")
    fixed = {label: i for i, label in enumerate(header[: option_columns[0]]) if label}

    def required(*labels: str) -> int:
        for label in labels:
            if label in fixed:
                return fixed[label]
        raise ParseError(f"{origem}: none of the columns {labels} in the header")

    groups: list[tuple[int, int, int | None]] = []
    for position, start_col in enumerate(option_columns):
        number = header[start_col].removeprefix("opção ")
        end = option_columns[position + 1] if position + 1 < len(option_columns) else len(header)
        inside = {header[i]: i for i in range(start_col + 1, end)}
        if f"votos {number}" not in inside:
            raise ParseError(f"{origem}: option {number} has no votes column")
        groups.append((start_col, inside[f"votos {number}"], inside.get(f"mandatos {number}")))
    codigo = required("código")
    if codigo > 1 or (codigo == 1 and header[0] != "tipo"):
        raise ParseError(f"{origem}: unexpected columns before 'código': {header[:codigo]}")
    return Layout(
        width=len(header),
        tipo=0 if codigo == 1 else None,
        codigo=codigo,
        nome=codigo + 1,
        inscritos=required("inscritos"),
        votantes=required("votantes", "votos"),
        brancos=required("brancos"),
        nulos=required("nulos"),
        mandatos=fixed.get("mandatos"),
        mensagem=fixed.get("mensagem"),
        groups=tuple(groups),
    )


def _opcional(cells: Sequence[object], index: int | None) -> object:
    return cells[index] if index is not None else None


def _listas(
    cells: Sequence[object], layout: Layout, where: str
) -> list[tuple[str, int, int | None]]:
    """Return (sigla, votes, seats) of each list a row fills."""
    found: list[tuple[str, int, int | None]] = []
    siglas: set[str] = set()
    for c_sigla, c_votos, c_seats in layout.groups:
        sigla = texto(cells[c_sigla])
        votos = inteiro(cells[c_votos], where)
        if not sigla and votos is None:
            continue
        # A group with votes and no name is kept as printed, with an empty sigla;
        # a second one in the same row would be indistinguishable and fails below.
        if votos is None:
            raise ParseError(f"{where}: list {sigla!r} without votes")
        if sigla in siglas:
            raise ParseError(f"{where}: list {sigla!r} appears twice")
        siglas.add(sigla)
        found.append((sigla, votos, inteiro(_opcional(cells, c_seats), where)))
    return found


def _rodape(cells: Sequence[object], where: str) -> str | None:
    """Return what a footer row says about the last update; other text is an error.

    The date follows "última atualização" on the same row, or stands alone on
    the row below it. A row holding only the address of the publisher's site
    says nothing and is skipped.
    """
    filled = [texto(c) for c in cells if texto(c)]
    if not filled:
        return None
    update = next((m.group(1) for c in filled if (m := _ATUALIZACAO.search(c))), None)
    if update is not None:
        return update.strip()
    if len(filled) == 1 and (_ENDERECO.fullmatch(filled[0]) or _SO_DATA.fullmatch(filled[0])):
        return filled[0] if _SO_DATA.fullmatch(filled[0]) else None
    raise ParseError(f"{where}: row without a code: {filled!r}")


def _sem_territorio(cells: Sequence[object], layout: Layout) -> bool:
    """Tell whether a row is a footer or blank rather than a territory."""
    codigo = texto(cells[layout.codigo])
    if layout.tipo is None:
        return codigo == ""
    return texto(cells[layout.tipo]) == "" and not CODIGO.match(codigo)


def _nivel_da_linha(
    cells: Sequence[object], layout: Layout, sheet_nivel: str, nome: str, where: str
) -> tuple[str, int | None]:
    """Return the level of a row and, in the single-sheet layout, the width of its code."""
    if layout.tipo is None:
        return _nivel(sheet_nivel, nome), None
    tipo = _label(cells[layout.tipo])
    if not tipo and CODIGO.match(texto(cells[layout.codigo])):
        # One row of the 2025 assembleia municipal workbook has no type; a code of
        # six characters can only be a freguesia in this layout.
        return "freguesia", None
    if tipo not in TIPOS:
        raise ParseError(f"{where}: unknown row type {tipo!r}")
    nivel = _nivel("distrito", nome) if TIPOS[tipo] == "distrito" else TIPOS[tipo]
    return nivel, {"distrito": 2, "concelho": 4}.get(nivel)


def parse_sheet(
    rows: Sequence[Row],
    *,
    ato_id: str,
    data_ato: date,
    orgao: str,
    sheet_nivel: str,
    origem: str,
) -> Parsed:
    """Parse the rows of one sheet. ``origem`` names the file and sheet."""
    if orgao not in ORGAOS_LOCAIS:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    start = next(
        (i for i, row in enumerate(rows) if "código" in [_label(cell) for cell in row[:2]]),
        None,
    )
    if start is None:
        raise ParseError(f"{origem}: no header row with 'código'")
    found = data_do_titulo(rows[:start], origem)
    if found != data_ato:
        raise ParseError(f"{origem}: the file is for {found}, expected {data_ato}")
    layout = layout_de(rows[start], origem)
    if (layout.tipo is None) != (sheet_nivel != "todos"):
        raise ParseError(f"{origem}: the 'tipo' column and the sheet layout do not agree")

    parsed = Parsed(notas={"apuramento": _apuramento(rows[:start], origem)})
    seen: set[tuple[str, str]] = set()
    for offset, row in enumerate(rows[start + 1 :], start=start + 2):  # 1-based sheet row
        where = f"{origem}!{offset}"
        cells = list(row) + [""] * (layout.width - len(row))
        if _sem_territorio(cells, layout):
            update = _rodape(cells, where)
            if update:
                parsed.notas["atualizado"] = update
            continue
        nome = texto(cells[layout.nome])
        nivel, width = _nivel_da_linha(cells, layout, sheet_nivel, nome, where)
        codigo = _codigo(cells[layout.codigo], nivel, width, where)
        if (nivel, codigo) in seen:
            raise ParseError(f"{where}: code {codigo} appears twice")
        seen.add((nivel, codigo))
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=codigo,
                nivel=nivel,
                nome=nome,
                nome_pai=None,
                inscritos=inteiro(cells[layout.inscritos], where),
                votantes=inteiro(cells[layout.votantes], where),
                brancos=inteiro(cells[layout.brancos], where),
                nulos=inteiro(cells[layout.nulos], where),
                mandatos=inteiro(_opcional(cells, layout.mandatos), where),
                mensagem=texto(_opcional(cells, layout.mensagem)) or None,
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
            for sigla, votos, seats in _listas(cells, layout, where)
        )
    if not parsed.resultados:
        raise ParseError(f"{origem}: no data rows")
    return parsed


def _apuramento(title_rows: Sequence[Row], origem: str) -> str:
    """Return 'provisorio' or 'definitivo' as declared above the header."""
    text = " ".join(texto(cell) for row in title_rows for cell in row).lower()
    if "provisório" in text:
        return "provisorio"
    if "definitivo" in text:
        return "definitivo"
    raise ParseError(f"{origem}: the sheet does not say whether the count is provisional")


def sheet_nivel_de(name: str) -> str:
    """Return the level a sheet holds, from its name."""
    lowered = name.lower()
    if "freguesia" in lowered:
        return "freguesia"
    if "concelho" in lowered:
        return "concelho"
    if "distrito" in lowered:
        return "distrito"
    raise ParseError(f"unexpected sheet name {name!r}")


def read_workbook(path: Path, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Read one workbook: three sheets, or a single one. ``origem`` is its manifest path."""
    book = CalamineWorkbook.from_path(str(path))
    if len(book.sheet_names) == 1:
        name = book.sheet_names[0]
        rows = book.get_sheet_by_name(name).to_python(skip_empty_area=False)
        return parse_sheet(
            rows,
            ato_id=ato_id,
            data_ato=data_ato,
            orgao=orgao,
            sheet_nivel="todos",
            origem=f"{origem}#{name}",
        )
    parsed = Parsed()
    levels: set[str] = set()
    for name in book.sheet_names:
        nivel = sheet_nivel_de(name)
        if nivel in levels:
            raise ParseError(f"{origem}: two sheets for level {nivel}")
        levels.add(nivel)
        rows = book.get_sheet_by_name(name).to_python(skip_empty_area=False)
        parsed.extend(
            parse_sheet(
                rows,
                ato_id=ato_id,
                data_ato=data_ato,
                orgao=orgao,
                sheet_nivel=nivel,
                origem=f"{origem}#{name}",
            )
        )
    if levels != {"distrito", "concelho", "freguesia"}:
        raise ParseError(f"{origem}: expected three sheets, found {sorted(levels)}")
    return _um_total_nacional(parsed, origem)


_FIGURES = ("inscritos", "votantes", "brancos", "nulos", "mandatos")


def _um_total_nacional(parsed: Parsed, origem: str) -> Parsed:
    """Keep one national row when the workbook repeats it at the foot of other sheets.

    The repeated rows must agree with the first on every figure both print and
    on the total of votes given to lists; a workbook that contradicts itself is
    an error. The breakdown by list is not compared: the sheets group the
    citizens' lists differently ("GRUPO CIDADÃOS" against "GRUPO CIDADÃOS 1"
    and "2"), and the row kept is the one of the district sheet.
    """
    totals = [row for row in parsed.resultados if row.nivel == "pais"]
    if len(totals) <= 1:
        return parsed
    first = totals[0]
    votes = {
        local: sum(o.votos or 0 for o in parsed.opcoes if o.fonte_local == local)
        for local in (row.fonte_local for row in totals)
    }
    for other in totals[1:]:
        differing = [
            name
            for name in _FIGURES
            if None not in (getattr(first, name), getattr(other, name))
            and getattr(first, name) != getattr(other, name)
        ]
        if differing or votes[other.fonte_local] != votes[first.fonte_local]:
            raise ParseError(
                f"{origem}: the national totals at {first.fonte_local} and "
                f"{other.fonte_local} differ ({', '.join(differing) or 'votes for lists'})"
            )
    dropped = {row.fonte_local for row in totals[1:]}
    return Parsed(
        resultados=[row for row in parsed.resultados if row.fonte_local not in dropped],
        opcoes=[option for option in parsed.opcoes if option.fonte_local not in dropped],
        eleitos=parsed.eleitos,
        notas=parsed.notas,
    )
