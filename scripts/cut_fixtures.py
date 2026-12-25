"""Cut small test fixtures out of the raw pilot files in ``data/raw/``.

A fixture is a JSON file with the header rows and a few chosen territories of
each table, as the spreadsheet library returns them. The names of elected
people are replaced by placeholders: test data must not put personal data into
the git history, where it could never be rectified.

Usage: ``uv run python scripts/cut_fixtures.py data/raw tests/fixtures``
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from python_calamine import CalamineWorkbook

from eleicoes_pt.cne_mapa_al import normalizar, parse_mapa, read_tables, separar_nota
from eleicoes_pt.model import ORGAOS_LOCAIS, texto

Row = Sequence[object]
Escolha = dict[str, list[str] | None]  # concelho -> freguesias (None: all of them)

# Territories that exercise the awkward corners of each layout.
ESCOLHAS: dict[str, Escolha] = {
    "2017": {
        "VILA DE REI": None,  # a plenary of electors, marked (P)
        "ALJUSTREL": None,  # wrong freguesia codes in map I
        "PONTE DE LIMA": ["CORRELHA"],  # a group spelt differently in maps I and II
        "POMBAL": [],  # a sigla in another case
        "MONCHIQUE": [],  # a footnote marker on a concelho row
        "FIGUEIRA DA FOZ": [],  # no row in the annex
        "LISBOA": [],  # more than four lists with seats
        "CORVO": None,  # no freguesia organs
    },
    "2021": {
        "SEVER DO VOUGA": ["UNIAO DAS FREGUESIAS DE CEDRIM E PARADELA"],  # footnote (1)
        "ANADIA": ["AVELAS DE CAMINHO", "SANGALHOS"],  # odd labels in map III
        "SANTA CRUZ": ["CAMACHA", "CANICO"],  # two coalitions in placeholder columns
        "BARCELOS": [
            "UNIAO DAS FREGUESIAS DE NEGREIROS E CHAVAO",
            "UNIAO DAS FREGUESIAS DE VILA COVA E FEITOS",
        ],  # alphanumeric codes
        "VILA DE REI": None,
        "CABECEIRAS DE BASTO": ["BUCOS"],
        "BEJA": [],  # a coalition sigla that differs between maps
        "LISBOA": [],
        "CORVO": None,
    },
}


# Rows kept from the district sheet: the country, both regions and two districts.
AGREGADOS = {"500000", "300000", "400000", "010000", "180000"}


def _trim(row: Row) -> list[object]:
    cells: list[object] = [c if isinstance(c, (str, int, float, bool)) else str(c) for c in row]
    while cells and cells[-1] == "":
        cells.pop()
    return cells


def _wanted(escolha: Escolha, concelho: object, freguesia: object) -> bool:
    name = normalizar(separar_nota(concelho)[0])
    if name not in escolha:
        return False
    parish = normalizar(separar_nota(freguesia)[0])
    chosen = escolha[name]
    return not parish or chosen is None or parish in chosen


def _header_end(rows: Sequence[Row]) -> int:
    return next(i for i, row in enumerate(rows) if row and texto(row[0]).upper() == "CÓD")


def _cut_table(rows: Sequence[Row], escolha: Escolha, extra_header: int, tail: bool) -> list[Row]:
    """Keep the header, the chosen rows and (for map I) the legend below the data."""
    start = _header_end(rows) + extra_header
    kept = list(rows[: start + 1])
    last = start
    for index, row in enumerate(rows[start + 1 :], start=start + 1):
        if any(texto(c) in ORGAOS_LOCAIS for c in row[3:5]):
            last = index
            if _wanted(escolha, row[1], row[2]):
                kept.append(row)
    if tail:
        kept.extend(rows[last + 1 :])
    return kept


def _cut_eleitos(rows: Sequence[Row], escolha: Escolha) -> list[Row]:
    start = _header_end(rows)
    kept = list(rows[: start + 1])
    keeping = False
    for row in rows[start + 1 :]:
        is_block = texto(row[3]) in ORGAOS_LOCAIS and not isinstance(row[1], (int, float))
        if is_block:
            keeping = _wanted(escolha, row[1], row[2])
        if keeping:
            kept.append(row)
    return kept


def cut_cne(raw: Path, year: str, target: Path) -> None:
    """Write the fixture of one CNE official map."""
    escolha = ESCOLHAS[year]
    with tempfile.TemporaryDirectory() as tmp:
        tables, _ = read_tables(
            raw / f"cne/al/{year}/mapa_oficial.zip", origem="mapa", workdir=Path(tmp)
        )
    cut: dict[str, list[Row]] = {
        "mapa_i": _cut_table(tables["mapa_i"], escolha, 0, tail=True),
        "mapa_ii": _cut_table(tables["mapa_ii"], escolha, 1, tail=False),
        "mapa_iii": _cut_eleitos(tables["mapa_iii"], escolha),
        "anexo": _cut_table(tables["anexo"], escolha, 0, tail=False),
    }
    # Replace the name of every elected person by a placeholder.
    parsed = parse_mapa(
        cut["mapa_i"],
        cut["mapa_ii"],
        cut["mapa_iii"],
        cut["anexo"],
        ato_id="x",
        origens=("i", "ii", "iii", "anexo"),
    )
    names = {e.nome for e in parsed.eleitos}
    lines = {int(e.fonte_local.rsplit("!", 1)[1]) for e in parsed.eleitos}
    counter = 0
    anonymous: list[Row] = []
    for number, row in enumerate(cut["mapa_iii"], start=1):
        cells = list(row)
        if number in lines:
            for index, cell in enumerate(cells):
                if texto(cell) in names:
                    counter += 1
                    cells[index] = f"PESSOA FICTICIA {counter:04d}"
        anonymous.append(cells)
    cut["mapa_iii"] = anonymous
    _write(target / f"cne_mapa_al_{year}.json", cut)


def cut_sgmai(raw: Path, year: str, orgao: str, target: Path) -> None:
    """Write the fixture of one SGMAI workbook."""
    escolha = ESCOLHAS[year]
    book = CalamineWorkbook.from_path(str(raw / f"sgmai/al/{year}/resultados_{orgao}_{year}.xlsx"))
    sheets: dict[str, Sequence[Row]] = {
        name: book.get_sheet_by_name(name).to_python(skip_empty_area=False)
        for name in book.sheet_names
    }
    concelhos: dict[str, str] = {}  # code prefix -> normalised name
    cut: dict[str, list[Row]] = {}
    for name in sorted(sheets, key=lambda n: ("concelho" not in n.lower(), n)):
        rows = sheets[name]
        start = next(i for i, row in enumerate(rows) if row and texto(row[0]).lower() == "código")
        kept: list[Row] = list(rows[: start + 1])
        for row in rows[start + 1 :]:
            code, label = texto(row[0]), normalizar(texto(row[1]))
            if not code:
                kept.append(row)  # the footer
            elif "distrito" in name.lower():
                if code in AGREGADOS:
                    kept.append(row)
            elif "concelho" in name.lower():
                if label in escolha:
                    concelhos[code[:4]] = label
                    kept.append(row)
            elif code[:4] in concelhos:
                chosen = escolha[concelhos[code[:4]]]
                # SGMAI drops the "União das freguesias de" prefix the CNE prints.
                if chosen is None or any(c == label or c.endswith(f" {label}") for c in chosen):
                    kept.append(row)
        cut[name] = kept
    _write(target / f"sgmai_al_{year}_{orgao}.json", {name: cut[name] for name in sheets})


def cut_ine(raw: Path, target: Path) -> None:
    """Write the INE reference list, cut to the territories of the SGMAI fixtures."""
    wanted: set[str] = set()
    for fixture in sorted(target.glob("sgmai_al_*.json")):
        for rows in json.loads(fixture.read_text(encoding="utf-8")).values():
            wanted.update(texto(row[0]) for row in rows if row)
    book = CalamineWorkbook.from_path(str(raw / "ine/codigos_1960_2021.xlsx"))
    name = book.sheet_names[0]
    rows: Sequence[Row] = book.get_sheet_by_name(name).to_python(skip_empty_area=False)
    column = next(i for i, cell in enumerate(rows[0]) if str(cell).startswith("2021-12-31"))
    kept: list[Row] = list(rows[:2])
    for row in rows[2:]:
        code = texto(row[column])
        if len(code) == 2 or code.ljust(6, "0") in wanted:
            # Only the columns of the 2021 list: older lists are not used yet.
            kept.append([""] * column + list(row[column : column + 2]))
    _write(target / "ine_codigos_2021.json", {name: kept})


# Rows of the INE correspondences kept in the fixture: the município of Águeda, where
# unions of 2013 ended in 2025, and the old freguesias of which only a part went on.
CORRESPONDENCIAS = (
    ("ine/correspondencia_2013.xlsx", 0, ("0101", "021113", "110633", "110709", "110712")),
    ("ine/correspondencia_2025_a.xlsx", 1, ("0101",)),
    ("ine/correspondencia_2025_b.xlsx", 0, ("0101",)),
)


def cut_correspondencias(raw: Path, target: Path) -> None:
    """Write the three INE correspondences, cut to a few freguesias, one table per workbook."""
    tables: dict[str, list[Row]] = {}
    for path, column, prefixes in CORRESPONDENCIAS:
        book = CalamineWorkbook.from_path(str(raw / path))
        rows: Sequence[Row] = book.get_sheet_by_name(book.sheet_names[0]).to_python(
            skip_empty_area=False
        )
        tables[Path(path).stem] = [
            row
            for number, row in enumerate(rows)
            if number == 0 or texto(row[column]).startswith(prefixes)
        ]
    _write(target / "ine_correspondencias.json", tables)


def _write(path: Path, tables: dict[str, list[Row]]) -> None:
    payload = {name: [_trim(row) for row in rows] for name, rows in tables.items()}
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(
        f"{path}: {path.stat().st_size} bytes, "
        + ", ".join(f"{k}={len(v)}" for k, v in payload.items())
    )


def main(argv: Sequence[str]) -> int:
    """Cut every pilot fixture."""
    raw, target = Path(argv[1]), Path(argv[2])
    target.mkdir(parents=True, exist_ok=True)
    for year in ESCOLHAS:
        cut_cne(raw, year, target)
        for orgao in ORGAOS_LOCAIS:
            cut_sgmai(raw, year, orgao, target)
    cut_ine(raw, target)
    cut_correspondencias(raw, target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
