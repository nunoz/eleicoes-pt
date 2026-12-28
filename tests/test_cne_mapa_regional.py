"""Tests of the parser for the official maps of the regional elections."""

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

from eleicoes_pt import cne_mapa_regional
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import build
from eleicoes_pt.cne_mapa_regional import (
    NOTA_COMPENSACAO,
    NOTA_EM_BRANCO,
    NOTA_SO_ELEITAS,
    Pagina,
    parse_mapa,
    parse_paginas,
)
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.validate import passou, validate

A1996, D1996 = "alraa-1996-10-13", date(1996, 10, 13)
ITEM = "cne/alr/resultados_alraa_1996.pdf"
ACORES = (
    "Mapa oficial com os resultados das eleições para a Assembleia Legislativa Regional "
    "dos Açores realizadas em 13 de Outubro de 1996"
)
MADEIRA = (
    "Mapa oficial com os resultados das eleições para a Assembleia Legislativa Regional "
    "da Madeira realizadas em 13 de Outubro de 1996"
)
ROTULOS = "Eleitores inscritos Votantes Votos brancos Votos nulos"
CABECA = "N.o   N.o   %   N.o   %   N.o   %"
LISTA = "   N.o   %   md"
TOTAL = "Círculos eleitorais     Total de mandatos"
LEGENDA = (
    "md — número de mandatos.",
    "PS — Partido Socialista.",
    "PPD/PSD — Partido Social-Democrata.",
    "Comissão Nacional de Eleições, 23 de Outubro de 1996.",
)
SAO_MIGUEL = "São Miguel ......   1 000   600   60,00   10   1,67   5   0,83"
TERCEIRA = "Terceira ........   500   300   60,00   4   1,33   6   2,00"
TOTAIS = "Totais ......   1 500   900   60,00   14   1,56   11   1,22"
LINHAS = (
    f"{SAO_MIGUEL}   385   64,17   2   200   33,33   1   3",
    f"{TERCEIRA}   90   30,00   –   200   66,67   2   2",
    f"{TOTAIS}   475   52,78   2   400   44,44   3   5",
)


def metade(listas: str, cabeca: str, linhas: Sequence[str], total: bool = True) -> Pagina:
    """Return the lines and the drawn pieces of one half of a table."""
    above = [TOTAL] if total else ["Círculos eleitorais"]
    return Pagina("", (*above, cabeca, *linhas), (listas, *above, cabeca))


def pagina(titulo: str, *metades: Pagina, legenda: Sequence[str] = LEGENDA) -> Pagina:
    """Return one page with a title, the halves of a table and its legend."""
    lines = [titulo, *(line for half in metades for line in half.linhas), *legenda]
    pieces = [titulo, *(piece for half in metades for piece in half.fragmentos)]
    return Pagina(titulo, tuple(lines), tuple(pieces))


def simples(linhas: Sequence[str] = LINHAS, titulo: str = ACORES) -> Pagina:
    return pagina(titulo, metade(f"{ROTULOS} PS PPD/PSD", CABECA + LISTA * 2, linhas))


def ler(*pages: Pagina, dia: date = D1996, orgao: str = "ALRAA", ato_id: str = A1996) -> Parsed:
    return parse_paginas(pages, ato_id=ato_id, data_ato=dia, orgao=orgao, origem=ITEM)


def votos(parsed: Parsed, codigo: str) -> dict[str, tuple[int | None, int | None]]:
    return {o.sigla: (o.votos, o.mandatos) for o in parsed.opcoes if o.codigo == codigo}


def test_the_map_gives_each_island_and_the_region() -> None:
    parsed = ler(simples())

    assert [(r.codigo, r.nivel, r.nome) for r in parsed.resultados] == [
        ("1", "ilha", "São Miguel"),
        ("2", "ilha", "Terceira"),
        ("TOTAL", "regiao", "Totais"),
    ]
    first, _, total = parsed.resultados
    assert (first.inscritos, first.votantes, first.brancos, first.nulos) == (1000, 600, 10, 5)
    assert (first.mandatos, first.fonte_local) == (3, f"{ITEM}#1")
    assert (total.inscritos, total.votantes, total.mandatos) == (1500, 900, 5)
    assert votos(parsed, "1") == {"PS": (385, 2), "PPD/PSD": (200, 1)}
    assert votos(parsed, "2") == {"PS": (90, 0), "PPD/PSD": (200, 2)}
    assert votos(parsed, "TOTAL") == {"PS": (475, 2), "PPD/PSD": (400, 3)}
    assert {o.sigla: o.denominacao for o in parsed.opcoes} == {
        "PS": "Partido Socialista",
        "PPD/PSD": "Partido Social-Democrata",
    }
    assert parsed.notas == {"apuramento": "definitivo"}
    assert not parsed.candidatos
    assert not parsed.eleitos


