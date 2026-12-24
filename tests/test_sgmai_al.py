"""Tests for the SGMAI local-election workbook parser, on cuts of the real files."""

from __future__ import annotations

import copy
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from conftest import load_tables

from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.sgmai_al import data_do_titulo, parse_sheet, read_workbook, sheet_nivel_de

DATAS = {"2017": date(2017, 10, 1), "2021": date(2021, 9, 26)}


def parse(year: str, orgao: str, level: str, tables: dict[str, list[list[object]]]) -> Parsed:
    name = next(n for n in tables if sheet_nivel_de(n) == level)
    return parse_sheet(
        tables[name],
        ato_id=f"al-{year}",
        data_ato=DATAS[year],
        orgao=orgao,
        sheet_nivel=level,
        origem=f"f.xlsx#{name}",
    )


@pytest.mark.parametrize("year", ["2017", "2021"])
@pytest.mark.parametrize("orgao", ["CM", "AM", "AF"])
def test_every_sheet_of_every_workbook_parses(year: str, orgao: str) -> None:
    tables = load_tables(f"sgmai_al_{year}_{orgao}.json")
    levels = Counter[str]()
    for level in ("distrito", "concelho", "freguesia"):
        parsed = parse(year, orgao, level, tables)
        assert parsed.notas["apuramento"] == "provisorio"
        levels.update(r.nivel for r in parsed.resultados)
        assert all(r.orgao == orgao and r.ato_id == f"al-{year}" for r in parsed.resultados)
        assert all(r.fonte_local.startswith("f.xlsx#") for r in parsed.resultados)
    assert levels["pais"] == 1
    assert levels["regiao"] == 2
    assert levels["distrito"] == 2


def test_concelho_row_has_turnout_lists_and_seats() -> None:
    parsed = parse("2017", "CM", "concelho", load_tables("sgmai_al_2017_CM.json"))
    row = next(r for r in parsed.resultados if r.codigo == "051000")
    assert (row.nome, row.nivel) == ("Vila de Rei", "concelho")
    assert (row.inscritos, row.votantes, row.brancos, row.nulos, row.mandatos) == (
        2787,
        2062,
        42,
        79,
        5,
    )
    lists = {o.sigla: (o.votos, o.mandatos) for o in parsed.opcoes if o.codigo == "051000"}
    assert lists == {"CDS-PP": (70, 0), "PCP-PEV": (63, 0), "PPD/PSD": (1231, 4), "PS": (577, 1)}


def test_freguesia_rows_of_the_camara_have_votes_but_no_seats() -> None:
    parsed = parse("2017", "CM", "freguesia", load_tables("sgmai_al_2017_CM.json"))
    row = next(r for r in parsed.resultados if r.codigo == "051001")
    assert (row.nome, row.votantes, row.mandatos) == ("Fundada", 418, None)
    lists = {o.sigla: (o.votos, o.mandatos) for o in parsed.opcoes if o.codigo == "051001"}
    assert lists["PPD/PSD"] == (257, None)


def test_voters_column_is_found_under_either_label() -> None:
    # 2017 calls it "votantes", 2021 "votos".
    parsed = parse("2021", "AF", "distrito", load_tables("sgmai_al_2021_AF.json"))
    country = next(r for r in parsed.resultados if r.codigo == "500000")
    assert (country.nivel, country.inscritos, country.votantes) == ("pais", 9319425, 4999364)
    assert parsed.notas["atualizado"] == "17 de outubro de 2021"


def test_alphanumeric_codes_stay_text() -> None:
    parsed = parse("2021", "AF", "freguesia", load_tables("sgmai_al_2021_AF.json"))
    codes = {r.codigo for r in parsed.resultados}
    assert {"0302FB", "0302FH"} <= codes


def test_rows_without_a_ballot_keep_their_message() -> None:
    parsed = parse("2021", "AF", "freguesia", load_tables("sgmai_al_2021_AF.json"))
    messages = {r.codigo: r.mensagem for r in parsed.resultados if r.mensagem}
    assert messages == {
        "051002": "Plenário dos cidadãos eleitores",
        "490101": "Não existem orgãos de freguesia",
    }
    plenary = next(r for r in parsed.resultados if r.codigo == "051002")
    assert (plenary.inscritos, plenary.votantes, plenary.mandatos) == (None, None, None)
    assert not [o for o in parsed.opcoes if o.codigo == "051002"]


