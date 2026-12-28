"""End-to-end tests of the layouts of other years, on small workbooks written here.

The 1976 workbooks use the island districts abolished that year and a national
total under a code of their own; the 2025 ones have a single sheet. Both acts
are built and validated from tables small enough to read in full.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import raw_data

from eleicoes_pt import catalogue
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import BuildError, build
from eleicoes_pt.validate import passou, validate

A1976, A2025 = "al-1976-12-12", "al-2025-10-12"
Rows = list[list[object]]

# Votes of the two lists in each freguesia; seven seats give four and three by d'Hondt.
VOTES = {"Amadora": (200, 120), "Barcarena": (110, 80), "Água de Pau": (310, 200)}


def figures(*places: str) -> list[object]:
    """Return the cells from "inscritos" on for the sum of some freguesias."""
    first = sum(VOTES[place][0] for place in places)
    second = sum(VOTES[place][1] for place in places)
    blank, void = 10 * len(places), 5 * len(places)
    voters = first + second + blank + void
    fixed: list[object] = [float(2 * voters), float(voters), float(blank), float(void), 7.0]
    return [*fixed, "PS", float(first), 4.0, "CDS", float(second), 3.0]


COLUMNS = ["inscritos", "votantes", "brancos", "nulos", "mandatos"]
COLUMNS += ["opção 1", "votos 1", "mandatos 1", "opção 2", "votos 2", "mandatos 2"]


def comparison() -> Rows:
    """An INE comparison sheet: the island is recoded and Amadora abolished after 1970."""
    return [
        ["1970-12-31", "", "", "1981-12-31", ""],
        ["Código", "Código técnico", "Designação", "Código", "Designação"],
        ["11", "x", "Lisboa", "11", "Lisboa"],
        ["1110", "x", "Oeiras", "1110", "Oeiras"],
        ["111001", "x", "Amadora", "", ""],
        ["111002", "x", "Barcarena", "111002", "Barcarena"],
        ["", "", "", "29", "Ilha de São Miguel"],
        ["2101", "x", "Lagoa", "2901", "Lagoa"],
        ["210101", "x", "Água de Pau", "290101", "Água de Pau"],
        ["", "", "", "21", "Ilha de Santa Maria"],
        ["", "", "", "2101", "Vila do Porto"],
        ["", "", "", "23", "Ilha Terceira"],
        ["1901", "x", "Angra do Heroísmo", "2301", "Angra do Heroísmo"],
    ]


def workbook_1976(orgao: str) -> dict[str, Rows]:
    title: Rows = [
        ["", "ELEIÇÃO PARA AS AUTARQUIAS LOCAIS <> 12-Dezembro-1976"],
        ["", "Escrutínio provisório"],
        ["", "Despacho n.º 12/76"],
    ]

    def sheet(label: str, *rows: list[object]) -> Rows:
        return [*title, ["código", label, *COLUMNS], *rows]

    everywhere = ("Amadora", "Barcarena", "Água de Pau")
    return {
        f"{orgao}_1976_DISTRITO_REG_AUT": sheet(
            "nome do distrito/região autónoma",
            ["110000", "Lisboa", *figures("Amadora", "Barcarena")],
            ["210000", "Ponta Delgada", *figures("Água de Pau")],
            ["230000", "Território Nacional", *figures(*everywhere)],
        ),
        f"{orgao}_1976_CONCELHO": sheet(
            "concelho",
            ["111000", "Oeiras", *figures("Amadora", "Barcarena")],
            ["210100", "Lagoa", *figures("Água de Pau")],
            # A concelho under 19 or 20 is what tells the workbook uses the codes of 1970.
            ["190100", "Angra do Heroísmo", *figures("Barcarena")],
        ),
        f"{orgao}_1976_FREGUESIA": sheet(
            "freguesia",
            *(
                ["1110" + f"{i:02d}", place, *figures(place)]
                for i, place in ((1, "Amadora"), (2, "Barcarena"))
            ),
            ["210101", "Água de Pau", *figures("Água de Pau")],
        ),
    }


def table(data: Path, ato_id: str, name: str) -> list[dict[str, object]]:
    return pq.read_table(data / "processed" / ato_id / f"{name}.parquet").to_pylist()


def expect(monkeypatch: pytest.MonkeyPatch, ato_id: str, concelhos: int, freguesias: int) -> None:
    monkeypatch.setitem(
        ATOS, ato_id, dataclasses.replace(ATOS[ato_id], concelhos=concelhos, freguesias=freguesias)
    )


def test_an_act_with_the_island_districts_of_1970(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    books = {
        f"sgmai/al/1976/resultados_{orgao}_1976.xlsx": workbook_1976(orgao)
        for orgao in ("CM", "AM", "AF")
    }
    books["ine/codigos_1960_2021.xlsx"] = {"Compara 1960-2021": comparison()}
    data = raw_data(tmp_path, books)
    expect(monkeypatch, A1976, 3, 3)
    only = [i for i in catalogue.CATALOGUE if i.role != catalogue.PRESIDENTES]
    monkeypatch.setattr(catalogue, "CATALOGUE", only)

    counts = build(A1976, data)
    assert counts["resultado_fonte"] == 3 * 9
    territories = {str(t["territorio_id"]): t for t in table(data, A1976, "territorio")}
    # Only what the sources report, with its ancestors: Vila do Porto is not of the act.
    assert sorted(territories) == [
        "110000",
        "111000",
        "111001",
        "111002",
        "230000",
        "230100",
        "290000",
        "290100",
        "290101",
        "PT",
        "PT-20",
        "SG210000",
    ]
    assert (territories["SG210000"]["sistema"], territories["SG210000"]["pai_id"]) == (
        "SGMAI",
        "PT",
    )
    assert (
        territories["111001"]["fonte_local"]
        == "ine/codigos_1960_2021.xlsx#Compara 1960-2021!5 (1970-12-31)"
    )
    ties = {
        (a["codigo_fonte"], a["nome_fonte"]): (a["territorio_id"], a["metodo"])
        for a in table(data, A1976, "territorio_alias")
        if a["orgao"] == "CM"
    }
    assert ties == {
        ("230000", "Território Nacional"): ("PT", "agregado"),
        ("110000", "Lisboa"): ("110000", "codigo"),
        ("210000", "Ponta Delgada"): ("SG210000", "fonte"),
        ("111000", "Oeiras"): ("111000", "codigo"),
        ("210100", "Lagoa"): ("290100", "codigo-1970"),
        ("190100", "Angra do Heroísmo"): ("230100", "codigo-1970"),
        ("111001", "Amadora"): ("111001", "outra-data"),
        ("111002", "Barcarena"): ("111002", "codigo"),
        ("210101", "Água de Pau"): ("290101", "codigo-1970"),
    }

    results = validate(A1976, data)
    found = {r.id: r for r in results}
    assert passou(results)
    assert found["so-provisorio"].linhas == [(3,)]
    assert found["sem-definitivo"].linhas == []
    assert found["soma-votos"].linhas == [] and found["soma-filhos"].linhas == []
    assert found["dhondt"].linhas == []
    outside = {(r[2], r[4], r[5]) for r in found["territorio-fora-da-referencia"].linhas}
    assert outside == {("210000", "SG210000", "fonte"), ("111001", "111001", "outra-data")}
    assert [r[1:3] for r in found["territorio-codigo-antigo"].linhas] == [(3, 3)] * 3

    expect(monkeypatch, A1976, 3, 4)
    with pytest.raises(BuildError, match="the sources cover 3 freguesias, the act expects 4"):
        build(A1976, data)


def workbook_2025(orgao: str) -> dict[str, Rows]:
    def row(tipo: str, code: str, name: str, *places: str) -> list[object]:
        return [tipo, code, name, "Resultados Apurados", *figures(*places)]

    national = row("Território Nacional", "8100", "PORTUGAL", "Amadora", "Barcarena")
    # The national row splits one coalition under two spellings and names one list not at all.
    national[9:15] = ["PS - PAN", 300.0, 4.0, "PS-PAN", 10.0, 0.0]
    national += ["", 200.0, 3.0]
    header = ["tipo", "código", "nome do território", "Mensagem", *COLUMNS]
    return {
        f"resultados_eleicoes_AUT25_{orgao}": [
            [],
            ["", "", "", "ELEIÇÃO  PARA AS AUTARQUIAS LOCAIS »» 12-outubro-2025"],
            ["", "", "", "Escrutínio provisório"],
            [*header, "opção 3", "votos 3", "mandatos 3"],
            national,
            row("Distrito/RA", "03", "Braga", "Amadora"),
            row("Distrito/RA", "40", "Açores", "Barcarena"),
            row("Concelho", "0302", "Barcelos", "Amadora"),
            row("Concelho", "4901", "Corvo", "Barcarena"),
            row("Freguesia", "0302FA", "Milhazes", "Amadora"),
            row("Freguesia", "490101", "Corvo", "Barcarena"),
            [],
            ["", "Fonte: SGMAI-AE-DSIE,  última atualização"],
            ["", "", "29 de outubro de 2025"],
        ]
    }


def revision() -> Rows:
    return [
        ["Código da Divisão Administrativa/Revisão 2025"],
        ["Distrito (DT)", "Município (MN)", "Freguesia (FR)", "Designação", "Abreviatura"],
        ["03", "", "", "Braga", "Braga"],
        ["03", "02", "", "Barcelos", "Barcelos"],
        ["03", "02", "FA", "União das freguesias de Milhazes", "Milhazes"],
        ["03", "02", "FB", "União das freguesias de Negreiros e Chavão", "Negreiros e Chavão"],
        ["49", "", "", "Ilha do Corvo", "Corvo"],
        ["49", "01", "", "Corvo", "Corvo"],
        ["49", "01", "01", "Corvo", "Corvo"],
    ]


def test_an_act_in_the_single_sheet_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    books = {
        f"sgmai/al/2025/resultados_{orgao}_2025.xlsx": workbook_2025(orgao)
        for orgao in ("CM", "AM", "AF")
    }
    books["ine/divisao_administrativa_2025.xlsx"] = {"CSE": revision()}
    data = raw_data(tmp_path, books)
    expect(monkeypatch, A2025, 2, 2)
    # The official map of 2025 has tests of its own; this act is built from SGMAI alone.
    provisional = tuple(item for item in catalogue.CATALOGUE if item.role != "cne-mapa")
    monkeypatch.setattr(catalogue, "CATALOGUE", provisional)

    build(A2025, data)
    territories = {str(t["territorio_id"]) for t in table(data, A2025, "territorio")}
    assert territories == {
        "PT",
        "PT-20",
        "030000",
        "030200",
        "0302FA",
        "490000",
        "490100",
        "490101",
    }
    sources = {str(f["fonte_id"]): f for f in table(data, A2025, "fonte")}
    assert str(sources["territorio/ine-2025"]["titulo"]).endswith("revisão de 2025")
    assert sources[f"{A2025}/sgmai-cm"]["atualizado"] == "29 de outubro de 2025"
    ties = {
        (a["codigo_fonte"], a["territorio_id"], a["metodo"])
        for a in table(data, A2025, "territorio_alias")
    }
    assert ("8100", "PT", "agregado") in ties and ("40", "PT-20", "agregado") in ties
    assert ("0302FA", "0302FA", "codigo") in ties

    results = validate(A2025, data)
    found = {r.id: r for r in results}
    assert passou(results)
    assert found["chaves-unicas"].linhas == []
    assert [r[1:3] for r in found["lista-sem-sigla"].linhas] == [
        ("AF", "PT"),
        ("AM", "PT"),
        ("CM", "PT"),
    ]
    assert found["siglas-equivalentes"].linhas[0][3:] == (["PS - PAN", "PS-PAN"], [300, 10])
    # Milhazes is printed without "União das freguesias de": same name, spelling aside.
    assert found["territorio-nome-diferente"].linhas == []


def test_a_territory_list_without_a_parser_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    books = {"ine/correspondencia_2013.xlsx": {"x": [["a"]]}}
    data = raw_data(tmp_path, books)
    monkeypatch.setitem(ATOS, A2025, dataclasses.replace(ATOS[A2025], territorio_ref="ine-2013"))
    with pytest.raises(BuildError, match="no parser for the territory list 'ine-2013'"):
        build(A2025, data)
    monkeypatch.setitem(ATOS, A2025, dataclasses.replace(ATOS[A2025], territorio_ref="ine-1900"))
    with pytest.raises(BuildError, match="no catalogue entry for the territory list"):
        build(A2025, data)