def test_the_concelhos_of_madeira_are_its_constituencies() -> None:
    lines = [
        line.replace("São Miguel", "Funchal").replace("Terceira", "Calheta") for line in LINHAS
    ]
    parsed = ler(simples(lines, MADEIRA), orgao="ALRAM", ato_id="alram-1996-10-13")

    assert [(r.codigo, r.nivel, r.nome) for r in parsed.resultados] == [
        ("1", "concelho", "Funchal"),
        ("2", "concelho", "Calheta"),
        ("TOTAL", "regiao", "Totais"),
    ]


def test_a_table_in_two_halves_is_read_as_one() -> None:
    first = metade(
        f"{ROTULOS} PS",
        CABECA + LISTA,
        (f"{SAO_MIGUEL}   385   64,17   2", f"{TERCEIRA}   90   30,00   –", f"{TOTAIS}   475   2"),
        total=False,
    )
    second = metade(
        "PPD/PSD",
        LISTA.strip(),
        (
            "São Miguel ......   200   33,33   1   3",
            "Terceira ...   200   2   2",
            "Totais   400   3   5",
        ),
    )
    with pytest.raises(ParseError, match="does not fit the columns"):
        ler(pagina(ACORES, first, second))

    whole = [
        f"{SAO_MIGUEL}   385   64,17   2",
        f"{TERCEIRA}   90   30,00   –",
        f"{TOTAIS}   475   52,78   2",
    ]
    rest = [
        "São Miguel ......   200   33,33   1   3",
        "Terceira ........   200   66,67   2   2",
        "Totais ......   400   44,44   3   5",
    ]
    parsed = ler(
        pagina(
            ACORES,
            metade(f"{ROTULOS} PS", CABECA + LISTA, whole, total=False),
            metade("PPD/PSD", LISTA.strip(), rest),
        )
    )

    assert votos(parsed, "1") == {"PS": (385, 2), "PPD/PSD": (200, 1)}
    assert [r.mandatos for r in parsed.resultados] == [3, 2, 5]


def test_seats_left_blank_are_zero_and_the_map_says_so() -> None:
    lines = (
        LINHAS[0],
        f"{TERCEIRA}   90   30,00   200   66,67   2   2",
        LINHAS[2],
    )
    parsed = ler(simples(lines))

    assert votos(parsed, "2") == {"PS": (90, 0), "PPD/PSD": (200, 2)}
    assert parsed.notas["nota mandatos"] == NOTA_EM_BRANCO


@pytest.mark.parametrize("cells", ["n. c.", "–   –   –", "n.c.   –   –"])
def test_a_list_that_did_not_stand_in_a_constituency_has_no_row_there(cells: str) -> None:
    lines = (
        LINHAS[0],
        f"{TERCEIRA}   {cells}   290   96,67   2   2",
        f"{TOTAIS}   385   42,78   2   490   54,44   3   5",
    )
    parsed = ler(simples(lines))

    assert votos(parsed, "2") == {"PPD/PSD": (290, 2)}
    assert votos(parsed, "TOTAL") == {"PS": (385, 2), "PPD/PSD": (490, 3)}


def test_the_constituency_of_compensation_has_seats_and_no_votes() -> None:
    lines = (
        LINHAS[0],
        LINHAS[1],
        "Círculo regional de",
        (
            "compensação ......   (1 500)   (900)   (60,00)   (14)   (1,56)   (11)   (1,22)"
            "   (475)   (52,78)   1   (400)   (44,44)   –   1"
        ),
        f"{TOTAIS}   475   52,78   3   400   44,44   3   6",
    )
    parsed = ler(simples(lines))

    row = parsed.resultados[2]
    assert (row.codigo, row.nivel, row.nome) == (
        "COMPENSACAO",
        "circulo",
        "Círculo regional de compensação",
    )
    assert (row.inscritos, row.votantes, row.brancos, row.nulos, row.mandatos) == (
        None,
        None,
        None,
        None,
        1,
    )
    assert votos(parsed, "COMPENSACAO") == {"PS": (None, 1), "PPD/PSD": (None, 0)}
    assert parsed.notas["nota compensação"] == NOTA_COMPENSACAO


