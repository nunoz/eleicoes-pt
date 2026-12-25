"""Tests for the row helpers shared by the parsers."""

from __future__ import annotations

import pytest

from eleicoes_pt.model import Parsed, ParseError, codigo_de, curto, inteiro, texto


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (10309.0, "010309"),
        (310802, "310802"),
        ("0302FB", "0302FB"),
        (" 0302fb ", "0302FB"),
        ("51002", "051002"),
    ],
)
def test_codigo_de_keeps_codes_as_text(value: object, expected: str) -> None:
    assert codigo_de(value, "here") == expected


@pytest.mark.parametrize("value", [True, 1.5, "", "ABCDEF", "03-02", 1234567, -1, None])
def test_codigo_de_refuses_what_is_not_a_code(value: object) -> None:
    with pytest.raises(ParseError, match="here"):
        codigo_de(value, "here")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("", None), ("  ", None), (0, 0), (12.0, 12), ("345", 345), (" 7 ", 7)],
)
def test_inteiro_reads_counts(value: object, expected: int | None) -> None:
    assert inteiro(value, "here") == expected


@pytest.mark.parametrize("value", [True, 1.5, -3, "(P)", "1,5", "12a", [1]])
def test_inteiro_refuses_what_is_not_a_count(value: object) -> None:
    with pytest.raises(ParseError, match="here"):
        inteiro(value, "here")


def test_texto_collapses_whitespace() -> None:
    assert texto("  São  João\ndo Peso ") == "São João do Peso"
    assert texto(None) == ""
    assert texto(12.0) == "12.0"


def test_parsed_extend_refuses_conflicting_notes() -> None:
    first = Parsed(notas={"apuramento": "provisorio"})
    first.extend(Parsed(notas={"apuramento": "provisorio", "atualizado": "hoje"}))
    assert first.notas == {"apuramento": "provisorio", "atualizado": "hoje"}
    with pytest.raises(ParseError, match="conflicting apuramento"):
        first.extend(Parsed(notas={"apuramento": "definitivo"}))


def test_source_text_is_quoted_and_cut_short_in_messages() -> None:
    assert curto("abc") == "'abc'"
    assert curto(["a", "b"]) == "\"['a', 'b']\""
    assert curto("x" * 40) == repr("x" * 40)
    assert curto("x" * 41) == repr("x" * 40 + "…")
    assert curto("x" * 500, limite=3) == "'xxx…'"
