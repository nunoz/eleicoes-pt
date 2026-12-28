"""The lists of presidents of câmara of the CNE: made pages with placeholder names."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
import yaml
from conftest import pilot_data, write_manifest
from test_cne_mapa_al_tabelas import desenhar

from eleicoes_pt import catalogue
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import build
from eleicoes_pt.cne_presidentes import parse_lista, parse_paginas
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.pdf_celulas import Celula
from eleicoes_pt.validate import validate

ATO, DIA = "al-2001-12-16", date(2001, 12, 16)
Linha = Sequence[tuple[float, str]]
TITULO: Linha = [(200, "ELEIÇÃO AUTÁRQUICA DE 2001")]
SUBTITULO: Linha = [(150, "Relação dos Eleitos para Presidente da Câmara Municipal")]


def linha(concelho: str, nome: str, sigla: str) -> Linha:
    return [(85, concelho), (261, nome), (450, sigla)]


LISTA: list[Linha] = [
    TITULO,
    SUBTITULO,
    [(260, "Distrito de Aveiro")],
    linha("Águeda", "Pessoa Fictícia Um", "PPD / PSD"),
    linha("Feira", "P. Fictícia Dois (IND)", "PS"),
    [(300, "1")],
    [(230, "Região Autónoma dos Açores")],
    [(270, "Horta")],
    linha("Horta", "Pessoa Três", "I *"),
    [(85, "* I – “Nome de Grupo Fictício”")],
]


def ler(*lines: Linha) -> Parsed:
    page = [
        Celula(10.0 * number, x, x + 4 * len(text), text)
        for number, line in enumerate(lines)
        for x, text in line
    ]
    return parse_paginas([page], ato_id=ATO, data_ato=DIA, origem="lista.pdf")


def test_each_line_gives_a_concelho_a_name_and_a_sigla() -> None:
    parsed = ler(*LISTA)

    assert [(p.codigo, p.nome, p.sigla, p.denominacao) for p in parsed.presidentes] == [
        ("001", "Pessoa Fictícia Um", "PPD / PSD", None),
        ("002", "P. Fictícia Dois", "PS", None),
        ("003", "Pessoa Três", "I", "Nome de Grupo Fictício"),
    ]
    assert [(p.codigo, p.nome, p.acima, p.nivel) for p in parsed.lugares] == [
        ("001", "Águeda", "Aveiro", "concelho"),
        ("002", "Feira", "Aveiro", "concelho"),
        ("003", "Horta", "Açores", "concelho"),
    ]
    assert {p.fonte_local for p in parsed.presidentes} == {"lista.pdf: page 1"}
    assert not parsed.eleitos
    assert not parsed.resultados
    assert "3 câmaras" in parsed.notas["nota presidentes"]
    assert "1 nomes" in parsed.notas["nota independentes"]
    assert "apuramento" not in parsed.notas


def test_a_long_name_and_a_concelho_of_two_lines_are_read() -> None:
    parsed = ler(
        *LISTA[:3],
        linha("Águeda", "Pessoa Fictícia de Nome Muito Comprido", "PS"),
        [(31, "Santa"), (85, "Marta"), (138, "de")],
        [(31, "Penaguião"), (152, "Pessoa Fictícia Dois"), (437, "PS")],
    )

    assert [(p.nome, p.sigla) for p in parsed.presidentes] == [
        ("Pessoa Fictícia de Nome Muito Comprido", "PS"),
        ("Pessoa Fictícia Dois", "PS"),
    ]
    assert parsed.lugares[1].nome == "Santa Marta de Penaguião"


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ([], "does not start with its title"),
        (LISTA[1:], "does not start with its title"),
        ([[(200, "Eleição Autárquica de 1997")], *LISTA[1:]], "of 1997, not of 2001"),
        (LISTA[:3], "cut short"),
        ([*LISTA[:2], linha("Águeda", "Pessoa Um", "PS")], "unexpected line"),
        ([*LISTA[:4], [(85, "Ovar")]], "cut short"),
        ([*LISTA[:4], [(85, "Ovar")], [(260, "Distrito de Beja")]], "without a president"),
        ([*LISTA[:4], [(85, "Vila")], [(85, "Nova")]], "unexpected line"),
        ([*LISTA[:4], [(85, "Ovar"), (450, "PS")]], "unexpected line"),
        ([*LISTA[:4], [(261, "Pessoa Um"), (450, "PS")]], "without a concelho"),
        ([*LISTA[:4], linha("Ovar", "Pessoa", "PS")], "not a name"),
        ([*LISTA[:4], linha("Ovar", "Pessoa 2", "PS")], "not a name"),
        ([*LISTA[:4], linha("Ovar", "Pessoa Dois", "nenhuma")], "not a sigla"),
        ([*LISTA[:4], linha("Ovar", "Pessoa \ufffd", "PS")], "cannot be read"),
        ([*LISTA[:4], linha("Ovar", "Pessoa " * 20, "PS")], "cannot be read"),
        ([*LISTA[:4], [(85, "Ovar"), (261, "Pessoa Dois PCP / PEV")]], "not a sigla"),
        ([*LISTA[:8], [(85, "Horta")]], "for the second time"),
        (LISTA[:-1], "sends to no note"),
        ([*LISTA, LISTA[-1]], "printed twice"),
        ([*LISTA, [(85, "* II – “Outro”")]], "no sigla sends to"),
        ([*LISTA[:-1], linha("Lajes", "Pessoa Dez", "I *"), LISTA[-1]], "shared one"),
        ([*LISTA[:4], *[LISTA[3]] * 1000], "more than a list has"),
    ],
)
def test_a_list_of_another_shape_fails_without_quoting_a_name(
    lines: Sequence[Linha], message: str
) -> None:
    with pytest.raises(ParseError, match=message) as error:
        ler(*lines)

    assert "Pessoa" not in str(error.value)


def test_the_file_is_read_by_where_it_draws_each_cell() -> None:
    parsed = parse_lista(
        desenhar([list(line) for line in LISTA[:5]]),
        ato_id=ATO,
        data_ato=DIA,
        orgao="CM",
        origem="lista.pdf",
    )

    assert [p.sigla for p in parsed.presidentes] == ["PPD / PSD", "PS"]


A2017 = "al-2017-10-01"
ITEM = "cne/al/2017/presidentes.pdf"
CONCELHOS = {
    "Beja": ["Aljustrel"],
    "Castelo Branco": ["Vila de Rei"],
    "Coimbra": ["Figueira Foz"],
    "Faro": ["Monchique"],
    "Leiria": ["Pombal"],
    "Lisboa": ["Lisboa"],
    "Viana do Castelo": ["Ponte de Lima"],
}


def preparar(root: Path, monkeypatch: pytest.MonkeyPatch, supressao: str = "") -> Path:
    """Lay out the pilot of 2017 with a list of presidents, which leaves the Corvo out."""
    data, concelhos, freguesias = pilot_data(root, "2017")
    item = catalogue.SourceFile(
        A2017, catalogue.PRESIDENTES, "https://www.cne.pt/presidentes.pdf", ITEM, "CNE"
    )
    monkeypatch.setattr(catalogue, "CATALOGUE", (*catalogue.CATALOGUE, item))
    ato = dataclasses.replace(ATOS[A2017], concelhos=concelhos, freguesias=freguesias)
    monkeypatch.setitem(ATOS, A2017, ato)
    lines: list[Linha] = [[(200, "ELEIÇÃO AUTÁRQUICA DE 2017")]]
    for distrito, nomes in CONCELHOS.items():
        lines.append([(260, f"Distrito de {distrito}")])
        lines += [linha(nome, f"Pessoa {nome}", "PS") for nome in nomes]
    (data / "raw" / ITEM).write_bytes(desenhar([list(line) for line in lines]))
    written = {
        str(path.relative_to(data / "raw")): path
        for path in (data / "raw").rglob("*")
        if path.is_file()
    }
    write_manifest(data, written)
    (data / "overrides").mkdir(exist_ok=True)
    correction = {
        "fonte": ITEM,
        "nivel": "concelho",
        "acima": "Coimbra",
        "nome": "Figueira Foz",
        "territorio": "Figueira da Foz",
        "motivo": "Motivo.",
        "evidencia": "Evidência.",
    }
    (data / "overrides" / f"{A2017}.yaml").write_text(
        yaml.safe_dump({"territorios_de_eleitos": [correction]}), encoding="utf-8"
    )
    if supressao:
        (data / "overrides" / "supressao.yaml").write_text(
            yaml.safe_dump({"nomes": [{"nome": supressao}]}), encoding="utf-8"
        )
    return data


def tabela(data: Path, name: str) -> list[dict[str, object]]:
    return pq.read_table(data / "processed" / A2017 / f"{name}.parquet").to_pylist()


def test_the_presidents_are_a_table_of_their_own_tied_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = preparar(tmp_path, monkeypatch)
    build(A2017, data)

    rows = tabela(data, "cargo_publicado")
    fonte_id = f"{A2017}/{catalogue.PRESIDENTES}"
    assert {row["fonte_id"] for row in rows} == {fonte_id}
    assert {row["cargo"] for row in rows} == {"presidente-da-camara"}
    assert {str(row["territorio_id"]) for row in rows} == {
        "020100", "051000", "060500", "080900", "101500", "110600", "160700",
    }  # fmt: skip
    assert not [row for row in tabela(data, "candidatura") if row["fonte_id"] == fonte_id]
    (source,) = [row for row in tabela(data, "fonte") if row["fonte_id"] == fonte_id]
    assert source["apuramento"] is None

    results = {check.id: check for check in validate(A2017, data)}
    assert not results["cargo-publicado"].linhas
    assert not results["chaves-unicas"].linhas
    assert not results["dados-pessoais"].linhas
    assert [row[1] for row in results["presidente-por-publicar"].linhas] == ["490100"]
    # the names made up here are of nobody the map gives as elected
    assert results["presidente-publicado-derivado"].linhas
    assert results["presidente-publicado-lista"].linhas
    assert "Pessoa" not in str(
        [check.linhas for check in results.values() if "presidente" in check.id]
    )


def test_a_name_on_the_suppression_list_is_left_out_and_not_pointed_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = preparar(tmp_path, monkeypatch, "Pessoa Pombal")
    build(A2017, data)

    assert len(tabela(data, "cargo_publicado")) == 6
    assert "101500" not in {row["territorio_id"] for row in tabela(data, "cargo_publicado")}
    results = {check.id: check for check in validate(A2017, data)}
    fonte_id = f"{A2017}/{catalogue.PRESIDENTES}"
    assert results["presidente-por-publicar"].linhas == [(fonte_id, None, None, 2)]