def test_a_count_split_by_the_layout_is_put_together() -> None:
    lines = (
        (
            "São Miguel ......   1   000   600   60,00   10   1,67   5   0,83"
            "   385   64,17   2   200   33,33   1   3"
        ),
        LINHAS[1],
        LINHAS[2],
    )

    assert ler(simples(lines)).resultados[0].inscritos == 1000


def test_a_percentage_without_its_comma_is_still_a_percentage() -> None:
    lines = (LINHAS[0].replace("60,00", "6000").replace("64,17", "64 17"), LINHAS[1], LINHAS[2])
    parsed = ler(simples(lines))

    assert parsed.resultados[0].votantes == 600
    assert votos(parsed, "1") == {"PS": (385, 2), "PPD/PSD": (200, 1)}


def test_a_file_with_both_regions_gives_each_its_table() -> None:
    madeira = [
        line.replace("São Miguel", "Funchal").replace("Terceira", "Calheta") for line in LINHAS
    ]
    pages = (simples(madeira, MADEIRA), simples())

    assert [r.nome for r in ler(*pages).resultados] == ["São Miguel", "Terceira", "Totais"]
    other = ler(*pages, orgao="ALRAM", ato_id="alram-1996-10-13")
    assert [r.nome for r in other.resultados] == ["Funchal", "Calheta", "Totais"]


