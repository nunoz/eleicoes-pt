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
    Alias,
    Pedido,
    Referencia,
    Territorio,
    TerritorioError,
    chave_nome,
    parse_ine,
    parse_listas,
    parse_revisao,
    read_ine,
    read_revisao,
    territorios_de,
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


def tie(
    ref: Referencia,
    nivel: str,
    *rows: tuple[str, str, str | None],
    sistema: str = "CNE",
    antigo: bool = False,
) -> list[tuple[str, str, bool]]:
    pedidos = [Pedido(code, name, parent, f"w{i}") for i, (code, name, parent) in enumerate(rows)]
    found = ref.resolver_grupo(pedidos, nivel, sistema=sistema, antigo=antigo)
    return [(a.territorio_id, a.metodo, a.nome_confere) for a in found]


def test_a_valid_code_is_accepted(ref: Referencia) -> None:
    assert tie(ref, "concelho", ("051000", "VILA DE REI", None)) == [("051000", "codigo", True)]
    assert tie(
        ref, "freguesia", ("0302FB", "UNIÃO DAS FREGUESIAS DE NEGREIROS E CHAVÃO", "030200")
    ) == [("0302FB", "codigo", True)]
    # A valid code under the right parent is kept when the name is no other territory's.
    assert tie(ref, "freguesia", ("051002", "S. JOÃO DO PEZO", "051000")) == [
        ("051002", "codigo", False)
    ]


def test_an_invalid_code_is_resolved_by_name_within_the_parent(ref: Referencia) -> None:
    # The 2017 official map prints district codes on the rows of Aljustrel.
    assert tie(ref, "concelho", ("030000", "ALJUSTREL", None)) == [("020100", "nome", True)]
    assert tie(ref, "freguesia", ("050000", "ERVIDEL", "020100")) == [("020102", "nome", True)]
    # A valid freguesia code of another concelho is not accepted either.
    assert tie(ref, "freguesia", ("051001", "MESSEJANA", "020100")) == [("020103", "nome", True)]


def test_the_name_prevails_over_a_code_that_names_another_territory(ref: Referencia) -> None:
    # Two rows with their codes swapped: each name is the name of exactly one freguesia.
    assert tie(
        ref,
        "freguesia",
        ("020102", "MESSEJANA", "020100"),
        ("020103", "ERVIDEL", "020100"),
    ) == [("020103", "nome", True), ("020102", "nome", True)]
    # A row whose name says nothing keeps its code only if no other row claimed it.
    rows_ = (("020102", "ERVIDEL", "020100"), ("020102", "LUGAR SEM NOME NA LISTA", "020100"))
    assert tie(ref, "freguesia", *rows_) == [
        ("020102", "codigo", True),
        ("CN020102", "fonte", True),
    ]
    with pytest.raises(TerritorioError, match="unknown coding system"):
        tie(ref, "freguesia", *rows_, sistema="?")


def test_nothing_is_resolved_by_guessing(ref: Referencia) -> None:
    with pytest.raises(TerritorioError, match="is not a concelho of the reference list"):
        tie(ref, "concelho", ("030000", "ATLÂNTIDA", None))
    with pytest.raises(TerritorioError, match="resolve to the same territory 020102"):
        tie(ref, "freguesia", ("020102", "ERVIDEL", "020100"), ("999999", "Ervidel", "020100"))
    # A freguesia of another concelho is not found by its name here: the source defines it.
    assert tie(ref, "freguesia", ("050000", "ERVIDEL", "051000"), sistema="SGMAI") == [
        ("SG050000", "fonte", True)
    ]
    assert ref.obter("SG050000").pai_id == "051000"
    assert ref.obter("SG050000").sistema == "SGMAI"
    with pytest.raises(TerritorioError, match="unknown territory"):
        ref.obter("999999")


def test_aggregate_rows_go_by_level_and_name(ref: Referencia) -> None:
    assert ref.agregado("pais", "Território Nacional", "w").territorio_id == PAIS
    assert ref.agregado("regiao", "Madeira", "w").territorio_id == MADEIRA
    assert ref.agregado("regiao", "Região Autónoma dos Açores", "w").territorio_id == ACORES
    assert ref.agregado("regiao", "Açores", "w").metodo == "agregado"
    with pytest.raises(TerritorioError, match="is not a known regiao"):
        ref.agregado("regiao", "Atlântida", "w")
    assert tie(ref, "distrito", ("010000", "Aveiro", None)) == [("010000", "codigo", True)]


# --- lists of several dates, on a small table written here ---------------------------

D70, D81, D91 = date(1970, 12, 31), date(1981, 12, 31), date(1991, 12, 31)


