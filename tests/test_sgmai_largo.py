"""Tests of the parser for the workbooks with one column per candidate or list."""

from __future__ import annotations

import dataclasses
from collections import Counter
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import raw_data, write_xlsx

from eleicoes_pt import catalogue
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import build
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.sgmai_largo import (
    layout_de,
    nivel_da_folha,
    read_sheets,
    read_sheets_com_titulo,
    read_workbook,
)
from eleicoes_pt.validate import passou, validate

Rows = list[list[object]]
Sheets = dict[str, Rows]
PR2011 = "pr-2011-01-23"
DIA = date(2011, 1, 23)
FIXAS = ("código", "nome", "ano", "total de freguesias", "inscritos", "votantes", "% votantes")
TITULO: Rows = [
    ["", "ELEIÇÃO PARA A PRESIDÊNCIA DA REPÚBLICA - 23 de Janeiro de 2011"],
    ["", "Escrutínio provisório"],
    ["", "despacho normativo nº 1/2011, de 3 de Janeiro de 2011"],
]
NOTA = "Percentagem de votos dos candidatos é calculada sobre os votos validamente expressos."


def cabecalho(*opcoes: str, mandatos: bool = False, total: str = "") -> list[object]:
    cells: list[object] = [*FIXAS, "brancos", "% brancos", "nulos", "% nulos"]
    cells += [total] if total else []
    for opcao in opcoes:
        cells += [opcao, "% votos", *(["mandatos"] if mandatos else [])]
    return cells


def linha(code: object, name: str, *figures: object, ano: object = 2011.0) -> list[object]:
    """Return a row: electors, voters, blank, null, then what follows as printed."""
    inscritos, votantes, brancos, nulos, *rest = figures
    cells: list[object] = [code, name, ano, "", inscritos, votantes, 50.0, brancos, 1.0, nulos, 1.0]
    return cells + list(rest)


def votos(*values: object) -> list[object]:
    """Return the cells of the options: each value followed by its percentage."""
    return [cell for value in values for cell in (value, 50.0)]


CANDIDATOS = cabecalho("Candidato A", "Candidato B")
NACIONAL = linha(500000.0, "Território Nacional", 350.0, 210.0, 7.0, 10.0, *votos(100.0, 93.0))
FORA = linha(800000.0, "Estrangeiro", 100.0, 30.0, 1.0, 2.0, *votos(15.0, 12.0))


def presidenciais() -> Sheets:
    """The workbook of a presidential election since 2011, with placeholder candidates."""
    return {
        "PR_2011_Globais": [
            *TITULO,
            CANDIDATOS,
            linha(990000.0, "Resultados Globais", 450.0, 240.0, 8.0, 12.0, *votos(115.0, 105.0)),
            NACIONAL,
            FORA,
            [],
            ["", NOTA],
        ],
        "PR_2011_Distrito_Reg.Autónoma": [
            *TITULO,
            CANDIDATOS,
            NACIONAL,
            linha(110000.0, "Lisboa", 300.0, 180.0, 6.0, 9.0, *votos(80.0, 85.0)),
            linha(300000.0, "Madeira", 50.0, 30.0, 1.0, 1.0, *votos(20.0, 8.0)),
        ],
        "PR_2011_Concelho": [
            *TITULO,
            CANDIDATOS,
            linha(111000.0, "Oeiras", 300.0, 180.0, 6.0, 9.0, *votos(80.0, 85.0)),
            linha(310300.0, "Funchal", 50.0, 30.0, 1.0, 1.0, *votos(20.0, 8.0)),
        ],
        "PR_2011_Freguesia": [
            *TITULO,
            CANDIDATOS,
            linha(111002.0, "Barcarena", 100.0, 60.0, 2.0, 3.0, *votos(30.0, 25.0)),
            linha(111003.0, "Carnaxide *)", 200.0, 120.0, 4.0, 6.0, *votos(50.0, 60.0)),
            linha("310301", "Sé", 50.0, 30.0, 1.0, 1.0, *votos(20.0, 8.0)),
            [],
            ["*) Não se realizou votação; nova votação no dia 25 de Janeiro"],
        ],
        "PR_2011_Continente": [
            *TITULO,
            CANDIDATOS,
            linha(810000.0, "Europa", 40.0, 10.0, 0.0, 1.0, *votos(5.0, 4.0)),
            linha(920000.0, "América", 60.0, 20.0, 1.0, 1.0, *votos(10.0, 8.0)),
            [],
            FORA,
        ],
        "PR_2011_País": [
            *TITULO,
            CANDIDATOS,
            linha(810200.0, "Alemanha", 40.0, 10.0, 0.0, 1.0, *votos(5.0, 4.0)),
            linha(920300.0, "Brasil", 60.0, 20.0, 1.0, 1.0, *votos(10.0, 8.0)),
        ],
        # The workbooks of 2011 to 2021 kept the sheet name of an older year.
        "PR_2001_Consulado": [
            *TITULO,
            CANDIDATOS,
            linha("810201", "Berlim", 40.0, 10.0, 0.0, 1.0, *votos(5.0, 4.0)),
            linha("920301", "Brasília", 60.0, 20.0, 1.0, 1.0, *votos(10.0, 8.0)),
            ["SGMAI-AE, última atualização - 4 de fevereiro de 2011"],
        ],
    }


