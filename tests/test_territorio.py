"""Tests for the territory reference list and the resolution of source rows."""

from __future__ import annotations

import copy
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from conftest import load_tables

from eleicoes_pt.model import ParseError
from eleicoes_pt.territorio import (
    ACORES,
    MADEIRA,
    PAIS,
    Referencia,
    TerritorioError,
    chave_nome,
    parse_ine,
    read_ine,
)

DIA = date(2021, 12, 31)


def rows() -> list[list[object]]:
    return copy.deepcopy(next(iter(load_tables("ine_codigos_2021.json").values())))


@pytest.fixture(scope="module")
def ref() -> Referencia:
    return Referencia(parse_ine(rows(), DIA, "ine.xlsx#Compara"))


def test_list_has_three_ine_levels_and_the_project_aggregates(ref: Referencia) -> None:
    levels = Counter(t.nivel for t in ref.por_id.values())
    assert (levels["pais"], levels["regiao"], levels["distrito"], levels["ilha"]) == (1, 2, 18, 11)
    assert ref.contar("concelho") == levels["concelho"] > 10
    aljustrel = ref.por_id["020100"]
    assert (aljustrel.sistema, aljustrel.codigo, aljustrel.nivel, aljustrel.nome) == (
        "INE",
        "0201",
        "concelho",
        "Aljustrel",
    )
    assert aljustrel.pai_id == "020000"
    assert aljustrel.fonte_local is not None and aljustrel.fonte_local.startswith("ine.xlsx#")
    assert ref.por_id["020102"].pai_id == "020100"
    assert ref.por_id["020000"].pai_id == PAIS
    assert ref.por_id["310000"].pai_id == MADEIRA
    assert ref.por_id["490000"].pai_id == ACORES
    assert (ref.por_id[PAIS].sistema, ref.por_id[PAIS].pai_id) == ("APP", None)
    assert ref.por_id["0302FB"].nome == "União das freguesias de Negreiros e Chavão"


def test_unexpected_lists_fail_loudly() -> None:
    with pytest.raises(ParseError, match="no column for 2031-12-31"):
        parse_ine(rows(), date(2031, 12, 31), "f")
    with pytest.raises(ParseError, match="no data rows"):
        parse_ine(rows()[:2], DIA, "f")

    broken = rows()
    broken[1][0] = "Code"
    with pytest.raises(ParseError, match="unexpected header"):
        parse_ine(broken, DIA, "f")

    broken = rows()
    broken.append(list(broken[-1]))
    with pytest.raises(ParseError, match="appears twice"):
        parse_ine(broken, DIA, "f")

    for bad in ("1", "99", "0101A", "01-01"):
        broken = rows()
        broken[2][14] = bad
        with pytest.raises(ParseError, match="unexpected"):
            parse_ine(broken, DIA, "f")

    broken = [r for r in rows() if len(r) < 15 or r[14] != "0201"]
    with pytest.raises(ParseError, match="without their parent"):
        parse_ine(broken, DIA, "f")


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("UNIÃO DAS FREGUESIAS DE ALJUSTREL E RIO DE MOINHOS", "Aljustrel e Rio de Moinhos"),
        ("CALHETA (R.A.M.)", "Calheta"),
        ("LAGOA (R.A.A)", "Lagoa"),
        ("GUADALUPE (R.A.AÇORES)", "Guadalupe"),
        ("TOPO (NOSSA SENHORA DO ROSÁRIO)(R.A.AÇORES)", "Topo (Nossa Senhora do Rosário)"),
        ("União de freguesias da cidade de Santarém", "CIDADE DE SANTARÉM"),
        ("São João do Peso", "SAO JOAO DO PESO"),
    ],
)
def test_spellings_of_the_same_name_share_a_key(one: str, other: str) -> None:
    assert chave_nome(one) == chave_nome(other)


def test_different_names_keep_different_keys() -> None:
    assert chave_nome("Vila de Rei") != chave_nome("Vila Real")
    assert chave_nome("União das freguesias de Aljustrel e Rio de Moinhos") != chave_nome(
        "Aljustrel"
    )


def test_a_valid_code_is_accepted(ref: Referencia) -> None:
    alias = ref.resolver("051000", "VILA DE REI", "concelho", None, "w")
    assert (alias.territorio_id, alias.metodo, alias.nome_confere) == ("051000", "codigo", True)
    alias = ref.resolver(
        "0302FB", "UNIÃO DAS FREGUESIAS DE NEGREIROS E CHAVÃO", "freguesia", "030200", "w"
    )
    assert (alias.territorio_id, alias.metodo, alias.nome_confere) == ("0302FB", "codigo", True)
    # A valid code under the right parent is kept even if the name is spelt in another way.
    alias = ref.resolver("051002", "S. JOÃO DO PEZO", "freguesia", "051000", "w")
    assert (alias.territorio_id, alias.metodo, alias.nome_confere) == ("051002", "codigo", False)


def test_an_invalid_code_is_resolved_by_name_within_the_parent(ref: Referencia) -> None:
    # The 2017 official map prints district codes on the rows of Aljustrel.
    alias = ref.resolver("030000", "ALJUSTREL", "concelho", None, "w")
    assert (alias.territorio_id, alias.metodo) == ("020100", "nome")
    alias = ref.resolver("050000", "ERVIDEL", "freguesia", "020100", "w")
    assert (alias.territorio_id, alias.metodo, alias.nome_confere) == ("020102", "nome", True)
    # A valid freguesia code of another concelho is not accepted either.
    alias = ref.resolver("051001", "MESSEJANA", "freguesia", "020100", "w")
    assert (alias.territorio_id, alias.metodo) == ("020103", "nome")


def test_nothing_is_resolved_by_guessing(ref: Referencia) -> None:
    with pytest.raises(TerritorioError, match="matches 0 territories"):
        ref.resolver("030000", "ATLÂNTIDA", "concelho", None, "w")
    with pytest.raises(TerritorioError, match="matches 0 territories"):
        ref.resolver("050000", "ERVIDEL", "freguesia", "051000", "w")
    # A valid code whose name is the name of another territory of the same concelho.
    with pytest.raises(TerritorioError, match="but the name"):
        ref.resolver("020102", "MESSEJANA", "freguesia", "020100", "w")


def test_printed_codes_of_the_provisional_source(ref: Referencia) -> None:
    assert ref.por_codigo("500000", ("pais",), "w") == PAIS
    assert ref.por_codigo("300000", ("regiao",), "w") == MADEIRA
    assert ref.por_codigo("400000", ("regiao",), "w") == ACORES
    assert ref.por_codigo("010000", ("distrito",), "w") == "010000"
    assert ref.por_codigo("051002", ("freguesia",), "w") == "051002"
    with pytest.raises(TerritorioError, match="is not a known concelho"):
        ref.por_codigo("051002", ("concelho",), "w")
    with pytest.raises(TerritorioError, match="is not a known freguesia"):
        ref.por_codigo("999999", ("freguesia",), "w")


def test_read_ine_reads_the_single_sheet(tmp_path: Path, xlsx: Callable[..., Path]) -> None:
    path = xlsx(tmp_path / "ine.xlsx", {"Compara 1960-2021": rows()})
    found = read_ine(path, DIA, "ine/codigos.xlsx")
    assert len(found) == len(parse_ine(rows(), DIA, "f"))
    assert found[-1].territorio_id == "PT-30"
    two = xlsx(tmp_path / "two.xlsx", {"a": rows(), "b": rows()})
    with pytest.raises(ParseError, match="expected one sheet"):
        read_ine(two, DIA, "ine/codigos.xlsx")