def historic_rows() -> list[list[object]]:
    """A comparison sheet with three dates; the islands are recoded between 1970 and 1981."""
    head = ["1970-12-31", "", "", "1981-12-31", "", "1991-12-31", ""]
    labels = [
        "Código",
        "Código técnico",
        "Designação",
        "Código",
        "Designação",
        "Código",
        "Designação",
    ]
    data: list[list[object]] = [
        ["11", "x", "Lisboa", "11", "Lisboa", "11", "Lisboa"],
        ["1110", "x", "Oeiras", "1110", "Oeiras", "1110", "Oeiras"],
        ["111001", "x", "Amadora", "", "", "", ""],
        ["111002", "x", "Barcarena", "111002", "Barcarena", "111002", "Barcarena"],
        ["111003", "x", "Carnaxide", "111003", "Carnaxide", "111003", "Carnaxide"],
        ["", "", "", "", "", 111004.0, "Algés"],
        ["", "", "", "21", "Ilha de Santa Maria", "21", "Ilha de Santa Maria"],
        ["2101", "x", "Lagoa", "2901", "Lagoa", "2901", "Lagoa"],
        ["210101", "x", "Água de Pau", "290101", "Água de Pau", "290101", "Água de Pau"],
        ["", "", "", "29", "Ilha de São Miguel", "29", "Ilha de São Miguel"],
        ["", "", "", "2101", "Vila do Porto", "2101", "Vila do Porto"],
        ["", "", "", "210101", "Almagreira", "210101", "Almagreira"],
        ["", "", "", "290102", "Cabouco", "290102", "Cabouco"],
    ]
    return [list[object](head), list[object](labels), *data]


@pytest.fixture
def old() -> Referencia:
    listas = parse_listas(historic_rows(), "ine.xlsx#Compara")
    return Referencia(territorios_de(listas, D81), listas, D81)


def test_every_date_column_is_a_list_and_rows_align_them() -> None:
    listas = parse_listas(historic_rows(), "ine.xlsx#Compara")
    assert sorted(listas.colunas) == [D70, D81, D91]
    assert listas.colunas[D70]["210100"].nome == "Lagoa"
    assert listas.colunas[D91]["111004"].codigo == "111004"  # a code stored as a number
    assert listas.traducao(D70, D81)["210101"] == "290101"
    assert "111001" not in listas.traducao(D70, D81)
    levels = Counter(t.nivel for t in territorios_de(listas, D81))
    assert (levels["ilha"], levels["concelho"], levels["freguesia"]) == (2, 3, 5)
    with pytest.raises(ParseError, match="no column for 2001-12-31"):
        territorios_de(listas, date(2001, 12, 31))


def test_island_codes_of_1970_are_translated_through_the_ine_row(old: Referencia) -> None:
    # 2101 is Lagoa in the codes of 1970 and Vila do Porto in the list of 1981.
    assert tie(old, "concelho", ("210100", "Lagoa", None), sistema="SGMAI", antigo=True) == [
        ("290100", "codigo-1970", True)
    ]
    assert tie(old, "concelho", ("210100", "Vila do Porto", None), sistema="SGMAI") == [
        ("210100", "codigo", True)
    ]
    found = tie(
        old,
        "freguesia",
        ("210101", "Água de Pau", "290100"),
        ("210102", "Cabouco", "290100"),  # created after 1970: no translation, found by name
        ("210103", "Ribeira Chã", "290100"),  # in no list: defined by the source
        sistema="SGMAI",
        antigo=True,
    )
    assert found == [
        ("290101", "codigo-1970", True),
        ("290102", "nome", True),
        ("SG210103", "fonte", True),
    ]
    # Without the old scheme the same code is the freguesia the list gives it to.
    assert tie(old, "freguesia", ("210101", "Almagreira", "210100"), sistema="SGMAI") == [
        ("210101", "codigo", True)
    ]