def ler(sheets: Sheets, orgao: str = "PR", dia: date = DIA) -> Parsed:
    ato = f"{orgao.lower()}-{dia.isoformat()}"
    return read_sheets(dict(sheets), ato_id=ato, data_ato=dia, orgao=orgao, origem="livro.xlsx")


def test_a_presidential_workbook_is_read() -> None:
    parsed = ler(presidenciais())
    assert Counter(row.nivel for row in parsed.resultados) == {
        "total": 1,
        "pais": 1,
        "estrangeiro": 1,
        "distrito": 1,
        "regiao": 1,
        "concelho": 2,
        "freguesia": 3,
        "continente": 2,
        "pais-estrangeiro": 2,
        "consulado": 2,
    }
    rows = {(row.nivel, row.codigo): row for row in parsed.resultados}
    # A total printed in several sheets is kept once, where it first appears.
    assert rows["pais", "500000"].fonte_local == "livro.xlsx#PR_2011_Globais!6"
    lisboa = rows["distrito", "110000"]
    assert (lisboa.inscritos, lisboa.votantes, lisboa.brancos, lisboa.nulos) == (300, 180, 6, 9)
    assert lisboa.mandatos is None
    # A footnote marker leaves the name and brings its text to the row.
    carnaxide = rows["freguesia", "111003"]
    assert carnaxide.nome == "Carnaxide"
    assert carnaxide.mensagem == "Não se realizou votação; nova votação no dia 25 de Janeiro"
    options = [(o.sigla, o.votos, o.mandatos) for o in parsed.opcoes if o.codigo == "810201"]
    assert options == [("Candidato A", 5, None), ("Candidato B", 4, None)]
    assert parsed.notas["apuramento"] == "provisorio"
    assert parsed.notas["atualizado"] == "4 de fevereiro de 2011"
    assert parsed.notas["nota *)"].startswith("Não se realizou votação")


def antigas() -> Sheets:
    """The layout of 1976 to 2006: a message code per row, explained at the foot."""
    header: list[object] = ["código", "freguesia", "ano", "indicador", "inscritos", "votantes"]
    header += ["% votantes"]
    header += ["brancos", "% brancos", "nulos", "% nulos", "votos validamente expressos"]
    header += ["CANDIDATO A", "% Votos", "CANDIDATO B", "% Votos"]

    def row(code: object, name: str, indicador: object, *figures: float) -> list[object]:
        if not figures:
            return [code, name, "1986_2", indicador]
        inscritos, votantes, a, b = figures
        turnout: list[object] = [inscritos, votantes, 0.5, 1.0, 0.1, 1.0, 0.1]
        return [code, name, "1986_2", indicador, *turnout, a + b, a, 0.5, b, 0.5]

    title: Rows = [
        ["ELEIÇÃO DO PRESIDENTE DA REPÚBLICA <> 16-fevereiro-1986 « Escrutínio provisório »"]
    ]
    legend: Rows = [
        [],
        ["indicador"],
        ["100 = Sem mensagem", "100 = Sem mensagem"],
        ["500 = Não existia na data da eleição"],
        ["600 = Não se realizaram eleições"],
        ["a) Contem os resultados de MACAU"],
    ]
    total = row("230000", "TOTAL NO PAIS", 100.0, 300.0, 182.0, 100.0, 80.0)
    lisboa = row("110000", "LISBOA a)", 100.0, 300.0, 182.0, 100.0, 80.0)
    oeiras = row("111000", "OEIRAS", 100.0, 300.0, 182.0, 100.0, 80.0)
    return {
        "Pr86_2_EP_DistritoReg_Autónomas": [*title, header, total, lisboa, *legend],
        "Pr86_2 _Concelho": [*title, header, total, oeiras, *legend],
        # This workbook repeats the districts and the concelhos among the freguesias.
        "Pr86_2_EP_Freguesia": [
            *title,
            header,
            total,
            lisboa,
            oeiras,
            row("111002", "BARCARENA", 100.0, 100.0, 62.0, 30.0, 30.0),
            row("111003", "CARNAXIDE", 600.0, 200.0, 120.0, 70.0, 48.0),
            row("111004", "PORTO SALVO", 500.0),
            *legend,
        ],
    }


def test_message_codes_are_explained_and_missing_territories_left_out() -> None:
    parsed = ler(antigas(), dia=date(1986, 2, 16))
    rows = {(row.nivel, row.codigo): row for row in parsed.resultados}
    assert sorted(rows) == [
        ("concelho", "111000"),
        ("distrito", "110000"),
        ("freguesia", "111002"),
        ("freguesia", "111003"),
        ("pais", "230000"),
    ]
    assert rows["freguesia", "111002"].mensagem is None
    assert rows["freguesia", "111003"].mensagem == "Não se realizaram eleições"
    assert rows["distrito", "110000"].mensagem == "Contem os resultados de MACAU"
    assert parsed.notas["mensagem 500"] == "Não existia na data da eleição"


