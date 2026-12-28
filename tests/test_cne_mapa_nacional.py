"""Tests of the reader of the national maps of the CNE. Every name and figure is made up."""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Sequence
from datetime import date

import pytest

from eleicoes_pt import build, catalogue, cne_mapa_nacional, manifest
from eleicoes_pt.cne_mapa_nacional import (
    CIRCULOS,
    NOTA_SEGUNDO_SUFRAGIO,
    Retificacao,
    ler_deputados_europeus,
    parse_mapa,
    parse_relacao,
)
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.pdf_celulas import Celula

ITEM = "cne/mapa.pdf"
DECLARACAO = "cne/retificacao.pdf"
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DIAS = {
    "AR": date(2011, 6, 5),
    "PE": date(2014, 5, 25),
    "PR": date(2021, 1, 24),
}


def pessoa(number: int) -> str:
    """Return a made-up name that no other number gives."""
    first, second = divmod(number, 26)
    return f"Pessoa {LETRAS[first]}fictícia {LETRAS[second]}exemplo"


@pytest.fixture
def ler(monkeypatch: pytest.MonkeyPatch):
    """Return a function that reads made pages: the bytes only say which file is asked for."""

    def read(
        orgao: str,
        linhas: Sequence[str],
        *,
        dia: date | None = None,
        declaracao: Sequence[str] = (),
        relacao: bool = False,
    ) -> Parsed:
        texts = {ITEM: ["\n".join(linhas)], DECLARACAO: ["\n".join(declaracao)]}
        monkeypatch.setattr(
            cne_mapa_nacional, "texto_das_paginas", lambda _conteudo, origem: texts[origem]
        )
        ato = {"ato_id": "x", "data_ato": dia or DIAS[orgao], "orgao": orgao, "origem": ITEM}
        if relacao:
            return parse_relacao(b"", **ato)
        emenda = Retificacao(DECLARACAO, b"") if declaracao else None
        return parse_mapa(b"", **ato, retificacao=emenda)

    return read


# Assembleia da República

NOMES_DOS_CIRCULOS = (
    "Aveiro", "Beja", "Braga", "Bragança", "Castelo Branco", "Coimbra", "Évora", "Faro",
    "Guarda", "Leiria", "Lisboa", "Portalegre", "Porto", "Santarém", "Setúbal",
    "Viana do Castelo", "Vila Real", "Viseu", "Região Autónoma dos Açores",
    "Região Autónoma da Madeira", "Europa", "Fora da Europa",
)  # fmt: skip


def mapa_ar(ultimo: int = 20) -> list[str]:
    """Return a map with ten deputies in each constituency and what is left in the last."""
    lines = ["Relação dos deputados eleitos na eleição realizada em 5 de Junho de 2011:"]
    number = 0
    for index, name in enumerate(NOMES_DOS_CIRCULOS, start=1):
        seats = ultimo if index == CIRCULOS else 10
        lines += [f"{index} — Círculo de {name} ({seats})", f"PS — Partido Socialista ({seats}):"]
        lines += [f"{pessoa(number + n)}." for n in range(seats)]
        number += seats
    return [*lines, "Número de eleitores inscritos e de votantes"]


def test_the_deputies_are_read_by_constituency(ler) -> None:
    parsed = ler("AR", mapa_ar())

    assert len(parsed.eleitos) == 230
    assert not parsed.resultados
    assert "apuramento" not in parsed.notas  # the results of the act come from another source
    assert Counter(place.nivel for place in parsed.lugares) == {
        "distrito": 18,
        "regiao": 2,
        "continente": 2,
    }
    first, last = parsed.eleitos[0], parsed.eleitos[-1]
    assert (first.codigo, first.nivel, first.sigla, first.ordem) == ("01", "distrito", "PS", 1)
    assert (last.codigo, last.nivel, last.ordem) == ("22", "continente", 20)
    assert first.nome == pessoa(0)
    assert parsed.lugares[18].nome == "Açores"


def test_a_map_with_a_deputy_less_is_refused(ler) -> None:
    with pytest.raises(ParseError, match="229 deputies in 22 constituencies") as error:
        ler("AR", mapa_ar(ultimo=19))
    assert "Pessoa" not in str(error.value)


def test_a_map_of_another_day_is_refused(ler) -> None:
    with pytest.raises(ParseError, match="does not say it is of 2011-06-12"):
        ler("AR", mapa_ar(), dia=date(2011, 6, 12))


def correcao(antes: str, depois: str) -> list[str]:
    return [
        "Na eleição realizada em 5 de Junho de 2011, na relação dos eleitos pelo PS — Partido",
        f"Socialista, no círculo de Beja, onde se lê «{antes}» deve ler-se «{depois}».",
    ]