def test_a_freguesia_of_another_date_is_taken_from_that_list(old: Referencia) -> None:
    found = tie(
        old,
        "freguesia",
        ("111001", "Amadora", "111000"),  # abolished before 1981
        ("111004", "Algés", "111000"),  # created after 1981
        ("111002", "Barcarena", "111000"),
        sistema="SGMAI",
    )
    assert found == [
        ("111001", "outra-data", True),
        ("111004", "outra-data", True),
        ("111002", "codigo", True),
    ]
    amadora = old.obter("111001")
    assert (amadora.sistema, amadora.pai_id, amadora.nome) == ("INE", "111000", "Amadora")
    assert amadora.fonte_local == "ine.xlsx#Compara!5 (1970-12-31)"
    assert "111001" in old.extra and "111001" not in old.por_id
    # The same row tied again (another organ of the same source) is the same territory.
    assert tie(old, "freguesia", ("111001", "Amadora", "111000"), sistema="SGMAI") == [
        ("111001", "outra-data", True)
    ]
    # A district of 1970 no list has is defined by the source, under the country.
    assert tie(
        old, "distrito", ("210000", "Ponta Delgada", None), sistema="SGMAI", antigo=True
    ) == [("SG210000", "fonte", True)]
    assert old.obter("SG210000").pai_id == PAIS
    with pytest.raises(TerritorioError, match="is 'Ponta Delgada' elsewhere in the source"):
        tie(old, "distrito", ("210000", "Horta", None), sistema="SGMAI", antigo=True)


def test_an_ambiguous_name_is_an_error() -> None:
    rows_ = historic_rows()
    rows_.append(["", "", "", "111005", "Barcarena", "", ""])
    listas = parse_listas(rows_, "ine.xlsx#Compara")
    ref = Referencia(territorios_de(listas, D81), listas, D81)
    with pytest.raises(TerritorioError, match="matches 2 freguesias"):
        tie(ref, "freguesia", ("111099", "Barcarena", "111000"), sistema="SGMAI")
    assert tie(ref, "freguesia", ("111005", "Barcarena", "111000")) == [("111005", "codigo", True)]


@pytest.mark.parametrize(
    ("row", "cell", "value", "message"),
    [
        (1, 0, "Code", "unexpected header"),
        (2, 0, "1", "unexpected code '1'"),
        (2, 2, "", "code 11 without a name"),
        (4, 0, "1110", "code 1110 appears twice"),
    ],
)
def test_unexpected_comparison_sheets_fail(row: int, cell: int, value: str, message: str) -> None:
    rows_ = historic_rows()
    rows_[row][cell] = value
    with pytest.raises(ParseError, match=message):
        parse_listas(rows_, "f")


def test_comparison_sheet_needs_its_columns_and_rows() -> None:
    with pytest.raises(ParseError, match="no data rows"):
        parse_listas(historic_rows()[:2], "f")
    rows_ = historic_rows()
    rows_[0] = ["" for _ in rows_[0]]
    with pytest.raises(ParseError, match="no date columns"):
        parse_listas(rows_, "f")
    rows_ = historic_rows()
    rows_[1][2] = "Nome"
    with pytest.raises(ParseError, match="unexpected columns for 1970-12-31"):
        parse_listas(rows_, "f")
    rows_ = historic_rows()
    del rows_[8]  # the island of Santa Maria: its concelho is left without a parent
    with pytest.raises(ParseError, match="territories without their parent"):
        territorios_de(parse_listas(rows_, "f"), D81)


def revision_rows() -> list[list[object]]:
    return [
        ["Código da Divisão Administrativa/Revisão 2025"],
        [],
        ["Nota explicativa"],
        ["Distrito (DT)", "Município (MN)", "Freguesia (FR)", "Designação", "Abreviatura"],
        ["03", "", "", "Braga", "Braga"],
        ["03", "02", "", "Barcelos", "Barcelos"],
        ["03", "02", "FA", "União das freguesias de Milhazes", "Milhazes"],
        ["49", "", "", "Ilha do Corvo", "Corvo"],
        ["49", "01", "", "Corvo", "Corvo"],
        [],
    ]


def test_single_date_revision_is_read(tmp_path: Path, xlsx: Callable[..., Path]) -> None:
    found = {t.territorio_id: t for t in parse_revisao(revision_rows(), "ine.xlsx#CSE")}
    assert found["0302FA"].pai_id == "030200"
    assert (found["490000"].nivel, found["490000"].pai_id) == ("ilha", ACORES)
    assert found["030200"].fonte_local == "ine.xlsx#CSE!6"
    assert len(found) == 3 + 5
    path = xlsx(tmp_path / "rev.xlsx", {"CSE": revision_rows()})
    assert len(read_revisao(path, "ine/rev.xlsx")) == 8
    with pytest.raises(ParseError, match="expected one sheet"):
        read_revisao(xlsx(tmp_path / "two.xlsx", {"a": revision_rows(), "b": []}), "x")

    for index, cells, message in (
        (3, ["DT", "MN", "FR", "Nome"], "no header row"),
        (5, ["03", "", "FA", "Sem município"], "unexpected row"),
        (5, ["03", "02", "", ""], "unexpected row"),
        (6, ["03", "02", "", "Barcelos outra vez"], "appears twice"),
        (4, ["04", "", "", "Bragança"], "territories without their parent"),
    ):
        rows_ = revision_rows()
        rows_[index] = list(cells)
        with pytest.raises(ParseError, match=message):
            parse_revisao(rows_, "f")


