"""Tests of the reader of those elected in the official map of 2009, printed in columns."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
import yaml
from conftest import pilot_data, write_manifest
from test_cne_mapa_al_quadros import dos_eleitos, quadros
from test_pdf_celulas import pdf

from eleicoes_pt import catalogue
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import BuildError, build
from eleicoes_pt.cne_mapa_al_colunas import (
    FORA_DE_COLUNA,
    LISTA_SEM_NOMES,
    NOME,
    NOMES_JUNTOS,
    SEM_LINHAS,
    SIGLAS,
    parse_celulas,
    parse_mapa,
    parse_retificacao,
)
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.pdf_celulas import ILEGIVEL_CHAR, Celula, celulas_das_paginas
from eleicoes_pt.validate import passou, validate

ATO, DIA = "al-2009-10-11", date(2009, 10, 11)
ITEM = "cne/al/2009/mapa_oficial.pdf"
# Where the columns of a block start, and how far apart its lines are.
C1, C2, C3, C4 = 51.3, 258.4, 471.2, 650.0
PASSO = 8.5
Linha = Sequence[tuple[float, str]]


def linha(y: float, *cells: tuple[float, str]) -> list[Celula]:
    """Return the cells of one row: every glyph is 4 points wide."""
    return [Celula(y, x, x + 4.0 * len(text), text) for x, text in cells]


def pagina(*rows: Linha, de: float = 60.0, passo: float = PASSO) -> list[Celula]:
    """Return a page with the rows one under the other; a row of ``()`` leaves a gap."""
    cells: list[Celula] = []
    y = de
    for row in rows:
        cells += linha(y, *row)
        y += passo
    return cells


TITULO: Linha = [(60.0, "Mapa oficial dos resultados das eleições gerais para os órgãos")]
TITULO_2: Linha = [(60.0, "das autarquias locais de 11 de Outubro de 2009")]
JORNAL: Linha = [
    (50.0, "Diário da República, 1.ª série — N.º 49 — 11 de Março de 2010"),
    (700.0, "852-(3)"),
]
RESULTADOS: tuple[Linha, ...] = (
    [(380.0, "I — Resultados")],
    [(370.0, "010000 — Aveiro")],
    [(58.0, "CÓD"), (110.0, "CONC"), (200.0, "FREG"), (258.0, "ÓRG"), (290.0, "PS")],
    [(54.0, "010100 ÁGUEDA"), (259.0, "CM"), (295.0, "1 000"), (325.0, "600")],
    [(380.0, "II — Percentagens e mandatos")],
    [(54.0, "010100 ÁGUEDA"), (259.0, "CM"), (295.0, "60,00"), (325.0, "4")],
)
ELEITOS: Linha = [(383.0, "III — Eleitos")]
AVEIRO: Linha = [(372.0, "010000 — Aveiro")]
COLUNAS: Linha = [(147.0, "CÓD"), (354.0, "CONC"), (550.0, "FREG"), (700.0, "ÓRG")]
FIM: tuple[Linha, ...] = (
    [(60.0, "Observações:")],
    [(60.0, "(1) Pessoa Ficticia Cem substituiu outro eleito.")],
    [(380.0, "ANEXO")],
    [(54.0, "010100 ÁGUEDA"), (249.0, "CM"), (431.0, "III"), (451.0, "GRUPO DE CIDADÃOS")],
)


def cm(codigo: str, concelho: str, orgao: str = "CM") -> Linha:
    return [(142.0, codigo), (347.0, concelho), (702.0, orgao)]


def af(codigo: str, concelho: str, freguesia: str) -> Linha:
    return [(142.0, codigo), (347.0, concelho), (545.0, freguesia), (703.0, "AF")]


AGUEDA: tuple[Linha, ...] = (
    cm("010100", "ÁGUEDA"),
    [(C1, "PPD/PSD"), (C2, "PS"), (C3, "PPD/PSD . CDS-PP")],
    [(C1, "PESSOA FICTICIA UM"), (C2, "PESSOA FICTICIA DOIS"), (C3, "PESSOA FICTICIA TRES")],
    [(C1, "PESSOA FICTICIA QUATRO"), (C2, "PESSOA DE FICTICIA CINCO")],
    [(C1, "PESSOA FICTICIA SEIS")],
    cm("010100", "ÁGUEDA", "AM"),
    [(C1, "PS"), (C2, "msp")],
    [(C1, "PESSOA FICTICIA SETE"), (C2, "PESSOA FICTICIA OITO")],
    af("010101", "ÁGUEDA", "AGADÃO"),
    [(C1, "PS")],
    [(C1, "PESSOA FICTICIA NOVE")],
)


def mapa(*blocos: Linha, antes: Sequence[Linha] = RESULTADOS) -> list[list[Celula]]:
    """Return the pages of a map: the title, the results of a district and its elected."""
    return [
        pagina(TITULO, TITULO_2),
        pagina(JORNAL, *antes, ELEITOS, AVEIRO, COLUNAS, *blocos, *FIM),
    ]


def ler(paginas: Sequence[Sequence[Celula]], dia: date = DIA) -> Parsed:
    return parse_celulas(paginas, ato_id=ATO, data_ato=dia, origem=ITEM)


def eleitos(parsed: Parsed) -> list[tuple[str, str, str | None, int, str]]:
    return [(e.orgao, e.codigo, e.sigla, e.ordem, e.nome) for e in parsed.eleitos]


def test_a_name_is_of_the_list_whose_sigla_starts_where_it_starts() -> None:
    parsed = ler(mapa(*AGUEDA))

    assert eleitos(parsed) == [
        ("CM", "001", "PPD/PSD", 1, "PESSOA FICTICIA UM"),
        ("CM", "001", "PPD/PSD", 2, "PESSOA FICTICIA QUATRO"),
        ("CM", "001", "PPD/PSD", 3, "PESSOA FICTICIA SEIS"),
        ("CM", "001", "PS", 1, "PESSOA FICTICIA DOIS"),
        ("CM", "001", "PS", 2, "PESSOA DE FICTICIA CINCO"),
        ("CM", "001", "PPD/PSD . CDS-PP", 1, "PESSOA FICTICIA TRES"),
        ("AM", "001", "PS", 1, "PESSOA FICTICIA SETE"),
        ("AM", "001", "msp", 1, "PESSOA FICTICIA OITO"),
        ("AF", "001-0001", "PS", 1, "PESSOA FICTICIA NOVE"),
    ]
    assert {e.ato_id for e in parsed.eleitos} == {ATO}
    assert parsed.eleitos[0].fonte_local == f"{ITEM}: page 2, 010100 CM"
    assert parsed.por_ler == [] and parsed.resultados == []


def test_a_block_names_its_place_and_keeps_the_code_the_map_prints() -> None:
    parsed = ler(mapa(*AGUEDA))

    assert [
        (p.orgao, p.nivel, p.codigo, p.nome, p.pai, p.acima, p.impresso) for p in parsed.lugares
    ] == [
        ("CM", "concelho", "001", "ÁGUEDA", None, "Aveiro", "010100"),
        ("AM", "concelho", "001", "ÁGUEDA", None, "Aveiro", "010100"),
        ("AF", "freguesia", "001-0001", "AGADÃO", "ÁGUEDA", "Aveiro", "010101"),
    ]
    assert parsed.lugares[2].fonte_local == f"{ITEM}: page 2, 010101 AF"


def test_the_notes_say_what_the_map_is_and_what_is_left_out() -> None:
    notas = ler(mapa(*AGUEDA)).notas

    assert notas["apuramento"] == "definitivo"
    assert "pela posição na página" in notas["nota eleitos"]
    assert notas["nota blocos"].startswith("0 blocos do mapa")
    assert "; 0 concelhos não têm" in notas["nota blocos"]
    assert notas["nota codigos"].startswith("O mapa imprime 0 códigos em dois cabeçalhos")
    assert notas["nota marcas"].startswith("O mapa assinala 0 nomes")


def test_a_block_with_more_lists_than_fit_goes_on_with_another_row_of_siglas() -> None:
    parsed = ler(
        mapa(
            cm("010100", "ÁGUEDA", "AM"),
            [(C1, "PS"), (C2, "PPD/PSD"), (C3, "CDS-PP"), (C4, "PCP-PEV")],
            [
                (C1, "PESSOA FICTICIA UM"),
                (C2, "PESSOA FICTICIA DOIS"),
                (C4, "PESSOA FICTICIA TRES"),
            ],
            [(C3, "PESSOA FICTICIA QUATRO")],
            (),
            [(C1, "B.E.")],
            [(C1, "PESSOA FICTICIA CINCO")],
            [(C1, "PESSOA FICTICIA SEIS")],
        )
    )

    assert eleitos(parsed) == [
        ("AM", "001", "PS", 1, "PESSOA FICTICIA UM"),
        ("AM", "001", "PPD/PSD", 1, "PESSOA FICTICIA DOIS"),
        ("AM", "001", "CDS-PP", 1, "PESSOA FICTICIA QUATRO"),
        ("AM", "001", "PCP-PEV", 1, "PESSOA FICTICIA TRES"),
        ("AM", "001", "B.E.", 1, "PESSOA FICTICIA CINCO"),
        ("AM", "001", "B.E.", 2, "PESSOA FICTICIA SEIS"),
    ]


def test_a_name_too_long_for_its_column_goes_on_set_in_on_the_next_line() -> None:
    parsed = ler(
        mapa(
            cm("010100", "ÁGUEDA"),
            [(C1, "PS"), (C2, "PPD/PSD")],
            [(C1, "PESSOA FICTICIA UM DE"), (C2, "PESSOA FICTICIA DOIS")],
            [(C1 + 8.5, "MUITOS NOMES"), (C2, "PESSOA FICTICIA TRES")],
            [(C1, "PESSOA FICTICIA QUATRO")],
        )
    )

    assert eleitos(parsed) == [
        ("CM", "001", "PS", 1, "PESSOA FICTICIA UM DE MUITOS NOMES"),
        ("CM", "001", "PS", 2, "PESSOA FICTICIA QUATRO"),
        ("CM", "001", "PPD/PSD", 1, "PESSOA FICTICIA DOIS"),
        ("CM", "001", "PPD/PSD", 2, "PESSOA FICTICIA TRES"),
    ]


def test_a_word_alone_under_a_name_is_the_rest_of_it() -> None:
    parsed = ler(
        mapa(
            cm("010100", "ÁGUEDA"),
            [(C1, "PS"), (C2, "PPD/PSD")],
            [(C1, "PESSOA FICTICIA UM DE"), (C2, "PESSOA FICTICIA DOIS")],
            [(C1, "SOBRA")],
            [(C1, "PESSOA FICTICIA TRES")],
        )
    )

    assert [e.nome for e in parsed.eleitos] == [
        "PESSOA FICTICIA UM DE SOBRA",
        "PESSOA FICTICIA TRES",
        "PESSOA FICTICIA DOIS",
    ]


def test_a_word_divided_where_the_line_ends_is_joined_without_the_hyphen() -> None:
    parsed = ler(
        mapa(
            cm("010100", "ÁGUEDA"),
            [(C1, "PS"), (C2, "PPD/PSD")],
            [(C1, "PESSOA FICTICIA UM DE FIC-"), (C2, "PESSOA FICTICIA DOIS-")],
            [(C1 + 8.5, "TICIA"), (C2 + 8.5, "-TRES E QUATRO")],
        )
    )

    assert [e.nome for e in parsed.eleitos] == [
        "PESSOA FICTICIA UM DE FICTICIA",
        "PESSOA FICTICIA DOIS-TRES E QUATRO",
    ]
    assert "2 nomes vêm com uma palavra dividida" in parsed.notas["nota marcas"]


def test_names_are_kept_as_printed() -> None:
    parsed = ler(
        mapa(
            cm("010100", "ÁGUEDA"),
            [(C1, "f100%"), (C2, "PPD/PSD . CDS-PP . MPT")],
            [(C1, "Pessoa d’Ficticia Um"), (C2, "PESSOA FICTICIA D0IS, JR.")],
            [(C1, "PESSOA M. FICTICIA-TRES"), (C2, "PESSOA D´FICTICIA QUATRO")],
        )
    )

    assert eleitos(parsed) == [
        ("CM", "001", "f100%", 1, "Pessoa d’Ficticia Um"),
        ("CM", "001", "f100%", 2, "PESSOA M. FICTICIA-TRES"),
        ("CM", "001", "PPD/PSD . CDS-PP . MPT", 1, "PESSOA FICTICIA D0IS, JR."),
        ("CM", "001", "PPD/PSD . CDS-PP . MPT", 2, "PESSOA D´FICTICIA QUATRO"),
    ]


def test_the_marks_that_send_to_the_observations_are_counted_and_not_kept() -> None:
    parsed = ler(
        mapa(
            cm("010100", "ÁGUEDA (1)", "CM (1)"),
            [(C1, "PS"), (C2, "PPD/PSD")],
            [(C1, "PESSOA FICTICIA UM (2)"), (C2, "PESSOA FICTICIA DOIS")],
            [(C1, "PESSOA FICTICIA TRES"), (C2, "(3)")],
            af("010101", "ÁGUEDA", "AGADÃO (SÃO PEDRO) (1)"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA QUATRO")],
        )
    )

    assert [e.nome for e in parsed.eleitos] == [
        "PESSOA FICTICIA UM",
        "PESSOA FICTICIA TRES",
        "PESSOA FICTICIA DOIS",
        "PESSOA FICTICIA QUATRO",
    ]
    assert [p.nome for p in parsed.lugares] == ["ÁGUEDA", "AGADÃO (SÃO PEDRO)"]
    assert parsed.notas["nota marcas"].startswith("O mapa assinala 5 nomes ou cabeçalhos")


def test_a_block_goes_on_in_the_next_page_under_the_heads_of_the_columns() -> None:
    pages = [
        pagina(TITULO, TITULO_2),
        pagina(
            JORNAL,
            ELEITOS,
            AVEIRO,
            COLUNAS,
            cm("010100", "ÁGUEDA"),
            [(C1, "PS"), (C2, "PPD/PSD")],
            [(C1, "PESSOA FICTICIA UM"), (C2, "PESSOA FICTICIA DOIS")],
        ),
        pagina(
            JORNAL,
            COLUNAS,
            [(C1, "PESSOA FICTICIA TRES"), (C2, "PESSOA FICTICIA QUATRO")],
            cm("010100", "ÁGUEDA", "AM"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA CINCO")],
            *FIM,
        ),
    ]

    parsed = ler(pages)

    assert eleitos(parsed) == [
        ("CM", "001", "PS", 1, "PESSOA FICTICIA UM"),
        ("CM", "001", "PS", 2, "PESSOA FICTICIA TRES"),
        ("CM", "001", "PPD/PSD", 1, "PESSOA FICTICIA DOIS"),
        ("CM", "001", "PPD/PSD", 2, "PESSOA FICTICIA QUATRO"),
        ("AM", "001", "PS", 1, "PESSOA FICTICIA CINCO"),
    ]
    assert parsed.eleitos[1].fonte_local == f"{ITEM}: page 3, 010100 CM"


def test_a_concelho_may_have_only_blocks_of_freguesias() -> None:
    parsed = ler(
        mapa(
            *AGUEDA,
            af("011002", "OEIRAS", "BARCARENA"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA DEZ")],
        )
    )

    assert [(p.codigo, p.nome, p.pai) for p in parsed.lugares[-1:]] == [
        ("002-0002", "BARCARENA", "OEIRAS")
    ]
    assert "; 1 concelhos não têm" in parsed.notas["nota blocos"]


def test_the_codes_the_map_misprints_are_counted() -> None:
    parsed = ler(
        mapa(
            cm("010100", "ÁGUEDA"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA UM")],
            cm("010100", "ALBERGARIA-A-VELHA"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA DOIS")],
            cm("010201", "ALBERGARIA-A-VELHA", "AM"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA TRES")],
            af("010200", "ALBERGARIA-A-VELHA", "ALQUERUBIM"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA QUATRO")],
        )
    )

    assert [(p.codigo, p.nome, p.impresso) for p in parsed.lugares] == [
        ("001", "ÁGUEDA", "010100"),
        ("002", "ALBERGARIA-A-VELHA", "010100"),
        ("002", "ALBERGARIA-A-VELHA", "010201"),
        ("002-0001", "ALQUERUBIM", "010200"),
    ]
    assert parsed.notas["nota codigos"].startswith(
        "O mapa imprime 1 códigos em dois cabeçalhos do mesmo órgão e 2 códigos que não são"
    )


BOM: tuple[Linha, ...] = (
    cm("010100", "ÁGUEDA"),
    [(C1, "PS")],
    [(C1, "PESSOA FICTICIA UM")],
)


@pytest.mark.parametrize(
    ("bloco", "motivo"),
    [
        # Nothing under the heading.
        ([], SEM_LINHAS),
        # A name where a sigla should be.
        ([[(C1, "PS"), (C2, "PESSOA FICTICIA DOIS")], [(C1, "PESSOA FICTICIA TRES")]], SIGLAS),
        # The same sigla twice.
        ([[(C1, "PS"), (C2, "ps")], [(C1, "PESSOA FICTICIA DOIS")]], SIGLAS),
        # A name that starts where no column does.
        (
            [[(C1, "PS"), (C2, "B.E.")], [(C1, "PESSOA FICTICIA DOIS"), (300.0, "PESSOA TRES")]],
            FORA_DE_COLUNA,
        ),
        # The names of two lists, the first reaching the column of the second.
        (
            [
                [(C1, "PS"), (C2, "B.E."), (C3, "PCP-PEV")],
                [
                    (C1, "PESSOA FICTICIA DOIS"),
                    (C2, "PESSOA FICTICIA TRES DE MUITOS NOMES E APELIDOS PESSOA QUATRO"),
                ],
                [(C3, "PESSOA FICTICIA CINCO")],
            ],
            NOMES_JUNTOS,
        ),
        # A sigla with no name under it.
        ([[(C1, "PS"), (C2, "B.E.")], [(C1, "PESSOA FICTICIA DOIS")]], LISTA_SEM_NOMES),
        # The rest of a name with no name above it.
        ([[(C1, "PS")], [(C1 + 8.5, "FICTICIA DOIS")]], NOME),
        # One word where a name should start.
        ([[(C1, "PS"), (C2, "B.E.")], [(C1, "PESSOA FICTICIA DOIS"), (C2, "PESSOA")]], NOME),
        # A mark with no name above it.
        ([[(C1, "PS")], [(C1, "(1)")], [(C1, "PESSOA FICTICIA DOIS")]], NOME),
        # A name that ends in a hyphen and does not go on.
        ([[(C1, "PS")], [(C1, "PESSOA FICTICIA DOIS-")]], NOME),
        # Something that is not a name.
        ([[(C1, "PS")], [(C1, "PESSOA FICTICIA (DOIS) TRES")]], NOME),
    ],
)
def test_a_block_that_does_not_say_which_list_a_name_is_of_is_not_read(
    bloco: Sequence[Linha], motivo: str
) -> None:
    parsed = ler(
        mapa(
            *BOM,
            cm("010100", "ÁGUEDA", "AM"),
            *bloco,
            af("010101", "ÁGUEDA", "AGADÃO"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA NOVE")],
        )
    )

    assert [(b.orgao, b.codigo, b.motivo) for b in parsed.por_ler] == [("AM", "001", motivo)]
    assert parsed.por_ler[0].fonte_local == f"{ITEM}: page 2, 010100 AM"
    # The blocks around it are read, and the one set aside still names its place.
    assert eleitos(parsed) == [
        ("CM", "001", "PS", 1, "PESSOA FICTICIA UM"),
        ("AF", "001-0001", "PS", 1, "PESSOA FICTICIA NOVE"),
    ]
    assert [p.orgao for p in parsed.lugares] == ["CM", "AM", "AF"]
    assert parsed.notas["nota blocos"].startswith("1 blocos do mapa")


def test_a_word_alone_at_the_top_of_a_page_heads_a_column_only_if_it_is_a_sigla_elsewhere() -> None:
    def paginas(palavra: str) -> list[list[Celula]]:
        return [
            pagina(TITULO, TITULO_2),
            pagina(
                JORNAL,
                ELEITOS,
                AVEIRO,
                COLUNAS,
                cm("010100", "ÁGUEDA"),
                [(C1, "PS")],
                [(C1, "PESSOA FICTICIA UM DE")],
            ),
            pagina(
                JORNAL,
                COLUNAS,
                [(C1, palavra)],
                [(C1, "PESSOA FICTICIA DOIS")],
                cm("010100", "ÁGUEDA", "AM"),
                [(C1, "B.E.")],
                [(C1, "PESSOA FICTICIA TRES")],
                *FIM,
            ),
        ]

    known = ler(paginas("B.E."))
    assert eleitos(known)[:2] == [
        ("CM", "001", "PS", 1, "PESSOA FICTICIA UM DE"),
        ("CM", "001", "B.E.", 1, "PESSOA FICTICIA DOIS"),
    ]
    assert known.por_ler == []

    # It may be the last word of the name the page before ends with.
    unknown = ler(paginas("SOBRA"))
    assert [(b.orgao, b.motivo) for b in unknown.por_ler] == [("CM", SIGLAS)]
    assert [e.orgao for e in unknown.eleitos] == ["AM"]


def test_a_word_taken_as_the_rest_of_a_name_is_not_a_sigla_of_the_map() -> None:
    parsed = ler(
        mapa(
            cm("010100", "ÁGUEDA"),
            [(C1, "PS"), (C2, "MPT")],
            [(C1, "PESSOA FICTICIA UM"), (C2, "PESSOA FICTICIA DOIS")],
            cm("010100", "ÁGUEDA", "AM"),
            [(C1, "PS")],
            [(C1, "PESSOA FICTICIA TRES")],
            [(C1, "MPT")],
            [(C1, "PESSOA FICTICIA QUATRO")],
        )
    )

    assert [(b.orgao, b.motivo) for b in parsed.por_ler] == [("AM", SIGLAS)]
    assert [e.orgao for e in parsed.eleitos] == ["CM", "CM"]


def test_only_the_section_of_those_elected_is_read() -> None:
    parsed = ler(
        [
            *mapa(*BOM),
            pagina(
                JORNAL,
                *RESULTADOS,
                ELEITOS,
                [(372.0, "020000 — Beja")],
                COLUNAS,
                cm("020100", "ALJUSTREL"),
                [(C1, "PCP-PEV")],
                [(C1, "PESSOA FICTICIA DOIS")],
                [(380.0, "ANEXO")],
                [(54.0, "020100 ALJUSTREL"), (249.0, "CM"), (431.0, "III")],
            ),
        ]
    )

    assert eleitos(parsed) == [
        ("CM", "001", "PS", 1, "PESSOA FICTICIA UM"),
        ("CM", "002", "PCP-PEV", 1, "PESSOA FICTICIA DOIS"),
    ]
    assert [p.acima for p in parsed.lugares] == ["Aveiro", "Beja"]


def trocar(old: Linha, new: Sequence[Linha]) -> list[list[Celula]]:
    """Return the map of Águeda with one of its rows replaced by others."""
    rows: list[Linha] = []
    for row in AGUEDA:
        rows += list(new) if row == old else [row]
    assert rows != list(AGUEDA)
    return mapa(*rows)


@pytest.mark.parametrize(
    ("paginas", "message"),
    [
        (
            mapa(*AGUEDA, antes=[*RESULTADOS, cm("010100", "ÁGUEDA")]),
            "a heading of elected outside their section",
        ),
        (
            trocar(AGUEDA[5], [cm("010100", "ÁGUEDA")]),
            "CM twice, or after a freguesia, in 'ÁGUEDA'",
        ),
        (
            mapa(*AGUEDA, cm("010100", "ÁGUEDA", "AM")),
            "AM twice, or after a freguesia, in 'ÁGUEDA'",
        ),
        (mapa(*AGUEDA, *AGUEDA[8:]), "'AGADÃO' heads two blocks of 'ÁGUEDA'"),
        (
            trocar(AGUEDA[8], [[(142.0, "010101"), (347.0, "ÁGUEDA"), (703.0, "AF")]]),
            "a heading of AF with 3 cells",
        ),
        (
            trocar(AGUEDA[0], [[*AGUEDA[0][:2], (545.0, "AGADÃO"), AGUEDA[0][2]]]),
            "a heading of CM with 4 cells",
        ),
        (
            trocar(AGUEDA[8], [[(54.0, "010101 ÁGUEDA"), (545.0, "AGADÃO"), (703.0, "AF")]]),
            "a code where no heading is: '010101 XXXXXX' | 'XXXXXX' | 'XX'",
        ),
        (trocar(AGUEDA[0], []), "a line under no heading: 'XXX/XXX' | 'XX' | 'XXX/XXX . XXX-XX'"),
        (
            trocar(AGUEDA[2], [[(C1, f"PESSOA {ILEGIVEL_CHAR}ICTICIA UM")]]),
            "text in a font this reader does not take",
        ),
        (mapa(), "no elected in the map"),
        (mapa(cm("010100", "ÁGUEDA")), "no elected in the map"),
    ],
)
def test_an_unexpected_layout_fails(paginas: Sequence[Sequence[Celula]], message: str) -> None:
    with pytest.raises(ParseError) as error:
        ler(paginas)

    assert message in str(error.value)
    assert str(error.value).startswith(f"{ITEM}: ")
    assert "PESSOA" not in str(error.value) and "FICTICIA" not in str(error.value)


def test_a_heading_before_the_title_of_its_district_fails() -> None:
    pages = [
        pagina(TITULO, TITULO_2),
        pagina(JORNAL, ELEITOS, COLUNAS, *BOM, *FIM),
    ]

    with pytest.raises(ParseError, match="page 2: a heading before its district"):
        ler(pages)


def test_the_map_must_be_of_the_act() -> None:
    with pytest.raises(ParseError, match=r"the map is of \['2009-10-11'\], not of 2005-10-09"):
        ler(mapa(*AGUEDA), date(2005, 10, 9))
    with pytest.raises(ParseError, match=r"the map is of \[\], not of 2009-10-11"):
        ler(mapa(*AGUEDA)[1:])


# The same map as a file: cells drawn one by one on a page turned on its side.


def desenhar(paginas: Sequence[Sequence[Celula]]) -> bytes:
    """Return a PDF that draws each cell where it is, in a font of glyphs 4 points wide, 2 at a space."""
    streams: list[bytes] = []
    for page in paginas:
        ops = [
            b"BT /F1 8 Tf -2 Tw 0 1 -1 0 %.1f %.1f Tm (%b) Tj ET"
            % (
                cell.linha,
                cell.inicio,
                cell.texto.encode("cp1252").replace(b"(", b"\\(").replace(b")", b"\\)"),
            )
            for cell in page
        ]
        streams.append(b"\n".join(ops))
    return pdf(*streams)


def com_quadros(paginas: list[list[Celula]], dia: date) -> list[list[Celula]]:
    """Return a map with the tables of results its elected would come from, by district."""
    title, *others = paginas
    rows = parse_celulas(paginas, ato_id=ATO, data_ato=dia, origem=ITEM)
    tables: list[list[Celula]] = []
    for district in dict.fromkeys(place.acima for place in rows.lugares):
        here = Parsed(
            eleitos=rows.eleitos,
            lugares=[place for place in rows.lugares if place.acima == district],
        )
        tables += quadros(*dos_eleitos(here), distrito=f"010000 — {district}")
    return [title, *tables, *others]


def test_the_file_is_read_by_where_it_draws_each_name_and_figure() -> None:
    whole = [pagina(TITULO, TITULO_2), pagina(JORNAL, ELEITOS, AVEIRO, COLUNAS, *AGUEDA)]
    pages = com_quadros(whole, DIA)
    parsed = parse_mapa(desenhar(pages), ato_id=ATO, data_ato=DIA, orgao="CM", origem=ITEM)

    assert eleitos(parsed) == eleitos(ler(mapa(*AGUEDA)))
    assert [(o.orgao, o.codigo, o.sigla, o.votos, o.mandatos) for o in parsed.opcoes] == [
        ("CM", "001", "PPD/PSD", 300, 3),
        ("CM", "001", "PS", 200, 2),
        ("CM", "001", "PPD/PSD . CDS-PP", 100, 1),
        ("AM", "001", "PS", 100, 1),
        ("AM", "001", "msp", 100, 1),
        ("AF", "001-0001", "PS", 100, 1),
    ]
    assert [p.codigo for p in parsed.lugares] == [p.codigo for p in ler(mapa(*AGUEDA)).lugares]


# A name of 198 points, nine short of where the next list starts: the wide gap runs them together.
COMPRIDO = "PESSOA FICTICIA DE NOME COMPRIDO QUE CHEGA QUASE A UMA"
JUNTOS: tuple[Linha, ...] = (
    cm("010100", "ÁGUEDA"),
    [(C1, "PPD/PSD"), (C2, "PS")],
    [(C1, COMPRIDO), (C2, "PESSOA FICTICIA DOIS")],
    cm("010100", "ÁGUEDA", "AM"),
    [(C1, "PS")],
    [(C1, "PESSOA FICTICIA TRES")],
    af("010101", "ÁGUEDA", "AGADÃO"),
    [(C1, "PS")],
    [(C1, "PESSOA FICTICIA QUATRO")],
)


def _curtos(rows: Sequence[Linha]) -> tuple[Linha, ...]:
    """Return the same rows with a name that is nowhere near the next one."""
    return tuple(
        [(x, "PESSOA FICTICIA UM" if text == COMPRIDO else text) for x, text in row] for row in rows
    )


def ler_juntos(dos_quadros: Sequence[Linha]) -> Parsed:
    """Read a map with two names set close, and the seats that other rows would give."""
    titles = pagina(TITULO, TITULO_2)
    drawn = pagina(JORNAL, ELEITOS, AVEIRO, COLUNAS, *JUNTOS)
    others = pagina(JORNAL, ELEITOS, AVEIRO, COLUNAS, *dos_quadros)
    pages = [*com_quadros([titles, others], DIA)[:-1], drawn]
    return parse_mapa(desenhar(pages), ato_id=ATO, data_ato=DIA, orgao="CM", origem=ITEM)


def test_names_set_close_are_parted_when_the_seats_bear_them_out() -> None:
    (page,) = celulas_das_paginas(desenhar([pagina(JUNTOS[2])]), ITEM)
    assert len(page) == 1  # the first reading finds one cell

    parsed = ler_juntos(_curtos(JUNTOS))

    assert parsed.por_ler == []
    assert [e[1:] for e in eleitos(parsed) if e[0] == "CM"] == [
        ("001", "PPD/PSD", 1, COMPRIDO),
        ("001", "PS", 1, "PESSOA FICTICIA DOIS"),
    ]
    assert "Outros 1 blocos têm nomes" in parsed.notas["nota blocos"]


def test_names_set_close_stay_unread_when_the_seats_are_others() -> None:
    short = _curtos(JUNTOS)
    more = (*short[:3], [(C1, "PESSOA FICTICIA CINCO")], *short[3:])

    parsed = ler_juntos(more)

    assert [(b.orgao, b.codigo, b.motivo) for b in parsed.por_ler] == [("CM", "001", NOMES_JUNTOS)]
    assert {e.orgao for e in parsed.eleitos} == {"AM", "AF"}
    assert parsed.notas["nota blocos"].startswith("1 blocos do mapa")


# The declaration that published what the map left out: no district is printed.
DECLARACAO: tuple[Linha, ...] = (
    [(50.0, "Declaração de outro assunto"), (420.0, "Declaração de Rectificação")],
    [(420.0, "dos órgãos das autarquias locais realizadas em 11")],
    [(50.0, "autarquias locais realizadas em 5 de Maio de 1999"), (420.0, "de Outubro de 2009")],
)
OMITIDOS: tuple[Linha, ...] = (
    cm("111000", "OEIRAS"),
    [(C1, "PS"), (C2, "msp")],
    [(C1, "PESSOA FICTICIA UM"), (C2, "PESSOA FICTICIA DOIS")],
    # The heading of an assembleia municipal that names a freguesia by mistake.
    [(142.0, "111000"), (347.0, "OEIRAS"), (545.0, "BARCARENA"), (702.0, "AM")],
    [(C1, "PS")],
    [(C1, "PESSOA FICTICIA TRES")],
)
LISBOA = "110000 — Lisboa"


def retificacao(*capa: Linha) -> list[list[Celula]]:
    straight = (*OMITIDOS[:3], cm("111000", "OEIRAS", "AM"), *OMITIDOS[4:])
    lisboa: Linha = [(372.0, LISBOA)]
    whole = [pagina(TITULO, TITULO_2), pagina(JORNAL, ELEITOS, lisboa, COLUNAS, *straight)]
    tables = com_quadros(whole, DIA)[1:-1]
    bare = [[cell for cell in page if "0000 — " not in cell.texto] for page in tables]
    return [pagina(*capa), *bare, pagina(JORNAL, ELEITOS, COLUNAS, *OMITIDOS)]


def ler_retificacao(paginas: Sequence[Sequence[Celula]]) -> Parsed:
    return parse_retificacao(
        desenhar(paginas), ato_id=ATO, data_ato=DIA, orgao="CM", origem=ITEM, distrito=LISBOA
    )


def test_a_declaration_gives_the_organs_the_map_left_out() -> None:
    parsed = ler_retificacao(retificacao(*DECLARACAO))

    assert [(p.orgao, p.nivel, p.nome, p.pai, p.acima) for p in parsed.lugares] == [
        ("CM", "concelho", "OEIRAS", None, "Lisboa"),
        ("AM", "concelho", "OEIRAS", None, "Lisboa"),
    ]
    assert eleitos(parsed) == [
        ("CM", "001", "PS", 1, "PESSOA FICTICIA UM"),
        ("CM", "001", "msp", 1, "PESSOA FICTICIA DOIS"),
        ("AM", "001", "PS", 1, "PESSOA FICTICIA TRES"),
    ]
    assert [(o.orgao, o.sigla, o.votos, o.mandatos) for o in parsed.opcoes] == [
        ("CM", "PS", 100, 1),
        ("CM", "msp", 100, 1),
        ("AM", "PS", 100, 1),
    ]
    assert parsed.eleitos[0].fonte_local.startswith(f"{ITEM}: page {len(retificacao())}, ")
    assert "13-B/2010" in parsed.notas["nota retificacao"]


@pytest.mark.parametrize(
    ("paginas", "message"),
    [
        (retificacao(*DECLARACAO[:2]), "no declaration on the elections of 2009-10-11"),
        (retificacao(DECLARACAO[2]), "no declaration on the elections"),
        (retificacao(*DECLARACAO)[1:], "no declaration before the tables"),
        ([pagina(*DECLARACAO)], "no declaration before the tables"),
    ],
)
def test_a_declaration_of_another_thing_fails(paginas: list[list[Celula]], message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler_retificacao(paginas)


def test_what_is_not_a_pdf_fails() -> None:
    with pytest.raises(ParseError, match="not a PDF this reader takes"):
        parse_mapa(b"not a PDF", ato_id=ATO, data_ato=DIA, orgao="CM", origem=ITEM)


# The same reader, built into an act: the pilot of 2017 with a map of its own.

A2017 = "al-2017-10-01"
ITEM_2017 = "cne/al/2017/eleitos_em_colunas.pdf"
FONTE_ID = f"{A2017}/{catalogue.MAPA_ELEITOS}"
TITULO_2017: Linha = [(60.0, "órgãos das autarquias locais de 1 de Outubro de 2017")]
BEJA: Linha = [(372.0, "020000 — Beja")]
ALJUSTREL: tuple[Linha, ...] = (
    cm("020100", "ALJUSTREL"),
    [(C1, "PS"), (C2, "MIA")],
    [(C1, "PESSOA FICTICIA UM"), (C2, "PESSOA FICTICIA DOIS")],
    cm("020100", "ALJUSTREL", "AM"),
    [(C1, "PS")],
    [(C1, "PESSOA FICTICIA TRES")],
    af("020102", "ALJUSTREL", "ERVIDEL"),
    [(C1, "PCP-PEV")],
    [(C1, "PESSOA FICTICIA QUATRO")],
    # The list calls it "União das freguesias de Aljustrel e Rio de Moinhos".
    af("020106", "ALJUSTREL", "ALJ E RIO DE MOINHOS"),
    [(C1, "PS")],
    [(C1, "PESSOA FICTICIA CINCO")],
)
VILA_DE_REI: tuple[Linha, ...] = (
    [(372.0, "050000 — Castelo Branco")],
    af("051001", "VILA DE REI", "FUNDADA"),
    [(C1, "PPD/PSD")],
    [(C1, "PESSOA FICTICIA SEIS")],
)
POR_LER: tuple[Linha, ...] = (
    af("051002", "VILA DE REI", "SÃO JOÃO DO PESO"),
    [(C1, "PPD/PSD"), (C2, "PS")],
    [(C1, "PESSOA FICTICIA SETE")],
)
CONFIRMADO = {
    "fonte": ITEM_2017,
    "orgao": "AF",
    "distrito": "Castelo Branco",
    "concelho": "Vila de Rei",
    "freguesia": "São João do Peso",
    "motivo": "O mapa imprime uma sigla sem nomes por baixo.",
    "evidencia": "Página 2 do ficheiro.",
}


def preparar(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    blocos: Sequence[Linha] = (*ALJUSTREL, *VILA_DE_REI),
    correcoes: dict[str, list[dict[str, str]]] | None = None,
) -> Path:
    """Lay out the pilot of 2017 with a map of elected printed in columns."""
    data, concelhos, freguesias = pilot_data(root, "2017")
    item = catalogue.SourceFile(
        A2017, catalogue.MAPA_ELEITOS, "https://www.cne.pt/eleitos.pdf", ITEM_2017, "CNE"
    )
    # Two maps of one act would both be the definitive count: this one takes the place of the other.
    others = (i for i in catalogue.CATALOGUE if (i.group, i.role) != (A2017, "cne-mapa"))
    monkeypatch.setattr(catalogue, "CATALOGUE", (*others, item))
    monkeypatch.setattr(catalogue, "MAPAS_EM_COLUNAS", catalogue.MAPAS_EM_COLUNAS | {ITEM_2017})
    monkeypatch.setitem(
        ATOS, A2017, dataclasses.replace(ATOS[A2017], concelhos=concelhos, freguesias=freguesias)
    )
    pages = [pagina(TITULO_2017), pagina(JORNAL, ELEITOS, BEJA, COLUNAS, *blocos)]
    pages = com_quadros(pages, date(2017, 10, 1))
    (data / "raw" / "cne/al/2017/mapa_oficial.zip").unlink()
    (data / "raw" / ITEM_2017).write_bytes(desenhar(pages))
    written = {
        str(path.relative_to(data / "raw")): path
        for path in (data / "raw").rglob("*")
        if path.is_file()
    }
    write_manifest(data, written)
    if correcoes is not None:
        (data / "overrides").mkdir(exist_ok=True)
        (data / "overrides" / f"{A2017}.yaml").write_text(
            yaml.safe_dump(correcoes, allow_unicode=True), encoding="utf-8"
        )
    return data


def tabela(data: Path, name: str) -> list[dict[str, object]]:
    return pq.read_table(data / "processed" / A2017 / f"{name}.parquet").to_pylist()


def test_a_heading_is_tied_by_its_name_or_by_the_code_printed_with_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = preparar(tmp_path, monkeypatch)

    build(A2017, data)

    aliases = {
        (a["orgao"], a["nome_fonte"]): (a["territorio_id"], a["metodo"], a["nome_confere"])
        for a in tabela(data, "territorio_alias")
        if a["fonte_id"] == FONTE_ID
    }
    assert aliases == {
        ("CM", "ALJUSTREL"): ("020100", "so-nome", True),
        ("AM", "ALJUSTREL"): ("020100", "so-nome", True),
        ("AF", "ERVIDEL"): ("020102", "so-nome", True),
        # The name is not of the list: the code printed is of a freguesia of the concelho.
        ("AF", "ALJ E RIO DE MOINHOS"): ("020106", "codigo", False),
        # The concelho has no block of its own: its freguesia names it.
        ("AF", "FUNDADA"): ("051001", "so-nome", True),
    }
    rows = {
        (c["orgao"], c["territorio_id"], c["sigla"], c["ordem"], c["nome"], c["eleito"])
        for c in tabela(data, "candidatura")
        if c["fonte_id"] == FONTE_ID
    }
    assert rows == {
        ("CM", "020100", "PS", 1, "PESSOA FICTICIA UM", True),
        # A group of citizens has a sigla of its own in the map, and none in the results.
        ("CM", "020100", "MIA", 1, "PESSOA FICTICIA DOIS", True),
        ("AM", "020100", "PS", 1, "PESSOA FICTICIA TRES", True),
        ("AF", "020102", "PCP-PEV", 1, "PESSOA FICTICIA QUATRO", True),
        ("AF", "020106", "PS", 1, "PESSOA FICTICIA CINCO", True),
        ("AF", "051001", "PPD/PSD", 1, "PESSOA FICTICIA SEIS", True),
    }
    assert passou(validate(A2017, data))


def test_a_name_and_a_code_that_are_of_no_freguesia_of_the_concelho_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocos = [*ALJUSTREL[:9], af("051001", "ALJUSTREL", "ALJ E RIO DE MOINHOS"), *ALJUSTREL[10:]]
    data = preparar(tmp_path, monkeypatch, blocos)

    with pytest.raises(BuildError, match="'ALJ E RIO DE MOINHOS' names 0 freguesias"):
        build(A2017, data)


def test_two_headings_cannot_be_of_one_freguesia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocos = [*ALJUSTREL[:9], af("020102", "ALJUSTREL", "ALJ E RIO DE MOINHOS"), *ALJUSTREL[10:]]
    data = preparar(tmp_path, monkeypatch, blocos)

    with pytest.raises(BuildError, match="020102 AF: a second heading of AF for one place"):
        build(A2017, data)


def test_a_block_that_is_not_read_needs_a_correction_that_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocos = (*ALJUSTREL, *VILA_DE_REI, *POR_LER)
    data = preparar(tmp_path, monkeypatch, blocos)

    with pytest.raises(BuildError) as error:
        build(A2017, data)

    assert "1 blocks of elected could not be read and no correction names them" in str(error.value)
    assert "PESSOA" not in str(error.value)

    monkeypatch.undo()
    data = preparar(tmp_path / "confirmado", monkeypatch, blocos, {"blocos_por_ler": [CONFIRMADO]})
    build(A2017, data)

    of_the_block = [
        c
        for c in tabela(data, "candidatura")
        if c["fonte_id"] == FONTE_ID and c["territorio_id"] == "051002"
    ]
    assert of_the_block == []
    notas = {
        n["marcador"]: str(n["texto"])
        for n in tabela(data, "fonte_nota")
        if n["fonte_id"] == FONTE_ID
    }
    assert notas["blocos"].startswith("1 blocos do mapa")


def test_a_correction_for_a_block_that_is_read_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = preparar(tmp_path, monkeypatch, correcoes={"blocos_por_ler": [CONFIRMADO]})

    with pytest.raises(BuildError, match="corrections for blocks that are read"):
        build(A2017, data)
