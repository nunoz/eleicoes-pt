"""Tests for the reader of the CNE tables of results by constituency."""

from __future__ import annotations

import dataclasses
import zipfile
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import raw_data, write_manifest, write_xlsx
from test_sgmai_ar import comparison, sheet

from eleicoes_pt import cne_quadro_ar
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import build
from eleicoes_pt.cne_quadro_ar import parse_quadro, read_archive
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.validate import passou, validate

Row = list[object]
Rows = list[Row]
ATO = "ar-1991-10-06"
DIA = date(1991, 10, 6)
NOVO = date(2024, 3, 10)


def antigo() -> Rows:
    """Return a table in the layout used until 2015: one row per constituency."""
    return [
        [],
        ["", "Resultados das Eleições para a Assembleia da República de 6 de Outubro de 1991"],
        [],
        [
            *("", "Círculos Eleitorais", "", "Inscritos", "Votantes", ""),
            *("Votos Brancos", "", "Votos Nulos", "", "PS", "", ""),
            *("PDA", "", "", "", "", "Número total de mandatos"),
        ],
        [
            *("", "", "", "", "Número", "Percentagem", "Número", "Percentagem"),
            *("Número", "Percentagem", "Número", "Percentagem", "Md"),
            *("Número", "Percentagem", "Md", "Percentagem", "Md", ""),
        ],
        ["", 1.0, "Aveiro", "1 000", 600.0, 60.0, 10.0, 1.67, 20.0, 3.33]
        + [500.0, 83.33, 3.0, 70.0, 11.67, "-", "", "", 3.0],
        ["", 19.0, "Açores", 400.0, 200.0, 50.0, 5.0, 2.5, 5.0, 2.5]
        + [190.0, 95.0, 2.0, "-", "-", "-", "", "", 2.0],
        [],
        ["", 21.0, "Europa", 300.0, 100.0, 33.3, 1.0, 1.0, 2.0, 2.0]
        + ["97", 97.0, 1.0, "-", "-", 0.0, "", "", 1.0],
        ["", "Totais", "", 1700.0, 900.0, 52.9, 16.0, 1.8, 27.0, 3.0]
        + [787.0, 87.4, 6.0, 70.0, 7.8, "", "", "", 6.0],
        [],
        ["", "Md= Número de mandatos"],
        ["", "PS= Partido Socialista"],
        ["", "PDA-X= Outra lista"],
        ["", "Comissão Nacional de Eleições"],
    ]


def novo() -> Rows:
    """Return a table in the layout used from 2019: one column per constituency."""
    return [
        [],
        ["Círculo", "", 1.0, 20.0, 22.0, "Total"],
        ["", "", "Aveiro", "RA Madeira", "Fora da Europa", ""],
        ["Inscritos", "", 1000.0, 400.0, 300.0, 1700.0],
        ["Votantes", "Número", 600.0, 200.0, 100.0, 900.0],
        ["", "% / INSC", 60.0, 50.0, 33.3, 52.9],
        ["Abstenção", "% / INSC", 40.0, 50.0, 66.7, 47.1],
        ["Brancos", "Número", 10.0, 5.0, 1.0, 16.0],
        ["", "% / VTT", 1.67, 2.5, 1.0, 1.8],
        ["Nulos", "Número", 20.0, 5.0, 2.0, 27.0],
        ["", "% / VTT", 3.33, 2.5, 2.0, 3.0],
        ["Votos Val. Exp. (VVE)", "Número", 570.0, 190.0, 97.0, 857.0],
        ["", "% / VTT", 95.0, 95.0, 97.0, 95.2],
        ["PS", "Número", 500.0, 190.0, 97.0, 787.0],
        ["", "% / VVE*", 87.7, 100.0, 100.0, 91.8],
        ["", "md", 3.0, 2.0, 1.0, 6.0],
        ["X.Y", "Número", 70.0, "c.r.", "-", 70.0],
        ["", "% / VVE*", 12.3, "-", "-", 8.2],
        ["", "md", 0.0, "-", "-", 0.0],
        [],
        ["md - número de mandatos"],
        ["PS - Partido Socialista"],
        ["X.Y – Lista – Xis"],
        ["Observações:"],
        ["1. Uma observação sobre o círculo de Aveiro."],
        [],
        ["Comissão Nacional de Eleições, 22 de março de 2024. - O Presidente, Nome de Teste."],
    ]


def parse(rows: Rows, dia: date = DIA) -> Parsed:
    return parse_quadro(rows, ato_id=ATO, data_ato=dia, orgao="AR", origem="q.ods")