@pytest.mark.parametrize(
    ("pages", "dia", "orgao", "message"),
    [
        ([simples()], date(2000, 10, 15), "ALRAA", "the map is of 1996-10-13"),
        ([simples()], D1996, "ALRAM", "no map of the elections of Madeira"),
        ([Pagina("", (), ())], D1996, "ALRAA", "no map of the elections of Açores"),
        ([simples()], D1996, "AR", "unknown organ"),
        (
            [simples((LINHAS[0], LINHAS[1].replace("2   2", "1   2"), LINHAS[2]))],
            D1996,
            "ALRAA",
            "Terceira",
        ),
        (
            [simples((LINHAS[0].replace("385", "38x"), LINHAS[1], LINHAS[2]))],
            D1996,
            "ALRAA",
            "a row of figures with text among them",
        ),
        ([simples(LINHAS[:2])], D1996, "ALRAA", "ends before its totals"),
        (
            [pagina(ACORES, metade(f"{ROTULOS} PS", CABECA + LISTA * 2, LINHAS))],
            D1996,
            "ALRAA",
            "1 lists named over the columns of 2",
        ),
        (
            [simples((LINHAS[0], LINHAS[0], LINHAS[2]))],
            D1996,
            "ALRAA",
            "a constituency is in the table twice",
        ),
    ],
)
def test_unexpected_maps_fail(pages: Sequence[Pagina], dia: date, orgao: str, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler(*pages, dia=dia, orgao=orgao)


POR_LISTA = (
    "Mapa oficial com o resultado da eleição para a Assembleia Legislativa da Região Autónoma "
    "dos Açores realizada em 25 de outubro de 2020"
)
D2020 = date(2020, 10, 25)


def por_lista(*rows: str) -> Pagina:
    lines = (
        POR_LISTA,
        "                    São Miguel      Terceira      Compensação",
        "       Inscritos      1000      500      –      1500",
        "Votantes (VTT) . . . . . .   Número      600      300      –      900",
        "                             %/INSC      60,00      60,00      –      60,00",
        "Abstenção. . . . . . . .   %/INSC      40,00      40,00      –      40,00",
        "Brancos . . . . . . . .   Número      10      4      –      14",
        "                             %/VTT      1,67      1,33      –      1,56",
        "Nulos . . . . . . . . .   Número      5      6      –      11",
        "                             %/VTT      0,83      2,00      –      1,22",
        "Votos Val. Exp. (VVE). . . .   Número      585      290      –      875",
        "                             %/VTT      97,50      96,67      –      97,22",
        *rows,
        "       % — percentagem.",
        "       MD — número de mandatos",
        "       B.E. — Bloco de Esquerda.",
        "       PS — Partido Socialista.",
        "       PPD/PSD — Partido Social Democrata.",
    )
    return Pagina(POR_LISTA, lines, ())


LISTAS_2020 = (
    "B.E.. . . . . . . . . .   Número      n.c.      20      20,00      20",
    "                             %/VVE*      –      6,90      –      2,29",
    "PPD/PSD . . . . . . . .   Número      200      180      380,00      380",
    "                             %/VVE*      34,19      62,07      –      43,43",
    "                             MD1214",
    "PS. . . . . . . . . . .   Número      385      90      237,50      475",
    "                             %/VVE*      65,81      31,03      –      54,29",
    "                             MD2––2",
)


def test_the_table_with_a_column_for_each_constituency_is_read_by_list() -> None:
    parsed = ler(por_lista(*LISTAS_2020), dia=D2020, ato_id="alraa-2020-10-25")

    assert [(r.codigo, r.nivel, r.nome, r.inscritos, r.mandatos) for r in parsed.resultados] == [
        ("1", "ilha", "São Miguel", 1000, None),
        ("2", "ilha", "Terceira", 500, None),
        ("COMPENSACAO", "circulo", "Compensação", None, None),
        ("TOTAL", "regiao", "Total", 1500, None),
    ]
    assert votos(parsed, "1") == {"PPD/PSD": (200, 1), "PS": (385, 2)}
    assert votos(parsed, "2") == {"B.E.": (20, 0), "PPD/PSD": (180, 2), "PS": (90, 0)}
    assert votos(parsed, "COMPENSACAO") == {
        "B.E.": (None, 0),
        "PPD/PSD": (None, 1),
        "PS": (None, 0),
    }
    assert votos(parsed, "TOTAL") == {"B.E.": (20, 0), "PPD/PSD": (380, 4), "PS": (475, 2)}
    assert parsed.notas["nota mandatos"] == NOTA_SO_ELEITAS
    assert parsed.notas["nota compensação"] == NOTA_COMPENSACAO
    assert {o.sigla: o.denominacao for o in parsed.opcoes}["B.E."] == "Bloco de Esquerda"


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("MD1214", "MD1215", "ways to cut the seats"),
        ("MD2––2", "MD2–2", "ways to cut the seats"),
        ("385      90      237,50      475", "385      90      475", "3 figures for 4 columns"),
        ("PS. . . . . . . . . . .   Número", "PPD/PSD . . . . . . . .   Número", "twice"),
    ],
)
def test_unexpected_tables_by_list_fail(old: str, new: str, message: str) -> None:
    rows = [row.replace(old, new) for row in LISTAS_2020]
    assert rows != list(LISTAS_2020)
    with pytest.raises(ParseError, match=message):
        ler(por_lista(*rows), dia=D2020, ato_id="alraa-2020-10-25")


def relacao(regiao: str, primeiro: str, segundo: str) -> list[str]:
    """Return the page of the elected of the table of ``simples``: two and one, then two."""
    return [
        "Relação dos deputados eleitos para a Assembleia Legislativa Regional",
        f"{regiao}.",
        f"1 — Círculo eleitoral de {primeiro} (3)",
        "PS — Partido Socialista (2):",
        "Pessoa Fictícia Um.",
        "Pessoa Fictícia Dois.",
        "PPD/PSD — Partido Social-Democrata (1):",
        "Pessoa Fictícia Três.",
        f"2 — Círculo eleitoral da {segundo} (2)",
        "PPD/PSD — Partido Social-Democrata (2):",
        "Pessoa Fictícia Quatro.",
        "Pessoa Fictícia Cinco.",
        "Comissão Nacional de Eleições, 23 de Outubro de 1996.",
    ]


def ficheiro(segundo: str = "Terceira") -> bytes:
    """Return a file with the elected and the table of ``simples`` as its text."""
    return pdf(
        relacao("dos Açores", "São Miguel", segundo),
        [ACORES, f"{ROTULOS} PS PPD/PSD", TOTAL, CABECA + LISTA * 2, *LINHAS, *LEGENDA],
    )


