"""Tests of the reader of the tables of results in the official map of 2005."""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Sequence
from itertools import batched

import pytest
from test_pdf_celulas import pdf

from eleicoes_pt.cne_mapa_al_tabelas import COLUNAS, Tabela, juntar, ler_tabelas, siglas
from eleicoes_pt.model import Eleito, Lugar, Parsed, ParseError
from eleicoes_pt.pdf_celulas import Celula

ORIGEM, ATO = "mapa.pdf", "al-2005-10-09"
TITULOS = {"AM": "ASSEMBLEIA MUNICIPAL", "CM": "CÂMARA MUNICIPAL", "AF": "ASSEMBLEIA DE FREGUESIA"}
PASSO = 10.0
Lista = tuple[str, int, int]  # sigla as printed, votes and seats


def cheia(sigla: str) -> str:
    """Return a sigla filled as the map fills it."""
    return sigla.ljust(8, "X")


def quadro(orgao: str, *listas: Lista, nome: str = "", notas: Sequence[str] = ()) -> list[str]:
    """Return the lines of a table: 5 blank and 5 null votes besides those of the lists."""
    voters = sum(votes for _, votes, _ in listas) + 10

    def share(votes: int) -> str:
        return f"{100 * votes / voters:.2f}".replace(".", ",")

    return [
        TITULOS[orgao],
        *([f"xxxx{nome}xxxx"] if nome else []),
        f"NÚMERO DE MANDATOS: {sum(seats for *_, seats in listas)}",
        "INSCRITOS 9000",
        f"VOTANTES {voters} {share(voters)}",
        f"BRANCOS 5 {share(5)}",
        f"NULOS 5 {share(5)}",
        "Número % Md",
        *(f"{sigla} {votes} {share(votes)} {seats}" for sigla, votes, seats in listas),
        *notas,
    ]


def plenario(nome: str, inscritos: int = 90) -> list[str]:
    return [
        TITULOS["AF"],
        f"xxxx{nome}xxxx",
        "xxxxPLENÁRIO DE CIDADÃOSxxxx",
        f"xxxx(Inscritos: {inscritos})xxxx",
        "• Plenário de cidadãos.",
        "Nº de inscritos conforme DR, II Série,",
        "2º Suplemento de 27/06/2005",
    ]


def pagina(*tabelas: Sequence[str], distrito: str = "AVEIRO", concelho: str = "ÁGUEDA") -> Pagina:
    """Return a page with the tables of a concelho, three side by side."""
    lines: Pagina = [[(50.3, f"DISTRITO: {distrito}")], [(50.3, f"CONCELHO: {concelho}")]]
    for row in batched(tabelas, 3):
        for index in range(max(map(len, row))):
            line = [
                (COLUNAS[column] + (20 if index == 0 else 0), table[index])
                for column, table in enumerate(row)
                if index < len(table)
            ]
            lines.append(line)
    return lines


Pagina = list[list[tuple[float, str]]]


def celulas(page: Pagina) -> list[Celula]:
    return [
        Celula(number * PASSO, x, x + 4 * len(text), text)
        for number, line in enumerate(page)
        for x, text in line
    ]


def desenhar(*pages: Pagina) -> bytes:
    """Return a PDF that draws the pages, in a font of glyphs 4 points wide."""
    streams: list[bytes] = []
    for page in pages:
        ops = [
            b"BT /F1 8 Tf 1 0 0 1 %.1f %.1f Tm (%b) Tj ET"
            % (
                x,
                800 - number * PASSO,
                text.encode("cp1252").replace(b"(", b"\\(").replace(b")", b"\\)"),
            )
            for number, line in enumerate(page)
            for x, text in line
        ]
        streams.append(b"\n".join(ops))
    return pdf(*streams)


def quadros_dos_eleitos(parsed: Parsed) -> list[Pagina]:
    """Return the pages of results that the elected of a map would come from."""
    pages: list[Pagina] = []
    concelhos = dict.fromkeys((p.acima, p.pai or p.nome) for p in parsed.lugares)
    for acima, concelho in concelhos:
        tables: list[list[str]] = []
        for place in parsed.lugares:
            if (place.acima, place.pai or place.nome) != (acima, concelho):
                continue
            seats = Counter(
                e.sigla or ""
                for e in parsed.eleitos
                if (e.orgao, e.codigo) == (place.orgao, place.codigo)
            )
            name = place.nome if place.pai else ""
            lists = [(cheia(sigla), 100 * n, n) for sigla, n in seats.items()]
            tables.append(quadro(place.orgao, *lists, nome=name) if lists else plenario(name))
        pages.append(pagina(*tables, distrito=acima.split(" - ")[0], concelho=concelho))
    return pages