def legislativas() -> Sheets:
    """A parliament workbook of 2015: seats, a second header, footnotes that list territories."""
    listas = cabecalho("A", "B", mandatos=True, total="mandatos")
    listas[-1] = "mandatos 8"  # one workbook prints this label for the seats of a list
    sem_mandatos = cabecalho("A", "B")

    def com(code: object, name: str, *cells: object) -> list[object]:
        return linha(code, name, *cells, ano=2015.0)

    nacional = (350.0, 210.0, 7.0, 10.0)
    return {
        "AR_2015_Global": [
            ["", "", "ELEIÇÃO PARA A ASSEMBLEIA DA REPÚBLICA - 4 de Outubro de 2015"],
            ["", "", "Escrutínio provisório"],
            [],
            listas,
            com(
                990000.0,
                "Resultados Globais",
                450.0,
                240.0,
                8.0,
                12.0,
                6.0,
                115.0,
                1,
                3.0,
                105.0,
                1,
                3.0,
            ),
            com(500000.0, "Território Nacional a)", *nacional, 4.0, 100.0, 1, 2.0, 93.0, 1, 2.0),
            [],
            listas,
            com(600000.0, "Estrangeiro", 100.0, 30.0, 1.0, 2.0, 2.0, 15.0, 1, 1.0, 12.0, 1, 1.0),
            com(800000.0, "Europa", 40.0, 10.0, 0.0, 1.0, 1.0, 5.0, 1, 1.0, 4.0, 1, 0.0),
            com(900000.0, "Fora da Europa", 60.0, 20.0, 1.0, 1.0, 1.0, 10.0, 1, 1.0, 8.0, 1, 0.0),
            [],
            ["a) Votação não realizada em duas freguesias:"],
            [180303.0, "Cabril"],
            [182109.0, "Lajeosa"],
            ["SGMAI-AE, última atualização - "],
            ["15 de outubro de 2015"],
        ],
        "AR_2015_Distrito_Reg.Autónoma": [
            listas,
            # The national total under the name of the overall one.
            com(990000.0, "Resultados Globais", *nacional, 4.0, 100.0, 1, 2.0, 93.0, 1, 2.0),
            com("010000", "Aveiro", 300.0, 180.0, 6.0, 9.0, 3.0, 80.0, 1, 1.0, 85.0, 1, 2.0),
            com(300000.0, "Madeira", 50.0, 30.0, 1.0, 1.0, 1.0, 20.0, 1, 1.0, 8.0, 1, 0.0),
        ],
        "AR_2015_Concelho": [
            sem_mandatos,
            # This sheet prints the concelhos without their last zero.
            com("01010", "Águeda", 300.0, 180.0, 6.0, 9.0, *votos(80.0, 85.0)),
            com("31030", "Funchal", 50.0, 30.0, 1.0, 1.0, *votos(20.0, 8.0)),
        ],
        "AR_2015_Freguesia": [
            sem_mandatos,
            com("010103", "Aguada de Cima", 300.0, 180.0, 6.0, 9.0, *votos(80.0, 85.0)),
            com("010109", "Fermentelos", "« não se efectuou a votação »", "", "", ""),
            com("310301", "Sé", 50.0, 30.0, 1.0, 1.0, *votos(20.0, "-")),
        ],
    }


def test_a_parliament_workbook_is_read() -> None:
    parsed = ler(legislativas(), "AR", date(2015, 10, 4))
    rows = {(row.nivel, row.codigo): row for row in parsed.resultados}
    assert Counter(row.nivel for row in parsed.resultados) == {
        "total": 1,
        "pais": 1,
        "estrangeiro": 1,
        "continente": 2,
        "distrito": 1,
        "regiao": 1,
        "concelho": 2,
        "freguesia": 3,
    }
    assert rows["total", "990000"].mandatos == 6
    assert rows["continente", "800000"].mandatos == 1
    seats = {(o.codigo, o.sigla): o.mandatos for o in parsed.opcoes if o.nivel != "freguesia"}
    assert seats["010000", "A"] == 1
    assert seats["010000", "B"] == 2  # under the label "mandatos 8"
    assert seats["010100", "A"] is None
    # The footnote lists its territories on the rows under it.
    note = "Votação não realizada em duas freguesias:; 180303 Cabril; 182109 Lajeosa"
    assert parsed.notas["nota a)"] == note
    assert rows["pais", "500000"].mensagem == note
    assert parsed.notas["atualizado"] == "15 de outubro de 2015"
    where = "AR_2015_Distrito_Reg.Autónoma!2"
    assert parsed.notas["total nacional com o nome do total global"] == where
    assert ("concelho", "010100") in rows
    assert ("concelho", "310300") in rows
    fermentelos = rows["freguesia", "010109"]
    assert (fermentelos.inscritos, fermentelos.mensagem) == (None, "não se efectuou a votação")
    assert [o.sigla for o in parsed.opcoes if o.codigo == "310301"] == ["A"]


