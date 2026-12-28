"""Shared test helpers: fixture loading and a minimal spreadsheet writer."""

from __future__ import annotations

import json
import zipfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from xml.sax.saxutils import escape

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module", autouse=True)
def _results_only(request: pytest.FixtureRequest) -> Iterator[None]:
    """Leave each act with the sources of its results.

    The lists of candidates are many small files per act and have tests of
    their own, in modules marked ``candidatos``, which see the whole catalogue. The
    national maps of the CNE have their own tests too, and those with the data.
    """
    from eleicoes_pt import catalogue

    if request.node.get_closest_marker("candidatos") is not None:
        yield
        return
    apart = {
        catalogue.CANDIDATOS,
        catalogue.MAPA_NACIONAL,
        catalogue.MAPA_TRANSCRITO,
        catalogue.RETIFICACAO_NACIONAL,
        catalogue.RELACAO_NACIONAL,
    }
    kept = tuple(item for item in catalogue.CATALOGUE if item.role not in apart)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(catalogue, "CATALOGUE", kept)
        yield


Rows = Sequence[Sequence[object]]


def load_tables(name: str) -> dict[str, list[list[object]]]:
    """Return the tables of a JSON fixture cut by ``scripts/cut_fixtures.py``."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _column(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _sheet_xml(rows: Rows) -> str:
    lines: list[str] = []
    for r, row in enumerate(rows, start=1):
        cells: list[str] = []
        for c, value in enumerate(row):
            ref = f"{_column(c)}{r}"
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            elif value != "":
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>')
        lines.append(f'<row r="{r}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(lines)}</sheetData></worksheet>"
    )


def write_xlsx(path: Path, sheets: Mapping[str, Rows]) -> Path:
    """Write a minimal workbook: text and numbers only, one XML part per sheet."""
    ns = "http://schemas.openxmlformats.org"
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType='
        '"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    sheet_tags = "".join(
        f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, name in enumerate(sheets, start=1)
    )
    relations = "".join(
        f'<Relationship Id="rId{i}" Type="{ns}/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr(
            "[Content_Types].xml",
            f'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="{ns}/package/2006/content-types">'
            '<Default Extension="rels" ContentType='
            '"application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType='
            '"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            f"{overrides}</Types>",
        )
        book.writestr(
            "_rels/.rels",
            f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{ns}/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{ns}/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        )
        book.writestr(
            "xl/workbook.xml",
            f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="{ns}/spreadsheetml/2006/main" '
            f'xmlns:r="{ns}/officeDocument/2006/relationships"><sheets>{sheet_tags}</sheets></workbook>',
        )
        book.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{ns}/package/2006/relationships">'
            f"{relations}</Relationships>",
        )
        for i, rows in enumerate(sheets.values(), start=1):
            book.writestr(f"xl/worksheets/sheet{i}.xml", _sheet_xml(rows))
    return path


@pytest.fixture
def xlsx() -> Callable[[Path, Mapping[str, Rows]], Path]:
    """Return the minimal workbook writer."""
    return write_xlsx


def write_manifest(root: Path, written: Mapping[str, Path]) -> None:
    """Write the manifest of a test data directory from the catalogue entries of its files."""
    from eleicoes_pt import catalogue, manifest

    urls = {item.path: (item.url, item.source) for item in catalogue.CATALOGUE}
    entries = {
        relative: manifest.Entry(
            path=relative,
            url=urls[relative][0],
            fetched="2026-01-01",
            bytes=path.stat().st_size,
            sha256=manifest.sha256_of(path),
            source=urls[relative][1],
        )
        for relative, path in written.items()
    }
    manifest.save(root / "manifest.yaml", entries)


def raw_data(root: Path, books: Mapping[str, Mapping[str, Rows]]) -> Path:
    """Lay out a data directory from workbooks given as sheets, keyed by catalogue path."""
    written: dict[str, Path] = {}
    for relative, sheets in books.items():
        (root / "raw" / relative).parent.mkdir(parents=True, exist_ok=True)
        written[relative] = write_xlsx(root / "raw" / relative, sheets)
    write_manifest(root, written)
    return root


def pilot_data(root: Path, year: str) -> tuple[Path, int, int]:
    """Lay out a data directory holding the fixtures of one pilot year as raw files.

    Returns the directory and how many concelhos and freguesias its territory
    list has: the list is cut to the territories the SGMAI fixtures cover.
    """
    raw = root / "raw"
    codes: set[str] = set()
    written: dict[str, Path] = {}
    for orgao in ("CM", "AM", "AF"):
        tables = load_tables(f"sgmai_al_{year}_{orgao}.json")
        relative = f"sgmai/al/{year}/resultados_{orgao}_{year}.xlsx"
        (raw / relative).parent.mkdir(parents=True, exist_ok=True)
        written[relative] = write_xlsx(raw / relative, tables)
        codes.update(str(row[0]) for rows in tables.values() for row in rows if row)

    name, rows = next(iter(load_tables("ine_codigos_2021.json").items()))
    column = next(i for i, cell in enumerate(rows[0]) if str(cell).startswith("2021-12-31"))
    kept = rows[:2] + [
        row
        for row in rows[2:]
        if len(str(row[column])) == 2 or str(row[column]).ljust(6, "0") in codes
    ]
    relative = "ine/codigos_1960_2021.xlsx"
    (raw / relative).parent.mkdir(parents=True, exist_ok=True)
    written[relative] = write_xlsx(raw / relative, {name: kept})

    relative = f"cne/al/{year}/mapa_oficial.zip"
    (raw / relative).parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(raw / relative, "w") as archive:
        for role, member in (
            ("mapa_i", "mapa_1_resultados.xlsx"),
            ("mapa_ii", "mapa_2_perc_mandatos.xlsx"),
            ("mapa_iii", "mapa_3_eleitos.xlsx"),
            ("anexo", "mapa_anexo.xlsx"),
        ):
            tables = load_tables(f"cne_mapa_al_{year}.json")
            book = write_xlsx(root / f"{role}.xlsx", {"Folha1": tables[role]})
            archive.write(book, member)
    written[relative] = raw / relative

    write_manifest(root, written)
    return (
        root,
        sum(1 for row in kept[2:] if len(str(row[column])) == 4),
        sum(1 for row in kept[2:] if len(str(row[column])) == 6),
    )