def test_a_file_for_another_act_is_refused() -> None:
    tables = load_tables("sgmai_al_2017_CM.json")
    with pytest.raises(ParseError, match="the file is for 2017-10-01, expected 2021-09-26"):
        parse_sheet(
            next(iter(tables.values())),
            ato_id="al-2021",
            data_ato=DATAS["2021"],
            orgao="CM",
            sheet_nivel="distrito",
            origem="f",
        )


def _concelho_rows() -> list[list[object]]:
    tables = load_tables("sgmai_al_2017_CM.json")
    return copy.deepcopy(next(rows for name, rows in tables.items() if "Concelho" in name))


def _parse_concelho(rows: list[list[object]], orgao: str = "CM") -> Parsed:
    return parse_sheet(
        rows,
        ato_id="al-2017",
        data_ato=DATAS["2017"],
        orgao=orgao,
        sheet_nivel="concelho",
        origem="f",
    )


def _header_index(rows: list[list[object]]) -> int:
    return next(i for i, row in enumerate(rows) if row and str(row[0]).lower() == "código")


def test_unexpected_layouts_fail_loudly() -> None:
    rows = _concelho_rows()
    start = _header_index(rows)

    with pytest.raises(ParseError, match="unknown organ"):
        _parse_concelho(rows, orgao="PR")
    with pytest.raises(ParseError, match="no header row"):
        _parse_concelho(rows[:start])

    duplicated = [*rows[: start + 2], rows[start + 1], *rows[start + 2 :]]
    with pytest.raises(ParseError, match="appears twice"):
        _parse_concelho(duplicated)

    without_code = copy.deepcopy(rows)
    without_code[start + 1][0] = ""
    with pytest.raises(ParseError, match="row without a code"):
        _parse_concelho(without_code)

    wrong_level = copy.deepcopy(rows)
    wrong_level[start + 1][0] = "051001"
    with pytest.raises(ParseError, match="is not a concelho code"):
        _parse_concelho(wrong_level)

    not_provisional = copy.deepcopy(rows)
    for row in not_provisional[:start]:
        row[:] = [str(c).replace("provisório", "x") for c in row]
    with pytest.raises(ParseError, match="does not say whether the count is provisional"):
        _parse_concelho(not_provisional)

    with pytest.raises(ParseError, match="no data rows"):
        _parse_concelho(rows[: start + 1])


def test_header_must_have_the_expected_columns() -> None:
    rows = _concelho_rows()
    start = _header_index(rows)

    no_options = copy.deepcopy(rows)
    no_options[start] = [c for c in no_options[start] if not str(c).lower().startswith("opção")]
    with pytest.raises(ParseError, match="no option columns"):
        _parse_concelho(no_options)

    no_registered = copy.deepcopy(rows)
    no_registered[start] = ["x" if str(c).lower() == "inscritos" else c for c in rows[start]]
    with pytest.raises(ParseError, match="none of the columns"):
        _parse_concelho(no_registered)

    no_votes = copy.deepcopy(rows)
    no_votes[start] = ["x" if str(c).lower() == "votos 1" else c for c in rows[start]]
    with pytest.raises(ParseError, match="option 1 has no votes column"):
        _parse_concelho(no_votes)


def test_option_groups_must_be_consistent() -> None:
    rows = _concelho_rows()
    start = _header_index(rows)
    header = [str(c).lower() for c in rows[start]]
    # The groups are sparse: use the first two this row fills.
    data = rows[start + 1]
    data.extend([""] * (len(header) - len(data)))  # fixtures drop trailing empty cells
    filled = [i for i, label in enumerate(header) if label.startswith("opção") and data[i]]
    first, second = filled[0], filled[1]
    votes_of_first = header.index(header[first].replace("opção", "votos"))

    # Votes under no name are kept as printed, once per row.
    unnamed = copy.deepcopy(rows)
    unnamed[start + 1][first] = ""
    code = _parse_concelho(rows).resultados[0].codigo
    siglas = [o.sigla for o in _parse_concelho(unnamed).opcoes if o.codigo == code]
    assert siglas.count("") == 1
    unnamed[start + 1][second] = ""
    with pytest.raises(ParseError, match="list '' appears twice"):
        _parse_concelho(unnamed)

    no_votes = copy.deepcopy(rows)
    no_votes[start + 1][votes_of_first] = ""
    with pytest.raises(ParseError, match="without votes"):
        _parse_concelho(no_votes)

    twice = copy.deepcopy(rows)
    twice[start + 1][second] = twice[start + 1][first]
    with pytest.raises(ParseError, match="appears twice"):
        _parse_concelho(twice)