def test_read_ine_reads_the_single_sheet(tmp_path: Path, xlsx: Callable[..., Path]) -> None:
    path = xlsx(tmp_path / "ine.xlsx", {"Compara 1960-2021": rows()})
    found = read_ine(path, DIA, "ine/codigos.xlsx")
    assert len(found) == len(parse_ine(rows(), DIA, "f"))
    assert found[-1].territorio_id == "PT-30"
    two = xlsx(tmp_path / "two.xlsx", {"a": rows(), "b": rows()})
    with pytest.raises(ParseError, match="expected one sheet"):
        read_ine(two, DIA, "ine/codigos.xlsx")


def test_a_territory_another_source_defined_is_found_by_its_name(ref: Referencia) -> None:
    abroad = ref.agregado("estrangeiro", "", "f!1").territorio_id
    europa = ref.da_fonte(Pedido("810000", "Europa", abroad, "f!2"), "continente", sistema="SGMAI")
    assert ref.ja_definido("continente", "EUROPA", "g!1") == Alias(
        europa.territorio_id, "nome", True
    )
    assert ref.ja_definido("continente", "Fora da Europa", "g!2") is None
    assert ref.ja_definido("pais-estrangeiro", "Europa", "g!3") is None
    ref.da_fonte(Pedido("21", "Europa", abroad, "h!1"), "continente", sistema="CNE")
    with pytest.raises(TerritorioError, match="'Europa' names 2 continentes of the act"):
        ref.ja_definido("continente", "Europa", "g!4")


def test_a_code_under_another_name_is_a_territory_of_its_own_only_if_asked(
    ref: Referencia,
) -> None:
    abroad = ref.agregado("estrangeiro", "", "f!1").territorio_id
    first = ref.da_fonte(
        Pedido("810899", "Restantes Postos", abroad, "f!2"), "consulado", sistema="SGMAI"
    )
    again = Pedido("810899", "Postos Consulares", abroad, "g!2")
    with pytest.raises(TerritorioError, match="810899 is 'Restantes Postos' elsewhere"):
        ref.da_fonte(again, "consulado", sistema="SGMAI")
    other = ref.da_fonte(again, "consulado", sistema="SGMAI", variante="R")
    assert (first.territorio_id, other.territorio_id) == ("SG-E810899", "SG-E810899-R")
    assert ref.obter(other.territorio_id).codigo == "810899"
    # The same name under the same code is the same territory, variant or not.
    same = Pedido("810899", "RESTANTES POSTOS", abroad, "g!3")
    assert ref.da_fonte(same, "consulado", sistema="SGMAI", variante="R") == first
    third = Pedido("810899", "Outros Postos", abroad, "h!2")
    with pytest.raises(TerritorioError, match="810899 is 'Postos Consulares' elsewhere"):
        ref.da_fonte(third, "consulado", sistema="SGMAI", variante="R")


def test_a_territory_another_source_defined_is_found_by_its_code() -> None:
    ref = _homonyms()
    pedido = Pedido("510000", "Circulo Compensação", "PT-20", "f!1")
    circle = ref.da_fonte(pedido, "circulo", sistema="SGMAI")
    assert ref.ja_definido("circulo", "Compensação", "g!1") is None
    # The same body uses the same code, whatever it calls the constituency.
    assert ref.ja_definido_com_codigo("circulo", "510000", "SGMAI") == Alias(
        circle.territorio_id, "codigo", False
    )
    assert ref.ja_definido_com_codigo("circulo", "510000", "CNE") is None
    assert ref.ja_definido_com_codigo("continente", "510000", "SGMAI") is None


def _homonyms() -> Referencia:
    lagoa = [
        Territorio("08", "INE", "08", "distrito", "Faro", None, "f!1"),
        Territorio("0806", "INE", "0806", "concelho", "Lagoa", "08", "f!2"),
        Territorio("42", "INE", "42", "ilha", "Ilha de São Miguel", "PT-20", "f!3"),
        Territorio("4201", "INE", "4201", "concelho", "Lagoa", "42", "f!4"),
        Territorio("4203", "INE", "4203", "concelho", "Nordeste", "42", "f!5"),
        Territorio("PT-20", "APP", "PT-20", "regiao", "Região Autónoma dos Açores", None, None),
    ]
    return Referencia(lagoa)


