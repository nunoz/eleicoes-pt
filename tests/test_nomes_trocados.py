"""Tests of the correction of tables printed under the name of another freguesia."""

from __future__ import annotations

import dataclasses

import pytest

from eleicoes_pt.model import Eleito, Lugar, Parsed, ParseError, Resultado, ResultadoOpcao
from eleicoes_pt.nomes_trocados import MARCA, destrocar
from eleicoes_pt.overrides import COM_ELEITOS, SO_RESULTADOS, NomeTrocado

ATO, ORIGEM = "al-2005-10-09", "mapa.pdf"
NOMES = {"001-0001": "Bacelo", "001-0002": "Malagueira", "001-0003": "Canaviais"}

INSCRITOS = {"Bacelo": "10", "Malagueira": "20", "Canaviais": "30"}


def mapa() -> Parsed:
    """Return three freguesias of a concelho, whose votes and elected tell them apart."""
    return Parsed(
        lugares=[
            Lugar("AF", "freguesia", code, name, "ÉVORA", "ÉVORA", ORIGEM)
            for code, name in NOMES.items()
        ],
        resultados=[
            Resultado(ATO, "AF", code, "freguesia", name, "ÉVORA", 10 * n, n, 0, 0, 1, None, ORIGEM)
            for n, (code, name) in enumerate(NOMES.items(), start=1)
        ],
        opcoes=[
            ResultadoOpcao(ATO, "AF", code, "freguesia", "PS", None, n, 1, ORIGEM)
            for n, code in enumerate(NOMES, start=1)
        ],
        eleitos=[
            Eleito(ATO, "AF", code, "PS", n, "Pessoa Ficticia", ORIGEM)
            for n, code in enumerate(NOMES, start=1)
        ],
        notas={"nota eleitos": "Nota."},
    )


def troca(de: str, para: str, parte: str = COM_ELEITOS) -> NomeTrocado:
    return NomeTrocado(
        ORIGEM, "Évora", de, para, INSCRITOS.get(de, "0"), parte, f"É de {para}.", "A série."
    )


def lido(parsed: Parsed) -> tuple[dict[str, int | None], dict[str, int], dict[str, int]]:
    """Return the voters by name, and the votes and the order of the elected by code."""
    return (
        {row.nome: row.votantes for row in parsed.resultados},
        {NOMES[option.codigo]: option.votos or 0 for option in parsed.opcoes},
        {NOMES[person.codigo]: person.ordem for person in parsed.eleitos},
    )


def test_each_table_goes_whole_to_the_freguesia_it_is_of() -> None:
    parsed = destrocar(mapa(), [troca("Bacelo", "Malagueira"), troca("Malagueira", "Bacelo")], "f")

    expected = {"Malagueira": 1, "Bacelo": 2, "Canaviais": 3}
    assert lido(parsed) == (expected, expected, expected)
    assert {row.nome: row.codigo for row in parsed.resultados} == {v: k for k, v in NOMES.items()}
    assert [row.mensagem for row in parsed.resultados] == [MARCA, MARCA, None]
    assert "É de Malagueira. É de Bacelo." in parsed.notas[MARCA]
    assert parsed.notas["nota eleitos"] == "Nota."


def test_a_correction_the_source_no_longer_needs_fails() -> None:
    trades = [troca("Bacelo", "Malagueira"), troca("Malagueira", "Bacelo")]

    with pytest.raises(ParseError, match="no longer the one its correction is about"):
        destrocar(destrocar(mapa(), trades, "f"), trades, "f")


def test_the_elected_stay_where_only_the_results_trade_places() -> None:
    trades = [
        troca("Bacelo", "Malagueira", SO_RESULTADOS),
        troca("Malagueira", "Bacelo", SO_RESULTADOS),
    ]

    voters, votes, elected = lido(destrocar(mapa(), trades, "f"))

    assert voters == votes == {"Malagueira": 1, "Bacelo": 2, "Canaviais": 3}
    assert elected == {"Bacelo": 1, "Malagueira": 2, "Canaviais": 3}


def test_a_source_without_corrections_is_left_as_it_is() -> None:
    parsed = mapa()

    assert destrocar(parsed, [], "f") is parsed


@pytest.mark.parametrize(
    ("trades", "message"),
    [
        ([("Bacelo", "Malagueira")], "do not trade places"),
        ([("Bacelo", "Bacelo")], "twice or with none"),
        ([("Bacelo", "Trofa"), ("Trofa", "Bacelo")], "0 headings 'Trofa'"),
    ],
)
def test_a_correction_that_does_not_fit_fails(trades: list[tuple[str, str]], message: str) -> None:
    with pytest.raises(ParseError, match=message):
        destrocar(mapa(), [troca(*names) for names in trades], "f")


def test_names_without_a_row_of_results_do_not_trade_places() -> None:
    parsed = dataclasses.replace(mapa(), resultados=[])

    with pytest.raises(ParseError, match="no longer the one"):
        destrocar(parsed, [troca("Bacelo", "Malagueira"), troca("Malagueira", "Bacelo")], "f")
