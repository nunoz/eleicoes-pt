"""Tests of the reader of the tables of results in the official map of 2009."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

import pytest

from eleicoes_pt.cne_mapa_al import chave_sigla
from eleicoes_pt.cne_mapa_al_quadros import LISTAS, Quadros, juntar, ler_quadros
from eleicoes_pt.model import Eleito, Lugar, Parsed, ParseError
from eleicoes_pt.pdf_celulas import Celula

ORIGEM = "mapa.pdf"
# Where the columns of the tables are centred. Every glyph is 4 points wide.
PASSO = 8.5
FREGUESIA = 200.0
ORGAO = 330.0
AFLUENCIA = {"INSC": 380.0, "VOT": 430.0, "BR": 480.0, "NUL": 530.0}
COLUNAS = {name: 600.0 + 60.0 * index for index, name in enumerate(LISTAS)}
ANEXO = {"[A]": 420.0, "[B]": 820.0, "[C]": 1220.0}
TITULO_II = "II — Percentagens de votos expressos nas candidaturas e mandatos atribuídos"


@dataclass(frozen=True)
class Linha:
    """One organ in one territory, as the three tables print it."""

    codigo: str
    concelho: str
    freguesia: str = ""
    orgao: str = "CM"
    votos: Mapping[str, int | Sequence[int]] = field(default_factory=dict[str, "int | list[int]"])
    mandatos: Mapping[str, int | Sequence[int]] = field(
        default_factory=dict[str, "int | list[int]"]
    )
    anexo: Mapping[str, tuple[str, str]] = field(default_factory=dict[str, tuple[str, str]])
    votantes: int | None = None
    percentagens: Mapping[str, str] = field(default_factory=dict[str, str])
    # What table II prints for the names and the code, where it is not what table I does.
    no_quadro_ii: tuple[str, str, str] | None = None


def centrada(y: float, centre: float, text: str) -> Celula:
    return Celula(y, centre - 2.0 * len(text), centre + 2.0 * len(text), text)


def a_partir(y: float, start: float, text: str) -> Celula:
    return Celula(y, start, start + 4.0 * len(text), text)


def _lista(value: int | Sequence[int]) -> list[int]:
    return [value] if isinstance(value, int) else list(value)


def _nomes(y: float, codigo: str, concelho: str, freguesia: str, orgao: str) -> list[Celula]:
    cells = [a_partir(y, 40.0, codigo), a_partir(y, 80.0, concelho), a_partir(y, ORGAO, orgao)]
    return [*cells, a_partir(y, FREGUESIA, freguesia)] if freguesia else cells


def _titulos(section: str, district: str) -> list[Celula]:
    heads = ("CÓD", 50.0), ("CONC", 110.0), ("FREG", 230.0), ("ÓRG", 336.0)
    return [
        a_partir(40.0, 380.0, section),
        a_partir(50.0, 380.0, district),
        *(centrada(70.0, x, name) for name, x in heads),
    ]


def _validos(row: Linha) -> int:
    return sum(sum(_lista(value)) for value in row.votos.values())


def _quadro_i(rows: Sequence[Linha], district: str) -> list[Celula]:
    cells = _titulos("I — Resultados", district)
    cells += [centrada(70.0, x, name) for name, x in {**AFLUENCIA, **COLUNAS}.items()]
    y = 90.0
    for row in rows:
        cells += _nomes(y, row.codigo, row.concelho, row.freguesia, row.orgao)
        if not row.votos:
            cells += [centrada(y, AFLUENCIA["INSC"], "(P)"), centrada(y, AFLUENCIA["VOT"], "0")]
        else:
            voters = row.votantes if row.votantes is not None else _validos(row) + 5
            for name, value in (("INSC", 9000), ("VOT", voters), ("BR", 3), ("NUL", 2)):
                cells.append(centrada(y, AFLUENCIA[name], str(value)))
        for name, value in row.votos.items():
            for depth, votes in enumerate(_lista(value)):
                cells.append(centrada(y + depth * PASSO, COLUNAS[name], str(votes)))
        y += 2.5 * PASSO
    return cells


def _quadro_ii(rows: Sequence[Linha], district: str) -> list[Celula]:
    cells = _titulos(TITULO_II, district)
    for name, x in COLUNAS.items():
        cells += [centrada(70.0, x, name), centrada(78.0, x - 15, "%"), centrada(78.0, x + 15, "M")]
    y = 90.0
    for row in rows:
        if not row.votos:
            continue
        codigo, concelho, freguesia = row.no_quadro_ii or (
            row.codigo.lstrip("0"),
            row.concelho,
            row.freguesia,
        )
        cells += _nomes(y, codigo, concelho, freguesia, row.orgao)
        for name, x in COLUNAS.items():
            votes, seats = _lista(row.votos.get(name, [])), _lista(row.mandatos.get(name, 0))
            if not votes:  # the map prints no seats where no list stood
                cells.append(centrada(y, x + 15, str(seats[0])))
            for depth, value in enumerate(votes):
                share = f"{100 * value / _validos(row):.2f}".replace(".", ",")
                share = row.percentagens.get(name, share)
                cells.append(centrada(y + depth * PASSO, x - 15, share))
                cells.append(centrada(y + depth * PASSO, x + 15, str(seats[depth])))
        y += 2.5 * PASSO
    return cells


def _anexo(rows: Sequence[Linha], district: str) -> list[Celula]:
    cells = _titulos("ANEXO", district)
    for name, x in ANEXO.items():
        cells += [centrada(70.0, x, f"{name} Sigla"), centrada(70.0, x + 200, "Denominação")]
    y = 90.0
    for row in rows:
        if not row.anexo:
            continue
        cells += _nomes(y, row.codigo, row.concelho, row.freguesia, row.orgao)
        for name, (sigla, denominacao) in row.anexo.items():
            if sigla:
                cells.append(centrada(y, ANEXO[name], sigla))
            for depth, text in enumerate(denominacao.split("|")):
                cells.append(a_partir(y + depth * PASSO, ANEXO[name] + 60, text))
        y += 2.5 * PASSO
    return cells


def quadros(
    *rows: Linha, distrito: str = "010000 — Aveiro", notas: Sequence[str] = ()
) -> list[list[Celula]]:
    """Return the pages with the tables of results of one district."""
    noted = [
        a_partir(700.0 + PASSO * index, 60.0, text)
        for index, text in enumerate(("Observações:", *notas) if notas else ())
    ]
    return [_quadro_i(rows, distrito) + noted, _quadro_ii(rows, distrito), _anexo(rows, distrito)]


def dos_eleitos(parsed: Parsed) -> list[Linha]:
    """Return rows of results that agree with the elected of a map: 100 votes a seat."""
    rows: list[Linha] = []
    for place in parsed.lugares:
        count: dict[str, int] = {}
        for person in parsed.eleitos:
            if (person.orgao, person.codigo) == (place.orgao, place.codigo):
                count[person.sigla or ""] = count.get(person.sigla or "", 0) + 1
        letters = iter(ANEXO)
        columns = {sigla: sigla if sigla in LISTAS else next(letters) for sigla in count or {"PS"}}
        rows.append(
            Linha(
                place.impresso or "",
                place.pai or place.nome,
                place.nome if place.pai else "",
                place.orgao,
                votos={columns[sigla]: 100 * n for sigla, n in (count or {"PS": 1}).items()},
                mandatos={columns[sigla]: n for sigla, n in (count or {"PS": 1}).items()},
                anexo={c: (s, f"LISTA {s}") for s, c in columns.items() if c in ANEXO},
            )
        )
    return rows


CAMARA = Linha(
    "010100",
    "ÁGUEDA",
    votos={"PS": 600, "PCP-PEV": 50, "[A]": 350},
    mandatos={"PS": 4, "[A]": 3},
    anexo={"[A]": ("PPD/PSD . CDS-PP", "JUNTOS POR ÁGUE-|DA")},
)
JUNTA = Linha(
    "010101", "ÁGUEDA", "AGADÃO", "AF", votos={"PS": 60, "[B]": 40}, mandatos={"PS": 5, "[B]": 4}
)
JUNTA = replace(JUNTA, anexo={"[B]": ("upa", "UNIDOS POR AGADÃO")})
ASSEMBLEIA = replace(CAMARA, orgao="AM")
BASE = (CAMARA, ASSEMBLEIA, JUNTA)


def ler(*rows: Linha, **options: Sequence[str]) -> Quadros:
    return ler_quadros(quadros(*rows, **options), ORIGEM)  # type: ignore[arg-type]


def listas(found: Quadros, index: int = 0) -> list[tuple[str | None, str | None, int, int | None]]:
    return [(x.sigla, x.denominacao, x.votos, x.mandatos) for x in found.linhas[index].listas]


def test_a_figure_is_of_the_column_it_is_centred_on() -> None:
    found = ler(*BASE)

    assert listas(found) == [
        ("PS", None, 600, 4),
        ("PCP-PEV", None, 50, 0),
        ("PPD/PSD . CDS-PP", "JUNTOS POR ÁGUEDA", 350, 3),
    ]
    assert found.linhas[0].afluencia == {"INSC": 9000, "VOT": 1005, "BR": 3, "NUL": 2}
    assert listas(found, 2) == [("PS", None, 60, 5), ("upa", "UNIDOS POR AGADÃO", 40, 4)]
    assert found.linhas[2].chave == ("AVEIRO", "AF", "AGUEDA", "AGADAO")
    assert found.linhas[2].where == f"{ORIGEM}: page 1, 010101 AF"
    assert (found.percentagens, found.pelo_codigo) == ([], 0)


def test_two_lists_of_one_column_are_one_under_the_other() -> None:
    row = replace(
        JUNTA,
        votos={"PS": 60, "[C]": [30, 10]},
        mandatos={"PS": 5, "[C]": [3, 1]},
        anexo={"[C]": ("upa", "UNIDOS POR AGADÃO")},
    )
    pages = quadros(CAMARA, ASSEMBLEIA, row)
    y = next(cell.linha for cell in pages[2] if cell.texto == "upa") + PASSO
    pages[2] += [
        centrada(y, ANEXO["[C]"], "mia"),
        a_partir(y, ANEXO["[C]"] + 60, "MOVIMENTO POR AGADÃO"),
    ]

    assert listas(ler_quadros(pages, ORIGEM), 2) == [
        ("PS", None, 60, 5),
        ("upa", "UNIDOS POR AGADÃO", 30, 3),
        ("mia", "MOVIMENTO POR AGADÃO", 10, 1),
    ]


def test_figures_set_close_together_are_parted() -> None:
    pages = quadros(*BASE)
    cells = [c for c in pages[0] if c.texto in ("9000", "1005") and c.linha == 90.0]
    pages[0] = [c for c in pages[0] if c not in cells]
    # 9000 and 1005 in one cell, as wide as from the start of one to the end of the other.
    pages[0].append(Celula(90.0, cells[0].inicio, cells[1].fim, "9000 " + " " * 7 + " 1005"))

    assert ler_quadros(pages, ORIGEM).linhas[0].afluencia["VOT"] == 1005


def test_a_plenary_has_no_votes_and_carries_the_note_of_the_map() -> None:
    parsed = Parsed()
    row = Linha("010102", "ÁGUEDA", "BELAZAIMA", "AF")
    tables = ler_quadros(
        quadros(*BASE, row, notas=["(P) Freguesia com menos", "de 150 eleitores."]), ORIGEM
    )

    juntar(parsed, tables, "al-2009-10-11")

    last = parsed.resultados[-1]
    assert (last.inscritos, last.votantes, last.mensagem) == (None, None, "nota I Aveiro (P)")
    assert parsed.notas["nota I Aveiro (P)"] == "Freguesia com menos de 150 eleitores."
    assert [o for o in parsed.opcoes if o.codigo == last.codigo] == []


def test_a_mark_without_a_note_fails() -> None:
    row = Linha("010102", "ÁGUEDA", "BELAZAIMA", "AF")

    with pytest.raises(ParseError, match=r"marks that no note explains: \['nota I Aveiro \(P\)'\]"):
        juntar(Parsed(), ler(*BASE, row), "al-2009-10-11")


def test_a_row_of_seats_under_another_name_is_tied_by_its_code_and_its_percentages() -> None:
    renamed = replace(JUNTA, no_quadro_ii=("10101", "ÁGUEDA", "STA AGADÃO"))
    found = ler(CAMARA, ASSEMBLEIA, renamed)
    assert found.pelo_codigo == 1
    assert listas(found, 2) == [("PS", None, 60, 5), ("upa", "UNIDOS POR AGADÃO", 40, 4)]

    other = replace(renamed, percentagens={"PS": "40,00", "[B]": "60,00"})
    with pytest.raises(ParseError, match="a row of results without its row of seats"):
        ler(CAMARA, ASSEMBLEIA, other)


@pytest.mark.parametrize(("printed", "wrong"), [("5,00", 0), ("5", 0), ("5,1", 1), ("6,00", 1)])
def test_percentages_that_are_not_those_of_the_votes_are_counted(printed: str, wrong: int) -> None:
    found = ler(replace(CAMARA, percentagens={"PCP-PEV": printed}), ASSEMBLEIA, JUNTA)

    assert len(found.percentagens) == wrong
    assert listas(found)[1] == ("PCP-PEV", None, 50, 0)


def test_a_row_that_does_not_add_up_is_kept_and_counted() -> None:
    parsed = Parsed()
    juntar(parsed, ler(replace(CAMARA, votantes=1000), ASSEMBLEIA, JUNTA), "al-2009-10-11")

    assert parsed.resultados[0].votantes == 1000
    assert (
        "Em 1 linhas os votos, os brancos e os nulos não somam" in parsed.notas["nota resultados"]
    )


def test_the_only_list_of_the_annex_is_that_of_the_only_column_left() -> None:
    found = ler(CAMARA, ASSEMBLEIA, replace(JUNTA, anexo={"[C]": ("upa", "UNIDOS POR AGADÃO")}))

    assert found.trocadas == 1
    assert listas(found, 2)[1] == ("upa", "UNIDOS POR AGADÃO", 40, 4)


def test_an_annex_with_more_lists_than_the_row_fails() -> None:
    row = replace(JUNTA, anexo={**JUNTA.anexo, "[A]": ("PPD/PSD . CDS-PP", "JUNTOS")})

    with pytest.raises(ParseError, match="the annex names 2 lists and the row has votes for 1"):
        ler(CAMARA, ASSEMBLEIA, row)


def eleitos(*counts: tuple[str, str, str, int]) -> list[Eleito]:
    return [
        Eleito("al-2009-10-11", orgao, codigo, sigla, order, "PESSOA FICTICIA", "")
        for orgao, codigo, sigla, count in counts
        for order in range(1, count + 1)
    ]


def lugar(orgao: str, nome: str, pai: str | None = None, impresso: str = "010101") -> Lugar:
    if pai is None:
        return Lugar(orgao, "concelho", "001", nome, None, "Aveiro", "x", impresso)
    return Lugar(orgao, "freguesia", "001-0001", nome, pai, "Aveiro", "x", impresso)


def siglas(parsed: Parsed, orgao: str) -> list[tuple[str, int | None, int | None]]:
    return [(o.sigla, o.votos, o.mandatos) for o in parsed.opcoes if o.orgao == orgao]


def test_a_list_the_annex_forgets_takes_the_sigla_of_its_elected() -> None:
    row = replace(JUNTA, anexo={})
    parsed = Parsed(
        eleitos=eleitos(("AF", "001-0001", "PS", 5), ("AF", "001-0001", "upa", 4)),
        lugares=[lugar("AF", "AGADÃO", "ÁGUEDA")],
    )
    juntar(parsed, ler(CAMARA, ASSEMBLEIA, row), "al-2009-10-11")
    assert siglas(parsed, "AF") == [("PS", 60, 5), ("upa", 40, 4)]

    # With another number of elected it may be another list: the sigla is not guessed.
    fewer = Parsed(eleitos=eleitos(("AF", "001-0001", "upa", 3)), lugares=[parsed.lugares[0]])
    with pytest.raises(ParseError, match="votes in a column that nothing in the map names"):
        juntar(fewer, ler(CAMARA, ASSEMBLEIA, row), "al-2009-10-11")


def test_a_list_with_a_name_and_no_sigla_goes_by_its_name() -> None:
    parsed = Parsed()
    row = replace(JUNTA, anexo={"[B]": ("", "UNIDOS POR AGADÃO")})
    juntar(parsed, ler(CAMARA, ASSEMBLEIA, row), "al-2009-10-11")

    assert siglas(parsed, "AF")[1] == ("UNIDOS POR AGADÃO", 40, 4)
    assert "1 só têm denominação" in parsed.notas["nota resultados"]


def test_a_row_takes_the_place_of_the_heading_of_its_elected() -> None:
    # The heading of the freguesia writes its name in another way.
    parsed = Parsed(
        lugares=[lugar("CM", "ÁGUEDA", impresso="010100"), lugar("AF", "STO AGADÃO", "ÁGUEDA")]
    )
    juntar(parsed, ler(*BASE), "al-2009-10-11")

    assert [(r.orgao, r.codigo, r.nome) for r in parsed.resultados] == [
        ("CM", "001", "ÁGUEDA"),
        ("AM", "001", "ÁGUEDA"),
        ("AF", "001-0001", "AGADÃO"),
    ]
    assert len(parsed.lugares) == 3  # the assembly had no heading: it is a place of its own


def test_a_concelho_written_in_two_ways_is_tied_by_its_code() -> None:
    parsed = Parsed(
        lugares=[
            lugar("CM", "ÁGUEDA DE CIMA", impresso="010100"),
            lugar("AF", "AGADÃO", "ÁGUEDA DE CIMA"),
        ]
    )
    juntar(parsed, ler(CAMARA, JUNTA, ASSEMBLEIA), "al-2009-10-11")

    assert {(r.orgao, r.codigo) for r in parsed.resultados} >= {("CM", "001"), ("AF", "001-0001")}


def test_a_heading_of_elected_without_results_fails() -> None:
    parsed = Parsed(lugares=[lugar("AF", "OUTRA", "ÁGUEDA", "010199")])

    with pytest.raises(ParseError, match="1 headings of elected without results"):
        juntar(parsed, ler(*BASE), "al-2009-10-11")


# The coalition of the annex has an empty column, and its votes are under PCP-PEV.
DESLOCADA = replace(
    JUNTA,
    votos={"PS": 60, "PCP-PEV": 40},
    mandatos={"PS": 5, "PCP-PEV": 4},
    anexo={"[A]": ("PPD/PSD . CDS-PP", "JUNTOS POR ÁGUEDA")},
)
CHAVE = ("AVEIRO", "AF", "AGUEDA", "AGADAO")


def test_a_correction_says_of_which_list_a_column_is() -> None:
    pages = quadros(CAMARA, ASSEMBLEIA, DESLOCADA)
    with pytest.raises(ParseError, match="the annex names 1 lists and the row has votes for 0"):
        ler_quadros(pages, ORIGEM)

    found = ler_quadros(pages, ORIGEM, {CHAVE: ("PCP-PEV", "[A]")})
    parsed = Parsed(
        eleitos=eleitos(("AF", "001-0001", "PS", 5), ("AF", "001-0001", "PPD/PSD . CDS-PP", 4)),
        lugares=[lugar("AF", "AGADÃO", "ÁGUEDA")],
    )
    juntar(parsed, found, "al-2009-10-11")

    assert siglas(parsed, "AF") == [("PS", 60, 5), ("PPD/PSD . CDS-PP", 40, 4)]
    row = next(r for r in parsed.resultados if r.orgao == "AF")
    assert row.mensagem == "nota colunas trocadas"
    assert parsed.notas["nota colunas trocadas"].endswith("(1 linhas neste ato).")


def test_a_correction_swaps_two_columns_that_both_have_votes() -> None:
    row = replace(JUNTA, votos={"PS": 60, "B.E.": 40}, mandatos={"PS": 5, "B.E.": 4}, anexo={})
    found = ler_quadros(quadros(CAMARA, ASSEMBLEIA, row), ORIGEM, {CHAVE: ("B.E.", "PS")})

    assert sorted((x.sigla, x.votos) for x in found.linhas[2].listas) == [("B.E.", 60), ("PS", 40)]

    # Nothing in the map says so but the elected, which are not read here.
    with pytest.raises(ParseError, match="columns swapped, and no elected to say so"):
        juntar(Parsed(), found, "al-2009-10-11")


def test_a_correction_the_elected_do_not_bear_out_fails() -> None:
    found = ler_quadros(quadros(CAMARA, ASSEMBLEIA, DESLOCADA), ORIGEM, {CHAVE: ("PCP-PEV", "[A]")})
    parsed = Parsed(
        eleitos=eleitos(("AF", "001-0001", "PS", 5), ("AF", "001-0001", "PCP-PEV", 4)),
        lugares=[lugar("AF", "AGADÃO", "ÁGUEDA")],
    )

    with pytest.raises(ParseError, match="columns swapped, and the seats are not those elected"):
        juntar(parsed, found, "al-2009-10-11")


@pytest.mark.parametrize(
    ("key", "columns"),
    [(("AVEIRO", "AF", "AGUEDA", "OUTRA"), ("PCP-PEV", "[A]")), (CHAVE, ("PND", "[A]"))],
)
def test_a_correction_for_a_column_the_row_does_not_have_fails(
    key: tuple[str, str, str, str], columns: tuple[str, str]
) -> None:
    with pytest.raises(ParseError, match="a correction of columns for a row without that column"):
        ler_quadros(quadros(CAMARA, ASSEMBLEIA, DESLOCADA), ORIGEM, {key: columns})


def _sem(pages: list[list[Celula]], page: int, text: str) -> list[list[Celula]]:
    pages[page] = [cell for cell in pages[page] if cell.texto != text]
    return pages


AVEIRO = "010000 — Aveiro"
# Under the votes of PS, on the third row of the page.
_SOB_PLENARIO = centrada(90.0 + 5 * PASSO, COLUNAS["PS"], "12")


def _com(pages: list[list[Celula]], page: int, *cells: Celula) -> list[list[Celula]]:
    pages[page] += cells
    return pages


@pytest.mark.parametrize(
    ("pages", "message"),
    [
        (_sem(quadros(*BASE), 0, "MEP"), "columns missing or unknown: 'MEP'"),
        (_sem(quadros(*BASE), 0, "9000"), "no single number under 'INSC'"),
        (_sem(quadros(*BASE), 1, "%"), "no single '%' and 'M' under 'B.E.'"),
        (_sem(quadros(*BASE), 2, "[B] Sigla"), "an annex without its three columns"),
        (_com(quadros(*BASE), 0, centrada(90.0, 1530.0, "7")), "a figure under no column: '7'"),
        (_com(quadros(*BASE), 0, centrada(90.0, COLUNAS["PND"], "7x")), "votes that are no number"),
        (_com(quadros(*BASE), 1, centrada(90.0, COLUNAS["PND"] - 15, "7x")), "not a percentage"),
        (_com(quadros(*BASE), 0, a_partir(400.0, 60.0, "SOBRA")), "a line that is of no row"),
        # What is over a column may be a name, if the section is not the one it seems.
        (_com(quadros(*BASE), 0, centrada(70.0, 1530.0, "PESSOA")), "unknown: 'XXXXXX'$"),
        (_com(quadros(*BASE), 0, centrada(90.0, AFLUENCIA["INSC"], "9")), "no single number"),
        (quadros(*BASE, notas=["SOLTA"]), "a line among the notes that is of none: 'XXXXX'"),
        (quadros(*BASE, notas=["(1) Um.", "(1) Dois."]), "note I Aveiro .1. for the second time"),
        (quadros(*BASE, notas=["(1) " + "x" * 5000, "y"]), "note I Aveiro .1. does not end"),
        (
            _com(quadros(*BASE, notas=["(1) Um."]), 0, *_nomes(740.0, "010102", "A", "B", "AF")),
            "a row of a table among its notes",
        ),
        ([_titulos("I — Resultados", "010000 — Aveiro")], "a table without a row"),
        (
            [[*_titulos("I — Resultados", "010000 — Aveiro"), *[a_partir(70.0, 9.0, "x")] * 400]],
            "a heading that does not end",
        ),
        (
            _com(quadros(CAMARA, ASSEMBLEIA, replace(JUNTA, votos={})), 0, _SOB_PLENARIO),
            "figures where no list stood",
        ),
        (
            [*quadros(*BASE)[:2], _anexo([*BASE, replace(JUNTA, freguesia="OUTRA")], AVEIRO)],
            "1 rows of the annex that are of no row of results",
        ),
        (quadros(*BASE, JUNTA), "a row for the second time"),
        (quadros(CAMARA), "no results of the three organs in the map"),
        ([[]], "no results of the three organs in the map"),
    ],
)
def test_an_unexpected_layout_fails(pages: list[list[Celula]], message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler_quadros(pages, ORIGEM)


def test_two_lists_of_one_column_with_the_seats_of_one_fail() -> None:
    row = replace(JUNTA, votos={"PS": 60, "[C]": [30, 10]}, mandatos={"PS": 5, "[C]": [3, 1]})
    pages = quadros(CAMARA, ASSEMBLEIA, row)
    under = 90.0 + 5 * PASSO + PASSO
    pages[1] = [cell for cell in pages[1] if abs(cell.linha - under) > 1]

    with pytest.raises(ParseError, match=r"fewer seats than lists under '\[C\]'"):
        ler_quadros(pages, ORIGEM)


def test_a_new_concelho_takes_a_code_no_other_has() -> None:
    parsed = Parsed(lugares=[lugar("CM", "OUTRO", impresso="010900")])
    parsed.lugares[0] = replace(parsed.lugares[0], codigo="007")
    other = replace(CAMARA, codigo="010900", concelho="OUTRO")
    juntar(parsed, ler(CAMARA, ASSEMBLEIA, JUNTA, other), "al-2009-10-11")

    assert {r.codigo for r in parsed.resultados} == {"007", "008", "008-010101"}


def test_seats_for_a_list_without_votes_fail() -> None:
    row = replace(CAMARA, mandatos={**CAMARA.mandatos, "PND": 1})

    with pytest.raises(ParseError, match="seats in 'PND' for a list without votes"):
        ler(row, ASSEMBLEIA, JUNTA)


def test_the_same_sigla_twice_in_a_row_fails() -> None:
    row = replace(JUNTA, anexo={"[B]": ("p s", "OUTRA LISTA")})
    assert chave_sigla("p s") == chave_sigla("PS")

    with pytest.raises(ParseError, match="a sigla twice in a row"):
        juntar(Parsed(), ler(CAMARA, ASSEMBLEIA, row), "al-2009-10-11")