AM = quadro("AM", (cheia("PS"), 300, 2), ("PPD/PSDX", 200, 1))
CM = quadro("CM", (cheia("PS"), 250, 1), ("PPD/PSDX", 240, 1))
AGADAO = quadro("AF", (cheia("PS"), 100, 1), ("IIIXXXXX", 150, 2), nome="Agadão")


def ler(*tables: Sequence[str]) -> list[Tabela]:
    return ler_tabelas([celulas(pagina(*tables))], ORIGEM)


def test_the_tables_side_by_side_are_read_each_in_its_column() -> None:
    am, cm, af, plenary = ler(AM, CM, AGADAO, plenario("Macieira de Alcoba", 87))

    assert (am.orgao, am.distrito, am.concelho, am.mandatos) == ("AM", "AVEIRO", "ÁGUEDA", 3)
    assert am.afluencia == {"INSCRITOS": 9000, "VOTANTES": 510, "BRANCOS": 5, "NULOS": 5}
    assert [(o.sigla, o.votos, o.mandatos) for o in cm.listas] == [
        ("PSXXXXXX", 250, 1),
        ("PPD/PSDX", 240, 1),
    ]
    assert (af.freguesia, af.where) == ("Agadão", f"{ORIGEM}: page 1")
    assert (plenary.plenario, plenary.freguesia) == (True, "Macieira de Alcoba")
    assert (plenary.afluencia, plenary.mandatos) == ({"INSCRITOS": 87}, None)


def test_a_list_pushed_out_of_its_column_goes_where_its_percentage_is_right() -> None:
    page = celulas(pagina(AM, CM, AGADAO))
    moved = [
        dataclasses.replace(cell, inicio=cell.inicio + 30)
        if cell.texto.startswith("IIIXXXXX")
        else cell
        for cell in page
    ]

    assert ler_tabelas([moved], ORIGEM) == ler_tabelas([page], ORIGEM)


def test_only_the_tables_of_results_are_read() -> None:
    elected: Pagina = [
        [(50.3, "DISTRITO: AVEIRO")],
        [(50.3, "CONCELHO: ÁGUEDA")],
        [(50.3, "ASSEMBLEIA MUNICIPAL"), (300.0, "CÂMARA MUNICIPAL")],
        [(50.3, "Pessoa Ficticia Um PS"), (300.0, "Pessoa Ficticia Dois PS")],
    ]
    pages = [celulas(pagina(AM, CM, AGADAO)), celulas(elected)]

    assert len(ler_tabelas(pages, ORIGEM)) == 3


@pytest.mark.parametrize("nome", ["São Félix", "Vila Fernando", "Aldeia de S. João", "A V I S"])
def test_a_name_is_told_from_what_fills_its_line(nome: str) -> None:
    (*_, table) = ler(AM, CM, quadro("AF", (cheia("PS"), 100, 1), nome=nome))
    expected = Tabela("AF", "AVEIRO", "ÁGUEDA", "", freguesia=nome)

    assert table.chave() == expected.chave()


def test_the_elected_say_which_number_a_filled_sigla_is() -> None:
    table = ler(AM, CM, quadro("AF", ("IXXXXXXX", 200, 3), ("XIXXXXXX", 90, 1), nome="Trofa"))[2]

    assert siglas(table, {"IX": 3, "XI": 1}) == ["IX", "XI"]
    assert siglas(table, {"I": 3, "XIX": 1}) == ["I", "XIX"]
    with pytest.raises(ParseError, match="whose number nothing tells"):
        siglas(table, {"PS": 4})


def test_a_number_that_nothing_tells_keeps_every_reading() -> None:
    table = ler(AM, CM, quadro("AF", (cheia("PS"), 200, 3), ("IXXXXXXX", 9, 0), nome="Trofa"))[2]

    assert siglas(table, {"PS": 3}) == ["PS", "I ou IX"]
    # One of them is another list of the same organ.
    assert siglas(table, {"PS": 3, "I": 1}) == ["PS", "IX"]


def lugares() -> Parsed:
    return Parsed(
        lugares=[
            Lugar("AM", "concelho", "001", "ÁGUEDA", None, "AVEIRO", ORIGEM),
            Lugar("CM", "concelho", "001", "ÁGUEDA", None, "AVEIRO", ORIGEM),
            Lugar("AF", "freguesia", "001-0001", "Agadão", "ÁGUEDA", "AVEIRO", ORIGEM),
        ],
        eleitos=[
            Eleito(ATO, "AF", "001-0001", "III", 1, "Pessoa Ficticia", ORIGEM),
        ],
    )


