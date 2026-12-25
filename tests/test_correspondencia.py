"""Tests for the correspondence between the territories of the INE lists (ADR 0019)."""

from __future__ import annotations

import copy
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from conftest import load_tables, write_manifest

from eleicoes_pt import catalogue, cli, manifest
from eleicoes_pt import correspondencia as c
from eleicoes_pt.model import ParseError
from eleicoes_pt.territorio import data_da_lista, nivel_do_codigo, parse_listas, parse_revisao

D81, D91, D01 = date(1981, 12, 31), date(1991, 12, 31), date(2001, 12, 31)
D11, D21, D25 = c.ANTES_DE_2013, c.DEPOIS_DE_2013, c.REVISAO_2025
UNIAO = "União das freguesias de Agadão e Barrô"


def tables() -> dict[str, list[list[object]]]:
    return copy.deepcopy(load_tables("ine_correspondencias.json"))


# --- The three documents, on the cut of the real ones ---------------------------------


def test_the_correspondence_of_2013_gives_old_and_new_codes_and_marks_the_parts() -> None:
    pares = c.parse_2013(tables()["correspondencia_2013"], "ine/c.xlsx#Folha")
    assert len(pares) == 28
    first = pares[0]
    assert (first.de, first.para, first.parcial) == ("010103", "010103", False)
    assert first.local == "ine/c.xlsx#Folha!2"
    parts = [par for par in pares if par.parcial]
    assert {par.de for par in parts} == {"021113", "110633", "110709", "110712"}
    assert all("(parte)" not in par.de_nome for par in parts)  # the mark is not part of the name
    olivais = [par for par in pares if par.de == "110633"]
    assert sorted((par.para, par.parcial) for par in olivais) == [
        ("110633", False),
        ("110662", True),
    ]


def test_the_two_correspondences_of_2025_name_the_same_new_freguesias() -> None:
    found = tables()
    ended = c.parse_extintas_2025(found["correspondencia_2025_a"], "a#F")
    restored = c.parse_repostas_2025(found["correspondencia_2025_b"], "b#F")
    assert len(ended) == len(restored) == 7
    assert {par.para for par in ended} == {par.para for par in restored}
    assert Counter(par.de for par in ended) == {"010121": 2, "010122": 2, "010123": 3}
    assert (restored[0].de, restored[0].para, restored[0].para_nome) == (
        "010101",
        "010128",
        "Agadão",
    )


def test_a_code_stored_as_a_number_is_read_and_a_short_one_is_refused() -> None:
    rows = tables()["correspondencia_2013"][:2]
    rows[1][0] = 110640.0
    assert c.parse_2013(rows, "f")[0].de == "110640"
    rows[1][0] = 10103.0  # a leading zero lost in a number cell
    with pytest.raises(ParseError, match="unexpected freguesia code '10103'"):
        c.parse_2013(rows, "f")


@pytest.mark.parametrize(
    ("table", "parser", "change", "message"),
    [
        ("correspondencia_2013", c.parse_2013, (0, 3, "Novo"), "unexpected header row"),
        ("correspondencia_2013", c.parse_2013, (2, 1, ""), "a row with an empty cell"),
        ("correspondencia_2013", c.parse_2013, (2, None, None), "comes twice"),
        ("correspondencia_2025_a", c.parse_extintas_2025, (0, 0, "Concelho"), "unexpected header"),
        ("correspondencia_2025_a", c.parse_extintas_2025, (2, 3, "010128"), "new codes in two"),
        ("correspondencia_2025_b", c.parse_repostas_2025, (2, 0, "010101"), "restored twice"),
        ("correspondencia_2025_b", c.parse_repostas_2025, (1, 3, "01012"), "unexpected freguesia"),
    ],
)
def test_unexpected_documents_fail_loudly(
    table: str,
    parser: Callable[[list[list[object]], str], list[c.Par]],
    change: tuple[int, int | None, object],
    message: str,
) -> None:
    rows = tables()[table]
    index, cell, value = change
    if cell is None:
        rows[index] = list(rows[index - 1])
    else:
        rows[index][cell] = value
    with pytest.raises(ParseError, match=message):
        parser(rows, "f")