def europeias() -> Sheets:
    """A European workbook of 2014: a code and a name for each level above the row."""
    listas = ["B.E.", "%", "", "PS", "%", ""]
    comuns = ["inscritos", "votantes", "%", "brancos", "%", "nulos", "%", *listas]
    figures = [300.0, 180.0, 60.0, 6.0, 1.0, 9.0, 1.0, 80.0, 50.0, "", 85.0, 50.0, ""]
    title: Rows = [
        ["", "ELEIÇÃO PARA O PARLAMENTO EUROPEU - 25 de Maio de 2014"],
        ["", "Escutínio provisório"],
        ["", "despacho n.º 6396/2014, de 8-maio-2014"],
    ]
    return {
        "PE2014_Globais": [
            *title,
            ["código", "distrito/região autónoma", "ano", "concelhos", *comuns],
            [1.0, "Aveiro", 2014.0, 1.0, *figures],
            ["50", "Território Nacional (a)", 2014.0, 1.0, *figures],
            [],
            ["(a)", "Não se realizou a votação em 1 freguesia"],
        ],
        "PE2014_concelho": [
            *title,
            ["código", "distrito/ilha", "código", "concelho", "ano", "freguesias", *comuns],
            ["01", "Aveiro", "0101", "Águeda", 2014.0, 1.0, *figures],
            # The total of this sheet is printed one column to the right.
            ["", "", "50", "", "Território Nacional", 2014.0, 1.0, *figures],
        ],
        "PE2014_freguesia": [
            *title,
            [
                "código",
                "distrito/ilha",
                "código",
                "concelho",
                "código",
                "freguesia",
                "ano",
                *comuns,
            ],
            ["01", "Aveiro", "0101", "Águeda", "010103", "Aguada de Cima (b)", 2014.0, *figures],
            ["", "", "", "", "50", "Território Nacional", 2014.0, *figures],
            ["(b)", "Não se realizou a votação numa mesa"],
        ],
    }


def test_a_european_workbook_is_read() -> None:
    parsed = ler(europeias(), "PE", date(2014, 5, 25))
    rows = {(row.nivel, row.codigo): row for row in parsed.resultados}
    assert sorted(rows) == [
        ("concelho", "010100"),
        ("distrito", "010000"),
        ("freguesia", "010103"),
        ("pais", "50"),
    ]
    assert rows["concelho", "010100"].nome == "Águeda"
    assert rows["pais", "50"].mensagem == "Não se realizou a votação em 1 freguesia"
    assert rows["freguesia", "010103"].mensagem == "Não se realizou a votação numa mesa"
    assert parsed.notas["por ler PE2014_concelho"] == "livro.xlsx#PE2014_concelho!6"
    assert parsed.notas["apuramento"] == "provisorio"


def madeira() -> Sheets:
    """The workbook of Madeira of 2007: no code on the totals, the seats on a row."""
    title: Rows = [
        ["Eleição da Assembleia Legislativa da Região Autónoma da Madeira"],
        ["- 6 de Maio de 2007 -"],
        [],
    ]
    comuns = [
        "inscritos",
        "votantes",
        "%",
        "em_branco",
        "%",
        "nulos",
        "%",
        "PPD/PSD",
        "%",
        "PS",
        "%",
    ]
    figures = [50.0, 30.0, 0.6, 1.0, 0.1, 1.0, 0.1, 20.0, 0.5, 8.0, 0.5]
    seats = ["", "", "", "", "", "", "", 2.0, "", 1.0, ""]
    return {
        "Região Autonoma da Madeira_2007": [
            *title,
            ["Território", *comuns],
            ["Região Autónoma da Madeira =", *figures],
            ["Número de mandatos =", *seats],
            [],
            ["Escrutínio provisorio"],
            ["STAPE"],
            ["Av D. Carlos I, 134"],
            ["nome@exemplo.pt"],
        ],
        "Concelho": [
            *title,
            ["código", "concelho", *comuns],
            ["2203", "FUNCHAL", *figures],
            ["", "Total =", *figures],
            ["", "Número de mandatos =", *seats],
        ],
        "Freguesia": [
            *title,
            ["código", "concelho", "freguesia", *comuns],
            ["220301", "FUNCHAL", "Sé", *figures],
            ["", "", "Total =", *figures],
        ],
    }


def test_a_regional_workbook_is_read() -> None:
    parsed = ler(madeira(), "ALRAM", date(2007, 5, 6))
    rows = {(row.nivel, row.codigo): row for row in parsed.resultados}
    assert sorted(rows) == [("concelho", "220300"), ("freguesia", "220301"), ("regiao", "")]
    assert rows["regiao", ""].nome == "Região Autónoma da Madeira"
    assert rows["freguesia", "220301"].nome == "Sé"
    seats = {o.sigla: o.mandatos for o in parsed.opcoes if o.nivel == "regiao"}
    assert seats == {"PPD/PSD": 2, "PS": 1}
    assert parsed.notas["apuramento"] == "provisorio"


