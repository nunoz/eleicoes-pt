"""Tests of the parser for the CNE's book of the regional elections of 1976 to 1996."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import write_manifest, write_xlsx
from test_cne_mapa_referendo import pdf
from test_sgmai_ar import comparison

from eleicoes_pt import cne_livro_regional
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import build
from eleicoes_pt.cne_eleitos_regionais import ListaDeEleitos
from eleicoes_pt.cne_livro_regional import (
    NOTA_CABECALHO,
    NOTA_LISTAS,
    NOTA_SIGLAS,
    Linha,
    Pagina,
    juntar_eleitos,
    parse_livro,
    parse_paginas,
)
from eleicoes_pt.model import Parsed, ParseError, Resultado
from eleicoes_pt.validate import passou, validate

A1980, D1980 = "alraa-1980-10-05", date(1980, 10, 5)
D1976 = date(1976, 6, 27)
ITEM = "cne/alr/res_alr.pdf"
DATAS: tuple[Linha, ...] = (
    ("27", "05", "14", "09", "11", "13"),
    ("Junho", "Outubro", "Outubro", "Outubro", "Outubro", "Outubro"),
    ("1976", "1980", "1984", "1988", "1992", "1996"),
)
RODAPE: tuple[Linha, ...] = (
    ("%", "- percentagem correspondente"),
    ("md", "- mandatos obtidos"),
    ("(a)", "- Nesta eleição, os votos brancos e nulos foram apurados em conjunto."),
    ("21",),
)
OUTRAS = (
    "Concorreram ainda aos diversos actos eleitorais, não tendo obtido qualquer mandato:",
    "PDC",
)


def linha(rotulo: str, valores: str) -> Linha:
    """Return a row of the table: its label and one cell for each of the six acts."""
    return (rotulo, *valores.split())


def quadro(
    nome: str, linhas: Sequence[Linha], cabecalho: str = "AÇORES", rodape: Sequence[Linha] = RODAPE
) -> Pagina:
    """Return the page of a constituency, or of the totals of a region."""
    top: tuple[Linha, ...] = (
        ("RESULTADOS ELEITORAIS",),
        ("ASSEMBLEIAS LEGISLATIVAS REGIONAIS",),
        ("Região Autónoma",),
        (cabecalho,),
        (nome,),
    )
    return (*top, *DATAS, *linhas, *rodape)


TOTAIS = (
    linha("Inscritos", "1.400 1.500 1.600 1.700 1.800 1.900"),
    linha("Votantes", "800 900 950 960 970 980"),
    linha("%", "57,14 60,00 59,38 56,47 53,89 51,58"),
    linha("Abstenção", "600 600 650 740 830 920"),
    linha("%", "42,86 40,00 40,62 43,53 46,11 48,42"),
    linha("Brancos", "30 14 15 16 17 18"),
    linha("%", "3,75 1,56 1,58 1,67 1,75 1,84"),
    linha("Nulos", "(a) 11 12 13 14 15"),
    linha("%", "- 1,22 1,26 1,35 1,44 1,53"),
    linha("APU", "- 20 - - - -"),
    linha("%", "- 2,22 - - - -"),
    linha("md", "- - - - - -"),
    linha("PPD/PSD", "400 390 410 420 430 440"),
    linha("%", "50,00 43,33 43,16 43,75 44,33 44,90"),
    linha("md", "3 3 3 3 3 3"),
    linha("PS", "350 475 500 500 500 500"),
    linha("%", "43,75 52,78 52,63 52,08 51,55 51,02"),
    linha("md", "2 2 2 2 2 2"),
)
SAO_MIGUEL = (
    linha("Inscritos", "900 1.000 1.050 1.100 1.150 1.200"),
    linha("Votantes", "500 600 610 620 630 640"),
    linha("%", "55,56 60,00 58,10 56,36 54,78 53,33"),
    linha("Brancos", "20 10 11 12 13 14"),
    linha("Nulos", "(a) 5 6 7 8 9"),
    linha("APU", "- 20 - - - -"),
    linha("%", "- 3,33 - - - -"),
    linha("md", "- - - - - -"),
    linha("PPD/PSD", "200 190 200 210 220 230"),
    linha("%", "40,00 31,67 32,79 33,87 34,92 35,94"),
    linha("md", "1 1 1 1 1 1"),
    linha("PS", "270 385 390 390 390 390"),
    linha("%", "54,00 64,17 63,93 62,90 61,90 60,94"),
    linha("md", "2 2 2 2 2 2"),
)
TERCEIRA = (
    linha("Inscritos", "500 500 550 600 650 700"),
    linha("Votantes", "300 300 340 340 340 340"),
    linha("%", "60,00 60,00 61,82 56,67 52,31 48,57"),
    linha("Brancos", "10 4 4 4 4 4"),
    linha("Nulos", "(a) 6 6 6 6 6"),
    linha("APU", "- - - - - -"),
    linha("%", "- - - - - -"),
    linha("md", "- - - - - -"),
    linha("PPD/PSD", "200 200 210 210 210 210"),
    linha("%", "66,67 66,67 61,76 61,76 61,76 61,76"),
    linha("md", "2 2 2 2 2 2"),
    linha("PS", "80 90 110 110 110 110"),
    linha("%", "26,67 30,00 32,35 32,35 32,35 32,35"),
    linha("md", "- - - - - -"),
)
TEXTO: Pagina = (("RESULTADOS ELEITORAIS",), ("Nota",), DATAS[0], DATAS[1], DATAS[2])


def acores(
    totais: Sequence[Linha] = TOTAIS,
    sao_miguel: Sequence[Linha] = SAO_MIGUEL,
    terceira: Sequence[Linha] = TERCEIRA,
) -> list[Pagina]:
    return [
        TEXTO,
        quadro("Totais gerais", totais, rodape=(*RODAPE[:3], OUTRAS, RODAPE[3])),
        (),
        quadro("SÃO MIGUEL", sao_miguel),
        quadro("TERCEIRA", terceira),
    ]


def madeira() -> list[Pagina]:
    """The pages of Madeira: those of its concelhos say "AÇORES", as the book does."""
    return [
        quadro("Totais gerais", TOTAIS, "MADEIRA"),
        quadro("FUNCHAL", SAO_MIGUEL),
        quadro("CALHETA", TERCEIRA),
    ]


def ler(
    pages: Sequence[Pagina], dia: date = D1980, orgao: str = "ALRAA", ato_id: str = A1980
) -> Parsed:
    return parse_paginas(pages, ato_id=ato_id, data_ato=dia, orgao=orgao, origem=ITEM)


def votos(parsed: Parsed, codigo: str) -> dict[str, tuple[int | None, int | None]]:
    return {o.sigla: (o.votos, o.mandatos) for o in parsed.opcoes if o.codigo == codigo}


def trocar(linhas: Sequence[Linha], rotulo: str, valores: str, vez: int = 0) -> list[Linha]:
    """Return the rows with the cells of one of them changed."""
    found = [index for index, row in enumerate(linhas) if row[0] == rotulo]
    changed = list(linhas)
    changed[found[vez]] = linha(rotulo, valores)
    return changed


def test_the_column_of_the_act_gives_the_region_and_its_islands() -> None:
    parsed = ler(acores())

    assert [(r.codigo, r.nivel, r.nome) for r in parsed.resultados] == [
        ("TOTAL", "regiao", "Totais gerais"),
        ("1", "ilha", "SÃO MIGUEL"),
        ("2", "ilha", "TERCEIRA"),
    ]
    total, first, second = parsed.resultados
    assert (total.inscritos, total.votantes, total.brancos, total.nulos) == (1500, 900, 14, 11)
    assert (first.inscritos, first.votantes, first.brancos, first.nulos) == (1000, 600, 10, 5)
    assert (first.mandatos, first.fonte_local) == (None, f"{ITEM}#1")
    assert second.fonte_local == f"{ITEM}#2"
    assert votos(parsed, "TOTAL") == {"APU": (20, 0), "PPD/PSD": (390, 3), "PS": (475, 2)}
    assert votos(parsed, "1") == {"APU": (20, 0), "PPD/PSD": (190, 1), "PS": (385, 2)}
    # A dash under the act: the list has no votes there, and no row.
    assert votos(parsed, "2") == {"PPD/PSD": (200, 2), "PS": (90, 0)}
    assert {o.denominacao for o in parsed.opcoes} == {None}
    assert parsed.notas == {
        "apuramento": "definitivo",
        "nota listas": NOTA_LISTAS,
        "nota siglas": NOTA_SIGLAS,
        "nota outras listas": " ".join(OUTRAS),
    }
    assert not parsed.candidatos
    assert not parsed.eleitos


def test_another_act_is_another_column() -> None:
    parsed = ler(acores(), dia=date(1996, 10, 13), ato_id="alraa-1996-10-13")

    assert parsed.resultados[0].inscritos == 1900
    assert votos(parsed, "1") == {"PPD/PSD": (230, 1), "PS": (390, 2)}


def test_blank_and_null_votes_counted_together_are_a_note() -> None:
    parsed = ler(acores(), dia=D1976, ato_id="alraa-1976-06-27")

    total, first, _ = parsed.resultados
    assert (total.votantes, total.brancos, total.nulos) == (800, None, None)
    assert (first.brancos, first.nulos) == (None, None)
    assert parsed.notas["nota brancos e nulos TOTAL"].startswith("Totais gerais: 30 votos brancos")
    assert parsed.notas["nota brancos e nulos 1"].startswith("SÃO MIGUEL: 20 votos brancos e nulos")


def test_the_pages_of_madeira_follow_its_totals_whatever_their_heading() -> None:
    pages = [*acores(), *madeira()]
    parsed = ler(pages, orgao="ALRAM", ato_id="alram-1980-10-05")

    assert [(r.codigo, r.nivel, r.nome) for r in parsed.resultados] == [
        ("TOTAL", "regiao", "Totais gerais"),
        ("1", "concelho", "FUNCHAL"),
        ("2", "concelho", "CALHETA"),
    ]
    assert parsed.notas["nota cabeçalho"] == NOTA_CABECALHO
    assert "nota outras listas" not in parsed.notas
    assert [r.nome for r in ler(pages).resultados] == ["Totais gerais", "SÃO MIGUEL", "TERCEIRA"]
    assert "nota cabeçalho" not in ler(pages).notas


def test_counts_with_a_comma_or_without_a_dot_are_counts() -> None:
    changed = trocar(SAO_MIGUEL, "Inscritos", "900 1000 1.050 1.100 1.150 1.200")
    changed = trocar(changed, "PS", "270 1,385 390 390 390 390")
    parsed = ler(acores(sao_miguel=changed))

    assert parsed.resultados[1].inscritos == 1000
    assert votos(parsed, "1")["PS"] == (1385, 2)


def test_a_row_of_seats_that_lacks_a_cell_leaves_the_seats_unfilled() -> None:
    short = [row[:-1] if row == linha("md", "- - - - - -") else row for row in TERCEIRA]
    parsed = ler(acores(terceira=short))

    assert votos(parsed, "2") == {"PPD/PSD": (200, 2), "PS": (90, None)}
    assert votos(parsed, "1")["PS"] == (385, 2)
    assert parsed.notas["nota mandatos 2 PS"].startswith("TERCEIRA: a linha de mandatos de PS")


@pytest.mark.parametrize(
    ("pages", "dia", "orgao", "message"),
    [
        (acores(), date(1980, 10, 6), "ALRAA", "the book has no election of 1980-10-06"),
        (acores(), D1980, "ALRAM", "no results of Madeira in the book"),
        ([TEXTO], D1980, "ALRAA", "no results of Açores in the book"),
        (acores(), D1980, "AR", "unknown organ"),
        (acores()[3:], D1980, "ALRAA", "a constituency before the totals of its region"),
        ([*acores(), *acores()], D1980, "ALRAA", "the totals of Açores are in the book twice"),
        (acores()[:2], D1980, "ALRAA", "constituencies of Açores are missing or repeated"),
        ([*acores(), acores()[3]], D1980, "ALRAA", "missing or repeated"),
        (
            acores(sao_miguel=trocar(SAO_MIGUEL, "PS", "270 38x 390 390 390 390")),
            D1980,
            "ALRAA",
            "page 4: unexpected figure '38x' under 'PS'",
        ),
        (
            acores(sao_miguel=trocar(SAO_MIGUEL, "Brancos", "(a) 10 11 12 13 14")),
            D1980,
            "ALRAA",
            r"unexpected figure '\(a\)' under 'Brancos'",
        ),
        (
            acores(terceira=trocar(TERCEIRA, "md", "- 1 - - - -")),
            D1980,
            "ALRAA",
            "seats for 'APU', which has no votes",
        ),
        (
            acores(sao_miguel=[*SAO_MIGUEL, linha("PS", "1 1 1 1 1 1")]),
            D1980,
            "ALRAA",
            "the list 'PS' is in the table twice",
        ),
        (
            acores(sao_miguel=[*SAO_MIGUEL, linha("Votantes", "1 1 1 1 1 1")]),
            D1980,
            "ALRAA",
            "Votantes is in the table twice",
        ),
        (
            acores(sao_miguel=[*SAO_MIGUEL, linha("md", "1 1 1 1 1 1")]),
            D1980,
            "ALRAA",
            "seats that belong to no list",
        ),
        (
            acores(sao_miguel=[*SAO_MIGUEL, linha("%", "1 1 1 1 1 1"), linha("%", "1 1 1 1 1 1")]),
            D1980,
            "ALRAA",
            "a percentage of nothing",
        ),
        (
            acores(sao_miguel=SAO_MIGUEL[:-1]),
            D1980,
            "ALRAA",
            "a list without its seats",
        ),
        (
            acores(sao_miguel=[row for row in SAO_MIGUEL if row[0] != "Brancos"]),
            D1980,
            "ALRAA",
            "no brancos in the table",
        ),
        (
            acores(sao_miguel=[*SAO_MIGUEL, linha("Total de votos", "1 1 1 1 1 1")]),
            D1980,
            "ALRAA",
            "unexpected row 'Total de votos'",
        ),
        (
            [*acores()[:3], (*acores()[3], linha("PS", "1 1 1 1 1 1")), acores()[4]],
            D1980,
            "ALRAA",
            "a row of the table after its end",
        ),
        (
            [*acores()[:3], quadro("SÃO MIGUEL", SAO_MIGUEL, "LISBOA"), acores()[4]],
            D1980,
            "ALRAA",
            "no region and name over the table",
        ),
        (
            [*acores()[:3], tuple(r for r in acores()[3] if r != DATAS[1]), acores()[4]],
            D1980,
            "ALRAA",
            "no day, month and year of six acts",
        ),
        (
            [
                *acores()[:3],
                tuple(
                    ("27", "05", "14", "09", "11", "05") if r == DATAS[0] else r
                    for r in acores()[3]
                ),
                acores()[4],
            ],
            D1980,
            "ALRAA",
            "not all of the same acts",
        ),
    ],
)
def test_unexpected_books_fail(
    pages: Sequence[Pagina], dia: date, orgao: str, message: str
) -> None:
    with pytest.raises(ParseError, match=message):
        ler(pages, dia=dia, orgao=orgao)


def test_cells_are_told_apart_by_the_gap_between_their_characters() -> None:
    operations: list[tuple[list[object], bytes]] = [
        ([], b"BT"),
        ([6.5, 0, 0, 6.5, 91.5, 592.45], b"Tm"),
        ([0.521], b"Tc"),
        ([["B", -142, "r", 218, "an", -22, "co", -22, "s"]], b"TJ"),
        # Six narrow cells drawn as one run of characters, spread by the character spacing.
        ([7, 0, 0, 7, 190, 592.447], b"Tm"),
        ([8.444], b"Tc"),
        ([["41", 71, "2244"]], b"TJ"),
        # Two characters of one cell are pulled together again; "md" under them too.
        ([7, 0, 0, 7, 191, 374.447], b"Tm"),
        ([8.524], b"Tc"),
        ([["-5", -63, "-", 71, "6", -134, "-", 571, "8", 8080, "8"]], b"TJ"),
        ([-0.367, -2.643], b"TD"),
        ([["m", 8000, "d", -134, "-----", 71, "1"]], b"TJ"),
        ([], b"T*"),
        (["x"], b"Tj"),
        # Wide cells are parted by the kerning between them.
        ([7, 0, 0, 7, 183, 628.947], b"Tm"),
        ([0.444], b"Tc"),
        ([["275", -6000, "23", 50, "8", -5929, "1.232"]], b"TJ"),
        ([6.5, 0, 0, 6.5, 92.5, 374.45], b"Tm"),
        ([["CDS", 99, "-", 381, "P", 22, "P"]], b"TJ"),
        ([], b"ET"),
    ]

    assert cne_livro_regional._linhas(operations) == (  # pyright: ignore[reportPrivateUsage]
        ("275", "238", "1.232"),
        ("Brancos", "4", "1", "2", "2", "4", "4"),
        ("CDS-PP", "-", "5", "-", "6", "-", "88"),
        ("md", "-", "-", "-", "-", "-", "1"),
        ("x",),
    )


def test_someone_elected_under_a_sigla_without_results_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lista = ListaDeEleitos(None, "FICTÍCIA", 1, ITEM, ["Pessoa Um"])
    monkeypatch.setattr(cne_livro_regional, "ler_livro", lambda *_: ([lista], 1))
    row = Resultado(
        A1980, "ALRAA", "total", "regiao", "Açores", None, None, None, None, None, None, None, ITEM
    )
    with pytest.raises(ParseError, match="a list the results do not have") as caught:
        juntar_eleitos(Parsed(resultados=[row]), [], D1980, "ALRAA", ITEM)
    assert "FICTÍCIA" not in str(caught.value)


def test_the_lines_of_a_file_are_read() -> None:
    content = pdf(["RESULTADOS ELEITORAIS", "Região Autónoma"], [], ["21"])

    assert cne_livro_regional.paginas(content, ITEM) == [
        (("RESULTADOS ELEITORAIS",), ("Região Autónoma",)),
        (),
        (("21",),),
    ]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"not a PDF", "not a PDF this reader takes"),
        (pdf(["x"]), "no results of Açores in the book"),
        (pdf(*([["x"]] * 151)), "151 pages"),
    ],
)
def test_what_cannot_be_read_fails(content: bytes, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse_livro(content, ato_id=A1980, data_ato=D1980, orgao="ALRAA", origem=ITEM)


def test_a_page_with_too_many_operators_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cne_livro_regional, "MAX_OPERADORES", 3)
    with pytest.raises(ParseError, match="page 1 has"):
        cne_livro_regional.paginas(pdf(["one", "two", "three"]), ITEM)


def test_an_act_of_the_book_is_built_and_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scan = "cne/alr/resultados_alraa_1980.pdf"
    for item in (ITEM, scan):
        (tmp_path / "raw" / item).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "raw" / item).write_bytes(pdf(["x"]))
    list_path = tmp_path / "raw" / "ine" / "codigos_1960_2021.xlsx"
    list_path.parent.mkdir(parents=True)
    write_xlsx(list_path, {"Compara": comparison()})
    write_manifest(
        tmp_path,
        {
            ITEM: tmp_path / "raw" / ITEM,
            scan: tmp_path / "raw" / scan,
            "ine/codigos_1960_2021.xlsx": list_path,
        },
    )
    monkeypatch.setitem(ATOS, A1980, dataclasses.replace(ATOS[A1980]))
    # The text of the book is given as its lines: the file itself is read above.
    elected = (
        ("AÇORES",),
        ("PPD/PSD", "Pessoa Fictícia Um"),
        ("(3)", "Pessoa Fictícia Dois"),
        ("Pessoa Fictícia Três",),
        ("PS", "Pessoa Fictícia Quatro"),
        ("(2)", "Pessoa Fictícia Cinco"),
        ("(6)",),
        ("05 OUTUBRO 1980", "CANDIDATOS ELEITOS"),
    )
    monkeypatch.setattr(
        cne_livro_regional, "paginas", lambda _conteudo, _origem: [*acores(), elected]
    )

    build(A1980, tmp_path)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(tmp_path / "processed" / A1980 / f"{name}.parquet").to_pylist()

    sources = {f["fonte_id"]: f for f in table("fonte")}
    assert sources[f"{A1980}/cne-livro-regional"]["apuramento"] == "definitivo"
    assert f"{A1980}/cne-mapa-regional-imagem" in sources
    assert {(r["territorio_id"], r["nivel"], r["votantes"]) for r in table("resultado")} == {
        ("290000", "ilha", 600),
        ("230000", "ilha", 300),
        ("PT-20", "regiao", 900),
    }
    results = validate(A1980, tmp_path)
    assert passou(results)
    found = {r.id: r for r in results}
    assert found["cobertura"].linhas == []
    assert found["dhondt"].linhas == []
    # The scanned map is listed and not read; the votes of the lists left out are missing.
    assert [row[0] for row in found["fonte-por-ler"].linhas] == [
        f"{A1980}/cne-mapa-regional-imagem"
    ]
    assert len(found["soma-votos"].linhas) == 2
    # The book ties its names to the region alone, and its seats are compared there.
    assert {p["territorio_id"] for p in table("candidatura")} == {"PT-20"}
    assert found["eleitos-mandatos"].linhas == []
    # It prints a total that its own lists do not add up to: said, and not corrected.
    notes = {n["marcador"]: str(n["texto"]) for n in table("fonte_nota")}
    assert "imprime 6 no total" in notes["total de eleitos"]
    assert "somam 5" in notes["total de eleitos"]


def test_a_page_with_too_much_drawing_fails_before_it_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cne_livro_regional, "MAX_CONTEUDO", 3)
    with pytest.raises(ParseError, match="page 1 has .* bytes of drawing"):
        cne_livro_regional.paginas(pdf(["one"]), ITEM)