def test_a_declaration_corrects_one_deputy_and_the_row_names_both_files(ler) -> None:
    parsed = ler("AR", mapa_ar(), declaracao=correcao(pessoa(10), "Pessoa Corrigida"))

    corrected = [person for person in parsed.eleitos if person.nome == "Pessoa Corrigida"]
    assert [(p.codigo, p.ordem) for p in corrected] == [("02", 1)]
    assert corrected[0].fonte_local.startswith(f"{ITEM}#")
    assert corrected[0].fonte_local.endswith(f"{DECLARACAO}#p1")
    assert pessoa(10) not in {person.nome for person in parsed.eleitos}
    assert "Pessoa" not in parsed.notas["nota retificação"]


def test_a_correction_that_finds_nothing_to_correct_is_refused(ler) -> None:
    with pytest.raises(ParseError, match="a correction for 0 deputies") as error:
        ler("AR", mapa_ar(), declaracao=correcao("Pessoa Ausente", "Pessoa Corrigida"))
    assert "Pessoa" not in str(error.value)


# Parlamento Europeu

QUADRO_PE = (
    "Mapa dos resultados da eleição realizada em 25 de maio de 2014",
    "Inscritos . . . . . . . . . 100 000",
    "Votantes . . . . . . . . . 50 000 50,00",
    "Votos em branco . . . . . . 2 000 4,00",
    "Votos nulos . . . . . . . . 1 000 2,00",
    "Partido Fictício — PF . . . . 27 000 54,00 13",
    "Coligação de Nome Com-",
    "prido — A/B . . . . . . . . 18 000 36,00 8",
    "Partido Pequeno — PP . . . . 2 000 4,00 –",
    "Relação dos deputados eleitos",
)
DEPUTADOS_PE = (
    "PF — Partido Fictício (13):",
    *(f"{pessoa(n)}." for n in range(13)),
    "A/B — Coligação de Nome Comprido (8):",
    *(f"{pessoa(n)}." for n in range(13, 21)),
)


def test_the_table_and_the_deputies_to_the_european_parliament(ler) -> None:
    parsed = ler("PE", [*QUADRO_PE, *DEPUTADOS_PE])

    (row,) = parsed.resultados
    assert (row.nivel, row.inscritos, row.votantes, row.brancos, row.nulos) == (
        "total", 100000, 50000, 2000, 1000,
    )  # fmt: skip
    assert [(o.sigla, o.denominacao, o.votos, o.mandatos) for o in parsed.opcoes] == [
        ("PF", "Partido Fictício", 27000, 13),
        ("A/B", "Coligação de Nome Comprido", 18000, 8),
        ("PP", "Partido Pequeno", 2000, 0),
    ]
    assert Counter(person.sigla for person in parsed.eleitos) == {"PF": 13, "A/B": 8}
    assert {person.nivel for person in parsed.eleitos} == {"total"}
    assert parsed.notas["apuramento"] == "definitivo"


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        ("27 000 54,00 13", "27 000 45,00 13", "percentages that are not those"),
        ("50 000 50,00", "50 000 51,00", "a turnout that is not"),
        ("36,00 8", "36,00 7", "seats that do not add up to 21"),
        ("— PF .", "PF .", "a list without its sigla"),
        ("Votos nulos", "Votantes", "a figure for the second time"),
    ],
)
def test_a_table_that_contradicts_itself_is_refused(
    ler,
    before: str,
    after: str,
    message: str,
) -> None:
    lines = [line.replace(before, after) for line in QUADRO_PE]
    with pytest.raises(ParseError, match=message):
        ler("PE", [*lines, *DEPUTADOS_PE])


def test_deputies_that_are_not_the_seats_of_the_table_are_refused(ler) -> None:
    moved = [line.replace("(13)", "(12)").replace("(8)", "(9)") for line in DEPUTADOS_PE]
    moved.insert(13, moved.pop(14))
    with pytest.raises(ParseError, match="deputies that are not the seats"):
        ler("PE", [*QUADRO_PE, *moved])


def test_a_declaration_corrects_the_voters_only_where_the_map_has_that_number(ler) -> None:
    wrong = [line.replace("50 000 50,00", "50 001 50,00") for line in QUADRO_PE]
    text = "No mapa do Parlamento Europeu em 25 de maio de 2014: No total de votantes, onde se lê "
    parsed = ler(
        "PE", [*wrong, *DEPUTADOS_PE], declaracao=[f"{text}«50 001» deve ler-se «50 000»."]
    )

    assert parsed.resultados[0].votantes == 50000
    assert parsed.resultados[0].fonte_local.endswith(f"; {DECLARACAO}#p1")
    with pytest.raises(ParseError, match="a number of voters the map does not have"):
        ler("PE", [*wrong, *DEPUTADOS_PE], declaracao=[f"{text}«49 999» deve ler-se «50 000»."])