def test_the_text_of_a_file_is_read_as_lines_and_as_drawn() -> None:
    parsed = parse_mapa(ficheiro(), ato_id=A1996, data_ato=D1996, orgao="ALRAA", origem=ITEM)

    assert [r.nome for r in parsed.resultados] == ["São Miguel", "Terceira", "Totais"]
    assert votos(parsed, "TOTAL") == {"PS": (475, 2), "PPD/PSD": (400, 3)}
    assert [(e.codigo, e.nivel, e.sigla, e.ordem) for e in parsed.eleitos] == [
        ("1", "ilha", "PS", 1),
        ("1", "ilha", "PS", 2),
        ("1", "ilha", "PPD/PSD", 1),
        ("2", "ilha", "PPD/PSD", 1),
        ("2", "ilha", "PPD/PSD", 2),
    ]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"not a PDF", "not a PDF this reader takes"),
        (pdf([]), "no map of the elections of Açores"),
        (pdf(*([["x"]] * 9)), "pages"),
        (ficheiro("Graciosa"), "elected in a constituency the table does not have"),
    ],
)
def test_what_cannot_be_read_fails(content: bytes, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse_mapa(content, ato_id=A1996, data_ato=D1996, orgao="ALRAA", origem=ITEM)


def test_an_act_of_islands_is_built_and_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "raw" / ITEM).parent.mkdir(parents=True)
    (tmp_path / "raw" / ITEM).write_bytes(ficheiro())
    list_path = tmp_path / "raw" / "ine" / "codigos_1960_2021.xlsx"
    list_path.parent.mkdir(parents=True)
    write_xlsx(list_path, {"Compara": comparison()})
    write_manifest(
        tmp_path, {ITEM: tmp_path / "raw" / ITEM, "ine/codigos_1960_2021.xlsx": list_path}
    )
    changed = dataclasses.replace(ATOS[A1996], territorio_data=date(1981, 12, 31))
    monkeypatch.setitem(ATOS, A1996, changed)

    build(A1996, tmp_path)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(tmp_path / "processed" / A1996 / f"{name}.parquet").to_pylist()

    (source,) = (f for f in table("fonte") if f["fonte_id"] == f"{A1996}/cne-mapa-regional")
    assert (source["entidade"], source["apuramento"]) == ("CNE", "definitivo")
    assert {(r["territorio_id"], r["nivel"], r["mandatos"]) for r in table("resultado")} == {
        ("290000", "ilha", 3),
        ("230000", "ilha", 2),
        ("PT-20", "regiao", 5),
    }
    assert {a["metodo"] for a in table("territorio_alias")} == {"nome", "agregado"}
    results = validate(A1996, tmp_path)
    assert passou(results)
    found = {r.id: r for r in results}
    assert found["cobertura"].linhas == []
    assert found["soma-votos"].linhas == []
    assert found["dhondt"].linhas == []
    assert {
        (p["territorio_id"], p["sigla"], p["ordem"], p["eleito"]) for p in table("candidatura")
    } == {
        ("290000", "PS", 1, True),
        ("290000", "PS", 2, True),
        ("290000", "PPD/PSD", 1, True),
        ("230000", "PPD/PSD", 1, True),
        ("230000", "PPD/PSD", 2, True),
    }
    # The region has seats and no names of its own: they are those of its islands.
    assert found["eleitos-mandatos"].linhas == []


