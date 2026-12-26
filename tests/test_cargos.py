"""The offices the project derives from the votes and the elected of one source."""

from __future__ import annotations

import pyarrow as pa

from eleicoes_pt import cargos

ATO = "al-2021-09-26"
MAPA = f"{ATO}/cne-mapa"
SITIO = f"{ATO}/sgmai-candidatos"


def nome(
    orgao: str,
    territorio: str,
    sigla: str | None,
    ordem: int,
    *,
    eleito: bool | None = True,
    fonte: str = MAPA,
) -> dict[str, object]:
    key = sigla or "-"
    return {
        "candidatura_id": f"{fonte}/{orgao}/{territorio}/{key}/{ordem:03d}",
        "ato_id": ATO,
        "orgao": orgao,
        "territorio_id": territorio,
        "sigla_chave": sigla,
        "sigla": sigla,
        "efetivo": None,
        "ordem": ordem,
        "nome": f"PESSOA FICTICIA {ordem:04d}",
        "eleito": eleito,
        "fonte_id": fonte,
        "fonte_local": "mapa.pdf#p1",
    }


def votos(
    orgao: str, territorio: str, sigla: str, n: int | None, *, fonte: str = MAPA
) -> dict[str, object]:
    return {
        "ato_id": ATO,
        "orgao": orgao,
        "territorio_id": territorio,
        "fonte_id": fonte,
        "sigla_chave": sigla,
        "sigla": sigla,
        "denominacao": None,
        "votos": n,
        "mandatos": None,
        "fonte_local": "mapa.pdf#p1",
    }


def test_the_first_elected_of_the_most_voted_list_is_derived() -> None:
    names = [
        nome("CM", "110600", "A", 1),
        nome("CM", "110600", "A", 2),
        nome("CM", "110600", "B", 1),
        nome("AF", "110601", "B", 1),
        nome("AM", "110600", "A", 1),  # no office comes from the assembleia municipal
    ]
    counts = [
        votos("CM", "110600", "A", 900),
        votos("CM", "110600", "B", 500),
        votos("AF", "110601", "A", 10),
        votos("AF", "110601", "B", 30),
        votos("AM", "110600", "A", 800),
    ]
    assert cargos.derivar(names, counts) == [
        {
            "ato_id": ATO,
            "orgao": "AF",
            "territorio_id": "110601",
            "cargo": "presidente-da-junta",
            "candidatura_id": f"{MAPA}/AF/110601/B/001",
            "sigla_chave": "B",
            "sigla": "B",
            "votos": 30,
            "fonte_id": MAPA,
            "regra": cargos.REGRA,
        },
        {
            "ato_id": ATO,
            "orgao": "CM",
            "territorio_id": "110600",
            "cargo": "presidente-da-camara",
            "candidatura_id": f"{MAPA}/CM/110600/A/001",
            "sigla_chave": "A",
            "sigla": "A",
            "votos": 900,
            "fonte_id": MAPA,
            "regra": cargos.REGRA,
        },
    ]
    # Every row fits the schema of the table.
    assert pa.Table.from_pylist(cargos.derivar(names, counts), schema=cargos.ESQUEMA).num_rows == 2


def test_nothing_is_derived_from_a_tie() -> None:
    names = [nome("CM", "110600", "A", 1), nome("CM", "110600", "B", 1)]
    counts = [votos("CM", "110600", "A", 500), votos("CM", "110600", "B", 500)]
    assert cargos.derivar(names, counts) == []


def test_nothing_is_derived_where_a_list_has_no_votes() -> None:
    # The list left without votes may be the most voted.
    names = [nome("CM", "110600", "A", 1), nome("CM", "110600", "B", 1)]
    counts = [votos("CM", "110600", "A", None), votos("CM", "110600", "B", 500)]
    assert cargos.derivar(names, counts) == []


def test_nothing_is_derived_where_the_first_elected_of_the_list_is_not_named() -> None:
    # The name was left out on request, or the list is written otherwise among the elected.
    names = [nome("CM", "110600", "A", 2), nome("CM", "110600", "B", 1)]
    counts = [votos("CM", "110600", "A", 900), votos("CM", "110600", "B", 500)]
    assert cargos.derivar(names, counts) == []
    names = [nome("CM", "110600", "A.", 1), nome("CM", "110600", "B", 1)]
    assert cargos.derivar(names, counts) == []


def test_nothing_is_derived_from_two_first_names_of_one_list() -> None:
    names = [nome("CM", "110600", "A", 1), {**nome("CM", "110600", "A", 1), "candidatura_id": "x"}]
    assert cargos.derivar(names, [votos("CM", "110600", "A", 900)]) == []


def test_votes_and_names_come_from_the_same_source() -> None:
    # A site that marks the head of a list and prints no votes derives nothing, and the votes of
    # another source are never put beside its names.
    names = [nome("CM", "110600", "A", 1, fonte=SITIO)]
    counts = [votos("CM", "110600", "A", 900)]
    assert cargos.derivar(names, counts) == []


def test_a_name_no_source_gives_as_elected_derives_nothing() -> None:
    counts = [votos("CM", "110600", "A", 900)]
    assert cargos.derivar([nome("CM", "110600", "A", 1, eleito=None)], counts) == []
    assert cargos.derivar([nome("CM", "110600", "A", 1, eleito=False)], counts) == []


def test_a_plenary_and_a_place_without_votes_derive_nothing() -> None:
    # A freguesia with a plenary has elected people and no list.
    assert cargos.derivar([nome("AF", "110601", None, 1)], []) == []
    names = [nome("CM", "110600", "A", 1)]
    assert cargos.derivar(names, [votos("CM", "110600", "A", None)]) == []
    assert cargos.derivar(names, [votos("CM", "110600", "A", 0)]) == []