def acores() -> Sheets:
    """The workbook of the Azores of 2024: island constituencies and one of compensation."""
    header = cabecalho("A", "B", mandatos=True, total="mandatos")
    sem_mandatos = cabecalho("A", "B")
    title: Rows = [["", "Eleição da Assembleia Legislativa da Região Autónoma dos Açores 2024"]]

    def com(code: object, name: str, *cells: object) -> list[object]:
        return linha(code, name, *cells, ano=2024.0)

    ilhas = (50.0, 30.0, 1.0, 1.0, 2.0, 20.0, 1, 2.0, 8.0, 1, 0.0)
    regiao = (50.0, 30.0, 1.0, 1.0, 3.0, 20.0, 1, 3.0, 8.0, 1, 0.0)
    return {
        "resultados_eleicoes_ALRAA_2024": [
            *title,
            header,
            com(400000.0, "Circulo Ilhas", *ilhas),
            com(510000.0, "Circulo Compensação", "", "", "", "", 1.0, "", "", 1.0, "", "", 0.0),
            com(990000.0, "Resultados Globais Região Autónoma dos Açores", *regiao),
        ],
        "resultados_por_círculo": [
            *title,
            header,
            com(490000.0, "Corvo", *ilhas),
            com(990000.0, "Resultados Globais Região Autónoma dos Açores", *regiao),
        ],
        "resultados_por_Concelho": [
            sem_mandatos,
            com(490100.0, "Corvo", 50.0, 30.0, 1.0, 1.0, *votos(20.0, 8.0)),
        ],
        "resultados_por_freguesia": [
            sem_mandatos,
            com(490101.0, "Corvo", 50.0, 30.0, 1.0, 1.0, *votos(20.0, 8.0)),
        ],
    }


def test_island_constituencies_are_read() -> None:
    parsed = ler(acores(), "ALRAA", date(2024, 2, 4))
    rows = {(row.nivel, row.codigo): row for row in parsed.resultados}
    assert sorted(rows) == [
        ("circulo", "400000"),
        ("circulo", "510000"),
        ("concelho", "490100"),
        ("freguesia", "490101"),
        ("ilha", "490000"),
        ("regiao", "990000"),
    ]
    compensation = [(o.sigla, o.votos, o.mandatos) for o in parsed.opcoes if o.codigo == "510000"]
    assert compensation == [("A", None, 1), ("B", None, 0)]
    assert (rows["circulo", "510000"].inscritos, rows["circulo", "510000"].mandatos) == (None, 1)


def test_levels_come_from_the_sheet_names() -> None:
    names = {
        "PE2004_freguesi": "freguesia",
        "2_AR2005_c": "concelho",
        "1_AR2005_d": "distrito",
        "AR2009_Pais": "pais-estrangeiro",
        "AR_2011_Global": "global",
        "Região Autonoma da Madeira": "global",
    }
    assert {name: nivel_da_folha(name) for name in names} == names
    with pytest.raises(ParseError, match="unexpected sheet name"):
        nivel_da_folha("Folha1")


def test_the_sheet_in_another_layout_is_left_unread() -> None:
    sheets = presidenciais()
    sheets["AR2005"] = [["cod_STAPE", "div_admin", "denominação"], ["010000", "D", "AVEIRO"]]
    assert ler(sheets).notas["folhas por ler"] == "AR2005"


def change(sheets: Sheets, name: str, index: int, column: int, value: object) -> Sheets:
    sheets[name] = [list(row) for row in sheets[name]]
    sheets[name][index][column] = value
    return sheets


def without(sheets: Sheets, *names: str) -> Sheets:
    return {name: rows for name, rows in sheets.items() if name not in names}


GLOBAIS, FREGUESIA = "PR_2011_Globais", "PR_2011_Freguesia"
FAILURES = [
    (lambda s: change(s, GLOBAIS, 0, 1, "ELEIÇÃO - 23 de Janeiro de 2016"), "expected 2011-01-23"),
    (lambda s: change(s, FREGUESIA, 4, 2, 2016.0), "expected 2011"),
    (lambda s: change(s, GLOBAIS, 3, 3, "mesas"), "unknown column 'mesas'"),
    (lambda s: change(s, GLOBAIS, 3, 5, "inscritos"), "appears twice"),
    (lambda s: change(s, GLOBAIS, 3, 5, "ano"), "appears twice"),
    (lambda s: change(s, GLOBAIS, 3, 13, "Candidato A"), "option 'Candidato A' appears twice"),
    (
        lambda s: change(change(s, GLOBAIS, 3, 12, "mandatos"), GLOBAIS, 3, 13, "mandatos"),
        "belongs to no option",
    ),
    (lambda s: change(s, GLOBAIS, 5, 4, 351.0), "differ \\(inscritos\\)"),
    (lambda s: change(s, GLOBAIS, 5, 11, 99.0), "differ \\(votes\\)"),
    (lambda s: change(s, GLOBAIS, 8, 1, "Outra coisa"), "row without a code"),
    (lambda s: change(s, FREGUESIA, 4, 4, 1.5), "not a whole number"),
    (lambda s: change(s, "PR_2011_Concelho", 4, 0, 111002.0), "is not a concelho code"),
    # A code of a level above its sheet is read at that level, and then contradicts its copy.
    (lambda s: change(s, FREGUESIA, 4, 0, 111000.0), "differ \\(inscritos"),
    (lambda s: change(s, FREGUESIA, 4, 1, ""), "row without a name"),
    (lambda s: change(s, FREGUESIA, 5, 1, "Carnaxide b)"), "footnote 'b' is not explained"),
    (lambda s: change(s, FREGUESIA, 3, 4, "eleitores"), "no header row"),
    (lambda s: without(s, GLOBAIS) | {"PR_2011_Globais2": s[GLOBAIS], GLOBAIS: s[GLOBAIS]}, "two"),
    (lambda s: s | {"Folha1": s[GLOBAIS]}, "unexpected sheet name"),
    (lambda s: {GLOBAIS: s[GLOBAIS][:4]}, "no data rows"),
    (lambda _: {}, "no sheet with data"),
]


