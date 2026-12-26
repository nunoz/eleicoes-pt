"""Tests of the parser for the workbooks with one row type per level (1975 to 1999)."""

from __future__ import annotations

import dataclasses
from collections import Counter
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import raw_data, write_xlsx
from test_sgmai_estrangeiro import folhas

from eleicoes_pt import catalogue
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import NOTA_APURAMENTO, build
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.sgmai_ar import grupos_de, parse_sheet, read_workbook
from eleicoes_pt.validate import passou, validate

Rows = list[list[object]]
A1976 = "ar-1976-04-25"

HEADER: list[object] = [
    *("Código", "Div Admin", "Denominação", "Msg", "T conc", "T freg", "T mand"),
    *("Inscritos", "Votantes", "%", "Brancos", "%", "Nulos", "%"),
    *("Sigla 1", "Votos 1", "%", "Mand 1", "Sigla 2", "Votos 2", "%", "Mand 2"),
]
LEGEND: Rows = [
    [],
    ["", "", "", "100 - Os 4 mandatos dos residentes no estrangeiro não incluidos"],
    ["", "", "", "300 - Resultados da freguesia acumulados numa outra"],
    ["", "", "", "500 - Não existia na data da eleição"],
]


def row(
    code: str,
    tipo: str,
    name: str,
    msg: object,
    votes: tuple[int, int] | None,
    seats: tuple[int, int, int] = (0, 0, 0),
) -> list[object]:
    """One data row: the two lists get ``votes``; ten blank and five void ballots."""
    if votes is None:
        return [code, tipo, name, msg]
    voters = sum(votes) + 15
    cells: list[object] = [code, tipo, name, msg, 0.0, 0.0, float(seats[0])]
    cells += [2 * voters, float(voters), 50.0, 10.0, 1.0, 5.0, 0.5]
    cells += ["PS", float(votes[0]), 60.0, float(seats[1])]
    cells += ["PPD", float(votes[1]), 40.0, float(seats[2])]
    return cells


def sheet() -> Rows:
    """A country of one district and one region, three freguesias and one not yet created."""
    return [
        list(HEADER),
        row("230000", "P", "TOTAL NO PAIS", "100", (900, 450), (11, 5, 2)),
        row("110000", "D", "LISBOA", "000", (500, 300), (4, 3, 1)),
        row("111000", "C", "OEIRAS", "000", (500, 300)),
        row("111001", "F", "AMADORA", "000", (500, 300)),
        row("111002", "F", "BARCARENA", "300", None),
        row("111003", "F", "QUEIJAS", "500", None),
        row("190000", "R", "R. A. ACORES", "000", (400, 150), (3, 2, 1)),
        row("210100", "C", "LAGOA", "000", (400, 150)),
        row("210101", "F", "AGUA DE PAU", "000", (400, 150)),
        row("190100", "C", "ANGRA DO HEROISMO", "000", None),
        *(list(line) for line in LEGEND),
    ]


def parse(rows: Rows) -> Parsed:
    return parse_sheet(rows, ato_id=A1976, orgao="AR", origem="f#Ar76")


def test_rows_levels_messages_and_seats() -> None:
    parsed = parse(sheet())
    found = {r.codigo: r for r in parsed.resultados}
    assert [(r.codigo, r.nivel) for r in parsed.resultados] == [
        ("230000", "pais"),
        ("110000", "distrito"),
        ("111000", "concelho"),
        ("111001", "freguesia"),
        ("111002", "freguesia"),
        ("190000", "regiao"),
        ("210100", "concelho"),
        ("210101", "freguesia"),
        ("190100", "concelho"),
    ]
    country = found["230000"]
    assert (country.inscritos, country.votantes, country.brancos, country.nulos) == (
        2730,
        1365,
        10,
        5,
    )
    assert country.mandatos == 11
    assert country.mensagem == "Os 4 mandatos dos residentes no estrangeiro não incluidos"
    assert country.fonte_local == "f#Ar76!2"
    # Seats are read where they are allotted; the zeros below that level are not seats.
    assert found["110000"].mandatos == 4 and found["111000"].mandatos is None
    merged = found["111002"]
    assert merged.mensagem == "Resultados da freguesia acumulados numa outra"
    assert (merged.inscritos, merged.votantes) == (None, None)
    options = {(o.codigo, o.sigla): (o.votos, o.mandatos) for o in parsed.opcoes}
    assert options[("110000", "PS")] == (500, 3)
    assert options[("111001", "PPD")] == (300, None)
    assert ("111002", "PS") not in options
    assert parsed.notas["mensagem 500"] == "Não existia na data da eleição"
    assert "apuramento" not in parsed.notas