def test_the_file_that_only_names_the_deputies(ler) -> None:
    lines = ["Eleição realizada em 13 de Junho de 2004", "Partido Fictício (PF)"]
    lines += [pessoa(n) for n in range(24)]
    parsed = ler("PE", lines, dia=date(2004, 6, 13), relacao=True)

    assert len(parsed.eleitos) == 24
    assert [(place.nivel, place.codigo) for place in parsed.lugares] == [("total", "TOTAL")]
    assert not parsed.resultados
    with pytest.raises(ParseError, match="23 deputies, not 24"):
        ler("PE", lines[:-1], dia=date(2004, 6, 13), relacao=True)


def test_a_list_named_twice_is_refused() -> None:
    rows = [("PF — Partido Fictício (1):", "x"), (pessoa(1), "x")] * 2
    with pytest.raises(ParseError, match="a list for the second time"):
        ler_deputados_europeus(rows, 2, ITEM)


def test_a_line_no_journal_prints_is_refused(ler) -> None:
    with pytest.raises(ParseError, match="a line of 1001 characters"):
        ler("PE", [*QUADRO_PE, "x" * 1001])


# Presidente da República

QUADRO_PR = (
    "Mapa dos resultados da eleição realizada em 24 de janeiro de 2021",
    "Eleitores inscritos . . . . 10 000",
    "Votantes . . . . . . . . . 5 000 50,00",
    "Votos em branco . . . . . . 200 4,00",
    "Votos nulos . . . . . . . . 100 2,00",
    "Pessoa Aexemplo de Tal . . . 2 820 60,00",
    "Pessoa Bexemplo de Tal . . . 1 880 40,00",
    "Votos validamente expressos . 4 700 94,00",
    "% — percentagem",
)


def test_the_candidate_elected_is_the_one_the_map_names(ler) -> None:
    parsed = ler("PR", [*QUADRO_PR, "Candidato eleito: Pessoa Aexemplo de Tal."])

    assert [(o.sigla, o.votos) for o in parsed.opcoes] == [
        ("Pessoa Aexemplo de Tal", 2820),
        ("Pessoa Bexemplo de Tal", 1880),
    ]
    assert [(p.orgao, p.codigo, p.nome) for p in parsed.presidentes] == [
        ("PR", "TOTAL", "Pessoa Aexemplo de Tal")
    ]


def test_an_elected_candidate_without_most_of_the_votes_is_refused(ler) -> None:
    with pytest.raises(ParseError, match="has not most of the votes") as error:
        ler("PR", [*QUADRO_PR, "Candidato eleito: Pessoa Bexemplo de Tal."])
    assert "Pessoa" not in str(error.value)


def test_a_first_round_names_no_one_elected_and_its_note_no_one(ler) -> None:
    second = ["São concorrentes ao segundo sufrágio os seguintes candidatos:", "Pessoa Aexemplo."]
    with pytest.raises(ParseError, match="who has most of the votes"):
        ler("PR", [*QUADRO_PR, *second])
    even = [
        line.replace("2 820 60,00", "2 350 50,00").replace("1 880 40,00", "2 350 50,00")
        for line in QUADRO_PR
    ]
    parsed = ler("PR", [*even, *second])

    assert not parsed.presidentes
    assert parsed.notas["nota segundo sufrágio"] == NOTA_SEGUNDO_SUFRAGIO
    with pytest.raises(ParseError, match="neither a candidate elected nor a second round"):
        ler("PR", QUADRO_PR)


def pagina(*linhas: Sequence[tuple[float, str]]) -> list[Celula]:
    return [
        Celula(10.0 * number, x, x + 4 * len(text), text)
        for number, line in enumerate(linhas)
        for x, text in line
    ]