def test_empty_sheets_are_refused() -> None:
    with pytest.raises(ParseError, match="empty sheet"):
        c.parse_2013([], "f")
    with pytest.raises(ParseError, match="no data rows"):
        c.parse_2013(tables()["correspondencia_2013"][:1], "f")


# --- From the documents to the table, on small lists written here ---------------------


def comparison_rows() -> list[list[object]]:
    """Five dates; the islands are recoded in 2001, and 2013 is not in these rows."""
    head: list[object] = []
    for day in (D81, D91, D01, D11, D21):
        head += [day.isoformat(), ""]

    def row(*cells: tuple[str, str] | None) -> list[object]:
        found: list[object] = []
        for cell in cells:
            found += list(cell) if cell else ["", ""]
        return found

    def same(code: str, name: str, upto: int = 5) -> list[object]:
        return row(*([(code, name)] * upto + [None] * (5 - upto)))

    island = [("21", "Ilha de Santa Maria")] * 2 + [("41", "Ilha de Santa Maria")] * 3
    concelho = [("2101", "Vila do Porto")] * 2 + [("4101", "Vila do Porto")] * 3
    freguesia = [("210101", "Almagreira")] * 2 + [("410101", "Almagreira")] * 3
    return [
        head,
        ["Código", "Designação"] * 5,
        same("01", "Aveiro"),
        same("0101", "Águeda"),
        same("010101", "Agadão", 4),
        same("010102", "Barrô", 4),
        same("010103", "Aguada de Cima"),
        row(*[("010104", "Passos")] * 4, ("010104", "Paços")),
        same("010105", "Velha", 1),
        same("010106", "Gafanha", 4),
        row(None, None, None, None, ("010107", "Gafanha")),
        row(None, None, None, None, ("010123", UNIAO)),
        same("11", "Lisboa"),
        same("1106", "Lisboa"),
        same("110633", "Santa Maria dos Olivais", 4),
        row(None, None, None, None, ("110633", "Olivais")),
        same("110634", "Moscavide"),
        row(None, None, None, None, ("110662", "Parque das Nações")),
        row(*island),
        row(*concelho),
        row(*freguesia),
    ]


def revision_rows() -> list[list[object]]:
    return [
        ["Código da Divisão Administrativa/Revisão 2025"],
        ["Distrito (DT)", "Município (MN)", "Freguesia (FR)", "Designação"],
        ["01", "", "", "Aveiro"],
        ["01", "01", "", "Águeda"],
        ["01", "01", "03", "Aguada de Cima"],
        ["01", "01", "04", "Paços"],
        ["01", "01", "07", "Gafanha"],
        ["01", "01", "28", "Agadão"],
        ["01", "01", "29", "Barrô"],
        ["11", "", "", "Lisboa"],
        ["11", "06", "", "Lisboa"],
        ["11", "06", "33", "Olivais"],
        ["11", "06", "34", "Moscavide"],
        ["11", "06", "62", "Parque das Nações"],
        ["41", "", "", "Ilha de Santa Maria"],
        ["41", "01", "", "Vila do Porto"],
        ["41", "01", "01", "Almagreira"],
    ]


def par(de: str, de_nome: str, para: str, para_nome: str, parcial: bool = False) -> c.Par:
    return c.Par(de, de_nome, para, para_nome, parcial, f"doc!{de}-{para}")


def documentos(**changes: object) -> c.Documentos:
    found: dict[str, object] = {
        "listas": parse_listas(comparison_rows(), "ine/listas.xlsx#Compara"),
        "fonte_listas": "ine/listas.xlsx",
        "revisao": parse_revisao(revision_rows(), "ine/2025.xlsx#CSE"),
        "fonte_revisao": "ine/2025.xlsx",
        "de_2013": [
            par("010101", "Agadão", "010123", UNIAO),
            par("010102", "Barrô", "010123", UNIAO),
            par("010103", "Aguada de Cima", "010103", "Aguada de Cima"),
            par("010104", "Passos", "010104", "Paços"),
            par("010106", "Gafanha", "010107", "Gafanha"),
            par("110633", "Santa Maria dos Olivais", "110633", "Olivais"),
            par("110633", "Santa Maria dos Olivais", "110662", "Parque das Nações", True),
            par("110634", "Moscavide", "110634", "Moscavide"),
            par("110634", "Moscavide", "110662", "Parque das Nações", True),
            par("410101", "Almagreira", "410101", "Almagreira"),
        ],
        "fonte_2013": "ine/2013.xlsx",
        "extintas": [
            par("010123", UNIAO, "010128", "Agadão"),
            par("010123", UNIAO, "010129", "Barrô"),
        ],
        "fonte_extintas": "ine/2025a.xlsx",
        "repostas": [
            par("010101", "Agadão", "010128", "Agadão"),
            par("010102", "Barrô", "010129", "Barrô"),
        ],
        "fonte_repostas": "ine/2025b.xlsx",
    }
    return c.Documentos(**(found | changes))  # type: ignore[arg-type]