def lists(parsed: Parsed, codigo: str) -> dict[str, tuple[int | None, int | None]]:
    return {o.sigla: (o.votos, o.mandatos) for o in parsed.opcoes if o.codigo == codigo}


def test_one_row_per_constituency() -> None:
    parsed = parse(antigo())
    assert [(r.codigo, r.nivel, r.nome) for r in parsed.resultados] == [
        ("1", "distrito", "Aveiro"),
        ("19", "regiao", "Açores"),
        ("21", "continente", "Europa"),
        ("TOTAL", "total", "Totais"),
    ]
    aveiro = parsed.resultados[0]
    figures = (aveiro.inscritos, aveiro.votantes, aveiro.brancos, aveiro.nulos, aveiro.mandatos)
    # A count typed with a space between its thousands is the number it writes.
    assert figures == (1000, 600, 10, 20, 3)
    assert (aveiro.fonte_local, aveiro.mensagem) == ("q.ods!6", None)
    # A dash in the seats of a list with votes is zero seats.
    assert lists(parsed, "1") == {"PS": (500, 3), "PDA": (70, 0)}
    # A list with a dash for votes did not stand there, whatever its seats cell says.
    assert lists(parsed, "19") == {"PS": (190, 2)}
    assert lists(parsed, "21") == {"PS": (97, 1)}
    # An empty cell is a figure the table does not give.
    assert lists(parsed, "TOTAL") == {"PS": (787, 6), "PDA": (70, None)}
    assert {o.sigla: o.denominacao for o in parsed.opcoes} == {
        "PS": "Partido Socialista",
        "PDA": None,
    }
    assert parsed.notas == {
        "apuramento": "definitivo",
        "nota rodapé 1": "Md= Número de mandatos",
        "nota rodapé 2": "PDA-X= Outra lista",
    }


def test_blank_and_null_votes_given_together() -> None:
    rows = antigo()
    rows[3][6:10] = ["Brancos e Nulos", "", "", ""]
    rows[4][8:10] = ["", ""]
    for row in (rows[5], rows[6], rows[8], rows[9]):
        row[8:10] = ["", ""]
    parsed = parse(rows)
    assert {(r.brancos, r.nulos) for r in parsed.resultados} == {(None, None)}
    assert parsed.notas["nota brancos e nulos 19"] == (
        "Açores: 5 votos brancos e nulos, que o quadro não separa."
    )
    assert parsed.notas["nota brancos e nulos TOTAL"].startswith("Totais: 16 votos")


def test_a_remarks_column_is_the_message_of_the_row() -> None:
    rows = antigo()
    rows[3].append("Obs")
    rows[5].append("Ver nota")
    parsed = parse(rows)
    assert [r.mensagem for r in parsed.resultados] == ["Ver nota", None, None, None]


def test_one_column_per_constituency() -> None:
    parsed = parse(novo(), NOVO)
    assert [(r.codigo, r.nivel, r.nome, r.fonte_local) for r in parsed.resultados] == [
        ("1", "distrito", "Aveiro", "q.ods!C"),
        ("20", "regiao", "RA Madeira", "q.ods!D"),
        ("22", "continente", "Fora da Europa", "q.ods!E"),
        ("TOTAL", "total", "Total", "q.ods!F"),
    ]
    madeira = parsed.resultados[1]
    figures = (madeira.inscritos, madeira.votantes, madeira.brancos, madeira.nulos)
    assert figures == (400, 200, 5, 5)
    assert madeira.mandatos is None
    assert lists(parsed, "1") == {"PS": (500, 3), "X.Y": (70, 0)}
    assert lists(parsed, "20") == {"PS": (190, 2)}
    assert lists(parsed, "22") == {"PS": (97, 1)}
    assert lists(parsed, "TOTAL") == {"PS": (787, 6), "X.Y": (70, 0)}
    assert {o.sigla: o.denominacao for o in parsed.opcoes} == {
        "PS": "Partido Socialista",
        "X.Y": "Lista – Xis",
    }
    # The signature is not a note: it names the person who signed.
    assert parsed.notas == {
        "apuramento": "definitivo",
        "nota rodapé 1": "md - número de mandatos",
        "nota rodapé 2": "Observações:",
        "nota rodapé 3": "1. Uma observação sobre o círculo de Aveiro.",
        "nota c.r. X.Y 20": (
            "O quadro assinala «c.r.» (candidatura rejeitada) na lista X.Y, no círculo RA Madeira."
        ),
    }