def test_the_results_go_to_the_heading_of_the_elected_of_the_same_name() -> None:
    parsed = lugares()
    legend = {("AF", "001-0001"): {"III": "Força para a Mudança"}}

    juntar(parsed, ler(AM, CM, AGADAO), legend, ATO)

    row = parsed.resultados[2]
    assert (row.orgao, row.codigo, row.nivel, row.nome) == ("AF", "001-0001", "freguesia", "Agadão")
    assert (row.inscritos, row.votantes, row.brancos, row.nulos, row.mandatos) == (
        9000,
        260,
        5,
        5,
        3,
    )
    assert row.mensagem is None
    assert [(o.sigla, o.denominacao, o.votos, o.mandatos) for o in parsed.opcoes[-2:]] == [
        ("PS", None, 100, 1),
        ("III", "Força para a Mudança", 150, 2),
    ]


def test_the_notes_of_a_table_are_marks_with_their_text() -> None:
    notes = ["• Incorrecta aplicação método de Hondt", "com influência no resultado final."]
    noted = quadro("AF", (cheia("PS"), 100, 1), ("IIIXXXXX", 150, 2), nome="Agadão", notas=notes)
    parsed = lugares()

    juntar(parsed, ler(AM, CM, noted), {}, ATO)

    assert [row.mensagem for row in parsed.resultados] == [None, None, "nota Hondt"]
    assert "método de Hondt" in parsed.notas["nota Hondt"]
    assert "nota plenário" not in parsed.notas


def trocar(table: Sequence[str], old: str, new: str) -> list[str]:
    assert any(old in line for line in table)
    return [line.replace(old, new) for line in table]


@pytest.mark.parametrize(
    ("tables", "message"),
    [
        ((AM, CM), "no results of the three organs"),
        ((AM, CM, trocar(AGADAO, "xxxxAgadãoxxxx", "")), "a table of AF that is not whole"),
        ((AM, CM, trocar(AGADAO, "NULOS 5 1,92", "")), "a table of AF that is not whole"),
        ((AM, CM, trocar(AGADAO, "NULOS 5", "NULOS 6")), "NULOS that are not the percentage"),
        ((AM, CM, trocar(AGADAO, "NULOS 5", "BRANCOS 5")), "BRANCOS for the second time"),
        ((AM, CM, trocar(AGADAO, "150 57,69", "160 57,69")), "votes that are not the percentage"),
        (
            (AM, trocar(CM, "INSCRITOS 9000", "xxxxFicticiaxxxx"), AGADAO),
            "1 names for 0 tables",
        ),
        ((AM, CM, [*AGADAO, "Ficticia ?"]), "0 tables"),
        ((AM, CM, [*AGADAO, "NÚMERO DE MANDATOS: 3"]), "two numbers of seats"),
        ((AM, CM, [*AGADAO, "INSCRITOS 12345678"]), "names for 0 tables"),
    ],
)
def test_an_unexpected_table_fails_and_quotes_no_name(
    tables: Sequence[Sequence[str]], message: str
) -> None:
    with pytest.raises(ParseError, match=message) as error:
        ler(*tables)

    assert "Ficticia" not in str(error.value)


def test_two_lists_of_a_table_cannot_have_one_sigla() -> None:
    table = ler(AM, CM, quadro("AF", (cheia("PS"), 100, 1), ("PS", 50, 0), nome="Trofa"))[2]

    with pytest.raises(ParseError, match="two lists of a table under one sigla"):
        siglas(table, {"PS": 1})


@pytest.mark.parametrize(
    ("tables", "message"),
    [
        ((AM, CM, trocar(AGADAO, "Agadão", "Trofa")), "a table without a heading of elected"),
        ((AM, CM, AGADAO, AGADAO), "a table without a heading of elected, or a second"),
        ((AM, CM, plenario("Agadão"), quadro("CM", ("PS", 1, 1))), "or a second"),
    ],
)
def test_a_table_and_a_heading_of_elected_come_in_pairs(
    tables: Sequence[Sequence[str]], message: str
) -> None:
    with pytest.raises(ParseError, match=message):
        juntar(lugares(), ler(*tables), {}, ATO)


def test_a_heading_of_elected_without_its_table_fails() -> None:
    parsed = lugares()
    parsed.lugares.append(Lugar("AF", "freguesia", "001-0002", "Trofa", "ÁGUEDA", "AVEIRO", ORIGEM))

    with pytest.raises(ParseError, match="1 headings of elected without results"):
        juntar(parsed, ler(AM, CM, AGADAO), {}, ATO)