def relacao(links: list[c.Ligacao], de: tuple[date, str], para: tuple[date, str]) -> str:
    (found,) = [
        link
        for link in links
        if (link.de_data, link.de_id) == de and (link.para_data, link.para_id) == para
    ]
    return found.relacao


def test_every_link_says_what_the_documents_say() -> None:
    links = c.ligacoes(documentos())
    # the comparison list: rows that align two dates
    assert relacao(links, (D81, "010101"), (D91, "010101")) == c.IGUAL
    assert relacao(links, (D91, "210101"), (D01, "410101")) == c.RECODIFICADO
    assert relacao(links, (D91, "210100"), (D01, "410100")) == c.RECODIFICADO
    assert relacao(links, (D11, "010000"), (D21, "010000")) == c.IGUAL  # above the freguesia
    assert not [k for k in links if k.de_id == "010105"]  # in one list only: tied to nothing
    # 2013: the correspondence, not the comparison list
    assert relacao(links, (D11, "010101"), (D21, "010123")) == c.AGREGADO
    assert relacao(links, (D11, "010103"), (D21, "010103")) == c.IGUAL
    assert relacao(links, (D11, "010104"), (D21, "010104")) == c.RENOMEADO
    assert relacao(links, (D11, "010106"), (D21, "010107")) == c.RECODIFICADO
    assert relacao(links, (D11, "110633"), (D21, "110633")) == c.DESAGREGADO
    assert relacao(links, (D11, "110634"), (D21, "110662")) == c.AGREGADO
    parts = [k for k in links if k.parcial]
    assert sorted((k.de_id, k.para_id) for k in parts) == [
        ("110633", "110662"),
        ("110634", "110662"),
    ]
    # 2025: what the correspondences name, and what they do not name and did not change
    assert relacao(links, (D21, "010123"), (D25, "010128")) == c.DESAGREGADO
    assert relacao(links, (D11, "010101"), (D25, "010128")) == c.REPOSTO
    assert relacao(links, (D21, "010103"), (D25, "010103")) == c.IGUAL
    assert relacao(links, (D21, "410000"), (D25, "410000")) == c.IGUAL
    by_year = Counter(link.ano for link in links)
    assert (by_year[2013], by_year[2025]) == (10, 4)
    first = next(k for k in links if k.ano == 2013)
    assert (first.fonte, first.fonte_local, first.nivel) == (
        "ine/2013.xlsx",
        "doc!010101-010123",
        "freguesia",
    )
    assert c.tabela(links).num_rows == len(links)


def test_a_lineage_follows_a_territory_through_its_codes() -> None:
    found = c.linhagens(c.ligacoes(documentos()))
    assert found.nos["410101"] == (
        (D81, "210101"),
        (D91, "210101"),
        (D01, "410101"),
        (D11, "410101"),
        (D21, "410101"),
        (D25, "410101"),
    )
    assert found.chave[(D91, "210100")] == "410100"
    # restored in 2025: the union of the years between is another territory
    assert found.nos["010128"] == (
        (D81, "010101"),
        (D91, "010101"),
        (D01, "010101"),
        (D11, "010101"),
        (D25, "010128"),
    )
    assert found.nos["010123"] == ((D21, "010123"),)
    assert sorted((k.relacao, k.de_id, k.para_id) for k in found.vizinhas["010128"]) == [
        (c.AGREGADO, "010101", "010123"),
        (c.DESAGREGADO, "010123", "010128"),
    ]
    assert len(found.vizinhas["010123"]) == 4
    # one code, two territories: the one that reaches the latest list keeps the bare code
    assert found.chave[(D11, "110633")] == "110633-2011"
    assert found.chave[(D25, "110633")] == "110633"
    assert (D81, "010105") not in found.chave
    assert "010104" not in found.vizinhas