def test_the_table_is_cut_from_its_first_column() -> None:
    parsed = parse([["", "", *row] for row in novo()], NOVO)
    assert [r.fonte_local for r in parsed.resultados] == [f"q.ods!{c}" for c in "EFGH"]


def _titled(title: str) -> Rows:
    rows = novo()
    rows[0] = [title]
    return rows


def _signed(signature: str | None) -> Rows:
    rows = novo()
    rows[-1] = [signature] if signature else []
    return rows


@pytest.mark.parametrize(
    ("rows", "dia"),
    [
        (antigo(), DIA),
        (_titled("Eleições para a Assembleia da República 2024 - Mapa de Resultados"), NOVO),
        (_signed("Comissão Nacional de Eleições, 10 de março de 2024."), NOVO),
    ],
)
def test_the_date_of_the_act_is_checked(rows: Rows, dia: date) -> None:
    assert parse(rows, dia).resultados


@pytest.mark.parametrize(
    ("rows", "dia", "message"),
    [
        (antigo(), date(1991, 10, 5), "not the one of 1991-10-05"),
        (_titled("Eleições para a Assembleia da República 2022"), NOVO, "not the one of"),
        (_signed("Comissão Nacional de Eleições, 9 de março de 2024."), NOVO, "not the one of"),
        (_signed("Comissão Nacional de Eleições, 9 de junho de 2024."), NOVO, "not the one of"),
        (_signed(None), NOVO, "neither the title nor the signature gives a date"),
        (_signed("Comissão Nacional de Eleições, 22 de marco de 2024."), NOVO, "gives a date"),
    ],
)
def test_a_table_of_another_act_is_refused(rows: Rows, dia: date, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse(rows, dia)


def _changed(rows: Rows, row: int, column: int, value: object) -> Rows:
    rows[row][column] = value
    return rows


def _without(rows: Rows, row: int) -> Rows:
    del rows[row]
    return rows


def _with(rows: Rows, at: int, row: list[object]) -> Rows:
    rows.insert(at, row)
    return rows


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (_changed(antigo(), 3, 1, "Distritos"), "no header row"),
        (_without(antigo(), 9), "no row of totals"),
        (_changed(antigo(), 5, 1, ""), "expected a constituency or the totals"),
        (_changed(antigo(), 6, 2, ""), "expected a constituency or the totals"),
        (_changed(antigo(), 6, 15, 1.0), "seats for a list without votes"),
        (_changed(antigo(), 6, 17, 1.0), "cannot tell the columns of 'PDA'"),
        (_changed(antigo(), 4, 16, "Outra"), "unexpected columns under 'PDA'"),
        (_changed(antigo(), 4, 14, "Número"), "cannot tell the columns of 'PDA'"),
        (_changed(antigo(), 4, 12, ""), "unexpected columns under 'PS'"),
        (_changed(antigo(), 3, 18, "XX"), "the list 'XX' has no seats column"),
        (_changed(antigo(), 3, 13, "PS"), "a list is in the table twice"),
        (_changed(antigo(), 5, 10, 500.5), "not a whole number"),
        (_changed(antigo(), 5, 3, "-"), "no electors or no voters"),
        (_changed(novo(), 1, 2, ""), "expected a constituency"),
        (_changed(novo(), 2, 3, ""), "expected a constituency"),
        (_changed(novo(), 1, 4, "Total"), "'Total' is not a count"),
        (_changed(novo(), 1, 5, ""), "expected the totals once"),
        (_changed(novo(), 15, 1, "eleitos"), "unexpected row 'PS' 'eleitos'"),
        (_changed(novo(), 16, 0, "PS"), "the row 'PS' 'número' is repeated"),
        (_without(novo(), 18), "lists without votes or without seats"),
        (_changed(novo(), 18, 3, 1.0), "seats for a list without votes"),
        (_with(novo(), 4, ["Inscritos", "", 1.0, 1.0, 1.0, 3.0]), "'Inscritos' '' is repeated"),
        (_without(novo(), 4), "no electors or no voters"),
    ],
)
def test_other_unexpected_layouts_fail(rows: Rows, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse(rows, NOVO if rows[1][:1] == ["Círculo"] else DIA)


Xlsx = Callable[[Path, Mapping[str, Sequence[Sequence[object]]]], Path]


def _archive(tmp_path: Path, xlsx: Xlsx, sheets: Mapping[str, Rows], extra: int = 0) -> Path:
    book = xlsx(tmp_path / "quadro.xlsx", sheets)
    path = tmp_path / "quadro.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.write(book, "1991_ar_quadro_resultados.xlsx")
        archive.writestr("leia-me.txt", "texto")
        for number in range(extra):
            archive.writestr(f"extra{number}.txt", "texto")
    return path


def _read(path: Path, tmp_path: Path) -> Parsed:
    workdir = tmp_path / "work"
    workdir.mkdir(exist_ok=True)
    return read_archive(
        path, ato_id=ATO, data_ato=DIA, orgao="AR", origem="cne/q.zip", workdir=workdir
    )


def test_read_archive_parses_the_table(tmp_path: Path, xlsx: Xlsx) -> None:
    parsed = _read(_archive(tmp_path, xlsx, {"Folha1": antigo(), "Folha2": [[]]}), tmp_path)
    assert len(parsed.resultados) == 4
    assert parsed.resultados[0].fonte_local == "cne/q.zip:1991_ar_quadro_resultados.xlsx!6"


def test_read_archive_refuses_unexpected_archives(
    tmp_path: Path, xlsx: Xlsx, monkeypatch: pytest.MonkeyPatch
) -> None:
    not_zip = tmp_path / "texto.zip"
    not_zip.write_text("texto")
    with pytest.raises(ParseError, match="not a readable ZIP archive"):
        _read(not_zip, tmp_path)
    empty = tmp_path / "vazio.zip"
    with zipfile.ZipFile(empty, "w") as archive:
        archive.writestr("leia-me.txt", "texto")
    with pytest.raises(ParseError, match="no spreadsheet in the archive"):
        _read(empty, tmp_path)
    broken = tmp_path / "partido.zip"
    with zipfile.ZipFile(broken, "w") as archive:
        archive.writestr("quadro.ods", "texto")
    with pytest.raises(ParseError, match="cannot open the table"):
        _read(broken, tmp_path)
    with pytest.raises(ParseError, match="members, more than expected"):
        _read(_archive(tmp_path, xlsx, {"Folha1": antigo()}, extra=6), tmp_path)
    with pytest.raises(ParseError, match="2 sheets with content, expected one"):
        _read(_archive(tmp_path, xlsx, {"Folha1": antigo(), "Folha2": antigo()}), tmp_path)
    good = _archive(tmp_path, xlsx, {"Folha1": antigo()})
    monkeypatch.setattr(cne_quadro_ar, "MAX_MEMBER_BYTES", 100)
    with pytest.raises(ParseError, match="is larger than 100 bytes"):
        _read(good, tmp_path)


A1976 = "ar-1976-04-25"
SGMAI = "sgmai/ar/1976/ar-1976-04-25_sgmai.xls"
INE = "ine/codigos_1960_2021.xlsx"
QUADRO = "cne/ar/1976/quadro_resultados.zip"


def quadro_1976() -> Rows:
    """A table for the act of ``test_sgmai_ar.sheet``: a district, an old district, Europe."""

    def line(number: float, name: str, votes: tuple[int, int], seats: Sequence[object]) -> Row:
        voters = sum(votes) + 15
        cells: Row = ["", number, name, float(2 * voters), float(voters), 50.0, 10.0, 1.0]
        return [*cells, 5.0, 0.5, float(votes[0]), 60.0, seats[0], float(votes[1]), 40.0, seats[1]]

    return [
        [],
        ["", "Resultados das eleições para a Assembleia da República - 25 de Abril de 1976"],
        [],
        [
            *("", "Círculos Eleitorais", "", "Inscritos", "Votantes", "", "Votos Brancos", ""),
            *("Votos Nulos", "", "PS", "", "", "PPD", "", ""),
        ],
        [
            *("", "", "", "", "Número", "Percentagem", "Número", "Percentagem"),
            *("Número", "Percentagem", "Número", "Percentagem", "Md"),
            *("Número", "Percentagem", "Md"),
        ],
        line(11.0, "Lisboa", (510, 290), (3.0, 1.0)),
        line(19.0, "Angra do Heroísmo", (100, 50), (1.0, "-")),
        line(23.0, "Europa", (30, 20), (1.0, "-")),
        ["", "Totais", "", 2090.0, 1045.0, 50.0, 30.0, 1.0, 15.0, 0.5]
        + [640.0, 60.0, 5.0, 360.0, 40.0, 1.0],
        [],
        ["", "PS= Partido Socialista"],
        ["", "Comissão Nacional de Eleições"],
    ]


def _act(root: Path, quadro: Rows, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = raw_data(root, {SGMAI: {"Ar76": sheet()}, INE: {"Compara": comparison()}})
    book = write_xlsx(root / "quadro.xlsx", {"Folha1": quadro})
    target = data / "raw" / QUADRO
    target.parent.mkdir(parents=True)
    with zipfile.ZipFile(target, "w") as archive:
        archive.write(book, "1976_ar_quadro_resultados.xlsx")
    write_manifest(data, {name: data / "raw" / name for name in (SGMAI, INE, QUADRO)})
    monkeypatch.setitem(ATOS, A1976, dataclasses.replace(ATOS[A1976], concelhos=3, freguesias=3))
    build(A1976, data)
    return data


def _table(data: Path, name: str) -> list[dict[str, object]]:
    return pq.read_table(data / "processed" / A1976 / f"{name}.parquet").to_pylist()


def test_an_act_gets_the_definitive_count_of_its_constituencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _act(tmp_path, quadro_1976(), monkeypatch)
    fonte_id = f"{A1976}/cne-quadro"
    source = next(f for f in _table(data, "fonte") if f["fonte_id"] == fonte_id)
    assert (
        source["titulo"] == "Quadro de resultados por círculo eleitoral — Assembleia da República"
    )
    assert (source["entidade"], source["tipo"], source["apuramento"]) == (
        "CNE",
        "oficial",
        "definitivo",
    )
    ties = {
        a["codigo_fonte"]: (a["territorio_id"], a["metodo"])
        for a in _table(data, "territorio_alias")
        if a["fonte_id"] == fonte_id
    }
    assert ties == {
        "11": ("110000", "nome"),  # by its name: the number is not a territory code
        "19": ("CN19", "fonte"),  # a district of 1976 that no later list has
        "23": ("CN-E23", "fonte"),  # no other source of the act reports Europe
        "TOTAL": ("TOTAL", "agregado"),
    }
    territories = {t["territorio_id"]: t for t in _table(data, "territorio")}
    assert (territories["CN-E23"]["nivel"], territories["CN-E23"]["pai_id"]) == (
        "continente",
        "EST",
    )
    chosen = {(r["nivel"], r["territorio_id"]): r for r in _table(data, "resultado")}
    lisboa = chosen["distrito", "110000"]
    assert (lisboa["fonte_id"], lisboa["apuramento"], lisboa["votantes"]) == (
        fonte_id,
        "definitivo",
        815,
    )
    # The levels the table does not have keep the provisional count.
    assert chosen["regiao", "PT-20"]["apuramento"] == "provisorio"
    assert chosen["concelho", "111000"]["apuramento"] == "provisorio"
    options = {
        (o["territorio_id"], o["sigla"]): (o["votos"], o["mandatos"], o["denominacao"])
        for o in _table(data, "resultado_opcao")
        if o["fonte_id"] == fonte_id
    }
    assert options["110000", "PS"] == (510, 3, "Partido Socialista")
    assert options["CN19", "PPD"] == (50, 0, None)
    assert options["TOTAL", "PPD"] == (360, 1, None)

    results = validate(A1976, data)
    found = {r.id: r for r in results}
    assert passou(results)
    # Only the levels a definitive source covers are expected to have its count.
    assert found["sem-definitivo"].linhas == []
    assert found["so-provisorio"].linhas == []
    assert found["dhondt"].linhas == []
    assert found["soma-circulos"].linhas == []
    assert found["soma-circulos-listas"].linhas == []
    # Lisboa has the same turnout in both counts and other votes for its lists.
    assert found["provisorio-definitivo"].linhas == []
    assert [r[1:5] for r in found["provisorio-definitivo-listas"].linhas] == [
        ("110000", "PPD", 300, 290),
        ("110000", "PS", 500, 510),
    ]
    outside = {r[4] for r in found["territorio-fora-da-referencia"].linhas}
    assert "CN19" in outside


def test_totals_that_differ_from_the_constituencies_are_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    quadro = quadro_1976()
    quadro[8][4] = 1046.0  # voters
    quadro[8][10] = 641.0  # votes of PS
    quadro[8][15] = 2.0  # seats of PPD
    data = _act(tmp_path, quadro, monkeypatch)
    found = {r.id: r for r in validate(A1976, data)}
    assert [r[4:6] for r in found["soma-circulos"].linhas] == [(1046, 1045)]
    assert [r[2:] for r in found["soma-circulos-listas"].linhas] == [
        ("PPD", 360, 360, 2, 1),
        ("PS", 641, 640, 5, 5),
    ]
