"""Tests of the reader of the European results by constituency. Every figure is made up."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import pytest

from eleicoes_pt import cne_quadro_pe
from eleicoes_pt.cne_quadro_pe import parse_quadro
from eleicoes_pt.model import Parsed, ParseError

TITULO = "Dados constantes da ata de apuramento geral."
CABECALHO = (
    "Distrito/RA Eleitores inscritos Votantes Abstenções Votos brancos Votos nulos "
    "PPD/PSD. CDS-PP B.E. PCP- PEV PS"
)
DISTRITOS = [f"Distrito {chr(ord('A') + n)}" for n in range(18)]
LINHA = "100 60 40 5 5 20 15 5 10"


def tabela() -> list[str]:
    """Return a table that adds up, with one name cut over two lines."""
    rows = [f"{name} {LINHA}" for name in DISTRITOS[:-1]]
    rows += ["Distrito", f"R {LINHA}", "RA", f"Madeira {LINHA}", f"RA Açores {LINHA}"]
    rows.append("Nacional 2000 1200 800 100 100 400 300 100 200")
    rows += [f"Estrangeiro {LINHA}", "TOTAL", "PE2019 2100 1260 840 105 105 420 315 105 210"]
    return [TITULO, CABECALHO, *rows]


@pytest.fixture
def ler(monkeypatch: pytest.MonkeyPatch):
    def read(linhas: Sequence[str], *, orgao: str = "PE") -> Parsed:
        monkeypatch.setattr(
            cne_quadro_pe, "texto_das_paginas", lambda _conteudo, _origem: ["\n".join(linhas)]
        )
        return parse_quadro(
            b"", ato_id="x", data_ato=date(2019, 5, 26), orgao=orgao, origem="cne/quadro.pdf"
        )

    return read


def test_every_constituency_is_read_with_its_lists(ler) -> None:
    parsed = ler(tabela())

    levels = [row.nivel for row in parsed.resultados]
    assert [levels.count(x) for x in ("distrito", "regiao", "pais", "estrangeiro", "total")] == [
        18,
        2,
        1,
        1,
        1,
    ]
    assert {"Distrito R", "RA Madeira"} <= {row.nome for row in parsed.resultados}
    total = parsed.resultados[-1]
    assert (total.codigo, total.inscritos, total.votantes) == ("TOTAL", 2100, 1260)
    assert (total.brancos, total.nulos, total.mandatos) == (105, 105, None)
    # A sigla cut in the header is joined; one that ends with a stop of its own is not.
    assert [(o.sigla, o.votos) for o in parsed.opcoes if o.nivel == "total"] == [
        ("PPD/PSD.CDS-PP", 420),
        ("B.E.", 315),
        ("PCP-PEV", 105),
        ("PS", 210),
    ]
    assert parsed.notas["apuramento"] == "definitivo"


def trocar(before: str, after: str) -> list[str]:
    text = "\n".join(tabela())
    assert before in text
    return text.replace(before, after, 1).split("\n")


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        ("100 60 40 5 5 20 15 5 10", "100 60 40 5 5 20 15 5 11", "do not add up to the voters"),
        ("100 60 40 5 5 20 15 5 10", "100 60 41 5 5 20 15 5 10", "are not the electors"),
        ("100 60 40 5 5 20 15 5 10", "100 60 40 5 5 15 20 5 10", "2 columns do not add up"),
        ("100 60 40 5 5 20 15 5 10", "100 60 40 5 5 20 15 15", "8 figures for 9 columns"),
        ("Estrangeiro", "Distrito S", "not the constituencies"),
        ("PE2019", "PE2014", "the total of another election"),
        ("B.E. PCP- PEV PS", "B.E. PCP- PEV B.E.", "or one repeated"),
        ("Votos nulos", "Votos perdidos", "unexpected figures of the turnout"),
        (TITULO, "Dados provisórios", "not the table of the minutes"),
        ("RA\n", "RA\nNota 3 (a)\n", "not a row of the table"),
    ],
)
def test_a_table_that_does_not_hold_together_is_refused(ler, before, after, message) -> None:
    with pytest.raises(ParseError, match=message):
        ler(trocar(before, after))


def test_the_table_is_of_a_european_election(ler) -> None:
    with pytest.raises(ParseError, match="a table of results of AR"):
        ler(tabela(), orgao="AR")