def test_a_row_without_a_code_is_tied_by_its_name_and_what_is_above_it() -> None:
    ref = _homonyms()
    assert ref.por_nome("concelho", "NORDESTE", None, "f!1") == Alias("4203", "nome", True)
    assert ref.por_nome("concelho", "Lagoa", "Faro", "f!2") == Alias("0806", "nome", True)
    # A region answers to its short name, two levels up.
    assert ref.por_nome("concelho", "Lagoa", "Açores", "f!3") == Alias("4201", "nome", True)
    for above in (None, "Beja"):
        with pytest.raises(TerritorioError, match="'Lagoa' under .* names [02] concelhos"):
            ref.por_nome("concelho", "Lagoa", above, "f!4")
    with pytest.raises(TerritorioError, match="'Tavira' under 'Faro' names 0 concelhos"):
        ref.por_nome("concelho", "Tavira", "Faro", "f!5")


def test_an_island_is_tied_by_its_name_without_the_word_ilha() -> None:
    ref = Referencia(
        [
            Territorio("PT-20", "APP", "PT-20", "regiao", "Região Autónoma dos Açores", None, None),
            Territorio("PT-30", "APP", "PT-30", "regiao", "Região Autónoma da Madeira", None, None),
            Territorio("43", "INE", "43", "ilha", "Ilha Terceira", "PT-20", None),
            Territorio("48", "INE", "48", "ilha", "Ilha das Flores", "PT-20", None),
            Territorio("41", "INE", "41", "ilha", "Ilha de Santa Maria", "PT-20", None),
            Territorio("31", "INE", "31", "ilha", "Ilha da Madeira", "PT-30", None),
        ]
    )

    assert ref.ilha("Terceira", "PT-20", "f#1") == Alias("43", "nome", True)
    assert ref.ilha("FLORES", "PT-20", "f#2") == Alias("48", "nome", True)
    assert ref.ilha("Santa Maria", "PT-20", "f#3") == Alias("41", "nome", True)
    with pytest.raises(TerritorioError, match="'Madeira' names 0 islands of PT-20"):
        ref.ilha("Madeira", "PT-20", "f#4")
    with pytest.raises(TerritorioError, match="'Maria' names 0 islands"):
        ref.ilha("Maria", "PT-20", "f#5")


def _parishes() -> Referencia:
    braga = [
        Territorio("0303", "INE", "0303", "concelho", "Braga", None, "f!1"),
        Territorio("030301", "INE", "030301", "freguesia", "Adaúfe", "0303", "f!2"),
        Territorio("030343", "INE", "030343", "freguesia", "Braga (Sé)", "0303", "f!3"),
        Territorio("030345", "INE", "030345", "freguesia", "Braga (São Vicente)", "0303", "f!4"),
        Territorio("030346", "INE", "030346", "freguesia", "Penso (São Vicente)", "0303", "f!5"),
        Territorio("0304", "INE", "0304", "concelho", "Cabeceiras de Basto", None, "f!6"),
        Territorio("030401", "INE", "030401", "freguesia", "Sé", "0304", "f!7"),
    ]
    return Referencia(braga)


def test_a_freguesia_named_without_a_code_is_found_within_its_concelho() -> None:
    ref = _parishes()
    assert ref.freguesia_por_nome("0303", "ADAÚFE", "f!1") == Alias("030301", "nome", True)
    # The part the list gives in brackets, where one freguesia of the concelho alone has it.
    assert ref.freguesia_por_nome("0303", "Sé", "f!2") == Alias("030343", "nome", False)
    assert ref.freguesia_por_nome("0304", "Sé", "f!3") == Alias("030401", "nome", True)
    with pytest.raises(TerritorioError, match="'São Vicente' names 2 freguesias of 'Braga'"):
        ref.freguesia_por_nome("0303", "São Vicente", "f!4")
    with pytest.raises(TerritorioError, match="'Adaúfe' names 0 freguesias of 'Cabeceiras"):
        ref.freguesia_por_nome("0304", "Adaúfe", "f!5")


def test_a_printed_code_ties_a_freguesia_only_within_the_concelho_named(old: Referencia) -> None:
    ref = _parishes()
    assert ref.freguesia_por_codigo("0303", "030301") == Alias("030301", "codigo", False)
    # A code of another concelho, of another level or of no territory says nothing.
    assert ref.freguesia_por_codigo("0304", "030301") is None
    assert ref.freguesia_por_codigo("0303", "030300") is None
    assert ref.freguesia_por_codigo("0303", "039999") is None
    # A code of the island districts of 1970 is read as one.
    assert old.freguesia_por_codigo("290100", "210101") == Alias("290101", "codigo-1970", False)
    assert old.freguesia_por_codigo("210100", "210101") is None