def test_an_act_of_madeira_allots_its_seats_by_concelho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ato_id, item = "alram-1996-10-13", "cne/alr/resultados_alram_1996.pdf"
    lines = [
        line.replace("São Miguel", "Funchal").replace("Terceira", "Calheta") for line in LINHAS
    ]
    elected = relacao("da Madeira", "Funchal", "Calheta")
    content = pdf(
        elected, [MADEIRA, f"{ROTULOS} PS PPD/PSD", TOTAL, CABECA + LISTA * 2, *lines, *LEGENDA]
    )
    (tmp_path / "raw" / item).parent.mkdir(parents=True)
    (tmp_path / "raw" / item).write_bytes(content)
    # Another Calheta, in the Açores: the name alone does not say which is meant.
    islands = [
        *comparison(),
        ["", "", "", "25", "Ilha de São Jorge"],
        ["2001", "x", "Calheta", "2501", "Calheta"],
        ["", "", "", "31", "Ilha da Madeira"],
        ["2201", "x", "Calheta", "3101", "Calheta"],
        ["2203", "x", "Funchal", "3103", "Funchal"],
    ]
    list_path = tmp_path / "raw" / "ine" / "codigos_1960_2021.xlsx"
    list_path.parent.mkdir(parents=True)
    write_xlsx(list_path, {"Compara": islands})
    write_manifest(
        tmp_path, {item: tmp_path / "raw" / item, "ine/codigos_1960_2021.xlsx": list_path}
    )
    changed = dataclasses.replace(ATOS[ato_id], territorio_data=date(1981, 12, 31), concelhos=2)
    monkeypatch.setitem(ATOS, ato_id, changed)

    build(ato_id, tmp_path)

    rows = pq.read_table(tmp_path / "processed" / ato_id / "resultado.parquet").to_pylist()
    assert {(r["territorio_id"], r["nivel"], r["mandatos"]) for r in rows} == {
        ("310300", "concelho", 3),
        ("310100", "concelho", 2),
        ("PT-30", "regiao", 5),
    }
    results = validate(ato_id, tmp_path)
    assert passou(results)
    found = {r.id: r for r in results}
    assert found["cobertura"].linhas == []
    assert found["dhondt"].linhas == []
    assert found["dhondt-varios-circulos"].linhas == []

    # The check does look at the concelhos: a seat moved between lists is reported.
    wrong = [
        line.replace("90   30,00   –   200   66,67   2", "90   30,00   1   200   66,67   1")
        for line in lines
    ]
    wrong[2] = wrong[2].replace(
        "475   52,78   2   400   44,44   3", "475   52,78   3   400   44,44   2"
    )
    assert wrong != lines
    (tmp_path / "raw" / item).write_bytes(
        pdf(
            elected, [MADEIRA, f"{ROTULOS} PS PPD/PSD", TOTAL, CABECA + LISTA * 2, *wrong, *LEGENDA]
        )
    )
    write_manifest(
        tmp_path, {item: tmp_path / "raw" / item, "ine/codigos_1960_2021.xlsx": list_path}
    )
    build(ato_id, tmp_path)
    found = {r.id: r for r in validate(ato_id, tmp_path)}
    assert [row[2] for row in found["dhondt"].linhas] == ["310100"]
    # Nor do the names agree with the seats any longer, in that concelho alone.
    assert [row[2:] for row in found["eleitos-mandatos"].linhas] == [
        ("310100", "PPD/PSD", 1, 2),
        ("310100", "PS", 1, 0),
    ]


def test_a_row_with_too_many_readings_fails_before_they_are_tried() -> None:
    # Each list may be read with its seats or with the seats as the start of the next
    # count: twenty of them are a million readings, which no map has.
    forma = cne_mapa_regional._Forma((), 20, 1, False)  # pyright: ignore[reportPrivateUsage]
    passos = cne_mapa_regional._Passos("x")  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(ParseError, match="too many ways to read the row"):
        cne_mapa_regional._leituras(  # pyright: ignore[reportPrivateUsage]
            ["2", "345", "1,0"] * 20, forma, passos
        )


def test_a_run_of_seats_with_too_many_cuts_fails_before_they_are_tried() -> None:
    with pytest.raises(ParseError, match="too many ways to read the row"):
        cne_mapa_regional._cortar("1" * 36, 18, "x")  # pyright: ignore[reportPrivateUsage]


def test_a_line_longer_than_any_map_has_fails() -> None:
    page = Pagina("", ("x" * (cne_mapa_regional.MAX_LINHA + 1),))
    with pytest.raises(ParseError, match="a line of 4001 characters"):
        parse_paginas([page], ato_id=A1996, data_ato=D1996, orgao="ALRAA", origem=ITEM)


def test_a_run_of_digits_longer_than_a_count_is_not_a_count() -> None:
    lines = (LINHAS[0].replace("1 000", "1" * 13), LINHAS[1], LINHAS[2])
    with pytest.raises(ParseError, match="a row of figures with text among them"):
        ler(simples(lines))