def test_documents_that_do_not_fit_the_lists_are_refused() -> None:
    base = documentos()
    with pytest.raises(c.CorrespondenciaError, match="against the list of 2011: 1 codes"):
        c.ligacoes(documentos(de_2013=base.de_2013[1:]))
    with pytest.raises(c.CorrespondenciaError, match="against the list of 2021: 0 codes .* 1 of"):
        c.ligacoes(documentos(de_2013=[*base.de_2013, par("010103", "x", "010199", "y")]))
    with pytest.raises(c.CorrespondenciaError, match="do not name the same new freguesias"):
        c.ligacoes(documentos(repostas=base.repostas[:1]))
    with pytest.raises(c.CorrespondenciaError, match="against the list of 2025"):
        c.ligacoes(documentos(extintas=base.extintas[:1], repostas=base.repostas[:1]))
    with pytest.raises(c.CorrespondenciaError, match="do not fit the list of 2021"):
        changed = [par("010199", "x", "010128", "Agadão"), base.extintas[1]]
        c.ligacoes(documentos(extintas=changed))
    with pytest.raises(c.CorrespondenciaError, match="not in the list of 2011"):
        changed = [par("010199", "x", "010128", "Agadão"), base.repostas[1]]
        c.ligacoes(documentos(repostas=changed))
    renamed = revision_rows()
    renamed[4][3] = "Outra Freguesia"  # 010103 under another name, named by no correspondence
    with pytest.raises(c.CorrespondenciaError, match=r"another name .*\['010103'\]"):
        c.ligacoes(documentos(revisao=parse_revisao(renamed, "ine/2025.xlsx#CSE")))
    with pytest.raises(c.CorrespondenciaError, match="links stated twice"):
        c.ligacoes(documentos(repostas=[*base.repostas, par("010101", "Agadão", "010128", "x")]))


def test_two_territories_of_one_list_cannot_be_one_lineage() -> None:
    links = c.ligacoes(documentos())
    extra = c.Ligacao(
        D11,
        "010102",
        "Barrô",
        D25,
        "010128",
        "Agadão",
        "freguesia",
        c.REPOSTO,
        False,
        2025,
        "f",
        "f!1",
    )
    with pytest.raises(c.CorrespondenciaError, match="two territories of one list"):
        c.linhagens([*links, extra])


def test_the_report_counts_the_links_and_where_the_two_documents_differ() -> None:
    docs = documentos()
    assert c.desacordos(docs) == {
        "so_na_lista": [],
        "so_na_correspondencia": [("010106", "010107")],
    }
    text = c.relatorio(c.ligacoes(docs), docs)
    assert "| 2011 | 2021 | freguesia | agregado_em (agregado noutro, com outros) | 4 |" in text
    assert "| 2011 | 2025 | freguesia | reposto_em " in text
    assert "só parte do território passou para o seguinte: 2." in text
    assert "| Um para um na correspondência, não alinhados na lista | 010106 → 010107 |" in text
    assert "não na correspondência | nenhum |" in text


# --- Files ----------------------------------------------------------------------------

FOLHAS = {
    "ine-1960-2021": ("Compara", comparison_rows),
    "ine-2025": ("CSE", revision_rows),
}


def _documento(
    pares: list[c.Par], header: tuple[str, ...], order: tuple[int, ...]
) -> list[list[object]]:
    rows: list[list[object]] = [list(header)]
    for found in pares:
        cells = [
            found.de,
            found.de_nome + (" (parte)" if found.parcial else ""),
            found.para_nome,
            found.para,
            "Município",
        ]
        rows.append([cells[index] for index in order])
    return rows