def test_district_sheet_refuses_codes_of_other_levels() -> None:
    tables = load_tables("sgmai_al_2017_CM.json")
    rows = copy.deepcopy(next(rows for name, rows in tables.items() if "Distrito" in name))
    district = next(
        row
        for row in rows[_header_index(rows) + 1 :]
        if str(row[0]) not in ("500000", "300000", "400000")
    )
    district[0] = "051000"
    with pytest.raises(ParseError, match="051000 is not a district code"):
        parse_sheet(
            rows,
            ato_id="al-2017",
            data_ato=DATAS["2017"],
            orgao="CM",
            sheet_nivel="distrito",
            origem="f",
        )


def test_title_date() -> None:
    title = [["ELEIÇÃO PARA AS AUTARQUIAS LOCAIS »» 26-setembro-2021"]]
    assert data_do_titulo(title, "f") == date(2021, 9, 26)
    with pytest.raises(ParseError, match="unknown month"):
        data_do_titulo([["ELEIÇÃO »» 26-september-2021"]], "f")
    with pytest.raises(ParseError, match="no act date"):
        data_do_titulo([["Escrutínio provisório"]], "f")


def test_sheet_level_comes_from_the_sheet_name() -> None:
    assert sheet_nivel_de("JF_2021 Distrito_RegiãoAutónoma") == "distrito"
    assert sheet_nivel_de("AM_2017 Concelho") == "concelho"
    assert sheet_nivel_de("CM_2017 _Freguesia") == "freguesia"
    with pytest.raises(ParseError, match="unexpected sheet name"):
        sheet_nivel_de("Folha1")


def test_read_workbook_reads_the_three_sheets(tmp_path: Path, xlsx: Callable[..., Path]) -> None:
    tables = load_tables("sgmai_al_2021_AM.json")
    path = xlsx(tmp_path / "am.xlsx", tables)
    parsed = read_workbook(
        path, ato_id="al-2021", data_ato=DATAS["2021"], orgao="AM", origem="sgmai/am.xlsx"
    )
    expected = Counter[str]()
    for level in ("distrito", "concelho", "freguesia"):
        expected.update(r.nivel for r in parse("2021", "AM", level, tables).resultados)
    assert Counter(r.nivel for r in parsed.resultados) == expected
    assert expected["concelho"] == 9
    assert parsed.resultados[0].fonte_local.startswith("sgmai/am.xlsx#AM_2021")
    assert parsed.notas["apuramento"] == "provisorio"

    two = dict(list(tables.items())[:2])
    with pytest.raises(ParseError, match="expected three sheets"):
        read_workbook(
            xlsx(tmp_path / "two.xlsx", two),
            ato_id="al-2021",
            data_ato=DATAS["2021"],
            orgao="AM",
            origem="x",
        )
    first = next(iter(tables))
    doubled = {first: tables[first], f"{first} bis": tables[first]}
    with pytest.raises(ParseError, match="two sheets for level"):
        read_workbook(
            xlsx(tmp_path / "doubled.xlsx", doubled),
            ato_id="al-2021",
            data_ato=DATAS["2021"],
            orgao="AM",
            origem="x",
        )


# --- layouts of other years, on small tables written here -----------------------------

TITLE = [
    ["", "ELEIÇÃO PARA AS AUTARQUIAS LOCAIS <> 12-Dezembro-1976"],
    ["", "Escrutínio provisório"],
    ["", "Despacho n.º 12/76"],
]
HEADER = ["código", "nome", "ano", "inscritos", "mandatos", "votantes", "brancos", "nulos"]
OPTIONS = ["opção 1", "votos 1", "% votos 1", "mandatos 1", "opção 2", "votos 2", "% votos 2"]
D1976 = date(1976, 12, 12)