@pytest.mark.parametrize(("mutate", "message"), FAILURES)
def test_unexpected_layouts_fail(mutate, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler(mutate(presidenciais()))


def test_other_unexpected_layouts_fail() -> None:
    old = antigas()
    name = "Pr86_2_EP_Freguesia"
    with pytest.raises(ParseError, match="unknown message '700'"):
        ler(change(antigas(), name, 5, 3, 700.0), dia=date(1986, 2, 16))
    with pytest.raises(ParseError, match="figures on a territory that did not exist"):
        ler(change(antigas(), name, 6, 3, 500.0), dia=date(1986, 2, 16))
    old[name].append(["600 = Outra explicação"])
    with pytest.raises(ParseError, match="message 600 explained twice"):
        ler(old, dia=date(1986, 2, 16))
    with pytest.raises(ParseError, match="has no figures"):
        ler(
            change(presidenciais(), FREGUESIA, 3, 0, 0)
            | {FREGUESIA: [*TITULO, CANDIDATOS, [1.0, "X"]]}
        )
    seats = madeira()
    seats["Concelho"].insert(4, ["", "Número de mandatos =", 1.0])
    with pytest.raises(ParseError, match="seats without the total"):
        ler(seats, "ALRAM", date(2007, 5, 6))
    with pytest.raises(ParseError, match="unknown organ"):
        ler(presidenciais(), "AF")
    undated = {name: rows[3:] for name, rows in presidenciais().items()}
    undated = {
        name: [[*row[:2], "" if index else row[2], *row[3:]] for index, row in enumerate(rows)]
        for name, rows in undated.items()
    }
    with pytest.raises(ParseError, match="nothing in the file says which act"):
        ler(undated)
    with pytest.raises(ParseError, match="no column for the name"):
        layout_de(["inscritos", "votantes", "brancos", "nulos", "A"], "x")
    with pytest.raises(ParseError, match="no column \\['nulos'\\]"):
        layout_de(["código", "nome", "inscritos", "votantes", "brancos", "%"], "x")
    with pytest.raises(ParseError, match="no option columns"):
        layout_de(["código", "nome", "inscritos", "votantes", "brancos", "nulos", "%"], "x")
    with pytest.raises(ParseError, match="two columns for the seats"):
        layout_de(
            ["código", "nome", "inscritos", "mandatos", "votantes", "brancos", "nulos"]
            + ["mandatos", "A"],
            "x",
        )


def test_a_workbook_file_is_opened_by_content(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path / "livro.xls", presidenciais())
    parsed = read_workbook(path, ato_id=PR2011, data_ato=DIA, orgao="PR", origem="livro.xls")
    assert len(parsed.resultados) == 16
    broken = tmp_path / "broken.xls"
    broken.write_bytes(b"not a workbook")
    with pytest.raises(ParseError, match="cannot open the workbook"):
        read_workbook(broken, ato_id=PR2011, data_ato=DIA, orgao="PR", origem="broken.xls")


def comparison(day: str = "2011-12-31") -> Rows:
    """An INE comparison sheet for the territories of the workbooks above."""
    return [
        ["1970-12-31", "", "", day, ""],
        ["Código", "Código técnico", "Designação", "Código", "Designação"],
        ["11", "x", "Lisboa", "11", "Lisboa"],
        ["1110", "x", "Oeiras", "1110", "Oeiras"],
        ["111002", "x", "Barcarena", "111002", "Barcarena"],
        ["111003", "x", "Carnaxide", "111003", "Carnaxide"],
        ["", "", "", "31", "Ilha da Madeira"],
        ["2203", "x", "Funchal", "3103", "Funchal"],
        ["220301", "x", "Sé", "310301", "Sé"],
        ["", "", "", "49", "Ilha do Corvo"],
        ["2005", "x", "Corvo", "4901", "Corvo"],
        ["200501", "x", "Corvo", "490101", "Corvo"],
    ]


def test_an_act_with_results_abroad_is_built_and_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = "sgmai/pr/2011/pr-2011-01-23_sgmai.xls"
    books = {item: presidenciais(), "ine/codigos_1960_2021.xlsx": {"Compara": comparison()}}
    data = raw_data(tmp_path, books)
    monkeypatch.setitem(ATOS, PR2011, dataclasses.replace(ATOS[PR2011], concelhos=2, freguesias=3))

    build(PR2011, data)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(data / "processed" / PR2011 / f"{name}.parquet").to_pylist()

    assert next(iter(table("ato")))["designacao"] == (
        "Eleição do Presidente da República de 23 de janeiro de 2011"
    )
    ties = {a["codigo_fonte"]: (a["territorio_id"], a["metodo"]) for a in table("territorio_alias")}
    assert ties["990000"] == ("TOTAL", "agregado")
    assert ties["500000"] == ("PT", "agregado")
    assert ties["800000"] == ("EST", "agregado")
    assert ties["300000"] == ("PT-30", "agregado")
    assert ties["810000"] == ("SG-E810000", "fonte")
    assert ties["920301"] == ("SG-E920301", "fonte")
    assert ties["310301"] == ("310301", "codigo")
    parents = {t["territorio_id"]: t["pai_id"] for t in table("territorio")}
    assert parents["SG-E920301"] == "SG-E920300"
    assert parents["SG-E920300"] == "SG-E920000"
    assert parents["SG-E920000"] == "EST"
    assert (parents["EST"], parents["TOTAL"]) == (None, None)
    notes = {n["marcador"]: n["texto"] for n in table("fonte_nota")}
    assert str(notes["*)"]).startswith("Não se realizou votação")

    results = validate(PR2011, data)
    found = {r.id: r for r in results}
    assert passou(results)
    for check in ("cobertura", "soma-votos", "soma-filhos", "soma-total", "dhondt"):
        assert found[check].linhas == [], check
    assert found["territorio-fora-da-referencia"].linhas == []
    assert [row[1:] for row in found["territorio-da-fonte"].linhas] == [
        ("consulado", 2),
        ("continente", 2),
        ("pais-estrangeiro", 2),
    ]

    # A total that is not the sum of its parts is reported, level by level.
    broken = change(presidenciais(), GLOBAIS, 4, 4, 451.0)
    broken = change(broken, "PR_2011_País", 4, 4, 61.0)
    data = raw_data(tmp_path / "broken", books | {item: broken})
    build(PR2011, data)
    found = {r.id: r for r in validate(PR2011, data)}
    assert [row[2:4] for row in found["soma-total"].linhas] == [(451, 450)]
    assert [row[2:6] for row in found["soma-filhos"].linhas] == [
        ("SG-E810000", "pais-estrangeiro", 40, 61),
        ("SG-E810200", "consulado", 61, 40),
    ]


def regional(ato_id: str, item: str, sheets: Sheets, day: str, root: Path) -> Path:
    """Lay out and build a regional act of one concelho and one freguesia."""
    books = {item: sheets, "ine/codigos_1960_2021.xlsx": {"Compara": comparison(day)}}
    data = raw_data(root, books)
    build(ato_id, data)
    return data


def test_regional_acts_are_built_and_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    madeira_id, acores_id = "alram-2007-05-06", "alraa-2024-02-04"
    for ato_id in (madeira_id, acores_id):
        monkeypatch.setitem(
            ATOS, ato_id, dataclasses.replace(ATOS[ato_id], concelhos=1, freguesias=1)
        )

    def ties(data: Path, ato_id: str) -> dict[object, tuple[object, object]]:
        path = data / "processed" / ato_id / "territorio_alias.parquet"
        rows = pq.read_table(path).to_pylist()
        return {a["codigo_fonte"]: (a["territorio_id"], a["metodo"]) for a in rows}

    item = "sgmai/alram/2007/alram-2007-05-06_sgmai.xls"
    data = regional(madeira_id, item, madeira(), "2011-12-31", tmp_path / "madeira")
    found = ties(data, madeira_id)
    # The total of the workbook is the region of the organ, whatever its row says.
    assert found[""] == ("PT-30", "agregado")
    # A workbook of Madeira alone still uses the district of Funchal of 1970.
    assert found["220300"] == ("310300", "codigo-1970")
    results = {r.id: r for r in validate(madeira_id, data)}
    assert passou(list(results.values()))
    # 20 and 8 votes for three seats give two and one, as the seats row prints.
    assert results["dhondt"].linhas == []
    assert results["cobertura"].linhas == []

    item = "sgmai/alraa/2024/alraa-2024-02-04_sgmai.xlsx"
    data = regional(acores_id, item, acores(), "2021-12-31", tmp_path / "acores")
    found = ties(data, acores_id)
    assert found["990000"] == ("PT-20", "agregado")
    assert found["490000"] == ("490000", "codigo")
    assert found["510000"] == ("SG-C510000", "fonte")
    results = {r.id: r for r in validate(acores_id, data)}
    assert passou(list(results.values()))
    assert results["dhondt"].linhas == []
    assert results["soma-filhos"].linhas == []
    assert [row[1:] for row in results["territorio-da-fonte"].linhas] == [("circulo", 2)]


AR2022 = "ar-2022-01-30"
JANEIRO = "ELEIÇÃO PARA A ASSEMBLEIA DA REPÚBLICA - 30 de Janeiro de 2022"
REPETIDA = "ELEIÇÃO PARA A ASSEMBLEIA DA REPÚBLICA 2022 (Repetição Círculo da Europa)"


def de_2022(sheets: Sheets, titulos: dict[str, str]) -> Sheets:
    """The presidential workbook above as one of the parliament of 2022, sheet by sheet."""
    found: Sheets = {}
    for name, rows in sheets.items():
        level = name.removeprefix("PR_2011_").removeprefix("PR_2001_")
        body = [[2022.0 if cell == 2011.0 else cell for cell in row] for row in rows[len(TITULO) :]]
        found[f"AR_2022_{level}"] = [["", titulos.get(level, JANEIRO)], *body]
    return found


def repeticao() -> Sheets:
    """The workbook of the repeated vote: fewer voters in Europe, consulates grouped anew."""
    sheets = presidenciais()
    europa = (40.0, 8.0, 0.0, 1.0, *votos(4.0, 3.0))
    fora = linha(800000.0, "Estrangeiro", 100.0, 28.0, 1.0, 2.0, *votos(14.0, 11.0))
    sheets["PR_2011_Globais"][4] = linha(
        990000.0, "Resultados Globais", 450.0, 238.0, 8.0, 12.0, *votos(114.0, 104.0)
    )
    sheets["PR_2011_Globais"][6] = fora
    sheets["PR_2011_Continente"][4] = linha(810000.0, "Europa", *europa)
    sheets["PR_2011_Continente"][7] = fora
    sheets["PR_2011_País"][4] = linha(810200.0, "Alemanha", *europa)
    # The code of Berlim under another name, and no row for Brasília.
    sheets["PR_2001_Consulado"][4:6] = [linha("810201", "Postos Consulares da Alemanha", *europa)]
    titles = {level: REPETIDA for level in ("Globais", "Continente", "País", "Consulado")}
    return de_2022(sheets, titles)


def test_only_the_sheets_of_the_repeated_vote_are_read_from_its_workbook() -> None:
    day = date(2022, 1, 30)
    parsed = read_sheets_com_titulo(
        dict(repeticao()),
        titulo="repetição",
        ato_id=AR2022,
        data_ato=day,
        orgao="AR",
        origem="r.xlsx",
    )
    assert Counter(row.nivel for row in parsed.resultados) == {
        "total": 1,
        "pais": 1,
        "estrangeiro": 1,
        "continente": 2,
        "pais-estrangeiro": 2,
        "consulado": 1,
    }
    assert parsed.notas["nota folhas de outra votação"].endswith(
        "não foram lidas deste ficheiro: AR_2022_Distrito_Reg.Autónoma, AR_2022_Concelho, "
        "AR_2022_Freguesia."
    )
    whole = ler(repeticao(), "AR", day)
    assert "nota folhas de outra votação" not in whole.notas
    assert Counter(row.nivel for row in whole.resultados)["freguesia"] == 3
    with pytest.raises(ParseError, match="no sheet has 'Segunda' in its title"):
        read_sheets_com_titulo(
            dict(repeticao()),
            titulo="Segunda",
            ato_id=AR2022,
            data_ato=day,
            orgao="AR",
            origem="r.xlsx",
        )


def test_the_workbook_of_a_repeated_vote_replaces_the_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    roles = ("sgmai", "sgmai-repeticao-europa")
    kept = tuple(i for i in catalogue.CATALOGUE if i.group != AR2022 or i.role in roles)
    monkeypatch.setattr(catalogue, "CATALOGUE", kept)
    paths = {i.role: i.path for i in kept if i.group == AR2022}
    ato = ATOS[AR2022]
    books = {
        paths["sgmai"]: de_2022(presidenciais(), {}),
        paths["sgmai-repeticao-europa"]: repeticao(),
        "ine/codigos_1960_2021.xlsx": {"Compara": comparison(ato.territorio_data.isoformat())},
    }
    data = raw_data(tmp_path, books)
    monkeypatch.setitem(ATOS, AR2022, dataclasses.replace(ato, concelhos=2, freguesias=3))

    build(AR2022, data)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(data / "processed" / AR2022 / f"{name}.parquet").to_pylist()

    first, second = (f"{AR2022}/{role}" for role in roles)
    territories = {t["territorio_id"]: t for t in table("territorio")}
    # The code of Berlim names something else in the second workbook: a territory of its own.
    regrouped = territories["SG-E810201-R"]
    assert (regrouped["codigo"], regrouped["nome"], regrouped["pai_id"]) == (
        "810201",
        "Postos Consulares da Alemanha",
        "SG-E810200",
    )
    assert territories["SG-E810201"]["nome"] == "Berlim"
    chosen = {r["territorio_id"]: (r["fonte_id"], r["votantes"]) for r in table("resultado")}
    assert chosen["TOTAL"] == (second, 238)
    assert chosen["EST"] == (second, 28)
    assert chosen["SG-E810000"] == (second, 8)
    assert chosen["SG-E810200"] == (second, 8)
    assert chosen["SG-E810201-R"] == (second, 8)
    assert chosen["SG-E920300"] == (second, 20)
    assert chosen["110000"] == (first, 180)
    # What only the first workbook has, at a level the second reports, is not a result.
    assert "SG-E810201" not in chosen
    assert "SG-E920301" not in chosen
    assert not {"SG-E810201", "SG-E920301"} & {o["territorio_id"] for o in table("resultado_opcao")}
    # Both counts stay side by side, each with its source.
    both = {(r["fonte_id"], r["territorio_id"]): r["votantes"] for r in table("resultado_fonte")}
    assert (both[first, "SG-E810200"], both[second, "SG-E810200"]) == (10, 8)
    assert both[first, "SG-E920301"] == 20
    notes = {(n["fonte_id"], n["marcador"]) for n in table("fonte_nota")}
    assert (second, "folhas de outra votação") in notes

    results = validate(AR2022, data)
    found = {r.id: r for r in results}
    assert passou(results)
    assert found["fonte-substituida"].linhas == [
        (first, "AR", "consulado", "SG-E810201", "Berlim"),
        (first, "AR", "consulado", "SG-E920301", "Brasília"),
    ]
    # The second workbook has the total and the constituencies abroad only: not added up.
    for check in ("fonte-por-ler", "soma-circulos", "soma-circulos-listas", "soma-total"):
        assert found[check].linhas == [], check
