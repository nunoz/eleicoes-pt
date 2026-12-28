"""Tests of the reader of those elected in the regional elections. Every name is made up."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import pytest

from eleicoes_pt.cne_eleitos_regionais import (
    COMPENSACAO,
    ListaDeEleitos,
    ler_livro,
    ler_mapa,
    notas_dos_eleitos,
)
from eleicoes_pt.model import ParseError

ITEM = "cne/alr/mapa.pdf"
TITULO = (
    "Relação dos deputados eleitos e mapa oficial da eleição para",
    "a Assembleia Legis-",
    "lativa Regional dos Açores.",
)
CORVO = (
    "1 — Círculo eleitoral do Corvo (3)",
    "PS — Partido Socialista (2):",
    "Pessoa Fictícia Um.",
    "Pessoa Fictícia Dois.",
    "PPD/PSD — Partido Social-Democrata (1):",
    "Pessoa Fictícia de Três.",
)
FIM = ("Comissão Nacional de Eleições, 23 de Outubro de 1996.",)


def ler(*linhas: str, regiao: str = "Açores") -> list[ListaDeEleitos]:
    return ler_mapa(["\n".join(linhas)], regiao, ITEM)


def lidos(listas: Sequence[ListaDeEleitos]) -> list[tuple[str | None, str, list[str]]]:
    return [(lista.circulo, lista.sigla, lista.nomes) for lista in listas]


def test_each_list_has_its_names_in_order() -> None:
    listas = ler(*TITULO, *CORVO, *FIM)

    assert lidos(listas) == [
        ("Corvo", "PS", ["Pessoa Fictícia Um", "Pessoa Fictícia Dois"]),
        ("Corvo", "PPD/PSD", ["Pessoa Fictícia de Três"]),
    ]
    assert listas[0].where == f"{ITEM}#p1l5"


def test_words_the_text_of_the_file_glues_are_counted_and_not_parted() -> None:
    clean = ler(*TITULO, *CORVO, *FIM)
    glued = ler(*TITULO, *CORVO[:-1], "Pessoa FictíciaeTrês.", *FIM)

    assert glued[1].nomes == ["Pessoa FictíciaeTrês"]
    assert "nota nomes" not in notas_dos_eleitos(clean)
    note = notas_dos_eleitos(glued)["nota nomes"]
    assert "do ficheiro: 1." in note
    assert "Pessoa" not in note


def test_the_awkward_lines_of_the_maps_are_read() -> None:
    first = (
        *TITULO,
        "Círculo do Corvo",
        "PPD -PSD — Partido Social -Democrata (1):",
        "Pessoa San -Fictícia.",
        "PCP -PEV — CDU — Coligação Democrática Unitá-",
        "ria (1):",
        "Pessoa Fictícia com um Nome Compri-",
        "do.",
        "PPM.CDS -PP — Mais Corvo (1):",
        "Pessoa Fictícia",
        "Em Duas Linhas.",
        "Círculo das Flores",
        # The map of 1996 lacks a dash after one sigla and a full stop after one name.
        "PPD/PSD Partido Social-Democrata (2):",
        "Pessoa Sem Ponto.",
    )
    second = (
        "N.º 215 4 de novembro de 2020 Pág. 26-(3)",
        "Diário da República, 1.ª série",
        "Pessoa Também Sem",
        "B. E. — Bloco de Esquerda (1):",
        "Pessoa do Bloco.",
        "10 — Círculo Regional de Compensação (1)",
        "PS — Partido Socialista (1):",
        "Pessoa da Compensação.",
        "Mapa oficial dos resultados",
        "PS — Partido Socialista.",
    )

    assert lidos(ler_mapa(["\n".join(first), "\n".join(second)], "Açores", ITEM)) == [
        ("Corvo", "PPD-PSD", ["Pessoa San-Fictícia"]),
        ("Corvo", "PCP-PEV", ["Pessoa Fictícia com um Nome Comprido"]),
        ("Corvo", "PPM.CDS-PP", ["Pessoa Fictícia Em Duas Linhas"]),
        ("Flores", "PPD/PSD", ["Pessoa Sem Ponto", "Pessoa Também Sem"]),
        ("Flores", "B. E.", ["Pessoa do Bloco"]),
        (COMPENSACAO, "PS", ["Pessoa da Compensação"]),
    ]


def test_a_file_with_both_regions_gives_each_its_elected() -> None:
    madeira = (
        "Relação dos deputados eleitos para a Assembleia Legislativa Regional da Madeira.",
        "1 — Círculo eleitoral da Calheta (1)",
        "PS — Partido Socialista (1):",
        "Pessoa da Calheta.",
        *FIM,
    )
    text = (*madeira, *TITULO, *CORVO, *FIM)

    assert [x.circulo for x in ler(*text)] == ["Corvo", "Corvo"]
    assert [x.circulo for x in ler(*text, regiao="Madeira")] == ["Calheta"]


@pytest.mark.parametrize(
    ("linhas", "message"),
    [
        ((*TITULO, *CORVO[:3], *FIM), "1 names for the 2 the list elected"),
        ((*TITULO, *CORVO, "Pessoa a Mais.", *FIM), "a name more than the list elected"),
        ((*TITULO, CORVO[0].replace("3", "4"), *CORVO[1:], *FIM), "3 elected, not 4"),
        ((*TITULO, *CORVO, *CORVO, *FIM), "a constituency for the second time"),
        ((*TITULO, *CORVO, *CORVO[1:3], *FIM), "a list for the second time"),
        ((*TITULO, *CORVO, *FIM, *CORVO, *FIM), "are in the file twice"),
        ((*CORVO, *FIM), "under no title of a region"),
        (TITULO, "no elected of Açores"),
        ((*TITULO, CORVO[0], "PS — Partido Socialista", *FIM), "heading of a list does not end"),
        ((*TITULO, *CORVO[:2], "Pessoa 1234.", *FIM), "not a name"),
        ((*TITULO, *CORVO[:2], "Pessoa-", "Fictícia.", *FIM), "a hyphen at the end of a line"),
        ((*TITULO, *CORVO[:2], "Pessoa", "Muito", "Muito", "Longa.", *FIM), "too many lines"),
        (
            (*TITULO, *(f"Círculo da Ilha {chr(65 + n)}" for n in range(21)), *FIM),
            "more constituencies than a region has",
        ),
        (
            (
                *TITULO,
                "Círculo do Corvo",
                *(f"{chr(65 + n // 26)}{chr(65 + n % 26)} — Lista (0):" for n in range(151)),
                *FIM,
            ),
            "more lists than a region elects from",
        ),
    ],
)
def test_what_does_not_add_up_fails_and_quotes_no_name(linhas: Sequence[str], message: str) -> None:
    with pytest.raises(ParseError, match=message) as caught:
        ler(*linhas)
    assert "Pessoa" not in str(caught.value)


D1984 = date(1984, 10, 14)
LIVRO: tuple[tuple[str, ...], ...] = (
    ("RESULTADOS ELEIT", "ORAIS"),
    ("ASSEMBLEIAS LEGISLATIVAS REGIONAIS",),
    ("MADEIRA",),
    ("CDS-PP", "Pessoa Fictícia Um"),
    ("(1)",),
    ("PPD/PSD", "P", "essoa Fictícia Dois"),
    ("(3)", "Pessoa Fictícia Três"),
    ("(4)",),
    ("14 OUTUBRO 1984", "CANDIDATOS ELEITOS", "Pessoa Fictícia Quatro"),
    ("70",),
)


def test_the_book_gives_the_elected_of_the_region_by_list() -> None:
    listas, total = ler_livro([(("x",),), LIVRO], "Madeira", D1984, ITEM)

    assert total == 4
    assert lidos(listas) == [
        (None, "CDS-PP", ["Pessoa Fictícia Um"]),
        (
            None,
            "PPD/PSD",
            ["Pessoa Fictícia Dois", "Pessoa Fictícia Três", "Pessoa Fictícia Quatro"],
        ),
    ]


def trocada(old: tuple[str, ...], *new: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    """Return the page with one line put in the place of another, or taken out."""
    assert old in LIVRO
    return tuple(line for was in LIVRO for line in (new if was == old else (was,)))


def test_the_total_of_the_region_is_returned_as_printed() -> None:
    _, total = ler_livro([trocada(("(4)",), ("(5)",))], "Madeira", D1984, ITEM)
    assert total == 5


@pytest.mark.parametrize(
    ("page", "message"),
    [
        (trocada(("(1)",), ("(2)",)), "1 names for the 2 a list elected"),
        (trocada(("(1)",)), "does not say how many it elected"),
        (trocada(("(4)",)), "no single region, day and total"),
        (trocada(("MADEIRA",)), "no single region, day and total"),
        (trocada(("MADEIRA",), ("Pessoa Solta",)), "a name under no list"),
        (trocada(("PPD/PSD", "P", "essoa Fictícia Dois"), ("CDS-PP", "Pessoa Dois")), "or twice"),
        (trocada(("MADEIRA",), ("AÇORES",)), "0 pages of the elected"),
        (trocada(LIVRO[8], ("31 FEVEREIRO 1984", "CANDIDATOS ELEITOS")), "does not exist"),
        (trocada(LIVRO[8], ("14 OUTONO 1984", "CANDIDATOS ELEITOS")), "unknown month"),
        (trocada(LIVRO[3], ("CDS-PP", *["Pessoa"] * 200)), "201 cells in a line"),
    ],
)
def test_a_page_of_the_book_that_does_not_add_up_fails(
    page: tuple[tuple[str, ...], ...], message: str
) -> None:
    with pytest.raises(ParseError, match=message) as caught:
        ler_livro([page], "Madeira", D1984, ITEM)
    assert "Pessoa" not in str(caught.value)