def _sheet(*data: list[object], header: list[str] | None = None) -> list[list[object]]:
    labels: list[object] = [*(header or HEADER), *OPTIONS]
    return [*(list[object](row) for row in TITLE), labels, *data]


def _row(code: object, name: str, voters: int, first: int, second: int) -> list[object]:
    blank = voters - first - second
    return [code, name, 1976.0, 1000.0, 7.0, float(voters), float(blank), 0.0] + [
        "PS",
        float(first),
        50.0,
        4.0,
        "CDS",
        float(second),
        40.0,
    ]


def _old(rows: list[list[object]], level: str = "distrito") -> Parsed:
    return parse_sheet(
        rows, ato_id="al-1976", data_ato=D1976, orgao="CM", sheet_nivel=level, origem="f"
    )


def test_aggregate_rows_are_recognised_by_name_whatever_their_code() -> None:
    parsed = _old(
        _sheet(
            _row("010000", "Aveiro", 500, 300, 150),
            _row("190000", "Angra do Heroísmo", 400, 200, 150),
            _row("210000", "Açores", 400, 200, 150),
            _row("220000", "Madeira", 300, 200, 50),
            _row("000000", "Território Nacional", 1600, 900, 500),
        )
    )
    assert [(r.codigo, r.nivel) for r in parsed.resultados] == [
        ("010000", "distrito"),
        ("190000", "distrito"),
        ("210000", "regiao"),
        ("220000", "regiao"),
        ("000000", "pais"),
    ]
    assert {o.sigla for o in parsed.opcoes} == {"PS", "CDS"}
    assert parsed.resultados[0].mandatos == 7
    # Numbers stored by the spreadsheet lose nothing: 500000.0 is the code 500000.
    numeric = _old(_sheet(_row(500000.0, "Território Nacional", 1600, 900, 500)))
    assert numeric.resultados[0].codigo == "500000"
    with pytest.raises(ParseError, match="not the code of an aggregate row"):
        _old(_sheet(_row("PT", "Território Nacional", 1600, 900, 500)))
    with pytest.raises(ParseError, match="is not a district code"):
        _old(_sheet(_row("010100", "Aveiro", 500, 300, 150)))
    # Outside the district sheet "Madeira" is no aggregate, and a region code no concelho.
    with pytest.raises(ParseError, match="is not a concelho code"):
        _old(_sheet(_row("220000", "Madeira", 300, 200, 50)), "concelho")


def test_footers_give_the_update_date_or_nothing() -> None:
    data = _row("010000", "Aveiro", 500, 300, 150)
    site = _old(_sheet(data, ["", "www.dgai.mai.gov.pt"]))
    assert "atualizado" not in site.notas
    dated = _old(
        _sheet(data, ["", "Fonte: SGMAI, última atualização"], ["", "", "29 de outubro de 2025"])
    )
    assert dated.notas["atualizado"] == "29 de outubro de 2025"
    inline = _old(_sheet(data, ["", "SGMAI-AE, última atualização - 17 de outubro de 2021"]))
    assert inline.notas["atualizado"] == "17 de outubro de 2021"
    with pytest.raises(ParseError, match="row without a code"):
        _old(_sheet(data, ["", "Aveiro", 12.0]))


def _three_sheets(total_votes: int = 500) -> dict[str, list[list[object]]]:
    total = _row(500000.0, "Território Nacional", 500, 300, total_votes - 300)
    grouped = [*total[:8], "PS", 300.0, 60.0, 4.0, "GRUPO CIDADÃOS", float(total_votes - 300), 30.0]
    return {
        "CM_1976_DISTRITO_REG_AUT": _sheet(_row("010000", "Aveiro", 500, 300, 150), grouped),
        "CM_1976_CONCELHO": _sheet(_row("010100", "Águeda", 500, 300, 150), total),
        "CM_1976_FREGUESIA": _sheet(_row("010101", "Agadão", 500, 300, 150), total),
    }


