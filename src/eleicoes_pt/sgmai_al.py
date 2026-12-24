"""Parser for the SGMAI local-election workbooks (autárquicas).

One workbook per act and organ (CM, AM or AF), with three sheets: district or
region, concelho and freguesia. Every sheet has the same shape:

    row: title with the act date        "ELEIÇÃO PARA AS AUTARQUIAS LOCAIS »» 01-outubro-2017"
    row: "Escrutínio provisório"
    row: legal reference
    row: header                         código | name | ... | opção N | votos N | ... | mandatos N
    rows: one territory each
    row: optional footer                "SGMAI-AE, última atualização - 17 de outubro de 2021"

Column labels changed between years ("votantes" in 2017, "votos" in 2021), so
columns are located by label, never by position. The option groups are sparse:
a territory fills only the groups of the lists that stood there.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from python_calamine import CalamineWorkbook

from eleicoes_pt.model import (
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
_ATUALIZACAO = re.compile(r"última atualização\s*-\s*(.+)$", re.IGNORECASE)

# Codes of the aggregate rows of the district sheet.
PAIS = {"500000"}
REGIOES = {"300000", "400000"}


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


def _nivel(sheet_nivel: str, codigo: str, where: str) -> str:
    if sheet_nivel != "distrito":
        return sheet_nivel
    if codigo in PAIS:
        return "pais"
    if codigo in REGIOES:
        return "regiao"
    if codigo.endswith("0000") and "01" <= codigo[:2] <= "18":
        return "distrito"
    raise ParseError(f"{where}: unexpected code {codigo} in the district sheet")


def _check_code_level(codigo: str, nivel: str, where: str) -> None:
    is_concelho = codigo.endswith("00") and not codigo.endswith("0000")
    if nivel == "concelho" and not is_concelho:
        raise ParseError(f"{where}: {codigo} is not a concelho code")
    if nivel == "freguesia" and codigo.endswith("00"):
        raise ParseError(f"{where}: {codigo} is not a freguesia code")


@dataclass(frozen=True, slots=True)
class Layout:
    """Where the columns of a sheet are, found by label in its header row."""

    width: int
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
    return Layout(
        width=len(header),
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
        if not sigla:
            if votos is not None:
                raise ParseError(f"{where}: votes without a list name in column {c_votos}")
            continue
        if votos is None:
            raise ParseError(f"{where}: list {sigla!r} without votes")
        if sigla in siglas:
            raise ParseError(f"{where}: list {sigla!r} appears twice")
        siglas.add(sigla)
        found.append((sigla, votos, inteiro(_opcional(cells, c_seats), where)))
    return found


def _rodape(cells: Sequence[object], where: str) -> str | None:
    """Return the update date of a footer row; other text without a code is an error."""
    update = next((m.group(1) for c in cells if (m := _ATUALIZACAO.search(texto(c)))), None)
    if update is None and any(texto(c) for c in cells):
        raise ParseError(f"{where}: row without a code: {[c for c in cells if c != '']!r}")
    return update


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
    start = next((i for i, row in enumerate(rows) if row and _label(row[0]) == "código"), None)
    if start is None:
        raise ParseError(f"{origem}: no header row starting with 'código'")
    found = data_do_titulo(rows[:start], origem)
    if found != data_ato:
        raise ParseError(f"{origem}: the file is for {found}, expected {data_ato}")
    layout = layout_de(rows[start], origem)

    parsed = Parsed(notas={"apuramento": _apuramento(rows[:start], origem)})
    seen: set[str] = set()
    for offset, row in enumerate(rows[start + 1 :], start=start + 2):  # 1-based sheet row
        where = f"{origem}!{offset}"
        cells = list(row) + [""] * (layout.width - len(row))
        if texto(cells[0]) == "":
            update = _rodape(cells, where)
            if update:
                parsed.notas["atualizado"] = update
            continue
        codigo = codigo_de(cells[0], where)
        nivel = _nivel(sheet_nivel, codigo, where)
        _check_code_level(codigo, nivel, where)
        if codigo in seen:
            raise ParseError(f"{where}: code {codigo} appears twice")
        seen.add(codigo)
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=codigo,
                nivel=nivel,
                nome=texto(cells[1]),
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
    """Read the three sheets of one workbook. ``origem`` is its manifest path."""
    book = CalamineWorkbook.from_path(str(path))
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
    return parsed