@pytest.fixture
def data(tmp_path: Path, xlsx: Callable[..., Path]) -> Path:
    """A data directory with the five workbooks, small, and their manifest."""
    root = tmp_path / "data"
    docs = documentos()
    sheets: dict[str, tuple[str, list[list[object]]]] = {
        role: (name, rows()) for role, (name, rows) in FOLHAS.items()
    }
    sheets["ine-2013"] = (
        "Correspondências 2013",
        _documento(
            list(docs.de_2013),
            (
                "Código",
                "Freguesias antes da Reorganização",
                "Freguesias - Reorganização de 2013",
                "Código Novo",
            ),
            (0, 1, 2, 3),
        ),
    )
    sheets["ine-2025-a"] = (
        "Correspondências",
        _documento(
            list(docs.extintas),
            (
                "Designação - Município",
                "Código - freguesias Extintas 2025",
                "Designação - freguesias Extintas 2025",
                "Código -  freguesias Novas 2025",
                "Designação - freguesias Novas 2025",
            ),
            (4, 0, 1, 3, 2),
        ),
    )
    sheets["ine-2025-b"] = (
        "Sheet1",
        _documento(
            list(docs.repostas),
            (
                "Código - Freguesias antes da reorganização administrativa de 2013",
                "Designação - Freguesias antes da reorganização administrativa de 2013",
                "Designação - Município",
                "Código -  Freguesias repostas em 2025",
                "Designação - Freguesias repostas em 2025",
            ),
            (0, 1, 4, 3, 2),
        ),
    )
    written: dict[str, Path] = {}
    for item in catalogue.files_for("territorio"):
        name, rows = sheets[item.role]
        path = root / "raw" / item.path
        path.parent.mkdir(parents=True, exist_ok=True)
        written[item.path] = xlsx(path, {name: rows})
    write_manifest(root, written)
    return root


def test_the_table_is_built_from_the_verified_workbooks_and_read_back(data: Path) -> None:
    assert c.ler(data) is None
    links = c.construir(data)
    assert len(links) == len(c.ligacoes(documentos()))
    back = c.ler(data)
    assert back is not None and sorted(back, key=repr) == sorted(links, key=repr)
    assert [role for role, _, _ in c.origens(data)] == list(c._PAPEIS)  # pyright: ignore[reportPrivateUsage]
    assert c.origens(data)[2][1:] == ("https://smi.ine.pt/Versao/Download/9160", "2026-01-01")


def test_the_command_writes_the_table_and_its_report(data: Path, tmp_path: Path) -> None:
    report = tmp_path / "docs" / "correspondencia.md"
    assert cli.main(["--data", str(data), "territorios", "--report", str(report)]) == 0
    assert report.read_text(encoding="utf-8").startswith("# Correspondência entre territórios")
    assert (data / "processed" / c.PASTA / f"{c.TABELA}.parquet").is_file()


def test_a_missing_or_changed_workbook_fails_the_build(
    data: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = data / "raw" / "ine" / "correspondencia_2013.xlsx"
    path.write_bytes(path.read_bytes() + b"x")
    assert cli.main(["--data", str(data), "territorios"]) == 1
    assert "correspondence failed" in caplog.text
    manifest.save(data / "manifest.yaml", {})
    with pytest.raises(c.CorrespondenciaError, match="not fetched"):
        c.construir(data)
    with pytest.raises(c.CorrespondenciaError, match="not in the manifest"):
        c.origens(data)


def test_one_sheet_is_expected_in_a_correspondence(
    tmp_path: Path, xlsx: Callable[..., Path]
) -> None:
    rows = tables()["correspondencia_2013"]
    rows_, origem = c.read_folha(xlsx(tmp_path / "um.xlsx", {"Folha": rows}), "ine/um.xlsx")
    assert origem == "ine/um.xlsx#Folha" and len(c.parse_2013(rows_, origem)) == 28
    with pytest.raises(ParseError, match="expected one sheet"):
        c.read_folha(xlsx(tmp_path / "dois.xlsx", {"a": rows, "b": rows}), "x")


def test_helpers_of_the_territory_module() -> None:
    assert data_da_lista("ine/x.xlsx#Compara!12 (1991-12-31)") == D91
    assert data_da_lista("ine/x.xlsx#Compara!12") is None and data_da_lista(None) is None
    assert [nivel_do_codigo(code) for code in ("11", "41", "1106", "0101FA")] == [
        "distrito",
        "ilha",
        "concelho",
        "freguesia",
    ]