def test_the_row_across_the_page_is_read_by_position(monkeypatch: pytest.MonkeyPatch) -> None:
    page = pagina(
        [(50, "realizadas em 14 de Janeiro de 1996:")],
        [(120, "Votantes"), (300, "1"), (420, "2"), (520, "Total")],
        [(280, "Pessoa Aexemplo"), (400, "Pessoa")],
        [(395, "Bexemplo")],
        [(300, "N."), (340, "%")],
        [
            (60, "10 000"), (110, "5 000"), (160, "50,00"), (200, "200"), (240, "100"),
            (290, "2 820"), (340, "60,00"), (390, "1 880"), (440, "40,00"), (480, "4 700"),
            (530, "100,00"),
        ],
        [(60, "Candidato eleito: Pessoa Aexemplo.")],
    )  # fmt: skip
    monkeypatch.setattr(cne_mapa_nacional, "celulas_das_paginas", lambda *_a, **_k: [page])
    parsed = parse_mapa(b"", ato_id="x", data_ato=date(1996, 1, 14), orgao="PR", origem=ITEM)

    assert [(o.sigla, o.votos) for o in parsed.opcoes] == [
        ("Pessoa Aexemplo", 2820),
        ("Pessoa Bexemplo", 1880),
    ]
    assert parsed.resultados[0].votantes == 5000
    assert [p.nome for p in parsed.presidentes] == ["Pessoa Aexemplo"]


# The names of the candidates in the two sources


def fontes(ler, curtos: Sequence[str]) -> list[build.Fonte]:
    mapa = ler("PR", [*QUADRO_PR, "Candidato eleito: Pessoa Aexemplo de Tal."])
    other = Parsed(opcoes=[dataclasses.replace(mapa.opcoes[0], sigla=name) for name in curtos])
    entry = manifest.Entry(ITEM, "https://www.cne.pt/x", "2026-01-01", 1, "0" * 64, "CNE")
    return [
        build.Fonte(
            f"x/{role}",
            catalogue.SourceFile("x", role, "https://www.cne.pt/x", ITEM, "CNE"),
            entry,
            parsed,
        )
        for role, parsed in (("sgmai", other), (catalogue.MAPA_NACIONAL, mapa))
    ]


def test_the_candidates_take_the_name_the_other_source_calls_them_by(ler) -> None:
    both = fontes(ler, ["AEXEMPLO DE TAL", "Pessoa Bexemplo"])
    build._nomes_curtos(both)  # pyright: ignore[reportPrivateUsage]

    parsed = both[1].parsed
    assert [(o.sigla, o.denominacao) for o in parsed.opcoes] == [
        ("AEXEMPLO DE TAL", "Pessoa Aexemplo de Tal"),
        ("Pessoa Bexemplo", "Pessoa Bexemplo de Tal"),
    ]
    assert [(p.sigla, p.nome) for p in parsed.presidentes] == [
        ("AEXEMPLO DE TAL", "Pessoa Aexemplo de Tal")
    ]


@pytest.mark.parametrize(
    ("curtos", "message"),
    [
        (["Pessoa", "Bexemplo"], "a candidate with 2 names"),
        (["Aexemplo"], "a candidate with 0 names"),
        (["Aexemplo", "Bexemplo", "Outro"], "not the candidates of the other source"),
    ],
)
def test_candidates_that_do_not_match_one_to_one_are_refused(
    ler,
    curtos: list[str],
    message: str,
) -> None:
    with pytest.raises(build.BuildError, match=message) as error:
        build._nomes_curtos(fontes(ler, curtos))  # pyright: ignore[reportPrivateUsage]
    assert "exemplo" not in str(error.value)


def test_the_table_of_2004_goes_on_after_the_imprint_and_the_names_come_first(ler) -> None:
    lines = [
        "Eleições para o Parlamento Europeu realizadas em 13 de Junho de 2004",
        "CDU — Coligação Fictícia (PCP-",
        "-PEV):",
        *(f"{pessoa(n)}." for n in range(4)),
        "Partido Socialista (PS):",
        *(f"{pessoa(n)}." for n in range(4, 24)),
        "Total Percentagem Mandatos",
        "Eleitores inscritos ........... 20000",
        "Votantes .................. 10000 50,00",
        "Votos em branco ............ 100 1,00",
        "Votos nulos ................ 100 1,00",
        "Lista Fictícia (PND) .... 800 8,16 –",
        "Toda a correspondência sobre assinaturas deverá ser dirigida para outro lado,",
        "Rua Fictícia, 13, 1000-136 Lisboa",
        "Total Percentagem Mandatos",
        "CDU — Coligação Fictícia (PCP-",
        "-PEV) .................... 2 000 20,40 4",
        "Partido Socialista (PS) ....... 7000 71,42 20",
        "Comissão Nacional de Eleições, 6 de Julho de",
    ]
    parsed = ler("PE", lines, dia=date(2004, 6, 13))

    assert [(o.sigla, o.votos, o.mandatos) for o in parsed.opcoes] == [
        ("PND", 800, 0),
        ("PCP-PEV", 2000, 4),
        ("PS", 7000, 20),
    ]
    assert Counter(person.sigla for person in parsed.eleitos) == {"PCP-PEV": 4, "PS": 20}