def test_message_cells_of_the_1999_workbook() -> None:
    rows = sheet()
    rows[4][3] = ""  # no message at all
    rows[5][3] = 300.0  # the code stored as a number
    found = {r.codigo: r.mensagem for r in parse(rows).resultados}
    assert found["111001"] is None
    assert found["111002"] == "Resultados da freguesia acumulados numa outra"


def change(row_index: int, cell: int, value: object) -> Rows:
    rows = sheet()
    while len(rows[row_index]) <= cell:
        rows[row_index].append("")
    rows[row_index][cell] = value
    return rows


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([], "empty sheet"),
        (change(0, 1, "Tipo"), "unexpected header"),
        (change(0, 22, "Sigla 3"), "are not groups of four"),
        (change(0, 18, "Sigla 3"), "unexpected list columns"),
        ([HEADER[:14], *sheet()[1:]], "0 list columns"),
        (change(2, 1, "X"), "unknown row type 'X'"),
        (change(2, 3, "700"), "unknown message '700'"),
        (change(6, 7, 12.0), "figures on a territory that did not exist"),
        (change(3, 6, 2.0), "2 seats printed on a concelho row"),
        (change(3, 17, 1.0), "1 seats printed on a concelho row"),
        (change(2, 14, ""), "votes without a list name in group 1"),
        (change(2, 15, ""), "list 'PS' without votes"),
        (change(2, 18, "PS"), "list 'PS' appears twice"),
        (change(4, 0, "111000"), "111000 is not a freguesia code"),
        (change(3, 0, "110000"), "110000 is not a concelho code"),
        (change(2, 0, "111000"), "111000 is not a distrito code"),
        (change(8, 0, "111000"), "code 111000 appears twice"),
        (change(2, 0, "11"), "is not a territory code"),
        (change(2, 7, 10.5), "is not a whole number"),
        (change(12, 3, "texto solto"), "row without a code"),
        ([*sheet(), ["", "", "", "300 - Outra coisa"]], "message 300 explained twice"),
        (sheet()[:-1], "message 500 is not explained"),
        ([HEADER, *LEGEND], "no data rows"),
    ],
)
def test_unexpected_layouts_fail(rows: Rows, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse(rows)


def test_header_groups_and_unknown_organ() -> None:
    assert grupos_de(HEADER, "f") == 2
    assert grupos_de([*HEADER, "", ""], "f") == 2
    with pytest.raises(ParseError, match="unknown organ 'CM'"):
        parse_sheet(sheet(), ato_id=A1976, orgao="CM", origem="f")


def test_workbook_is_checked_against_the_year_of_the_act(tmp_path: Path) -> None:
    def read(path: Path, day: date = date(1976, 4, 25)) -> Parsed:
        return read_workbook(path, ato_id=A1976, data_ato=day, orgao="AR", origem="x.xlsx")

    good = write_xlsx(tmp_path / "good.xlsx", {"Ar76": sheet(), "Sheet2": []})
    assert read(good).resultados[0].fonte_local == "x.xlsx#Ar76!2"
    with pytest.raises(ParseError, match="the sheet 'Ar76' is not for 1979"):
        read(good, date(1979, 12, 2))
    two = write_xlsx(tmp_path / "two.xlsx", {"Ar76": sheet(), "Ar79": sheet()})
    with pytest.raises(ParseError, match="expected one sheet with data"):
        read(two)
    named = write_xlsx(tmp_path / "named.xlsx", {"Resultados": sheet()})
    with pytest.raises(ParseError, match="unexpected sheet name 'Resultados'"):
        read(named)
    broken = tmp_path / "broken.xlsx"
    broken.write_bytes(b"not a workbook")
    with pytest.raises(ParseError, match="cannot open the workbook"):
        read(broken)


def comparison() -> Rows:
    """An INE comparison sheet for the territories of ``sheet``."""
    return [
        ["1970-12-31", "", "", "1981-12-31", ""],
        ["Código", "Código técnico", "Designação", "Código", "Designação"],
        ["11", "x", "Lisboa", "11", "Lisboa"],
        ["1110", "x", "Oeiras", "1110", "Oeiras"],
        ["111001", "x", "Amadora", "111001", "Amadora"],
        ["111002", "x", "Barcarena", "111002", "Barcarena"],
        ["", "", "", "29", "Ilha de São Miguel"],
        ["2101", "x", "Lagoa", "2901", "Lagoa"],
        ["210101", "x", "Água de Pau", "290101", "Água de Pau"],
        ["", "", "", "23", "Ilha Terceira"],
        ["1901", "x", "Angra do Heroísmo", "2301", "Angra do Heroísmo"],
    ]


def without_the_cne_table(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the act with its SGMAI files; the CNE table has tests of its own."""
    kept = tuple(item for item in catalogue.CATALOGUE if item.role != "cne-quadro")
    monkeypatch.setattr(catalogue, "CATALOGUE", kept)


def test_an_act_is_built_and_validated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    without_the_cne_table(monkeypatch)
    item = "sgmai/ar/1976/ar-1976-04-25_sgmai.xls"
    data = raw_data(
        tmp_path,
        {item: {"Ar76": sheet()}, "ine/codigos_1960_2021.xlsx": {"Compara": comparison()}},
    )
    monkeypatch.setitem(ATOS, A1976, dataclasses.replace(ATOS[A1976], concelhos=3, freguesias=3))

    build(A1976, data)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(data / "processed" / A1976 / f"{name}.parquet").to_pylist()

    source = next(f for f in table("fonte") if f["fonte_id"] == f"{A1976}/sgmai")
    assert source["titulo"] == "Resultados eleitorais — Assembleia da República"
    # The workbook does not say which count it is: the build says what it assumed.
    assert source["apuramento"] == "provisorio"
    notes = {n["marcador"]: n["texto"] for n in table("fonte_nota")}
    assert notes["apuramento"] == NOTA_APURAMENTO
    assert notes["500"] == "Não existia na data da eleição"
    ties = {a["codigo_fonte"]: (a["territorio_id"], a["metodo"]) for a in table("territorio_alias")}
    assert ties["230000"] == ("PT", "agregado")
    assert ties["190000"] == ("PT-20", "agregado")
    assert ties["210100"] == ("290100", "codigo-1970")
    assert ties["190100"] == ("230100", "codigo-1970")
    assert ties["111002"] == ("111002", "codigo")

    results = validate(A1976, data)
    found = {r.id: r for r in results}
    assert passou(results)
    assert found["cobertura"].linhas == []
    assert found["fonte-por-ler"].linhas == []
    # The country prints eleven seats and its lists seven; the row carries a note.
    assert [r[1:5] for r in found["soma-mandatos"].linhas] == [("AR", "PT", 11, 7)]
    # Lisboa: 500 and 300 votes for four seats give three and one, as published.
    assert found["dhondt"].linhas == []
    # In 1976 the Azores were three constituencies: the regional total is not compared.
    assert [r[1:4] for r in found["dhondt-varios-circulos"].linhas] == [("AR", "PT-20", 3)]
    assert found["so-provisorio"].linhas == [(1,)]

    monkeypatch.setitem(
        ATOS, A1976, dataclasses.replace(ATOS[A1976], concelhos=3, freguesias=3, varios_circulos=())
    )
    assert [r[2] for r in {r.id: r for r in validate(A1976, data)}["dhondt"].linhas] == []


def abroad(
    codes: tuple[str, str, str, str],
    name: str,
    votes: tuple[int, int],
    seats: tuple[int, int] | None = None,
) -> list[object]:
    """One row of the workbook of the vote abroad of 1995: no blank or void ballots."""
    cells: list[object] = [*codes, name, 200.0, float(sum(votes)), 50.0, 0.0, 0.0, 0.0, 0.0]
    for index, sigla in enumerate(("PS", "PPD")):
        cells += [sigla, float(votes[index]), 50.0, float(seats[index]) if seats else ""]
    return cells[:-1]


def test_the_vote_abroad_of_1995_is_built_from_its_own_workbook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    without_the_cne_table(monkeypatch)
    a1995 = "ar-1995-10-01"
    emigration: Rows = [
        abroad(("0", "0", "00", "00"), "TOTAL (EUROPA+FORA DA EUROPA)", (90, 70), (3, 1)),
        abroad(("1", "0", "00", "00"), "CIRCULO EUROPA", (50, 60), (1, 1)),
        abroad(("1", "1", "02", "00"), "ALEMANHA", (50, 60)),
        abroad(("1", "1", "02", "01"), "CONSULADO DE BERLIM", (50, 60)),
        abroad(("2", "0", "00", "00"), "CIRCULO FORA DA EUROPA", (40, 10), (2, 0)),
        abroad(("2", "1", "00", "00"), "CONTINENTE ÁFRICA", (40, 10)),
        abroad(("2", "1", "01", "00"), "ANGOLA", (40, 10)),
    ]
    books = {
        "sgmai/ar/1995/ar-1995-10-01_sgmai.xls": {"AR95": sheet()},
        "sgmai/ar/1995/ar-1995-10-01_estrangeiro.xls": {"Sheet1": emigration},
        "ine/codigos_1960_2021.xlsx": {"Compara": comparison()},
    }
    data = raw_data(tmp_path, books)
    changed = dataclasses.replace(
        ATOS[a1995], concelhos=3, freguesias=3, territorio_data=date(1981, 12, 31)
    )
    monkeypatch.setitem(ATOS, a1995, changed)

    counts = build(a1995, data)
    assert counts["fonte"] == 3

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(data / "processed" / a1995 / f"{name}.parquet").to_pylist()

    fonte_id = f"{a1995}/sgmai-estrangeiro"
    source = next(f for f in table("fonte") if f["fonte_id"] == fonte_id)
    assert source["titulo"] == (
        "Resultados eleitorais dos residentes no estrangeiro — Assembleia da República"
    )
    assert source["apuramento"] == "provisorio"
    territories = {t["territorio_id"]: t for t in table("territorio")}
    parents = {key: t["pai_id"] for key, t in territories.items()}
    # A continent hangs from its constituency, which hangs from the vote abroad.
    assert parents["SG-E210100"] == "SG-E210000"
    assert parents["SG-E210000"] == "SG-E200000"
    assert parents["SG-E200000"] == "EST"
    assert parents["SG-E110201"] == "SG-E110200"
    assert parents["SG-E110200"] == "SG-E100000"
    assert territories["SG-E200000"]["nome"] == "FORA DA EUROPA"
    ties = {a["codigo_fonte"]: a["territorio_id"] for a in table("territorio_alias")}
    assert ties["000000"] == "EST"
    chosen = {r["territorio_id"]: r for r in table("resultado")}
    assert chosen["EST"]["fonte_id"] == fonte_id
    assert (chosen["SG-E100000"]["inscritos"], chosen["SG-E100000"]["votantes"]) == (200, 110)
    seats = {
        (o["territorio_id"], o["sigla"]): o["mandatos"]
        for o in table("resultado_opcao")
        if o["fonte_id"] == fonte_id
    }
    assert seats["SG-E200000", "PS"] == 2
    assert seats["SG-E210000", "PS"] is None
    notes = {n["marcador"]: n["texto"] for n in table("fonte_nota") if n["fonte_id"] == fonte_id}
    assert str(notes["data"]).startswith("A folha não imprime a data nem o ano do ato")

    results = validate(a1995, data)
    found = {r.id: r for r in results}
    assert passou(results)
    for check in ("fonte-por-ler", "sem-definitivo", "fonte-substituida", "dhondt"):
        assert found[check].linhas == [], check
    assert [row for row in found["territorio-da-fonte"].linhas if row[0] == fonte_id] == [
        (fonte_id, "consulado", 1),
        (fonte_id, "continente", 3),
        (fonte_id, "pais-estrangeiro", 2),
    ]


def test_the_lists_of_the_vote_abroad_are_built_with_its_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    without_the_cne_table(monkeypatch)
    a1999 = "ar-1999-10-10"
    books = {
        "sgmai/ar/1999/ar-1999-10-10_sgmai.xls": {"AR99": sheet()},
        "sgmai/ar/1999/ar-1999-10-10_estrangeiro.xls": folhas(1999),
        "ine/codigos_1960_2021.xlsx": {"Compara": comparison()},
    }
    data = raw_data(tmp_path, books)
    changed = dataclasses.replace(
        ATOS[a1999], concelhos=3, freguesias=3, territorio_data=date(1981, 12, 31)
    )
    monkeypatch.setitem(ATOS, a1999, changed)
    build(a1999, data)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(data / "processed" / a1999 / f"{name}.parquet").to_pylist()

    fonte_id = f"{a1999}/sgmai-estrangeiro"
    names = table("candidatura")
    assert {n["fonte_id"] for n in names} == {fonte_id}
    assert [(n["territorio_id"], n["sigla"], n["efetivo"], n["ordem"]) for n in names] == [
        ("SG-E100000", "A", True, 1),
        ("SG-E100000", "A", True, 2),
        ("SG-E100000", "A", False, 1),
        ("SG-E100000", "B.B.", True, 1),
        ("SG-E200000", "A", True, 1),
        ("SG-E200000", "A", True, 2),
        ("SG-E200000", "A", False, 1),
    ]
    one = names[0]
    assert one["candidatura_id"] == f"{fonte_id}/AR/SG-E100000/A/E001"
    assert one["eleito"] is None and str(one["fonte_local"]).endswith("#Candidatos!A7")
    # The constituencies of the lists are those of the results: named once by the source.
    ties = [a for a in table("territorio_alias") if a["fonte_id"] == fonte_id]
    assert Counter(a["codigo_fonte"] for a in ties)["100000"] == 1
    assert Counter(a["codigo_fonte"] for a in ties)["200000"] == 1
    notes = {n["marcador"]: n["texto"] for n in table("fonte_nota") if n["fonte_id"] == fonte_id}
    assert "não diz quem foi eleito" in str(notes["candidatos"])

    found = {r.id: r for r in validate(a1999, data)}
    # A list written otherwise than in the results is listed, by its sigla.
    assert found["candidatos-sem-lista"].linhas == [(fonte_id, "AR", "SG-E100000", "B.B.", 1)]
    # The sheet names no one as elected, so its seats are not held against its names.
    assert found["eleitos-mandatos"].linhas == []
    assert found["dados-pessoais"].linhas == []
    assert found["chaves-unicas"].linhas == []
