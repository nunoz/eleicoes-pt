"""Tests of the parser for the workbooks of the vote abroad (1995 to 2005)."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

import pytest
from conftest import write_xlsx

from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.sgmai_estrangeiro import parse_folha_1995, parse_folhas, read_workbook

Rows = list[list[object]]
Sheets = dict[str, Rows]
A1995, A2002 = "ar-1995-10-01", "ar-2002-03-17"
DIA = date(2002, 3, 17)


def linha95(
    codes: tuple[object, object, object, object],
    name: str,
    a: tuple[int, int | None] | None,
    b: tuple[int, int | None] | None,
) -> list[object]:
    """One row of 1995: each list is its votes and seats, or None where it did not stand."""
    votes = sum(found[0] for found in (a, b) if found)
    cells: list[object] = [*codes, name, float(2 * votes + 30), float(votes + 15), 50.0]
    cells += [10.0, 1.0, 5.0, 0.5]
    for sigla, found in (("A", a), ("B", b)):
        if found is None:
            cells += ["", "", "", ""]
        else:
            cells += [sigla, float(found[0]), 40.0, "" if found[1] is None else float(found[1])]
    return cells[:-1]  # the sheet ends before the seats of its last list


def folha95() -> Rows:
    """The vote abroad of 1995: two constituencies, one continent, countries and consulates."""
    return [
        linha95(("0", "0", "00", "00"), "TOTAL (EUROPA+FORA DA EUROPA)", (90, 2), (60, 2)),
        linha95(("1", "0", "00", "00"), "CIRCULO EUROPA", (50, 1), (60, 1)),
        # Codes typed as numbers lose their leading zero.
        linha95((1.0, 1.0, 2.0, 0.0), "ALEMANHA", (30, None), (40, None)),
        linha95(("1", "1", "02", "01"), "CONSULADO DE BERLIM", (10, None), (15, None)),
        linha95(("1", "1", "02", "99"), "RESTANTES CONSULADOS", (20, None), (25, None)),
        linha95(("1", "1", "99", "99"), "RESTANTES PAISES DA EUROPA", (20, None), (20, None)),
        [],
        linha95(("2", "0", "00", "00"), "CIRCULO FORA DA EUROPA", (40, 2), None),
        linha95(("2", "1", "00", "00"), "CONTINENTE ÁFRICA", (40, None), None),
        linha95(("2", "1", "01", "00"), "ANGOLA", (40, None), None),
    ]


def ler95(rows: Rows) -> Parsed:
    return parse_folha_1995(rows, ato_id=A1995, orgao="AR", origem="f.xls#Sheet1")


def test_the_sheet_of_1995_is_read() -> None:
    parsed = ler95(folha95())
    rows = {row.codigo: row for row in parsed.resultados}
    assert {code: row.nivel for code, row in rows.items()} == {
        "000000": "estrangeiro",
        "100000": "continente",
        "110200": "pais-estrangeiro",
        "110201": "consulado",
        "110299": "consulado",
        "119999": "pais-estrangeiro",
        "200000": "continente",
        "210000": "continente",
        "210100": "pais-estrangeiro",
    }
    # A constituency or a continent is named without the word for what it is.
    assert [rows[code].nome for code in ("100000", "200000", "210000")] == [
        "EUROPA",
        "FORA DA EUROPA",
        "ÁFRICA",
    ]
    assert rows["000000"].nome == "TOTAL (EUROPA+FORA DA EUROPA)"
    assert rows["110201"].nome == "CONSULADO DE BERLIM"
    europa = rows["100000"]
    assert (europa.inscritos, europa.votantes, europa.brancos, europa.nulos) == (250, 125, 10, 5)
    assert europa.fonte_local == "f.xls#Sheet1!2"
    seats = {(o.codigo, o.sigla): (o.votos, o.mandatos) for o in parsed.opcoes}
    assert seats["100000", "A"] == (50, 1)
    assert seats["100000", "B"] == (60, None)  # the last list has no cell for its seats
    assert seats["110200", "A"] == (30, None)
    # A list that did not stand in a constituency has an empty group there.
    assert [o.sigla for o in parsed.opcoes if o.codigo == "200000"] == ["A"]
    assert "não imprime a data" in parsed.notas["nota data"]


def com(rows: Rows, index: int, column: int, value: object) -> Rows:
    rows[index][column] = value
    return rows


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (com(folha95(), 0, 1, "1"), "unexpected codes 0 1 00 00"),
        (com(folha95(), 5, 3, "00"), "unexpected codes 1 1 99 00"),
        (com(folha95(), 3, 2, "2"), "is not a code of 2 digits"),
        (com(folha95(), 4, 3, "01"), "code 110201 appears twice"),
        (com(folha95(), 2, 15, 1.0), "seats printed on a pais-estrangeiro row"),
        (com(folha95(), 1, 4, "EUROPA"), "does not name a constituency or a continent"),
        (com(folha95(), 2, 4, ""), "a row without a name"),
        (com(folha95(), 2, 12, ""), "without its sigla or its votes"),
        (com(folha95(), 2, 16, "A"), "list 'A' appears twice"),
        ([row[:12] for row in folha95()], "a row of 12 cells"),
        ([[*row[:12], "", ""] for row in folha95() if row], "a row without lists"),
        ([[], []], "no data rows"),
    ],
)
def test_unexpected_rows_of_1995_fail(rows: Rows, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler95(rows)


CABECALHO: list[object] = ["", "", "Mesas", "Mesas Apuradas", "Inscritos", "Votantes"]
CABECALHO += ["Em Branco", "Nulos"]
PERCENTAGENS: list[object] = ["", "", "", "", "", 0.4, 0.02, 0.05, 0.5, 0.4]


def figuras(first: str, second: str, inscritos: int, a: int, b: int) -> list[object]:
    """A row of figures: two tables, five blank and ten void ballots."""
    return [first, second, 2.0, 2.0, float(inscritos), float(a + b + 15), 5.0, 10.0, a, b]


def bloco(title: str, siglas: tuple[str, str], total: list[object], seats: object) -> Rows:
    return [
        ["", title],
        [*CABECALHO, *siglas],
        total,
        list(PERCENTAGENS),
        ["", "Mandatos", "", "", "", "", "", "", seats, " "],
        [],
    ]


def continente(title: str, siglas: tuple[str, str], *rows: list[object]) -> Rows:
    """A continent sheet: every row of figures is followed by one of percentages."""
    found: Rows = [[title], [*CABECALHO, *siglas]]
    for row in rows:
        found += [row, list(PERCENTAGENS)]
    return found


def folhas(year: int = 2002) -> Sheets:
    """The vote abroad of 2002: two constituencies, four continents, and sheets not read."""
    fora = ("A", "C")
    return {
        "TOTAL": [
            ["", f"Legislativas {year}"],
            [],
            *bloco("Círculo da Europa", ("A", "B"), figuras("", "Total", 300, 60, 50), 2.0),
            *bloco("Círculo de Fora da Europa", fora, figuras("", "Total", 500, 80, 30), 2.0),
        ],
        "Europa": continente(
            "Legislativas  2002 | Europa",
            ("A", "B"),
            figuras("Total", "", 300, 60, 50),
            figuras("Alemanha", "", 200, 40, 30),
            figuras("", "Berlim", 120, 25, 20),
            figuras("", "Hamburgo", 80, 15, 10),
            figuras("Bélgica", "", 100, 20, 20),
        ),
        "África": continente(
            "Legislativas  2002 | África",
            fora,
            figuras("Total", "", 100, 20, 10),
            figuras("Angola", "", 100, 20, 10),
        ),
        "América": continente(
            "Legislativas  2002 | América",
            fora,
            figuras("Total", "", 300, 40, 15),
            figuras("Brasil", "", 300, 40, 15),
            figuras("", "S. Paulo", 300, 40, 15),
        ),
        "Ásia e Oc.": continente(
            "Legislativas  2002 | Ásia e Oceania",
            fora,
            figuras("Total", "", 100, 20, 5),
            figuras("China", "", 100, 20, 5),
        ),
        "Obs.": [["Os resultados incluem os votos recebidos até ao dia do apuramento."]],
        "Mesas 1 a 18": [["Assembleia da República 2002"], ["Mesa 1", 10.0]],
        "Candidatos": candidatos(),
    }


def candidatos() -> Rows:
    """The sheet of candidates: a column for each constituency, the lists down each one."""
    return [
        [],  # the sheet starts with a blank row
        ["Círculo Eleitoral da Europa", "", "Círculo Eleitoral Fora da Europa"],
        [],
        ["Partido A - A", "", "Partido A - A"],
        [],
        ["Candidatos Efectivos:", "", "Candidatos Efectivos:"],
        ["PESSOA FICTICIA 0001", "", "PESSOA FICTICIA 0005"],
        ["PESSOA FICTICIA 0002", "", "PESSOA FICTICIA 0006"],
        ["Candidatos Suplentes:", "", "Candidatos Suplentes:"],
        ["PESSOA FICTICIA 0003", "", "PESSOA FICTICIA 0007"],
        [],
        ["Coligação B - Unidos - B.B.", "", ""],
        [],
        ["Candidatos Efectivos:"],
        ["PESSOA FICTICIA 0004"],
    ]


def ler(sheets: Sheets, dia: date = DIA) -> Parsed:
    return parse_folhas(dict(sheets), ato_id=A2002, data_ato=dia, orgao="AR", origem="f.xls")


def test_the_sheets_of_1999_to_2005_are_read() -> None:
    sheets = folhas()
    sheets["TOTAL"].append(["", date(2002, 3, 27)])
    parsed = ler(sheets)
    rows = {row.codigo: row for row in parsed.resultados}
    assert {code: (row.nivel, row.nome) for code, row in rows.items()} == {
        "100000": ("continente", "Europa"),
        "200000": ("continente", "Fora da Europa"),
        # The sheets number nothing: countries and consulates by the order printed.
        "110100": ("pais-estrangeiro", "Alemanha"),
        "110101": ("consulado", "Berlim"),
        "110102": ("consulado", "Hamburgo"),
        "110200": ("pais-estrangeiro", "Bélgica"),
        "210000": ("continente", "África"),
        "210100": ("pais-estrangeiro", "Angola"),
        "220000": ("continente", "América"),
        "220100": ("pais-estrangeiro", "Brasil"),
        "220101": ("consulado", "S. Paulo"),
        "230000": ("continente", "Ásia e Oceania"),
        "230100": ("pais-estrangeiro", "China"),
    }
    # The total of the sheet of Europa is the constituency: kept once, from TOTAL.
    assert Counter(row.codigo for row in parsed.resultados)["100000"] == 1
    europa = rows["100000"]
    assert (europa.inscritos, europa.votantes, europa.brancos, europa.nulos) == (300, 125, 5, 10)
    assert europa.fonte_local == "f.xls#TOTAL!5"
    assert rows["110101"].fonte_local == "f.xls#Europa!7"
    seats = {(o.codigo, o.sigla): (o.votos, o.mandatos) for o in parsed.opcoes}
    assert seats["100000", "A"] == (60, 2)
    assert seats["100000", "B"] == (50, None)  # a blank cell in the row of seats
    assert seats["200000", "C"] == (30, None)
    assert seats["210000", "A"] == (20, None)
    assert seats["220101", "C"] == (15, None)
    assert parsed.notas["nota data"].startswith("A folha TOTAL imprime no fim a data 2002-03-27")
    assert parsed.notas["nota folhas por ler"].endswith("e observações): Obs., Mesas 1 a 18.")
    assert not any(key.startswith("nota título") for key in parsed.notas)


def test_the_sheet_of_candidates_is_read() -> None:
    parsed = ler(folhas())
    found = [
        (c.codigo, c.sigla, c.tipo, c.ordem, c.nome[-4:], c.fonte_local) for c in parsed.candidatos
    ]
    assert found == [
        ("100000", "A", "efetivo", 1, "0001", "f.xls#Candidatos!A7"),
        ("100000", "A", "efetivo", 2, "0002", "f.xls#Candidatos!A8"),
        ("100000", "A", "suplente", 1, "0003", "f.xls#Candidatos!A10"),
        # The sigla is what follows the last separator, as printed.
        ("100000", "B.B.", "efetivo", 1, "0004", "f.xls#Candidatos!A15"),
        ("200000", "A", "efetivo", 1, "0005", "f.xls#Candidatos!C7"),
        ("200000", "A", "efetivo", 2, "0006", "f.xls#Candidatos!C8"),
        ("200000", "A", "suplente", 1, "0007", "f.xls#Candidatos!C10"),
    ]
    one = parsed.candidatos[0]
    assert (one.ato_id, one.orgao, one.nivel, one.territorio) == (
        A2002,
        "AR",
        "continente",
        "Europa",
    )
    assert one.pai is None and {c.eleito for c in parsed.candidatos} == {
        None
    }  # the sheet does not say
    assert "não diz quem foi eleito" in parsed.notas["nota candidatos"]
    # No name goes into a note.
    assert "FICTICIA" not in " ".join(parsed.notas.values())
    # A workbook without the sheet has no candidates and no note about them.
    without = ler(sem(folhas(), "Candidatos"))
    assert without.candidatos == [] and "nota candidatos" not in without.notas


def nomes(index: int, column: int, value: object) -> Sheets:
    sheets = folhas()
    row = sheets["Candidatos"][index + 1]  # under the blank first row
    row += [""] * (column + 1 - len(row))
    row[column] = value
    return sheets


@pytest.mark.parametrize(
    ("sheets", "message"),
    [
        (nomes(0, 0, "Círculo Eleitoral da Ásia"), "A2: expected the title of a constituency"),
        (nomes(0, 2, "Círculo Eleitoral da Europa"), "C2: expected the title of a constituency"),
        (nomes(0, 2, ""), "a column for each of the two constituencies"),
        (nomes(5, 1, "PESSOA FICTICIA 0009"), "B7: a cell outside the columns"),
        (nomes(5, 0, 12.0), "A7: a cell that is not text"),
        (nomes(2, 0, "Partido A"), "A4: expected the name and the sigla of a new list"),
        (nomes(10, 0, "Partido A - A"), "A12: expected the name and the sigla of a new list"),
        (nomes(10, 0, "Candidatos Efectivos:"), "A12: unexpected section of a list"),
        (nomes(2, 0, "Candidatos Efectivos:"), "A4: a section before any list"),
        (nomes(4, 0, "PESSOA FICTICIA 0009"), "A4: a list without an effective candidate"),
        (nomes(4, 0, "Candidatos Suplentes:"), "A6: unexpected section of a list"),
        (nomes(7, 0, "Candidatos Efectivos:"), "A9: unexpected section of a list"),
        (nomes(8, 0, "Candidatos Suplentes:"), "A10: unexpected section of a list"),
        (nomes(13, 0, ""), "A12: a list without an effective candidate"),
        (nomes(8, 2, ""), "C4: the last section of the list has no name"),
        (nomes(5, 0, "PESSOA FICTICIA " * 13), "A7: a cell longer than the 200 characters"),
        (nomes(0, 0, "Legislativas 2002 | PESSOA FICTICIA 0099"), "A2: expected the title of a"),
        (folhas() | {"Candidatos": [[], ["", ""]]}, "#Candidatos: an empty sheet"),
        (folhas() | {"Candidatos": []}, "#Candidatos: an empty sheet"),
        (nomes(1, 0, "Partido Z - Z"), "A4: a name outside the sections of a list"),
    ],
)
def test_an_unexpected_sheet_of_candidates_fails_without_quoting_a_cell(
    sheets: Sheets, message: str
) -> None:
    with pytest.raises(ParseError, match=message) as error:
        ler(sheets)
    assert "FICTICIA" not in str(error.value) and "Partido" not in str(error.value)


def test_a_continent_sheet_titled_with_another_year_is_noted() -> None:
    parsed = ler(folhas(1999), date(1999, 10, 10))
    assert len(parsed.resultados) == 13
    note = parsed.notas["nota título Europa"]
    assert note.startswith("O título da folha diz 2002 e o ato é de 1999")
    assert len([key for key in parsed.notas if key.startswith("nota título")]) == 4


def sem(sheets: Sheets, name: str) -> Sheets:
    del sheets[name]
    return sheets


def mudar(sheets: Sheets, name: str, index: int, column: int, value: object) -> Sheets:
    sheets[name][index][column] = value
    return sheets


@pytest.mark.parametrize(
    ("sheets", "message"),
    [
        (folhas(2005), r"the sheet is for \[2005\], expected 2002"),
        (sem(folhas(), "TOTAL"), "no sheet TOTAL"),
        (sem(folhas(), "África"), "expected a sheet for each continent"),
        (folhas() | {"Resumo": [["x"]]}, "unexpected sheet 'Resumo'"),
        (mudar(folhas(), "TOTAL", 2, 1, "Círculo da Ásia"), "unexpected constituency"),
        (mudar(folhas(), "TOTAL", 8, 1, "Círculo da Europa"), "unexpected constituency"),
        (mudar(folhas(), "TOTAL", 4, 1, "Soma"), "expected the total of the constituency"),
        (mudar(folhas(), "TOTAL", 6, 1, "Eleitos"), "expected the seats of the constituency"),
        (mudar(folhas(), "TOTAL", 3, 4, "Eleitores"), "unexpected header"),
        (mudar(folhas(), "TOTAL", 3, 9, "A"), "unexpected list columns"),
        (mudar(folhas(), "TOTAL", 5, 5, 40.0), "on a row without a name"),
        (mudar(folhas(), "Europa", 2, 4, 301.0), "differs from the constituency in TOTAL"),
        (mudar(folhas(), "África", 1, 9, "B"), "the lists are not those of the constituency"),
        (mudar(folhas(), "África", 0, 0, "Legislativas 2002 | Antártida"), "unexpected continent"),
        (
            mudar(mudar(folhas(), "América", 4, 0, ""), "América", 4, 1, "Rio de Janeiro"),
            "a consulate before any country",
        ),
        (mudar(folhas(), "América", 6, 0, "Brasil"), "a row with two names"),
        (mudar(folhas(), "Europa", 4, 0, "Total"), "unexpected total"),
        (mudar(folhas(), "Europa", 4, 8, ""), "list 'A' without votes"),
        (mudar(folhas(), "Europa", 4, 8, "muitos"), "muitos"),
        (mudar(folhas(), "Ásia e Oc.", 2, 0, "China"), "without its total"),
    ],
)
def test_unexpected_sheets_fail(sheets: Sheets, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler(sheets)


def test_another_organ_is_refused() -> None:
    with pytest.raises(ParseError, match="unknown organ 'PR'"):
        parse_folhas(dict(folhas()), ato_id=A2002, data_ato=DIA, orgao="PR", origem="f.xls")
    with pytest.raises(ParseError, match="unknown organ 'PR'"):
        parse_folha_1995(folha95(), ato_id=A1995, orgao="PR", origem="f.xls#Sheet1")


def test_the_layout_is_told_from_the_sheets_of_the_workbook(tmp_path: Path) -> None:
    def read(path: Path, ato_id: str, dia: date) -> Parsed:
        return read_workbook(path, ato_id=ato_id, data_ato=dia, orgao="AR", origem=path.name)

    old = read(write_xlsx(tmp_path / "a.xls", {"Sheet1": folha95()}), A1995, date(1995, 10, 1))
    assert len(old.resultados) == 9
    assert old.resultados[0].fonte_local == "a.xls#Sheet1!1"
    new = read(write_xlsx(tmp_path / "b.xls", folhas()), A2002, DIA)
    assert len(new.resultados) == 13
    names = write_xlsx(tmp_path / "e.xls", {"Candidatos": candidatos()})
    with pytest.raises(ParseError, match="a sheet of candidates without the sheet TOTAL") as error:
        read(names, A2002, DIA)
    assert "FICTICIA" not in str(error.value)
    two = write_xlsx(tmp_path / "c.xls", {"a": folha95(), "b": folha95()})
    with pytest.raises(ParseError, match="expected one sheet with data"):
        read(two, A1995, date(1995, 10, 1))
    broken = tmp_path / "d.xls"
    broken.write_bytes(b"not a workbook")
    with pytest.raises(ParseError, match="cannot open the workbook"):
        read(broken, A1995, date(1995, 10, 1))
