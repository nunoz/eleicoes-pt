"""Tests of the reader of the lists of candidates on the SGMAI results sites."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import write_manifest, write_xlsx
from test_sgmai_largo import acores, comparison

from eleicoes_pt import catalogue
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import NOTA_SITIO, BuildError, build
from eleicoes_pt.model import Candidato, Parsed, ParseError
from eleicoes_pt.sgmai_candidatos import (
    NOTA_PRESIDENTES,
    NOTA_SEM_DATA,
    NOTA_SEM_ELEITOS,
    Ficheiro,
    nivel_da_chave,
    parse,
)
from eleicoes_pt.validate import passou, validate

pytestmark = pytest.mark.candidatos

DIA = date(2024, 2, 4)
Json = dict[str, object]


def lista(sigla: str, efetivos: Sequence[str], suplentes: Sequence[str] = (), **more: int) -> Json:
    return {
        "party": sigla,
        "effectiveCandidates": list(efetivos),
        "alternateCandidates": list(suplentes) or None,
        "mandates": more.get("mandatos", 0),
        "presidents": more.get("presidentes", 0),
        "url": None,
    }


def territorio(chave: str, nome: str, *listas: Json, acima: str | None = "Açores") -> Json:
    return {
        "territoryKey": chave,
        "territoryName": nome,
        "parentTerritoryName": acima,
        "candidates": list(listas),
    }


def pagina(*territorios: Json, page: int = 1, pages: int = 1) -> Json:
    return {"electionCandidates": list(territorios), "page": page, "numberOfPages": pages}


def ficheiro(doc: object, parte: str = "lista", pedido: str = "p", n: int = 1) -> Ficheiro:
    return Ficheiro(f"s/{pedido}-{parte}-{n}.json", parte, pedido, json.dumps(doc).encode())


def configuracao(day: str = "2024-02-04") -> Ficheiro:
    return ficheiro({"configurations": {"electionDate": day}}, "configuracao", "configuracao")


def listas() -> Json:
    return pagina(
        territorio(
            "LOCAL-490000",
            "Corvo",
            lista("A", ["PESSOA  UM", "PESSOA DOIS", "PESSOA TRES"], ["PESSOA QUATRO"], mandatos=2),
            lista("B", ["PESSOA CINCO"], mandatos=0),
        ),
        territorio(
            "LOCAL-510000", "Compensação", lista("A", ["PESSOA UM"], mandatos=1), acima=None
        ),
    )


def eleitos() -> Json:
    return pagina(
        territorio("LOCAL-490000", "Corvo", lista("A", ["PESSOA UM", "PESSOA DOIS"], mandatos=2)),
        territorio(
            "LOCAL-510000", "Compensação", lista("A", ["PESSOA UM"], mandatos=1), acima=None
        ),
    )


def ler(*ficheiros: Ficheiro, orgao: str = "ALRAA") -> Parsed:
    return parse(ficheiros, ato_id="alraa-2024-02-04", data_ato=DIA, orgao=orgao)


def test_names_keep_their_order_and_say_who_was_elected() -> None:
    parsed = ler(configuracao(), ficheiro(listas()), ficheiro(eleitos(), "eleitos"))
    rows = {(c.codigo, c.sigla, c.tipo, c.ordem): c for c in parsed.candidatos}
    assert len(rows) == len(parsed.candidatos) == 6
    first = rows["490000", "A", "efetivo", 1]
    assert first == Candidato(
        "alraa-2024-02-04",
        "ALRAA",
        "490000",
        "ilha",
        "Corvo",
        "Açores",
        "A",
        "efetivo",
        1,
        "PESSOA UM",  # runs of blanks are collapsed, nothing else changes
        True,
        "s/p-lista-1.json#LOCAL-490000/A/E1",
    )
    assert [rows["490000", "A", "efetivo", n].eleito for n in (1, 2, 3)] == [True, True, False]
    assert rows["490000", "A", "suplente", 1].eleito is False
    assert rows["490000", "B", "efetivo", 1].eleito is False
    compensation = rows["510000", "A", "efetivo", 1]
    assert (compensation.nivel, compensation.pai, compensation.eleito) == ("circulo", None, True)
    assert parsed.notas == {}


def test_the_notice_that_a_list_withdrew_is_not_a_candidate() -> None:
    notice = "Desistência da totalidade dos candidatos da lista - Pº 1/00"

    def com(*efetivos: str) -> Json:
        return pagina(
            territorio(
                "LOCAL-490000",
                "Corvo",
                lista("A", ["PESSOA UM"], mandatos=1),
                lista("B", efetivos),
            )
        )

    elected = pagina(territorio("LOCAL-490000", "Corvo", lista("A", ["PESSOA UM"], mandatos=1)))
    parsed = ler(configuracao(), ficheiro(com(notice)), ficheiro(elected, "eleitos"))
    assert [(c.sigla, c.eleito) for c in parsed.candidatos] == [("A", True)]
    assert parsed.notas == {"nota lista B 490000": notice}
    # Beside other names it is not known what the notice is about.
    with pytest.raises(ParseError, match="notice of withdrawal among the names") as caught:
        ler(configuracao(), ficheiro(com("PESSOA DOIS", notice)))
    assert "PESSOA" not in str(caught.value)


def test_elected_names_out_of_order_are_found_by_name() -> None:
    elected = pagina(
        territorio("LOCAL-490000", "Corvo", lista("A", ["PESSOA TRES", "PESSOA UM"], mandatos=2)),
        territorio(
            "LOCAL-510000", "Compensação", lista("A", ["PESSOA UM"], mandatos=1), acima=None
        ),
    )
    parsed = ler(ficheiro(listas()), ficheiro(elected, "eleitos"))
    marks = [c.eleito for c in parsed.candidatos if (c.codigo, c.sigla) == ("490000", "A")]
    assert marks == [True, False, True, False]
    assert parsed.notas == {"nota data": NOTA_SEM_DATA}


def test_a_territory_whose_elected_are_not_all_named_is_left_unsaid() -> None:
    elected = pagina(
        territorio("LOCAL-490000", "Corvo", lista("A", ["PESSOA UM"], mandatos=1)),
        territorio(
            "LOCAL-510000", "Compensação", lista("A", ["PESSOA UM"], mandatos=1), acima=None
        ),
    )
    parsed = ler(configuracao(), ficheiro(listas()), ficheiro(elected, "eleitos"))
    said = {c.codigo: c.eleito for c in parsed.candidatos}
    assert said == {"490000": None, "510000": True}
    assert list(parsed.notas) == ["nota eleitos 490000"]
    assert "dá 2 mandatos às listas e nomeia 1 eleitos" in parsed.notas["nota eleitos 490000"]


def test_seats_missing_from_the_lists_are_taken_from_the_elected() -> None:
    doc = listas()
    for place in doc["electionCandidates"]:  # type: ignore[union-attr]
        for entry in place["candidates"]:
            entry["mandates"] = 0
    parsed = ler(configuracao(), ficheiro(doc), ficheiro(eleitos(), "eleitos"))
    assert sum(c.eleito is True for c in parsed.candidatos) == 3
    assert parsed.notas == {}
    # Without seats anywhere, and without names, nothing is said.
    parsed = ler(configuracao(), ficheiro(doc), ficheiro(pagina(page=0, pages=0), "eleitos"))
    assert {c.eleito for c in parsed.candidatos} == {None}
    assert sorted(parsed.notas) == ["nota eleitos 490000", "nota eleitos 510000"]


def test_without_a_list_of_elected_only_a_president_is_said() -> None:
    parsed = ler(configuracao(), ficheiro(listas()))
    assert {c.eleito for c in parsed.candidatos} == {None}
    assert parsed.notas == {"nota eleitos": NOTA_SEM_ELEITOS}

    heads = pagina(
        territorio(
            "LOCAL-490100",
            "Corvo",
            lista("A", ["PESSOA UM"], mandatos=3, presidentes=1),
            lista("B", ["PESSOA DOIS"], mandatos=2),
        )
    )
    parsed = ler(configuracao(), ficheiro(heads), orgao="CM")
    assert [(c.nivel, c.sigla, c.eleito) for c in parsed.candidatos] == [
        ("concelho", "A", True),
        ("concelho", "B", None),
    ]
    assert parsed.notas == {"nota eleitos": NOTA_PRESIDENTES}


def nova(page: int = 1, pages: int = 1, estado: str = "President", tipo: str = "Efetivo") -> Json:
    def option(sigla: str, state: str) -> Json:
        person = {"position": 1, "name": f"PESSOA {sigla}", "type": tipo, "state": state}
        return {"votingOption": {"id": 9, "name": sigla}, "candidates": [person]}

    concelho = {
        "id": 3 + page,
        "description": f"Concelho {page}",
        "territoryType": 6,
        "votingOptions": [option("A", estado), option("B", "NA")],
    }
    district = {"id": 2, "description": "Aveiro", "territoryType": 5, "territories": [concelho]}
    return {"data": {"territories": [district], "page": page, "numberOfPages": pages}}


def test_the_layout_of_2025_gives_a_position_a_type_and_a_state() -> None:
    parsed = ler(ficheiro(nova(1, 2), n=1), ficheiro(nova(2, 2), n=2), orgao="CM")
    assert [
        (c.codigo, c.territorio, c.pai, c.sigla, c.tipo, c.ordem, c.eleito, c.fonte_local)
        for c in parsed.candidatos
    ] == [
        ("4", "Concelho 1", "Aveiro", "A", "efetivo", 1, True, "s/p-lista-1.json#4/A/E1"),
        ("4", "Concelho 1", "Aveiro", "B", "efetivo", 1, None, "s/p-lista-1.json#4/B/E1"),
        ("5", "Concelho 2", "Aveiro", "A", "efetivo", 1, True, "s/p-lista-2.json#5/A/E1"),
        ("5", "Concelho 2", "Aveiro", "B", "efetivo", 1, None, "s/p-lista-2.json#5/B/E1"),
    ]
    assert parsed.notas == {"nota eleitos": NOTA_PRESIDENTES, "nota data": NOTA_SEM_DATA}


def test_the_date_of_the_site_is_checked() -> None:
    assert "nota data" not in ler(configuracao(), ficheiro(listas())).notas
    near = ler(configuracao("2024-02-02"), ficheiro(listas())).notas["nota data"]
    assert near == "A configuração do sítio dá a data 2024-02-02; o ato é de 2024-02-04."
    for day in ("2024-05-26", "2023-02-04", "", "04/02/2024"):
        with pytest.raises(ParseError, match="the site is of .*, not of 2024-02-04"):
            ler(configuracao(day), ficheiro(listas()))
    with pytest.raises(ParseError, match="the site is of None"):
        ler(ficheiro({"configurations": {}}, "configuracao"), ficheiro(listas()))
    with pytest.raises(ParseError, match="a second settings file"):
        ler(configuracao(), configuracao(), ficheiro(listas()))


@pytest.mark.parametrize(
    ("chave", "expected"),
    [
        ("GLOBAL-990000", ("total", "990000")),
        ("FOREIGN-800000", ("continente", "800000")),
        ("LOCAL-300000", ("regiao", "300000")),
        ("LOCAL-400000", ("regiao", "400000")),
        ("LOCAL-010000", ("distrito", "010000")),
        ("LOCAL-180000", ("distrito", "180000")),
        ("LOCAL-490000", ("ilha", "490000")),
        ("LOCAL-510000", ("circulo", "510000")),
        ("LOCAL-010100", ("concelho", "010100")),
        ("LOCAL-310100", ("concelho", "310100")),
    ],
)
def test_a_territory_key_says_its_level(chave: str, expected: tuple[str, str]) -> None:
    assert nivel_da_chave(chave, "f") == expected


@pytest.mark.parametrize("chave", ["LOCAL-500000", "LOCAL-190000", "LOCAL-010101", "X-1", None])
def test_an_unknown_territory_key_fails(chave: object) -> None:
    with pytest.raises(ParseError, match="territory key|no level is known"):
        nivel_da_chave(chave, "f")


def _with(change: dict[str, object]) -> Json:
    doc = listas()
    place = doc["electionCandidates"][0]  # type: ignore[index]
    place["candidates"][0].update(change)
    return doc


PAGINAS = [ficheiro(pagina(page=1, pages=2), n=1), ficheiro(pagina(page=1, pages=2), n=2)]


@pytest.mark.parametrize(
    ("ficheiros", "message"),
    [
        ([], "no file with the lists"),
        ([configuracao()], "no file with the lists"),
        ([ficheiro(listas(), "outra")], "not a known part of the source"),
        ([Ficheiro("s/x.json", "lista", "p", b"{")], "not a JSON document"),
        ([Ficheiro("s/x.json", "lista", "p", b"\xff")], "not a JSON document"),
        ([ficheiro([])], "expected an object"),
        ([ficheiro({"electionCandidates": 3, "page": 1, "numberOfPages": 1})], "expected a list"),
        ([ficheiro({"electionCandidates": [], "page": "1", "numberOfPages": 1})], "not a count"),
        ([ficheiro({"electionCandidates": [], "page": True, "numberOfPages": 1})], "not a count"),
        ([ficheiro(pagina(page=0, pages=0))], "the lists have no names"),
        ([ficheiro(_with({"party": " "}))], "expected a text"),
        ([ficheiro(_with({"effectiveCandidates": ["PESSOA UM", ""]}))], "expected a text"),
        ([ficheiro(_with({"effectiveCandidates": ["PESSOA UM", 7]}))], "expected a text"),
        ([ficheiro(_with({"mandates": -1}))], "not a count"),
        ([ficheiro(_with({"party": "B"}))], "the list comes twice"),
        ([ficheiro(listas(), n=1), ficheiro(listas(), n=2)], "the list comes twice"),
        ([ficheiro(pagina(territorio("LOCAL-500000", "País")))], "no level is known"),
        ([ficheiro(pagina(territorio("LOCAL-490000", "")))], "expected a text"),
        (PAGINAS, "has the pages \\[1, 1\\] of \\[2\\]"),
        ([ficheiro(pagina(territorio("LOCAL-490000", "Corvo"), pages=2))], "has the pages"),
        (
            [
                ficheiro(listas()),
                ficheiro(
                    pagina(territorio("LOCAL-490000", "Corvo", lista("C", ["X Y"]))), "eleitos"
                ),
            ],
            "elected on a list that has no names",
        ),
        (
            [
                ficheiro(listas()),
                ficheiro(
                    pagina(territorio("LOCAL-490000", "Corvo", lista("A", ["PESSOA NOVE"]))),
                    "eleitos",
                ),
            ],
            "cannot tell which efetivo name of the list the elected name 1 is",
        ),
        (
            [ficheiro(_with({"presidents": 1}))],
            "cannot tell which name is the president",
        ),
        ([ficheiro(nova()), ficheiro(eleitos(), "eleitos")], "no separate list of elected"),
        ([ficheiro(nova(estado="Vereador"))], "a name has an unexpected type or state"),
        ([ficheiro(nova(tipo="Outro"))], "a name has an unexpected type or state"),
        ([ficheiro(nova(1, 2))], "has the pages \\[1\\] of \\[2\\]"),
        ([ficheiro(nova(), n=1), ficheiro(nova(), n=2)], "has the pages \\[1, 1\\] of \\[1\\]"),
        (
            [
                ficheiro(
                    {
                        "data": {
                            "territories": [
                                {
                                    "description": "Aveiro",
                                    "territories": [{"description": "X", "id": "3"}],
                                }
                            ],
                            "page": 1,
                            "numberOfPages": 1,
                        }
                    }
                )
            ],
            "not a count",
        ),
    ],
)
def test_unexpected_files_fail(ficheiros: list[Ficheiro], message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler(*ficheiros)


def test_a_position_that_comes_twice_fails() -> None:
    doc = nova()
    option = doc["data"]["territories"][0]["territories"][0]["votingOptions"][0]  # type: ignore[index]
    option["candidates"].append(dict(option["candidates"][0], name="PESSOA OUTRA", state="NA"))
    with pytest.raises(ParseError, match="positions that come twice"):
        ler(ficheiro(doc), orgao="CM")
    doc = nova()
    option = doc["data"]["territories"][0]["territories"][0]["votingOptions"][0]  # type: ignore[index]
    option["candidates"][0]["position"] = 0
    with pytest.raises(ParseError, match="0 is not a position"):
        ler(ficheiro(doc), orgao="CM")


# ------------------------------------------------------------------ the build

ACORES = "alraa-2024-02-04"
SITIO = "sgmai/candidatos/regionais2024"


def _act(root: Path, documents: dict[str, object], monkeypatch: pytest.MonkeyPatch) -> Path:
    """Lay out the act of the Azores with its workbook and the files of its site."""
    monkeypatch.setitem(ATOS, ACORES, dataclasses.replace(ATOS[ACORES], concelhos=1, freguesias=1))
    written: dict[str, Path] = {}
    books = {
        "sgmai/alraa/2024/alraa-2024-02-04_sgmai.xlsx": acores(),
        "ine/codigos_1960_2021.xlsx": {"Compara": comparison("2021-12-31")},
    }
    for relative, sheets in books.items():
        (root / "raw" / relative).parent.mkdir(parents=True, exist_ok=True)
        written[relative] = write_xlsx(root / "raw" / relative, sheets)
    for name, document in documents.items():
        path = root / "raw" / SITIO / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")
        written[f"{SITIO}/{name}"] = path
    write_manifest(root, written)
    return root


def documentos() -> dict[str, object]:
    return {
        "configuracao.json": {"configurations": {"electionDate": "2024-02-04"}},
        "local-400000-lista-1.json": listas(),
        "local-400000-eleitos-1.json": eleitos(),
    }


def _table(data: Path, name: str) -> list[dict[str, object]]:
    return pq.read_table(data / "processed" / ACORES / f"{name}.parquet").to_pylist()


def test_the_catalogue_names_every_file_of_a_site() -> None:
    parts = [i for i in catalogue.files_for(ACORES) if i.role == catalogue.CANDIDATOS]
    assert [(i.path, i.parte) for i in parts] == [
        (f"{SITIO}/configuracao.json", "configuracao"),
        (f"{SITIO}/local-400000-lista-1.json", "lista"),
        (f"{SITIO}/local-400000-eleitos-1.json", "eleitos"),
    ]
    assert parts[1].url == (
        "https://www.eleicoes.mai.gov.pt/regionais2024/assets/static/candidates/"
        "parties-candidates-RA-LOCAL-400000-1-false.json"
    )
    urls = {i.group: i.url for i in catalogue.CATALOGUE if i.role == catalogue.CANDIDATOS}
    assert urls["ar-2015-10-04"].endswith(
        "/legislativas2015/static-data/candidates/"
        "PARTIES-CANDIDATES-AR-FOREIGN-900000-PAGE-1-ELECTED-FALSE.json"
    )
    assert urls["pe-2019-05-26"].endswith("PARTIES-CANDIDATES-EUR-PAGE-1-ELECTED-TRUE.json")
    assert urls["al-2025-10-12"].endswith("candidatesElected=false-page=2.json")
    assert all(i.max_bytes == 2_000_000 for i in catalogue.CATALOGUE if i.parte)


def test_an_act_gets_the_names_on_its_lists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _act(tmp_path, documentos(), monkeypatch)
    build(ACORES, data)
    fonte_id = f"{ACORES}/sgmai-candidatos"
    source = next(f for f in _table(data, "fonte") if f["fonte_id"] == fonte_id)
    assert source["titulo"] == "Listas de candidatos — sítio de resultados do SGMAI"
    # A source made of several files gives its site and its folder; each file is listed.
    assert (source["url"], source["ficheiro"], source["sha256"]) == (
        "https://www.eleicoes.mai.gov.pt/regionais2024/",
        f"{SITIO}/",
        None,
    )
    notes = {
        n["marcador"]: n["texto"] for n in _table(data, "fonte_nota") if n["fonte_id"] == fonte_id
    }
    assert (source["apuramento"], notes["apuramento"]) == ("provisorio", NOTA_SITIO)
    files = [f for f in _table(data, "fonte_ficheiro") if f["fonte_id"] == fonte_id]
    assert [f["ficheiro"].rpartition("/")[2] for f in files] == sorted(documentos())  # type: ignore[union-attr]
    assert source["bytes"] == sum(f["bytes"] for f in files)  # type: ignore[misc]
    assert all(len(str(f["sha256"])) == 64 for f in _table(data, "fonte_ficheiro"))

    ties = {
        a["codigo_fonte"]: (a["territorio_id"], a["metodo"], a["nome_confere"])
        for a in _table(data, "territorio_alias")
        if a["fonte_id"] == fonte_id
    }
    assert ties == {
        "490000": ("490000", "codigo", False),  # "Corvo" in the site, "Ilha do Corvo" in the list
        # The constituency the workbook of the same body defines under the same code.
        "510000": ("SG-C510000", "codigo", False),
    }
    rows = {str(r["candidatura_id"]): r for r in _table(data, "candidatura")}
    assert sorted(rows) == [
        f"{fonte_id}/ALRAA/490000/A/E001",
        f"{fonte_id}/ALRAA/490000/A/E002",
        f"{fonte_id}/ALRAA/490000/A/E003",
        f"{fonte_id}/ALRAA/490000/A/S001",
        f"{fonte_id}/ALRAA/490000/B/E001",
        f"{fonte_id}/ALRAA/SG-C510000/A/E001",
    ]
    alternate = rows[f"{fonte_id}/ALRAA/490000/A/S001"]
    assert (alternate["efetivo"], alternate["ordem"], alternate["eleito"]) == (False, 1, False)
    assert alternate["fonte_local"] == f"{SITIO}/local-400000-lista-1.json#LOCAL-490000/A/S1"

    found = {r.id: r for r in validate(ACORES, data)}
    assert passou(list(found.values()))
    assert found["fonte-por-ler"].linhas == []
    assert found["dados-pessoais"].linhas == []
    # The site names two elected of A in Corvo, as many as the seats of the workbook.
    assert found["eleitos-candidatos"].linhas == []
    assert found["candidatos-sem-lista"].linhas == []
    assert found["listas-sem-candidatos"].linhas == [(fonte_id, "ALRAA", "SG-C510000", "B", None)]


def test_elected_names_are_compared_with_the_seats_of_the_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def corvo(a: int, b: int) -> Json:
        return pagina(
            territorio(
                "LOCAL-490000",
                "Corvo",
                lista(
                    "A", ["PESSOA UM", "PESSOA DOIS"][:a] if a < 3 else ["PESSOA UM"], mandatos=a
                ),
                lista("B", ["PESSOA CINCO"], mandatos=b),
            )
        )

    documents = documentos() | {
        "local-400000-lista-1.json": corvo(1, 1),
        "local-400000-eleitos-1.json": corvo(1, 1),
    }
    data = _act(tmp_path, documents, monkeypatch)
    build(ACORES, data)
    found = {r.id: r for r in validate(ACORES, data)}
    assert passou(list(found.values()))
    # The workbook gives A two seats and B none; the site names one of each.
    assert [row[2:] for row in found["eleitos-candidatos"].linhas] == [
        ("490000", "A", f"{ACORES}/sgmai", 2, 1),
        ("490000", "B", f"{ACORES}/sgmai", 0, 1),
    ]


def test_lists_must_be_of_territories_and_lists_the_act_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stray = pagina(
        territorio("LOCAL-490000", "Corvo", lista("C", ["PESSOA SEIS"])),
        territorio("LOCAL-480000", "Flores", lista("A", ["PESSOA SETE"])),
    )
    documents = documentos() | {"local-400000-lista-1.json": stray}
    del documents["local-400000-eleitos-1.json"]
    data = _act(tmp_path / "a", documents, monkeypatch)
    with pytest.raises(BuildError, match="local-400000-eleitos-1.json: not in the manifest"):
        build(ACORES, data)

    documents["local-400000-eleitos-1.json"] = pagina(page=0, pages=0)
    data = _act(tmp_path / "b", documents, monkeypatch)
    with pytest.raises(BuildError, match="territories the act does not have"):
        build(ACORES, data)

    only = pagina(territorio("LOCAL-490000", "Corvo", lista("C", ["PESSOA SEIS"])))
    data = _act(tmp_path / "c", documents | {"local-400000-lista-1.json": only}, monkeypatch)
    build(ACORES, data)
    found = {r.id: r for r in validate(ACORES, data)}
    assert [row[1:] for row in found["candidatos-sem-lista"].linhas] == [
        ("ALRAA", "490000", "C", 1)
    ]
    # No name is given as elected or not, so nothing is compared with the seats.
    assert found["eleitos-candidatos"].linhas == []

    twice = pagina(
        territorio("LOCAL-490000", "Corvo", lista("A", ["PESSOA UM"])),
        territorio("FOREIGN-800000", "Europa", lista("A", ["PESSOA UM"]), acima=None),
    )
    data = _act(tmp_path / "d", documents | {"local-400000-lista-1.json": twice}, monkeypatch)
    with pytest.raises(BuildError, match="no result of the act defines the continente 'Europa'"):
        build(ACORES, data)

    renamed = pagina(
        territorio("LOCAL-490000", "Corvo", lista("A", ["PESSOA UM"])),
        territorio("LOCAL-490000", "Flores", lista("B", ["PESSOA UM"])),
    )
    data = _act(tmp_path / "e", documents | {"local-400000-lista-1.json": renamed}, monkeypatch)
    with pytest.raises(BuildError, match="490000 is 'Corvo' and 'Flores'"):
        build(ACORES, data)


def test_errors_never_echo_what_may_be_a_name() -> None:
    wrong = pagina(territorio("LOCAL-490000", "Corvo", lista("A", ["PESSOA UM"])))
    wrong["electionCandidates"][0]["candidates"][0]["effectiveCandidates"] = [  # type: ignore[index]
        {"name": "PESSOA SECRETA"}
    ]
    with pytest.raises(ParseError) as error:
        ler(ficheiro(wrong))
    assert "expected a text, found dict" in str(error.value)
    assert "SECRETA" not in str(error.value)


def test_files_that_would_exhaust_the_reader_fail_cleanly() -> None:
    huge = listas() | {"numberOfPages": 10**12}
    with pytest.raises(ParseError, match="expected each page once"):
        ler(ficheiro(huge))
    deep = Ficheiro("s/p-lista-1.json", "lista", "p", b"[" * 100_000 + b"]" * 100_000)
    with pytest.raises(ParseError, match="not a JSON document this reader takes"):
        ler(deep)
    digits = Ficheiro("s/p-lista-1.json", "lista", "p", b'{"a": ' + b"9" * 5000 + b"}")
    with pytest.raises(ParseError, match="not a JSON document this reader takes"):
        ler(digits)