def test_a_national_total_repeated_in_other_sheets_is_kept_once(
    tmp_path: Path, xlsx: Callable[..., Path]
) -> None:
    def read(sheets: dict[str, list[list[object]]], name: str) -> Parsed:
        return read_workbook(
            xlsx(tmp_path / name, sheets), ato_id="al-1976", data_ato=D1976, orgao="CM", origem=name
        )

    parsed = read(_three_sheets(), "same.xlsx")
    totals = [r for r in parsed.resultados if r.nivel == "pais"]
    assert [r.fonte_local for r in totals] == ["same.xlsx#CM_1976_DISTRITO_REG_AUT!6"]
    # The row kept is the one of the district sheet, with its own grouping of the lists.
    assert {o.sigla for o in parsed.opcoes if o.nivel == "pais"} == {"PS", "GRUPO CIDADÃOS"}
    assert len(parsed.resultados) == 4

    other = _three_sheets()
    other["CM_1976_CONCELHO"][-1][3] = 999.0
    with pytest.raises(ParseError, match=r"national totals .* differ \(inscritos\)"):
        read(other, "figures.xlsx")
    other = _three_sheets()
    other["CM_1976_FREGUESIA"][-1][9] = 299.0
    with pytest.raises(ParseError, match=r"differ \(votes for lists\)"):
        read(other, "votes.xlsx")


def _single_sheet() -> list[list[object]]:
    header = ["tipo", "código", "nome do território", "Mensagem", "inscritos", "mandatos"]
    header += ["votantes", "brancos", "nulos"]

    def row(tipo: str, code: str, name: str) -> list[object]:
        fixed: list[object] = [
            tipo,
            code,
            name,
            "Resultados Apurados",
            1000.0,
            7.0,
            500.0,
            50.0,
            0.0,
        ]
        return fixed + ["PS", 300.0, 60.0, 4.0, "CDS", 150.0, 30.0]

    return [
        [],
        ["", "", "", "ELEIÇÃO  PARA AS AUTARQUIAS LOCAIS »» 12-dezembro-1976"],
        ["", "", "", "Escrutínio provisório"],
        [*header, *OPTIONS],
        row("Território Nacional", "8100", "PORTUGAL"),
        row("Distrito/RA", "01", "Aveiro"),
        row("Distrito/RA", "40", "Açores"),
        row("Concelho", "0101", "Águeda"),
        row("Freguesia", "010103", "Aguada de Cima"),
        row("", "0101AB", "Uma união"),
        [],
        ["", "Fonte: SGMAI-AE-DSIE,  última atualização"],
        ["", "", "29 de outubro de 2025"],
    ]


def test_single_sheet_layout_names_the_level_of_each_row(
    tmp_path: Path, xlsx: Callable[..., Path]
) -> None:
    path = xlsx(tmp_path / "one.xlsx", {"resultados_eleicoes_AUT25_CM": _single_sheet()})
    parsed = read_workbook(path, ato_id="al-1976", data_ato=D1976, orgao="CM", origem="one.xlsx")
    assert [(r.codigo, r.nivel) for r in parsed.resultados] == [
        ("8100", "pais"),
        ("010000", "distrito"),
        ("40", "regiao"),
        ("010100", "concelho"),
        ("010103", "freguesia"),
        ("0101AB", "freguesia"),  # a row without a type, placed by its six-character code
    ]
    assert parsed.resultados[0].mensagem == "Resultados Apurados"
    assert parsed.notas["atualizado"] == "29 de outubro de 2025"

    rows = _single_sheet()
    rows[5][0] = "Círculo"
    with pytest.raises(ParseError, match="unknown row type 'círculo'"):
        _old(rows, "todos")
    rows = _single_sheet()
    rows[7][1] = "010100"
    with pytest.raises(ParseError, match="not a concelho code of 4 characters"):
        _old(rows, "todos")
    with pytest.raises(ParseError, match="do not agree"):
        _old(_single_sheet(), "concelho")
    with pytest.raises(ParseError, match="unexpected columns before"):
        _old(_sheet(header=["x", "código", "nome", "inscritos", "votantes", "brancos", "nulos"]))
