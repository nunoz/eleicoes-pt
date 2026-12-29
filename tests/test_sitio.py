"""The static site: its data documents, its pages and what it must never contain."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from eleicoes_pt import (
    build,
    catalogue,
    cli,
    correspondencia,
    geografia,
    manifest,
    pessoas,
    siglas,
    sitio,
)
from eleicoes_pt.nomes import nome_apresentado
from eleicoes_pt.sitio import dados, markdown, paginas
from eleicoes_pt.sitio import pessoas as sitio_pessoas

AR = "ar-2024-03-10"
AL = "al-2021-09-26"
ACORES = "alraa-2024-02-04"
VAZIOS = frozenset({"meta", "link", "input", "br", "hr", "img"})
INE = "territorio/ine-1960-2021"


def _escrever(
    folder: Path, schemas: dict[str, pa.Schema], **tables: list[dict[str, object]]
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        pq.write_table(pa.Table.from_pylist(rows, schema=schemas[name]), folder / f"{name}.parquet")


def _lugar(tid: str, nivel: str, nome: str, pai: str | None) -> dict[str, object]:
    return {
        "territorio_id": tid,
        "sistema": "INE" if tid[:1].isdigit() else "APP",
        "codigo": tid,
        "nivel": nivel,
        "nome": nome,
        "pai_id": pai,
        "fonte_id": INE,
        "fonte_local": "x",
    }


def _fonte(
    fonte_id: str, entidade: str, apuramento: str | None, tipo: str = "oficial"
) -> dict[str, object]:
    return {
        "fonte_id": fonte_id,
        "entidade": entidade,
        "titulo": f"Resultados <{entidade}>",
        "tipo": tipo,
        "apuramento": apuramento,
        "url": f"https://example.org/{entidade.lower()}?a=1&b=2",
        "ficheiro": "f.xlsx",
        "consultado": "2026-12-24",
        "bytes": 1,
        "sha256": "0" * 64,
    }


def _ato(
    data: Path,
    ato_id: str,
    tipo: str,
    dia: date,
    lugares: list[dict[str, object]],
    linhas: list[tuple[str, str, str, int, list[tuple[str, int, int | None]]]],
    fontes: list[dict[str, object]],
    candidaturas: list[dict[str, object]] | None = None,
) -> None:
    """Write the processed tables of a small act: (organ, territory, source, voters, votes)."""
    niveis = {str(place["territorio_id"]): str(place["nivel"]) for place in lugares}
    resultado, opcoes = [], []
    for orgao, tid, fonte_id, votantes, votos in linhas:
        resultado.append(
            {
                "ato_id": ato_id,
                "orgao": orgao,
                "territorio_id": tid,
                "nivel": niveis[tid],
                "fonte_id": fonte_id,
                "apuramento": "definitivo" if fonte_id.endswith("cne") else "provisorio",
                "inscritos": 2 * votantes,
                "votantes": votantes,
                "brancos": 1,
                "nulos": None,
                "mandatos": 3 if niveis[tid] == "distrito" else None,
                "mensagem": "Falta apurar <1> freguesia" if tid == "110601" else None,
                "fonte_local": "x",
            }
        )
        opcoes.extend(
            {
                "ato_id": ato_id,
                "orgao": orgao,
                "territorio_id": tid,
                "fonte_id": fonte_id,
                "sigla_chave": sigla,
                "sigla": sigla,
                "denominacao": "Partido <B>" if sigla == "B&B" else None,
                "votos": quantos,
                "mandatos": mandatos,
                "fonte_local": "x",
            }
            for sigla, quantos, mandatos in votos
        )
    _escrever(
        data / "processed" / ato_id,
        build.SCHEMAS,
        ato=[
            {
                "ato_id": ato_id,
                "tipo": tipo,
                "data": dia,
                "designacao": f"Ato de {dia}",
                "ambito": "nacional",
            }
        ],
        fonte=fontes,
        fonte_nota=[
            {"fonte_id": fontes[0]["fonte_id"], "marcador": "nota <x>", "texto": "Texto & nota"}
        ],
        fonte_ficheiro=[
            {"fonte_id": fontes[0]["fonte_id"], "ficheiro": f"{n}.xlsx"} for n in range(2)
        ],
        territorio=lugares,
        resultado=resultado,
        resultado_opcao=opcoes,
        candidatura=candidaturas or [],
        cargo_derivado=[],
        cargo_publicado=[],
    )


def _candidatura(cid: str, ato_id: str, orgao: str, nome: str, ordem: int) -> dict[str, object]:
    return {
        "candidatura_id": cid,
        "ato_id": ato_id,
        "orgao": orgao,
        "territorio_id": "110600",
        "sigla_chave": "A",
        "sigla": "A",
        "efetivo": ordem == 1,
        "ordem": ordem,
        "nome": nome,
        "nome_apresentado": nome_apresentado(nome),
        "eleito": True if ordem == 1 else None,
        "fonte_id": f"{ato_id}/sgmai",
        "fonte_local": "x",
    }


@pytest.fixture
def projeto(tmp_path: Path) -> tuple[Path, Path]:
    """Lay out three small built acts, the tables of people and the documents."""
    data, docs = tmp_path / "data", tmp_path / "docs"
    pais = [_lugar("PT", "pais", "Portugal", None)]
    lisboa = [
        _lugar("110000", "distrito", "Lisboa", "PT"),
        _lugar("110600", "concelho", "Lisboa", "110000"),
        _lugar("110601", "freguesia", "Ajuda & Belém", "110600"),
    ]
    fora = [
        _lugar("TOTAL", "total", "Território nacional e estrangeiro", None),
        _lugar("EST", "estrangeiro", "Estrangeiro", None),
        _lugar("SG-E800000", "continente", "Europa", "EST"),
    ]
    votos = [("A", 60, 2), ("B&B", 30, 1), ("<script>alert(1)</script>", 5, None)]
    _ato(
        data,
        AR,
        "AR",
        date(2024, 3, 10),
        pais + lisboa + fora,
        [
            ("AR", "TOTAL", f"{AR}/cne", 300, votos),
            ("AR", "PT", f"{AR}/sgmai", 200, votos),
            ("AR", "EST", f"{AR}/sgmai", 100, votos),
            ("AR", "110000", f"{AR}/cne", 100, votos),
            ("AR", "110600", f"{AR}/sgmai", 100, votos),
            ("AR", "110601", f"{AR}/sgmai", 100, votos),
            ("AR", "SG-E800000", f"{AR}/sgmai", 100, votos),
        ],
        [
            _fonte(f"{AR}/cne", "CNE", "definitivo"),
            _fonte(f"{AR}/sgmai", "SGMAI", "provisorio"),
            _fonte(f"{AR}/comunidade", "Comunidade", None, tipo="comunitaria"),
        ],
    )
    _ato(
        data,
        AL,
        "AL",
        date(2021, 9, 26),
        pais + lisboa,
        [
            (orgao, tid, f"{AL}/sgmai", 100, votos[:2])
            for orgao in ("CM", "AF")
            for tid in ("PT", "110000", "110600", "110601")
        ],
        [_fonte(f"{AL}/sgmai", "SGMAI", "provisorio")],
        [
            _candidatura("c1", AL, "CM", "Pessoa Fictícia Árvore", 1),
            _candidatura("c2", AL, "AF", "PESSOA FICTICIA ARVORE", 2),
            _candidatura("c3", AL, "CM", "Outra Pessoa 9", 3),
        ],
    )
    _ato(
        data,
        ACORES,
        "ALRAA",
        date(2024, 2, 4),
        [
            *pais,
            _lugar("PT-20", "regiao", "Açores", "PT"),
            _lugar("490000", "ilha", "Corvo", "PT-20"),
        ],
        [
            ("ALRAA", "PT-20", f"{ACORES}/sgmai", 50, votos[:1]),
            ("ALRAA", "490000", f"{ACORES}/sgmai", 50, votos[:1]),
        ],
        [_fonte(f"{ACORES}/sgmai", "SGMAI", "provisorio")],
    )
    _escrever(
        data / "processed" / pessoas.PASTA,
        pessoas.SCHEMAS,
        pessoa=[],
        pessoa_ligacao=[
            {"candidatura_id": "c1", "pessoa_id": "p-" + "ab" * 8, "metodo": "mesmo-ato-e-lista"},
            {"candidatura_id": "c2", "pessoa_id": "p-" + "ab" * 8, "metodo": "mesmo-ato-e-lista"},
            {"candidatura_id": "c3", "pessoa_id": "p-" + "cd" * 8, "metodo": "sem-ligacao"},
            {"candidatura_id": "gone", "pessoa_id": "p-" + "ef" * 8, "metodo": "sem-ligacao"},
        ],
    )
    (docs / "quality").mkdir(parents=True)
    (docs / "coverage.md").write_text(
        "# Cobertura\n\nVer [privacidade](privacy.md), [o relatório](quality/al-2021-09-26.md#avisos),\n"
        "[o código](../src/x.py), [um ADR](adr/0001-stack.md) e [fora](../../x).\n",
        encoding="utf-8",
    )
    (docs / "privacy.md").write_text("# Privacidade\n\nTexto.\n", encoding="utf-8")
    (docs / "quality" / "README.md").write_text(
        "# Qualidade\n\n| Ato | Relatório |\n|---|---|\n| x | [al](al-2021-09-26.md) |\n",
        encoding="utf-8",
    )
    (docs / "quality" / f"{AL}.md").write_text("# Relatório\n\n- um `a|b`\n", encoding="utf-8")
    return data, docs


class _Pagina(HTMLParser):
    """Check that a page is well formed and collect what the tests look at."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.abertos: list[str] = []
        self.atributos: list[tuple[str, dict[str, str | None]]] = []
        self.texto: list[str] = []
        self.erros: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.atributos.append((tag, dict(attrs)))
        if tag not in VAZIOS:
            self.abertos.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if not self.abertos or self.abertos.pop() != tag:
            self.erros.append(f"unexpected </{tag}>")

    def handle_data(self, data: str) -> None:
        self.texto.append(data)


def _ler(path: Path) -> _Pagina:
    page = _Pagina()
    page.feed(path.read_text(encoding="utf-8"))
    page.close()
    assert not page.erros, f"{path.name}: {page.erros[:3]}"
    assert not page.abertos, f"{path.name}: left open {page.abertos}"
    return page


# --- Markdown -----------------------------------------------------------------


def test_markdown_covers_what_the_documents_use() -> None:
    html = markdown.para_html(
        "# Título\n\nUm *texto* com **força**, `có|digo` e [ligação](a.md).\ncontinua <https://e.pt/x>\n\n"
        "- um\n  continua\n  - dentro\n- dois\n\n1. primeiro\n2. segundo\n\n"
        "| A | B |\n|---|:---:|\n| `x|y` | z \\| w |\n\n> citação\n> [l](b.md)\n\n## Fim\ntexto",
        lambda url: f"/{url}",
        nivel=1,
    )
    assert "<h2>Título</h2>" in html
    assert "<h3>Fim</h3>\n<p>texto</p>" in html
    assert "<em>texto</em> com <strong>força</strong>, <code>có|digo</code>" in html
    assert '<a href="/a.md">ligação</a>. continua' in html
    assert '<a href="/https://e.pt/x">https://e.pt/x</a>' in html  # passed through ``ligar``
    assert "<ul><li>um continua<ul><li>dentro</li></ul></li><li>dois</li></ul>" in html
    assert "<ol><li>primeiro</li><li>segundo</li></ol>" in html
    assert '<th scope="col">A</th><th scope="col">B</th>' in html
    assert "<td><code>x|y</code></td><td>z | w</td>" in html
    assert '<blockquote><p>citação <a href="/b.md">l</a></p></blockquote>' in html


def test_markdown_escapes_text_and_drops_unsafe_links() -> None:
    html = markdown.para_html(
        "<script>alert(1)</script> & [x](javascript:alert) [y](data:text/html,x) "
        '[z](https://e.pt/"a) <https://e.pt/?a=1&b=2>\n\n###### fundo',
        nivel=3,
    )
    assert "<script" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp;" in html
    assert "javascript:" not in html.replace("x(javascript:alert)", "")
    assert 'href="data:' not in html
    assert '<a href="https://e.pt/&quot;a" rel="noopener noreferrer">z</a>' in html
    assert '<a href="https://e.pt/?a=1&amp;b=2" rel="noopener noreferrer">' in html
    assert "<h6>fundo</h6>" in html
    assert markdown.para_html("") == ""


def test_markdown_keeps_a_cell_that_is_one_code_in_one_line() -> None:
    html = markdown.para_html(
        "| Ato | Relatório |\n|---|---|\n| Um ato | [al-1976-12-12](al-1976-12-12.md) |\n"
    )
    assert "<td>Um ato</td>" in html
    assert '<td class="inteiro"><a ' in html


def test_markdown_gives_headings_the_anchors_links_expect() -> None:
    titulos: list[markdown.Titulo] = []
    html = markdown.para_html(
        "# Título\n\n## Avisos & `erros`: *já*\n\n## Avisos & `erros`: *já*\n\n> ## Dentro\n\n### !",
        titulos=titulos,
    )
    assert titulos == [
        (1, "título", "Título"),
        (2, "avisos--erros-já", "Avisos & erros: já"),
        (2, "avisos--erros-já-1", "Avisos & erros: já"),
        (3, "seccao", "!"),
    ]
    assert '<h2 id="avisos--erros-já">Avisos &amp; <code>erros</code>: <em>já</em></h2>' in html
    assert "<h2>Dentro</h2>" in html


# --- Data ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mensagem", "texto"),
    [
        (None, None),
        ("Resultados Apurados", None),
        ("Falta apurar 1 freguesia", "Falta apurar 1 freguesia"),
        ("nota (1)", "Erro na ata."),
        ("nota (1); nota II Beja (2)", "Erro na ata. Dois mandatos a mais."),
        ("nota (1); nota (3)", "Erro na ata."),
        ("nota (9)", "nota (9)"),  # a mark without a text is shown as it is
    ],
)
def test_the_marks_of_a_row_become_the_notes_of_its_source(
    mensagem: str | None, texto: str | None
) -> None:
    notas = {"(1)": "Erro na ata.", "(3)": "Erro na ata.", "II Beja (2)": "Dois mandatos a mais"}
    assert dados._mensagem(mensagem, notas) == texto


def test_documents_cut_an_act_by_the_territory_below_each_root(projeto: tuple[Path, Path]) -> None:
    data, _ = projeto
    assert dados.atos_construidos(data) == [AL, ACORES, AR]
    ato = dados.ler_ato(AR, data)
    assert ato.orgaos == ("AR",)
    assert [row["territorio_id"] for row in ato.raizes("AR")] == ["TOTAL", "PT", "EST"]
    assert ato.unidade("PT") is None
    assert ato.unidade("110601") == "110000"
    assert ato.unidade("SG-E800000") == "SG-E800000"
    assert ato.unidade("unknown") is None
    docs = dados.documentos(ato)
    assert sorted(docs) == ["AR/110000", "AR/SG-E800000", "AR/topo"]
    top = docs["AR/topo"]
    assert top["unidades"] == ["110000", "SG-E800000"]
    levels = top["niveis"]
    assert isinstance(levels, list) and levels[:3] == ["total", "pais", "estrangeiro"]
    assert {"distrito", "concelho", "freguesia"} <= set(levels) and levels[-1] == "freguesia"
    assert [row[0] for row in top["linhas"]] == ["EST", "PT", "TOTAL", "110000", "SG-E800000"]  # type: ignore[index, union-attr]
    # Each root has the levels under it; a total, those of the act.
    por_nivel = {"continente": 1, "distrito": 1, "concelho": 1, "freguesia": 1}
    portugal = {"distrito": 1, "concelho": 1, "freguesia": 1}
    assert top["niveis_de"] == {"EST": {"continente": 1}, "PT": portugal, "TOTAL": por_nivel}
    unit = docs["AR/110000"]
    assert unit["opcoes"] == [
        ["A", None],
        ["B&B", "Partido <B>"],
        ["<script>alert(1)</script>", None],
    ]
    assert unit["fontes"] == [f"{AR}/cne", f"{AR}/sgmai"]
    assert unit["linhas"][0] == [  # type: ignore[index]
        "110000", "Lisboa", "distrito", "PT", 200, 100, 1, None, 3, 0, None,
        [[0, 60, 2], [1, 30, 1], [2, 5, None]],
    ]  # fmt: skip
    assert unit["linhas"][2][9:11] == [1, "Falta apurar <1> freguesia"]  # type: ignore[index]
    assert dados.cobertura(ato)[0] == ("AR", "concelho", f"{AR}/sgmai", 1)

    # An act with no row for the country: its top is the region.
    acores = dados.ler_ato(ACORES, data)
    assert [row["territorio_id"] for row in acores.raizes("ALRAA")] == ["PT-20"]
    assert sorted(dados.documentos(acores)) == ["ALRAA/PT-20", "ALRAA/topo"]

    with pytest.raises(dados.SitioError, match="not built"):
        dados.ler_ato("pe-2024-06-09", data)


def test_a_territory_is_under_the_nearest_one_above_it_with_a_row(tmp_path: Path) -> None:
    ato_id = "alram-2025-03-23"
    lugares = [
        _lugar("PT", "pais", "Portugal", None),
        _lugar("PT-30", "regiao", "Madeira", "PT"),
        _lugar("310000", "ilha", "Ilha da Madeira", "PT-30"),
        _lugar("310300", "concelho", "Funchal", "310000"),
    ]
    fonte = f"{ato_id}/sgmai"
    linhas = [("ALRAM", tid, fonte, 50, [("A", 5, None)]) for tid in ("PT-30", "310300")]
    _ato(
        tmp_path,
        ato_id,
        "ALRAM",
        date(2025, 3, 23),
        lugares,
        linhas,  # type: ignore[arg-type]
        [_fonte(fonte, "SGMAI", "provisorio")],
    )
    docs = dados.documentos(dados.ler_ato(ato_id, tmp_path))
    # The island has no row: the concelho is read under the region, which keeps its own parent.
    parents = {row[0]: row[3] for row in docs["ALRAM/PT-30"]["linhas"]}  # type: ignore[index, union-attr]
    assert parents == {"PT-30": "PT", "310300": "PT-30"}
    assert docs["ALRAM/topo"]["niveis_de"] == {"PT-30": {"concelho": 1}}


def _identidades(data: Path) -> None:
    """Write the derived tables for the acts of the project: "A" is a group in Lisboa."""
    known = {"A": "partido:A", "B&B": "coligacao:A+C"}
    linhas = [
        {
            "ato_id": ato_id,
            "concelho_id": None,
            "sigla": sigla,
            "tipo": known[sigla].partition(":")[0] if sigla in known else None,
            "base": None,
            "identidade_id": known.get(sigla),
            "sigla_normalizada": {"A": "A.", "B&B": "A + C"}.get(sigla),
        }
        for ato_id in dados.atos_construidos(data)
        for sigla in ("A", "B&B", "<script>alert(1)</script>")
    ]
    grupo = {"tipo": "grupo", "identidade_id": f"grupo:{AL}:110600:A", "sigla_normalizada": "A"}
    linhas.append(linhas[0] | {"ato_id": AL, "concelho_id": "110600"} | grupo)
    _escrever(
        data / "processed" / siglas.PASTA,
        siglas.SCHEMAS,
        lista_identidade=linhas,
        partido=[{"partido_id": "partido:A", "nome": "Partido A", "sucede_a": "partido:Z"}],
        coligacao_partido=[
            {"identidade_id": "coligacao:A+C", "partido_id": f"partido:{sigla}"} for sigla in "AC"
        ],
    )


def test_lists_are_tied_by_the_identity_and_keep_the_sigla_of_the_source(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, docs = projeto
    _identidades(data)
    out = tmp_path / "site"
    sitio.construir(data, docs, out, com_pessoas=False)
    unit = json.loads((out / "dados" / "atos" / AR / "AR" / "110000.json").read_text())
    assert unit["opcoes"] == [
        ["A", None, "partido:A", "A."],
        ["B&B", "Partido <B>", "coligacao:A+C", "A + C"],
        ["<script>alert(1)</script>", None],  # nothing says what it is
        # and in a concelho it is a list of that concelho alone
        [
            "<script>alert(1)</script>",
            None,
            f"sigla:{AR}:110600:<script>alert(1)</script>:",
            "<script>alert(1)</script>",
        ],
    ]
    lisboa = json.loads((out / "dados" / "historico" / "110600.json").read_text())
    ano = AL[3:7]
    grupo = [f"grupo:{AL}:110600:A", f"A ({ano})"]
    assert grupo in lisboa["listas"] and ["partido:A", "A."] in lisboa["listas"]
    votos = {row[0]: row[9][0] for row in lisboa["atos"]}
    assert votos[AL][0] == votos[AR][0] == "A"
    assert lisboa["listas"][votos[AL][3]] == grupo
    assert lisboa["listas"][votos[AR][3]] == ["partido:A", "A."]
    found = json.loads((out / "dados" / "partidos.json").read_text())
    por_id = {lista["id"]: lista for lista in found["listas"]}
    assert por_id["partido:A"] == {
        "id": "partido:A",
        "nome": "A.",
        "tipo": "partido",
        "denominacao": "Partido A",
        "sucede": "partido:Z",
    }
    assert por_id["coligacao:A+C"]["partidos"] == ["A", "C"]
    assert all(0 <= row[6] < len(found["listas"]) for row in found["linhas"])


def test_tables_older_than_an_act_stop_the_site(projeto: tuple[Path, Path], tmp_path: Path) -> None:
    data, docs = projeto
    _identidades(data)
    folder = data / "processed" / siglas.PASTA
    empty = pa.Table.from_pylist([], schema=siglas.SCHEMAS["lista_identidade"])
    pq.write_table(empty, folder / "lista_identidade.parquet")
    with pytest.raises(dados.SitioError, match="run `eleicoes-pt siglas`"):
        sitio.construir(data, docs, tmp_path / "site", com_pessoas=False)
    (folder / "partido.parquet").unlink()
    with pytest.raises(dados.SitioError, match="partido is missing"):
        sitio.construir(data, docs, tmp_path / "site", com_pessoas=False)


def test_the_acts_are_gathered_into_histories_an_index_and_parties(
    projeto: tuple[Path, Path],
) -> None:
    data, _ = projeto
    acumulado = dados.Acumulado()
    for ato_id in dados.atos_construidos(data):
        acumulado.juntar(dados.ler_ato(ato_id, data))
    assert sorted(acumulado.historico) == [
        "110000",
        "110600",
        "490000",
        "EST",
        "PT",
        "PT-20",
        "TOTAL",
    ]
    lisboa = acumulado.historico["110600"]
    assert (lisboa["nome"], lisboa["nivel"]) == ("Lisboa", "concelho")
    assert [row[:2] for row in lisboa["atos"]] == [[AL, "CM"], [AL, "AF"], [AR, "AR"]]  # type: ignore[union-attr]
    assert lisboa["atos"][2][7:] == [  # type: ignore[index]
        "provisorio", f"{AR}/sgmai", [["A", 60, 2], ["B&B", 30, 1], ["<script>alert(1)</script>", 5, None]],
    ]  # fmt: skip
    assert acumulado.territorios["110601"] == [
        "110601",
        "Ajuda & Belém",
        "freguesia",
        "Lisboa",
        AR,
        "110000",
        None,  # below the concelho there is no history without the lineages of the INE
    ]
    assert acumulado.territorios["PT"][3:] == [None, AR, None, "PT"]
    assert [AR, "AR", "A", 60, 2, 300, 0] in acumulado.partidos  # with the voters of the row
    assert [AL, "CM", "B&B", 30, 1, 100, 1] in acumulado.partidos


ANTIGO = "ar-2011-06-05"
D11, D21 = date(2011, 12, 31), date(2021, 12, 31)


def _ligacao(de: str, para: str, relacao: str, nome: str = "x") -> correspondencia.Ligacao:
    year = 2013 if relacao == correspondencia.AGREGADO else None
    return correspondencia.Ligacao(
        D11, de, nome, D21, para, "Ajuda & Belém", "freguesia", relacao, False, year, "f", "f!1"
    )


def _com_ato_antigo(data: Path) -> list[correspondencia.Ligacao]:
    """Add an act of the list of 2011, where Ajuda & Belém has another code and a neighbour."""
    antiga = _lugar("110697", "freguesia", "Só de 1991", "110600")
    antiga["fonte_local"] = "ine/listas.xlsx#Compara!9 (1991-12-31)"
    _ato(
        data,
        ANTIGO,
        "AR",
        date(2011, 6, 5),
        [
            _lugar("PT", "pais", "Portugal", None),
            _lugar("110000", "distrito", "Lisboa", "PT"),
            _lugar("110600", "concelho", "Lisboa", "110000"),
            _lugar("110699", "freguesia", "Ajuda", "110600"),
            _lugar("110698", "freguesia", "Belém", "110600"),
            antiga,
            _lugar("SG110650", "freguesia", "Só da fonte", "110600") | {"sistema": "SGMAI"},
        ],
        [
            ("AR", tid, f"{ANTIGO}/sgmai", 100, [("A", 60, 2)])
            for tid in ("PT", "110000", "110600", "110699", "110698", "110697", "SG110650")
        ],
        [_fonte(f"{ANTIGO}/sgmai", "SGMAI", "provisorio")],
    )
    return [
        _ligacao("110699", "110601", correspondencia.RECODIFICADO),
        _ligacao("110698", "110601", correspondencia.AGREGADO, "Belém"),
        _ligacao("110600", "110600", correspondencia.IGUAL),
    ]


def test_a_history_follows_the_lineage_of_a_territory_through_its_codes(
    projeto: tuple[Path, Path],
) -> None:
    data, _ = projeto
    acumulado = dados.Acumulado(correspondencia.linhagens(_com_ato_antigo(data)))
    for ato_id in dados.atos_construidos(data):
        acumulado.juntar(dados.ler_ato(ato_id, data))
    acumulado.fechar()
    ajuda = acumulado.historico["110601"]
    assert [row[0] for row in ajuda["atos"]] == [ANTIGO, AL, AL, AR]  # type: ignore[union-attr]
    # the row of the act that has it under another code says where to read it there
    assert ajuda["atos"][0][10:] == ["110699", "110000"]  # type: ignore[index]
    assert len(ajuda["atos"][3]) == 10  # type: ignore[index, arg-type]
    assert (ajuda["id"], ajuda["unidade"], ajuda["nome"]) == ("110601", "110000", "Ajuda & Belém")
    assert ajuda["codigos"] == [["110699", 2011, 2011], ["110601", 2021, 2021]]
    assert ajuda["ligacoes"] == [[2013, "agregado_em", "para", "110698", "Belém", False]]
    belem = acumulado.historico["110698"]
    assert belem["ligacoes"] == [[2013, "agregado_em", "de", "110601", "Ajuda & Belém", False]]
    assert "codigos" not in belem and [row[0] for row in belem["atos"]] == [ANTIGO]  # type: ignore[union-attr]
    # a territory of a list no document ties to another: its own key, with the year of its list
    assert acumulado.historico["110697-1991"]["id"] == "110697"
    # a territory only a source has: no history below the concelho
    assert "SG110650" not in acumulado.historico
    assert acumulado.territorios["SG110650"][6] is None
    assert acumulado.territorios["110601"][0::6] == ["110601", "110601"]
    assert "110699" not in acumulado.territorios  # one entry per lineage
    assert acumulado.guia() == {
        "freguesias": True,
        "chaves": {"2011-12-31": {"110697": "110697-1991", "110699": "110601"}},
        "sem": {"2011-12-31": ["SG110650"], "2021-12-31": ["SG-E800000"]},
    }
    assert dados.Acumulado().guia() == {"freguesias": False, "chaves": {}, "sem": {}}


def test_the_site_shows_the_histories_by_lineage_and_names_the_documents(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, docs = projeto
    out = tmp_path / "site"
    sitio.construir(data, docs, out)
    assert json.loads((out / "dados" / "linhagens.json").read_text())["freguesias"] is False
    assert "Territórios entre atos" not in (out / "fontes.html").read_text(encoding="utf-8")
    assert "o ato mais recente em que existem.</p>" in (out / "territorios.html").read_text()

    path = data / "processed" / correspondencia.PASTA / f"{correspondencia.TABELA}.parquet"
    path.parent.mkdir(parents=True)
    pq.write_table(correspondencia.tabela(_com_ato_antigo(data)), path)
    entries = {
        item.path: manifest.Entry(item.path, item.url, "2026-12-25", 1, "0" * 64, "INE")
        for item in catalogue.files_for("territorio")
    }
    manifest.save(data / "manifest.yaml", entries)
    counts = sitio.construir(data, docs, out)
    assert counts["historicos"] == 7 + 3  # three freguesias more, each with its lineage
    guide = json.loads((out / "dados" / "linhagens.json").read_text(encoding="utf-8"))
    assert guide["chaves"]["2011-12-31"]["110699"] == "110601"
    history = json.loads((out / "dados" / "historico" / "110601.json").read_text())
    assert history["codigos"][0] == ["110699", 2011, 2011] and "_lugares" not in history
    summary = json.loads((out / "dados" / "atos.json").read_text(encoding="utf-8"))
    assert summary["atos"][ANTIGO][7] == "2011-12-31" and summary["atos"][AR][7] == "2021-12-31"
    sources = (out / "fontes.html").read_text(encoding="utf-8")
    assert '<h2 id="territorios">Territórios entre atos</h2>' in sources
    assert sources.count("https://smi.ine.pt/Versao/Download/") == 5
    assert "Correspondência das freguesias na reorganização de 2013" in sources
    assert "seguindo-o pelos códigos" in (out / "territorios.html").read_text(encoding="utf-8")

    # the table without its documents in the manifest: a clean error, the site left as it was
    manifest.save(data / "manifest.yaml", {})
    with pytest.raises(sitio.SitioError, match="territories across lists: .* not in the manifest"):
        sitio.construir(data, docs, out)
    assert (out / "dados" / "linhagens.json").is_file()


# --- The whole site -----------------------------------------------------------


def test_the_site_is_written_with_sources_next_to_every_result(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, docs = projeto
    out = tmp_path / "site"
    counts = sitio.construir(data, docs, out)
    assert counts == {
        "atos": 3,
        "documentos": 3 + 4 + 2,
        "resultados": 7 + 8 + 2,
        "historicos": 7,
        "pessoas": 2,
        "limites": 0,
        "paginas": 3 + 5 + 8,
    }
    pages = sorted(out.rglob("*.html"))
    assert len(pages) == counts["paginas"]
    for path in pages:
        page = _ler(path)
        root = "../" * (len(path.relative_to(out).parts) - 1)
        tags = dict(page.atributos)
        assert tags["html"] == {"lang": "pt-PT"}
        assert (
            "meta",
            {"http-equiv": "Content-Security-Policy", "content": paginas.CSP},
        ) in page.atributos
        assert tags["body"] == {"data-raiz": root}
        icon = {"rel": "icon", "type": "image/svg+xml", "href": f"{root}assets/icone.svg"}
        assert ("link", icon) in page.atributos
        for tag, attrs in page.atributos:
            assert not [name for name in attrs if name.startswith("on") or name == "style"], path
            if tag == "script":
                assert attrs in (
                    {"src": f"{root}assets/tema.js"},
                    {"type": "module", "src": f"{root}assets/app.js"},
                )
            assert tag not in {"style", "iframe", "object", "embed", "base"}
            if attrs.get("class") == "rolar":
                # a table wider than the screen scrolls with the keyboard too, and has a name
                assert attrs.get("tabindex") == "0" and attrs.get("role") == "group", path
                assert attrs.get("aria-label"), path
            for name in ("href", "src", "action"):
                target = attrs.get(name)
                if target is None or target.startswith(("https://", "#")):
                    continue
                assert not re.match(r"[a-z]+:|//", target), f"{path.name}: {target}"
                assert (path.parent / re.split("[?#]", target)[0]).is_file(), (
                    f"{path.name}: {target}"
                )

    act = (out / "atos" / f"{AR}.html").read_text(encoding="utf-8")
    assert act.count('<section class="resumo">') == 3  # total, country, abroad
    assert act.count('<p class="fonte">Fonte: <a href="#fontes">') == 3
    assert "CNE — Resultados &lt;CNE&gt;, apuramento definitivo" in act
    assert (
        'Resultados &lt;Comunidade&gt; <strong class="selo">fonte não oficial</strong></th>'
        "<td>Comunidade</td>" in act
    )
    assert 'href="https://example.org/cne?a=1&amp;b=2" rel="noopener noreferrer"' in act
    assert "<strong>nota &lt;x&gt;</strong>: Texto &amp; nota" in act and "(2 ficheiros)" in act
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in act and "<script>alert" not in act
    assert 'id="f-cne" data-fonte="CNE — Resultados &lt;CNE&gt;, apuramento definitivo"' in act
    # under a heading of the page, the consultation titles itself one level below it
    assert (
        '<div id="consulta" class="consulta" data-ato="ar-2024-03-10" data-nivel="3"><noscript>'
        in act
    )
    assert "Relatório de qualidade" not in act
    local = (out / "atos" / f"{AL}.html").read_text(encoding="utf-8")
    assert (
        'href="../qualidade/al-2021-09-26.html"' in local
        and "<strong>3</strong> candidaturas com nome" in local
    )
    assert '<a href="consulta.html">Explorar resultados</a> escolhe-se' in (
        out / "sobre.html"
    ).read_text(encoding="utf-8")
    consult = (out / "consulta.html").read_text(encoding="utf-8")
    assert '<div id="consulta" class="consulta"><noscript>' in consult
    assert 'href="consulta.html" aria-current="page">Explorar resultados</a>' in consult
    # the widest result is open; the others of the same organ wait behind their names
    assert act.count('<details class="mais"><summary>') == 3
    assert "<summary>Portugal</summary>" in act and "<summary>Estrangeiro</summary>" in act
    assert '<rect class="barra-valor" width="50.00%"' in act

    sources = (out / "fontes.html").read_text(encoding="utf-8")
    assert sources.count("<tr><td>") == 5 and 'class="selo">não oficial' in sources
    first = (out / "index.html").read_text(encoding="utf-8")
    assert '<a href="atos/ar-2024-03-10.html">10 de março de 2024</a>' in first
    assert '<a href="atos/ar-2024-03-10.html">Legislativas de 2024</a>' in first
    assert '<a href="atos.html?tipo=AR">Assembleia da República</a>' in first
    assert "3 atos eleitorais e 17 resultados" in first
    assert '<a class="botao so-largo" href="consulta.html">' in first
    every = (out / "atos.html").read_text(encoding="utf-8")
    assert re.findall(r'data-tipo="(\w+)"><a href="atos/([\w-]+)\.html"', every) == [
        ("AR", AR),
        ("ALRAA", ACORES),
        ("AL", AL),
    ]
    assert re.findall(r"<h2>(\d+)</h2>", every) == ["2024", "2021"]
    assert '<strong>Legislativas</strong> <span class="menor">10 de março</span>' in every
    cover = (out / "cobertura.html").read_text(encoding="utf-8")
    assert 'href="privacidade.html"' in cover
    assert 'href="qualidade/al-2021-09-26.html#avisos"' in cover
    assert f'href="{paginas.REPOSITORIO}/blob/main/src/x.py"' in cover
    assert f'href="{paginas.REPOSITORIO}/blob/main/docs/adr/0001-stack.md"' in cover
    assert f'<a href="{paginas.REPOSITORIO}" rel="noopener noreferrer">fora</a>' in cover
    assert 'href="../qualidade/al-2021-09-26.html"' in (out / "qualidade" / "index.html").read_text(
        encoding="utf-8"
    )

    summary = json.loads((out / "dados" / "atos.json").read_text(encoding="utf-8"))
    assert summary["orgaos"]["AR"] == "Assembleia da República"
    assert summary["tipos"][0] == ["AR", "Assembleia da República"]
    assert summary["atos"][AR][1:4] == ["2024-03-10", "AR", ["AR"]]
    # the levels at which each organ has names, for the page of lists
    assert summary["atos"][AR][5] == {}
    # no boundaries were built: no act has a map, and nothing about maps is written
    assert all(act[6] == [] for act in summary["atos"].values())
    assert not (out / "dados" / "geo").exists() and not list(out.rglob("mapa.json"))
    assert "Limites dos mapas" not in (out / "fontes.html").read_text(encoding="utf-8")
    assert summary["atos"][AL][5] == {"AF": ["concelho"], "CM": ["concelho"]}
    assert summary["atos"][AR][4][f"{AR}/comunidade"] == [
        "Comunidade — Resultados <Comunidade>",
        False,
    ]
    for path in (out / "dados").rglob("*.json"):
        json.loads(path.read_text(encoding="utf-8"))
    assert (out / "dados" / "atos" / AR / "AR" / "110000.json").is_file()
    assert (out / "dados" / "historico" / "PT-20.json").is_file()
    assert (out / ".nojekyll").is_file()
    # The page of candidates is left to crawlers, which then read its noindex.
    assert (out / "robots.txt").read_text() == "User-agent: *\nDisallow: /dados/pessoas/\n"


def test_the_same_data_gives_the_same_site_and_only_its_own_folder_is_cleared(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, docs = projeto
    out = tmp_path / "site"
    sitio.construir(data, docs, out)
    before = {path.relative_to(out): path.read_bytes() for path in out.rglob("*") if path.is_file()}
    (out / "stale.html").write_text("old")
    sitio.construir(data, docs, out)
    after = {path.relative_to(out): path.read_bytes() for path in out.rglob("*") if path.is_file()}
    assert after == before

    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "keep.txt").write_text("mine")
    with pytest.raises(sitio.SitioError, match="refusing to clear"):
        sitio.construir(data, docs, foreign)
    assert (foreign / "keep.txt").read_text() == "mine"
    with pytest.raises(sitio.SitioError, match="not a folder"):
        sitio.construir(data, docs, foreign / "keep.txt")
    (docs / "privacy.md").unlink()
    with pytest.raises(sitio.SitioError, match=r"docs/privacy\.md: missing"):
        sitio.construir(data, docs, tmp_path / "other")
    with pytest.raises(sitio.SitioError, match="no act is built"):
        sitio.construir(tmp_path / "empty", docs, tmp_path / "none")


# --- People -------------------------------------------------------------------


def test_people_files_hold_only_the_published_fields(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, docs = projeto
    out = tmp_path / "site"
    sitio.construir(data, docs, out)
    folder = out / "dados" / "pessoas"
    assert json.loads((folder / "indice.json").read_text()) == ["0", "ar"]
    person = "p-" + "ab" * 8
    assert json.loads((folder / "indice-ar.json").read_text()) == [
        [person, "Pessoa Fictícia Árvore", 2, 2021, "AL", True]
    ]
    assert json.loads((folder / "indice-0.json").read_text()) == [
        ["p-" + "cd" * 8, "Outra Pessoa 9", 1, 2021, "AL", None]  # the source does not say
    ]
    rows = json.loads((folder / "ab.json").read_text())[person]
    assert rows == [
        [
            AL,
            "AF",
            "Lisboa",
            "A",
            2,
            False,
            None,
            f"{AL}/sgmai",
            "PESSOA FICTICIA ARVORE",
            "mesmo-ato-e-lista",
            None,
            "Pessoa Ficticia Arvore",  # the name shown, where it is not the one printed
        ],
        [
            AL,
            "CM",
            "Lisboa",
            "A",
            1,
            True,
            True,
            f"{AL}/sgmai",
            "Pessoa Fictícia Árvore",
            "mesmo-ato-e-lista",
        ],
    ]
    # The lists of an act are cut as its results are, with the source of every name.
    lists = folder / "listas" / AL
    assert json.loads((lists / "CM" / "110000.json").read_text()) == {
        "ato": AL,
        "orgao": "CM",
        "fontes": [f"{AL}/sgmai"],
        "territorios": {
            "110600": [
                ["A", True, 1, True, 0, person, "Pessoa Fictícia Árvore"],
                ["A", False, 3, None, 0, "p-" + "cd" * 8, "Outra Pessoa 9"],
            ]
        },
    }
    assert json.loads((lists / "CM" / "indice.json").read_text()) == [
        ["110600", "Lisboa", "concelho", "Lisboa", "110000", 1, 2, 1, None]
    ]
    assert sorted(path.name for path in (lists / "AF").iterdir()) == ["110000.json", "indice.json"]
    assert not (folder / "listas" / AR).exists()

    for name in ("pessoas.html", "listas.html"):
        page = _ler(out / name)
        assert ("meta", {"name": "robots", "content": "noindex, nofollow"}) in page.atributos
    assert ("div", {"id": "consulta", "class": "consulta", "data-nomes": "sim"}) in page.atributos
    assert f'href="../listas.html?ato={AL}"' in (out / "atos" / f"{AL}.html").read_text(
        encoding="utf-8"
    )
    page = _ler(out / "pessoas.html")
    # The search of names only works with the script: a typed name never goes to the address.
    form = [
        attrs
        for tag, attrs in page.atributos
        if tag in {"input", "button"} and attrs.get("type") != "button"  # those send nothing
    ]
    assert all("disabled" in attrs for attrs in form) and len(form) == 2
    assert ("meta", {"name": "robots", "content": "noindex, nofollow"}) not in _ler(
        out / "index.html"
    ).atributos
    # No name of a candidate is on a page: names are only in the files the search reads.
    for path in out.rglob("*.html"):
        assert "Fictícia" not in path.read_text(encoding="utf-8")

    # A source that names no elected person does not make anyone "not elected".
    assert sitio_pessoas.eleito_em_algum([None, True, False]) is True
    assert sitio_pessoas.eleito_em_algum([False, False]) is False
    assert sitio_pessoas.eleito_em_algum([False, None]) is None
    assert sitio_pessoas.eleito_em_algum([None]) is None

    assert [sitio_pessoas.chave(name) for name in ("Ana Ávila", "José", "X Y Z", "", "A 1o")] == [
        "av", "jo", "0", "0", "0",
    ]  # fmt: skip


def test_lists_follow_the_tree_of_the_act_and_fail_on_an_unknown_territory(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, _ = projeto
    ato = dados.ler_ato(AL, data)

    def nomes(tid: str) -> sitio_pessoas.Nomes:
        row = sitio_pessoas.Candidatura(
            "c9", AL, "CM", tid, "x", "B", 1, None, True, f"{AL}/cne", "N F", "N F"
        )
        return sitio_pessoas.Nomes(por_ato={AL: [row]})

    # A name at a root is in the top document, and a candidacy tied to nobody has no person.
    assert sitio_pessoas.escrever_listas(ato, nomes("PT"), tmp_path) == {"CM": ["pais"]}
    top = json.loads((tmp_path / AL / "CM" / "topo.json").read_text())
    assert top["territorios"] == {"PT": [["B", None, 1, True, 0, None, "N F"]]}
    assert json.loads((tmp_path / AL / "CM" / "indice.json").read_text()) == [
        ["PT", "Portugal", "pais", None, "topo", 1, 1, 1, None]
    ]
    assert "derivados" not in top
    assert sitio_pessoas.escrever_listas(ato, sitio_pessoas.Nomes(), tmp_path) == {}

    # An office the project derives is said beside the rows, by the place of its row.
    derived = nomes("PT")
    derived.por_ato[AL].insert(
        0,
        sitio_pessoas.Candidatura(
            "c10", AL, "CM", "PT", "x", "B", 2, None, True, f"{AL}/cne", "O N", "O N"
        ),
    )
    derived.cargos["c9"] = "presidente-da-camara"
    sitio_pessoas.escrever_listas(ato, derived, tmp_path)
    top = json.loads((tmp_path / AL / "CM" / "topo.json").read_text())
    assert [row[2] for row in top["territorios"]["PT"]] == [1, 2]
    assert top["derivados"] == {"PT": [[0, "presidente-da-camara"]]}

    # A name typed from an image is said to be so, with its page, beside the others.
    typed = [
        sitio_pessoas.Candidatura(
            f"t{n}", AL, "CM", "PT", "x", "B", n, None, True, "f", "N", "N", transcrita=mark
        )
        for n, mark in ((2, [3, True]), (1, [2, False]))
    ]
    sitio_pessoas.escrever_listas(ato, sitio_pessoas.Nomes(por_ato={AL: typed}), tmp_path)
    top = json.loads((tmp_path / AL / "CM" / "topo.json").read_text())
    assert top["transcritas"] == {"PT": [[2, False], [3, True]]}

    # A list the source does not name stays without a name, and where no source says who was
    # elected the index has no count of elected.
    rows = [
        sitio_pessoas.Candidatura(
            "c7", AL, "AF", "110601", "x", None, 2, None, None, "f", "N B", "N B"
        ),
        sitio_pessoas.Candidatura(
            "c8", AL, "AF", "110601", "x", "A", 1, None, None, "f", "N A", "N A"
        ),
    ]
    sitio_pessoas.escrever_listas(ato, sitio_pessoas.Nomes(por_ato={AL: rows}), tmp_path)
    unit = json.loads((tmp_path / AL / "AF" / "110000.json").read_text())
    assert unit["territorios"]["110601"] == [
        [None, None, 2, None, 0, None, "N B"],
        ["A", None, 1, None, 0, None, "N A"],
    ]
    assert json.loads((tmp_path / AL / "AF" / "indice.json").read_text()) == [
        ["110601", "Ajuda & Belém", "freguesia", "Lisboa", "110000", 2, 2, None, None]
    ]

    with pytest.raises(sitio.SitioError, match="unknown territories") as error:
        sitio_pessoas.escrever_listas(ato, nomes("999999"), tmp_path)
    assert "Fictício" not in str(error.value)


def test_the_site_can_be_built_without_any_name(projeto: tuple[Path, Path], tmp_path: Path) -> None:
    data, docs = projeto
    out = tmp_path / "site"
    assert sitio.construir(data, docs, out, com_pessoas=False)["pessoas"] == 0
    assert not (out / "dados" / "pessoas").exists()
    for name in ("pessoas.html", "listas.html"):
        assert "construída sem as listas" in (out / name).read_text(encoding="utf-8")
    # and no search box, whose script would ask for an index that was not written
    people = (out / "pessoas.html").read_text(encoding="utf-8")
    assert 'id="pessoas"' not in people and "<form" not in people
    assert 'content="noindex, nofollow"' in people
    # a site without names neither starts the view of lists nor points to it
    assert 'id="consulta"' not in (out / "listas.html").read_text(encoding="utf-8")
    assert "listas.html" not in (out / "atos" / f"{AL}.html").read_text(encoding="utf-8")
    summary = json.loads((out / "dados" / "atos.json").read_text(encoding="utf-8"))
    assert all(act[5] == {} for act in summary["atos"].values())
    for path in out.rglob("*"):
        if path.is_file():
            assert b"Fict" not in path.read_bytes(), path

    for name in pessoas.SCHEMAS:  # the same when the acts were never linked
        (data / "processed" / pessoas.PASTA / f"{name}.parquet").unlink()
    assert sitio.construir(data, docs, out)["pessoas"] == 0


# --- Command line and assets --------------------------------------------------


def test_the_command_writes_the_site_and_logs_no_name(
    projeto: tuple[Path, Path], tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    data, docs = projeto
    out = tmp_path / "out"
    with caplog.at_level("INFO"):
        assert cli.main(["--data", str(data), "site", "--docs", str(docs), "--out", str(out)]) == 0
    assert (out / "index.html").is_file() and (out / "dados" / "pessoas" / "indice.json").is_file()
    assert "Fict" not in caplog.text and "site written to" in caplog.text
    assert (
        cli.main(
            ["--data", str(data), "site", "--docs", str(docs), "--out", str(out), "--sem-pessoas"]
        )
        == 0
    )
    assert not (out / "dados" / "pessoas").exists()
    assert (
        cli.main(["--data", str(tmp_path / "none"), "site", "--docs", str(docs), "--out", str(out)])
        == 1
    )


def test_the_script_and_the_style_sheet_stay_self_contained(
    tmp_path: Path, projeto: tuple[Path, Path]
) -> None:
    data, docs = projeto
    out = tmp_path / "site"
    sitio.construir(data, docs, out)
    scripts = sorted((out / "assets").glob("*.js"))
    assert {path.name for path in scripts} >= {"app.js", "base.js", "consulta.js", "logica.js"}
    for path in scripts:
        # The name of the SVG vocabulary is an identifier, not an address that is fetched.
        script = path.read_text(encoding="utf-8").replace('"http://www.w3.org/2000/svg"', "")
        for banned in (
            "innerHTML",
            "outerHTML",
            "insertAdjacentHTML",
            "document.write",
            "eval(",
            "Function(",
            'setAttribute("style"',
            "cssText",
            "http://",
            "https://",
            "sessionStorage",
            "document.cookie",
            "import(",
            "srcdoc",
            "createContextualFragment",
            "DOMParser",
            "style:",
            "console.",
            "from '",
        ):
            assert banned not in script, f"{path.name}: {banned}"
        # only the theme is kept in the browser, and only its own script does it
        assert ("localStorage" in script) == (path.name == "tema.js"), path.name
        for imported in re.findall(r'from "([^"]+)"', script):
            assert (path.parent / imported).is_file(), f"{path.name}: {imported}"
    # a heading of a document with the name of a page's box is never taken for the box
    assert "querySelector(`div#${id}`)" in (out / "assets" / "app.js").read_text(encoding="utf-8")
    # the search of every page never reads the names of candidates nor writes to the address
    search = (out / "assets" / "pesquisa.js").read_text(encoding="utf-8")
    assert "pessoas/" not in search and "escreverProcura" not in search
    assert "history." not in search and "location" not in search
    sheet = (out / "assets" / "estilo.css").read_text(encoding="utf-8")
    assert "url(" not in sheet and "@import" not in sheet
    # every table goes through what keeps its headings in view: those written here and those drawn
    assert 'querySelectorAll(".rolar").forEach(fixarCabecalho)' in (
        out / "assets" / "app.js"
    ).read_text(encoding="utf-8")
    assert "fixarCabecalho(caixa)" in (out / "assets" / "tabela.js").read_text(encoding="utf-8")
    assert "'unsafe-inline'" not in paginas.CSP and "default-src 'none'" in paginas.CSP


def test_a_failed_run_leaves_the_previous_site_and_nothing_else_is_cleared(
    projeto: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data, docs = projeto
    out = tmp_path / "site"
    sitio.construir(data, docs, out)
    before = {path.relative_to(out): path.read_bytes() for path in out.rglob("*") if path.is_file()}

    # A name on the suppression list that an act still has: the act was not rebuilt.
    (data / "overrides").mkdir()
    lista = data / "overrides" / "supressao.yaml"
    lista.write_text("nomes:\n  - nome: Outra Pessoa 9\n", encoding="utf-8")
    with pytest.raises(sitio.SitioError, match=r"rebuild \['al-2021-09-26'\]") as error:
        sitio.construir(data, docs, out)
    assert "Pessoa" not in str(error.value)
    after = {path.relative_to(out): path.read_bytes() for path in out.rglob("*") if path.is_file()}
    assert after == before and not (tmp_path / "site.novo").exists()
    assert sitio.construir(data, docs, out, com_pessoas=False)["pessoas"] == 0  # no name, no check
    lista.write_text("nomes: 3\n", encoding="utf-8")
    with pytest.raises(sitio.SitioError, match="expected the list nomes"):
        sitio.construir(data, docs, out)
    lista.unlink()

    # A checkout that holds a copy of the site is not ours to clear.
    (out / ".git").mkdir()
    with pytest.raises(sitio.SitioError, match="refusing to clear"):
        sitio.construir(data, docs, out)
    (out / ".git").rmdir()
    with pytest.raises(sitio.SitioError, match="refusing to clear"):
        sitio.construir(data, docs, tmp_path)
    monkeypatch.chdir(tmp_path / "docs")
    (tmp_path / "docs" / sitio.MARCA).write_text("")
    with pytest.raises(sitio.SitioError, match="holds"):
        sitio.construir(data, tmp_path / "elsewhere", tmp_path / "docs")
    (tmp_path / "docs" / sitio.MARCA).unlink()
    link = tmp_path / "link"
    link.symlink_to(out, target_is_directory=True)
    with pytest.raises(sitio.SitioError, match="not a folder"):
        sitio.construir(data, docs, link)
    stray = tmp_path / "site.novo"
    stray.mkdir()
    (stray / "keep.txt").write_text("mine")
    with pytest.raises(sitio.SitioError, match="remove it"):
        sitio.construir(data, docs, out)
    assert (stray / "keep.txt").read_text() == "mine"


def test_a_source_address_must_be_https(projeto: tuple[Path, Path], tmp_path: Path) -> None:
    data, docs = projeto
    path = data / "processed" / ACORES / "fonte.parquet"
    rows = pq.read_table(path).to_pylist()
    rows[0]["url"] = "javascript:alert(1)"
    pq.write_table(pa.Table.from_pylist(rows, schema=build.SCHEMAS["fonte"]), path)
    with pytest.raises(sitio.SitioError, match="not https"):
        sitio.construir(data, docs, tmp_path / "site")
    assert not (tmp_path / "site").exists() and not (tmp_path / "site.novo").exists()


def test_candidates_for_president_are_results_and_stay_without_the_lists(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, docs = projeto
    presidenciais = "pr-2021-01-24"
    _ato(
        data,
        presidenciais,
        "PR",
        date(2021, 1, 24),
        [_lugar("PT", "pais", "Portugal", None)],
        [("PR", "PT", f"{presidenciais}/sgmai", 100, [("Candidato Presidencial Um", 60, None)])],
        [_fonte(f"{presidenciais}/sgmai", "SGMAI", "provisorio")],
    )
    out = tmp_path / "site"
    sitio.construir(data, docs, out, com_pessoas=False)
    page = (out / "atos" / f"{presidenciais}.html").read_text(encoding="utf-8")
    assert '<th scope="col">Candidato</th>' in page and "Candidato Presidencial Um" in page
    assert f'<div id="consulta" class="consulta" data-ato="{presidenciais}" data-nivel="3">' in page
    # Not a party: the page of parties and lists leaves these acts out.
    assert "Presidencial" not in (out / "dados" / "partidos.json").read_text(encoding="utf-8")
    form = [
        attrs for tag, attrs in _ler(out / "pessoas.html").atributos if tag in {"input", "button"}
    ]
    assert len(form) == 3  # those of the header only: without the lists there is nothing to search
    open_form = [attrs for tag, attrs in _ler(out / "partidos.html").atributos if tag == "button"]
    assert open_form[-1] == {}  # the last one, after those of the header, sends the form


def test_a_candidate_for_president_is_shown_with_the_case_made_regular(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, docs = projeto
    ato_id = "pr-2021-01-24"
    votos: list[tuple[str, int, int | None]] = [
        ("PESSOA DE EXEMPLO", 60, None),
        ("Outra Pessoa", 40, None),
    ]
    _ato(
        data,
        ato_id,
        "PR",
        date(2021, 1, 24),
        [_lugar("PT", "pais", "Portugal", None)],
        [("PR", "PT", f"{ato_id}/sgmai", 100, votos)],
        [_fonte(f"{ato_id}/sgmai", "SGMAI", "provisorio")],
    )
    out = tmp_path / "site"
    sitio.construir(data, docs, out, com_pessoas=False)
    page = (out / "atos" / f"{ato_id}.html").read_text(encoding="utf-8")
    assert "Pessoa de Exemplo" in page and "PESSOA DE EXEMPLO" not in page
    document = json.loads((out / "dados" / "atos" / ato_id / "PR" / "topo.json").read_text())
    # The published name comes first, and there is no key: a candidate is not a list.
    assert document["opcoes"] == [
        ["PESSOA DE EXEMPLO", None, None, "Pessoa de Exemplo"],
        ["Outra Pessoa", None],
    ]


def test_names_are_shown_with_the_case_made_regular_beside_the_published_one(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, _ = projeto
    path = data / "processed" / AL / "candidatura.parquet"
    rows = [_candidatura("c1", AL, "CM", "PESSOA DE EXEMPLO", 1)]
    pq.write_table(pa.Table.from_pylist(rows, schema=build.SCHEMAS["candidatura"]), path)
    found = sitio_pessoas.ler(data)
    assert found is not None
    found.por_ato = {AL: found.por_ato[AL]}
    found.ligacoes = {"c1": ("p-0123456789abcdef", "sem-ligacao")}
    sitio_pessoas.escrever_listas(dados.ler_ato(AL, data), found, tmp_path / "listas")
    lists = json.loads((tmp_path / "listas" / AL / "CM" / "110000.json").read_text())
    assert lists["territorios"]["110600"][0][-1] == "Pessoa de Exemplo"
    sitio_pessoas.escrever_pessoas(found, tmp_path / "pessoas")
    (entry,) = json.loads((tmp_path / "pessoas" / "indice-ex.json").read_text())
    assert entry[1] == "Pessoa de Exemplo"
    (row,) = json.loads((tmp_path / "pessoas" / "01.json").read_text())["p-0123456789abcdef"]
    assert row[8:] == ["PESSOA DE EXEMPLO", "sem-ligacao", None, "Pessoa de Exemplo"]

    # An act built before the column stops the site.
    pq.write_table(pq.read_table(path).drop_columns(["nome_apresentado"]), path)
    with pytest.raises(sitio.SitioError, match="built before the names shown"):
        sitio_pessoas.ler(data)


# --- The full local data set (slow, never in CI) ------------------------------

REPO = Path(__file__).parent.parent


def _limites(data: Path, edicao: str, territorios: dict[str, list[object]]) -> None:
    """Lay out the boundaries of one edition as ``eleicoes-pt geo`` leaves them."""
    folder = data / "processed" / geografia.PASTA / edicao
    folder.mkdir(parents=True)
    shape = [0, 0, 10, 10]
    documents: dict[str, dict[str, list[object]]] = {}
    for code, (name, nivel) in territorios.items():
        doc = {"distrito": "base", "regiao": "base", "concelho": "concelho"}.get(
            str(nivel), f"freguesia-{code[:2]}"
        )
        documents.setdefault(doc, {})[code] = [name, shape, "M0,0l10,0 0,10z"]
    for doc, shapes in documents.items():
        (folder / f"{doc}.json").write_text(
            json.dumps({"edicao": edicao, "limites": shapes}), encoding="utf-8"
        )
    (folder / "indice.json").write_text(
        json.dumps({"edicao": edicao, "territorios": territorios}), encoding="utf-8"
    )


def test_an_act_gets_a_map_only_where_its_territories_are_those_of_an_edition(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, docs = projeto
    lisboa: dict[str, list[object]] = {
        "110000": ["Lisboa", "distrito"],
        "110600": ["Lisboa", "concelho"],
        "110601": ["Ajuda & Belém", "freguesia"],
    }
    _limites(data, "2024", lisboa)
    # a later edition gives the parish another name: the acts are not drawn with it
    _limites(data, "2025", {**lisboa, "110601": ["Ajuda", "freguesia"]})
    entries = {
        item.path: manifest.Entry(item.path, item.url, "2026-12-25", 1, "0" * 64, "DGT")
        for item in catalogue.files_for(catalogue.GEOGRAFIA)
    }
    manifest.save(data / "manifest.yaml", entries)
    out = tmp_path / "site"
    counts = sitio.construir(data, docs, out)
    summary = json.loads((out / "dados" / "atos.json").read_text(encoding="utf-8"))
    assert summary["atos"][AL][6] == ["base", "concelho", "freguesia"]
    guide = json.loads((out / "dados" / "atos" / AL / "mapa.json").read_text(encoding="utf-8"))
    assert guide == {
        "base": {"11": "2024"},
        "concelho": {"11": "2024"},
        "freguesia": {"11": "2024"},
    }
    # the shapes of the edition in use are copied, without its index; the other edition is not
    copied = sorted(
        path.relative_to(out / "dados" / "geo").as_posix()
        for path in (out / "dados" / "geo").rglob("*")
    )
    assert copied == ["2024", "2024/base.json", "2024/concelho.json", "2024/freguesia-11.json"]
    assert counts["limites"] == 3
    sources = (out / "fontes.html").read_text(encoding="utf-8")
    assert 'id="limites"' in sources and "CAOP 2024" in sources and "CAOP 2025" not in sources
    assert "CC BY 4.0" in sources and "CAOP_Continente_2024-gpkg.zip" in sources
    assert "geo2.dgterritorio.gov.pt" not in sources  # the host of the edition not in use

    # an index that is not one stops the site, and the previous one stays
    (data / "processed" / geografia.PASTA / "2024" / "indice.json").write_text(
        "[]", encoding="utf-8"
    )
    with pytest.raises(sitio.SitioError, match="boundaries"):
        sitio.construir(data, docs, out)
    assert (out / "dados" / "geo" / "2024" / "base.json").is_file()


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_logic_of_the_script_passes_its_own_tests(tmp_path: Path) -> None:
    """Run the tests of the script's pure logic with the test runner that comes with node."""
    node = shutil.which("node")
    assert node is not None
    source = REPO / "src" / "eleicoes_pt" / "sitio" / "assets" / "logica.js"
    # A copy named .mjs is a module for every version of node, with no package file.
    shutil.copyfile(source, tmp_path / "logica.mjs")
    shutil.copyfile(REPO / "tests" / "js" / "logica.test.mjs", tmp_path / "logica.test.mjs")
    done = subprocess.run(
        [node, "--test", str(tmp_path / "logica.test.mjs")],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-2000:]


def _ao_alcance(path: Path) -> None:
    """Check that the parent of every row that is not a root has a row too, and no level is empty."""
    linhas = json.loads(path.read_text(encoding="utf-8"))["linhas"]
    top = json.loads((path.parent / "topo.json").read_text(encoding="utf-8"))
    known = {row[0] for row in linhas + top["linhas"]}
    assert all(row[3] in known or row[0] in top["niveis_de"] for row in linhas), path
    assert all(n > 0 for levels in top["niveis_de"].values() for n in levels.values()), path


@pytest.mark.slow
@pytest.mark.skipif(not (REPO / "data" / "processed").is_dir(), reason="no local processed data")
def test_the_site_of_the_local_data_set_is_whole(tmp_path: Path) -> None:
    built = dados.atos_construidos(REPO / "data")
    out = tmp_path / "site"
    counts = sitio.construir(REPO / "data", REPO / "docs", out, com_pessoas=False)
    assert counts["atos"] == len(built) and counts["pessoas"] == 0
    pages = sorted(out.rglob("*.html"))
    assert len(pages) == counts["paginas"]
    for path in pages:
        page = _ler(path)
        for _, attrs in page.atributos:
            for name in ("href", "src", "action"):
                target = attrs.get(name)
                if target is None or target.startswith(("https://", "#")):
                    continue
                assert (path.parent / re.split("[?#]", target)[0]).is_file(), (
                    f"{path.name}: {target}"
                )
    for ato_id in built:
        act = (out / "atos" / f"{ato_id}.html").read_text(encoding="utf-8")
        tables = act.count('<section class="resumo">')
        # Every table of results names its source, and every source is listed below.
        assert tables >= 1 and act.count('<p class="fonte">Fonte: ') == tables, ato_id
        assert '<section id="fontes">' in act, ato_id
    rows = 0
    shapes = out / "dados" / "geo"
    for path in (out / "dados" / "atos").rglob("*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        if path.name == "mapa.json":
            # every group a guide names has its shapes in the site, under the edition it says
            for layer, groups in document.items():
                for group, edicao in groups.items():
                    name = f"freguesia-{group}" if layer == "freguesia" else layer
                    assert (shapes / edicao / f"{name}.json").is_file(), (path, layer, group)
            continue
        assert all(0 <= row[9] < len(document["fontes"]) for row in document["linhas"]), path
        _ao_alcance(path)
        units = set(document.get("unidades", []))
        rows += sum(1 for row in document["linhas"] if path.stem != "topo" or row[0] not in units)
    assert rows == counts["resultados"]  # every row is in one document, the units also on top
    assert counts["limites"] == len(list(shapes.rglob("*.json")))
    assert not (out / "dados" / "pessoas").exists()


def test_a_published_office_is_in_the_index_even_where_no_list_is(
    projeto: tuple[Path, Path], tmp_path: Path
) -> None:
    data, _ = projeto
    path = data / "processed" / AL / "cargo_publicado.parquet"
    schema = build.SCHEMAS["cargo_publicado"]
    row = {
        "ato_id": AL,
        "orgao": "CM",
        "territorio_id": "110600",
        "cargo": "presidente-da-camara",
        "nome": "Pessoa Fictícia PUBLICADA",
        "nome_apresentado": "Pessoa Fictícia Publicada",
        "sigla": "I",
        "denominacao": "Grupo Fictício",
        "fonte_id": f"{AL}/cne-presidentes",
    }
    pq.write_table(pa.Table.from_pylist([dict.fromkeys(schema.names) | row], schema=schema), path)
    found = sitio_pessoas.ler(data)
    assert found is not None
    office = ["Pessoa Fictícia Publicada", "I", "Grupo Fictício", f"{AL}/cne-presidentes"]
    assert found.publicados == {AL: {("CM", "110600"): office}}

    found.por_ato[AL] = []
    ato = dados.ler_ato(AL, data)
    assert ato.presidentes == 1
    assert sitio_pessoas.escrever_listas(ato, found, tmp_path / "sem") == {"CM": ["concelho"]}
    folder = tmp_path / "sem" / AL / "CM"
    assert [path.name for path in folder.iterdir()] == ["indice.json"]  # no lists to load
    (entry,) = json.loads((folder / "indice.json").read_text())
    assert (entry[0], entry[5:]) == ("110600", [0, 0, None, office])
    assert "org=CM" in paginas.pagina_do_ato(ato, com_relatorio=True)
    assert "Presidentes eleitos" not in paginas.pagina_do_ato(
        ato, com_relatorio=True, com_pessoas=False
    )

    # Beside the lists of the place, it does not change what is counted.
    linha = sitio_pessoas.Candidatura(
        "c1", AL, "CM", "110600", "x", "A", 1, None, True, "f", "NOME FICTÍCIO", "Nome Fictício"
    )
    found.por_ato[AL] = [linha]
    sitio_pessoas.escrever_listas(ato, found, tmp_path / "com")
    (entry,) = json.loads((tmp_path / "com" / AL / "CM" / "indice.json").read_text())
    assert entry[5:] == [1, 1, 1, office]

    # A name on the suppression list, or an act built before the table, stops the site.
    (data / "overrides").mkdir(exist_ok=True)
    (data / "overrides" / "supressao.yaml").write_text(
        "nomes:\n  - nome: Pessoa Fictícia Publicada\n", encoding="utf-8"
    )
    with pytest.raises(sitio.SitioError, match="suppression list changed") as error:
        sitio_pessoas.ler(data)
    assert "Pessoa" not in str(error.value)
    path.unlink()
    with pytest.raises(sitio.SitioError, match="built before the published offices"):
        sitio_pessoas.ler(data)


def test_the_offices_derived_are_read_with_the_names(projeto: tuple[Path, Path]) -> None:
    data, _ = projeto
    found = sitio_pessoas.ler(data)
    assert found is not None
    assert found.cargos == {}
    path = data / "processed" / AL / "cargo_derivado.parquet"
    row = dict.fromkeys(build.SCHEMAS["cargo_derivado"].names)
    row.update(candidatura_id="c1", cargo="presidente-da-camara")
    pq.write_table(pa.Table.from_pylist([row], schema=build.SCHEMAS["cargo_derivado"]), path)
    found = sitio_pessoas.ler(data)
    assert found is not None
    assert found.cargos == {"c1": "presidente-da-camara"}
    # An act built before the table existed stops the site: nothing is left out in silence.
    path.unlink()
    with pytest.raises(sitio.SitioError, match="built before the derived offices"):
        sitio_pessoas.ler(data)


def test_the_page_of_a_transcribed_name() -> None:
    mark = sitio_pessoas._transcrita
    assert mark("a/cne-quadro", "x.pdf#p2") is None
    assert mark("a/cne-mapa-transcrito", "x.pdf#p2") == [2, False]
    assert mark("a/cne-mapa-transcrito", "x.pdf#p2; y.pdf#p1") == [2, True]
    with pytest.raises(sitio_pessoas.SitioError, match="without its page"):
        mark("a/cne-mapa-transcrito", "x.pdf")


def test_the_page_of_a_person_says_which_names_were_typed(tmp_path: Path) -> None:
    rows = [
        sitio_pessoas.Candidatura(
            f"c{n}", AL, "CM", "110600", "x", "A", n, None, True, "f", "N B", "N B", transcrita=mark
        )
        for n, mark in ((1, [2, False]), (2, None))
    ]
    person = "p-" + "ab" * 8
    links = {"c1": (person, "m"), "c2": (person, "m")}
    names = sitio_pessoas.Nomes(por_ato={AL: rows}, ligacoes=links)
    assert sitio_pessoas.escrever_pessoas(names, tmp_path) == 1
    typed, other = json.loads((tmp_path / "ab.json").read_text())[person]
    assert typed[9:] == ["m", [2, False]]
    assert other[9:] == ["m"]


def test_a_long_note_is_cut_and_whole_in_a_side_panel() -> None:
    short = paginas._nota("Erro <na> ata.", "nota-cm-0")
    assert short == '<p class="nota">Erro &lt;na&gt; ata.</p>'
    text = "Importa assinalar <b> " + "x" * paginas.NOTA_CURTA
    long = paginas._nota(text, "nota-cm-0")
    # the text is there twice and unchanged: cut to two lines by the style sheet, whole in the panel
    assert long.count(f"Importa assinalar &lt;b&gt; {'x' * paginas.NOTA_CURTA}") == 2
    assert '<p class="nota-corte">' in long and "<b>" not in long
    assert 'popovertarget="nota-cm-0">Ler a nota completa</button>' in long
    assert '<div id="nota-cm-0" class="gaveta" popover role="dialog"' in long
    assert 'aria-labelledby="nota-cm-0-titulo"' in long and 'id="nota-cm-0-titulo"' in long
    assert 'popovertargetaction="hide" aria-label="Fechar"' in long


def test_a_page_a_script_fills_says_one_sentence_and_keeps_the_rest_in_a_panel() -> None:
    page = paginas.pagina_dinamica(
        "Partidos",
        '<p class="lead">Uma frase.</p>',
        "partidos",
        atual="partidos.html",
        ligacoes='<a href="listas.html">Listas</a>',
        detalhe="<p>O resto.</p>",
    )
    assert (
        '<p class="lead">Uma frase.</p><p class="apontadores"><a href="listas.html">Listas</a> · '
        '<button type="button" class="ligacao abre-gaveta" popovertarget="sobre-partidos">'
        "Sobre esta página</button></p>" in page
    )
    assert '<div class="gaveta-corpo"><p>O resto.</p></div>' in page
    plain = paginas.pagina_dinamica("Partidos", "<p>Uma frase.</p>", "partidos", atual="x.html")
    assert "apontadores" not in plain and "gaveta" not in plain


def test_markdown_folds_a_long_table_and_leaves_a_short_one_open() -> None:
    def table(rows: int) -> str:
        return "\n".join(["| a | b |", "|---|---|", *(f"| {n} | x |" for n in range(rows))])

    short = markdown.para_html(table(markdown.TABELA_LONGA))
    assert short.startswith('<div class="rolar"') and "<details" not in short
    rows = markdown.TABELA_LONGA + 1
    long = markdown.para_html(f"## Título\n\n{table(rows)}", titulos=[])
    # the heading stays outside: a link to it lands on something in view
    assert long.startswith('<h2 id="título">Título</h2>\n<details class="mais">')
    assert f"<summary>Ver a tabela ({rows} linhas)</summary>" in long
    assert long.count("<tr>") == rows + 1 and long.endswith("</table></div></details>")


def test_the_loaded_acts_are_listed_by_family_and_told_apart() -> None:
    acts = [
        ("pr-1986-01-26", "PR", "26 de janeiro de 1986", "Eleição (primeira volta)"),
        ("pr-1986-02-16", "PR", "16 de fevereiro de 1986", "Eleição (segunda volta)"),
        ("ref-1998-06-28", "REF", "28 de junho de 1998", "Referendo <a>"),
        ("ref-1998-11-08", "REF", "8 de novembro de 1998", "Referendo <b>"),
        ("ar-2024-03-10", "AR", "10 de março de 2024", "Eleição da AR"),
    ]
    html = paginas.atos_carregados(acts, "../")
    assert html.startswith("<p>Os 5 atos que o sítio tem")
    # the families come in the order of the first page, each with how many acts it has
    assert re.findall(r'<dt>([^<]+) <span class="menor">(\d+)</span>', html) == [
        ("Legislativas", "1"),
        ("Presidenciais", "2"),
        ("Referendo", "2"),
    ]
    assert (
        '<a href="../atos/pr-1986-02-16.html"><span class="oculto">Presidenciais, </span>'
        "1986 (2.ª)</a>" in html
    )
    # two acts of a family in one year are named by their day; the name of an act is not shown
    assert ">28 de junho de 1998</a>" in html and ">8 de novembro de 1998</a>" in html
    assert "<a>" not in html and "Referendo &lt;" not in html


def test_the_page_of_an_act_says_what_it_has_and_parts_its_organs(
    tmp_path: Path, projeto: tuple[Path, Path]
) -> None:
    data, docs = projeto
    out = tmp_path / "site"
    sitio.construir(data, docs, out)
    local = (out / "atos" / f"{AL}.html").read_text(encoding="utf-8")
    organs = re.findall(
        r'<section class="orgao" id="(org-[a-z]+)" aria-labelledby="\1-titulo">', local
    )
    # several organs: each is a section the script can show alone, and all are in the page without it
    assert len(organs) > 1 and len(set(organs)) == len(organs)
    assert '<div id="resultado" class="orgaos">' in local
    assert f'<li><a href="#resultado"><strong>{len(organs)}</strong> órgãos</a></li>' in local
    national = (out / "atos" / f"{AR}.html").read_text(encoding="utf-8")
    assert '<div id="resultado">' in national and "órgãos</a>" not in national
    for page in (local, national):
        facts = page.split('<ul class="factos"', 1)[1].split("</ul>", 1)[0]
        assert 'href="#por-territorio"><strong>' in facts and "territórios com resultados" in facts
        assert re.search(r'href="#fontes"><strong>\d+</strong> fontes?</a>', facts)
        # a panel and its button are tied by a name no other has
        panels = re.findall(r'class="gaveta" popover', page)
        assert len(panels) == len(set(re.findall(r'<div id="([^"]+)" class="gaveta"', page)))
    assert 'document.querySelectorAll(".orgaos").forEach(orgaos)' in (
        out / "assets" / "app.js"
    ).read_text(encoding="utf-8")
    cover = (out / "cobertura.html").read_text(encoding="utf-8")
    assert '<h2 id="atos-carregados">Atos carregados</h2>' in cover
    assert f'<a href="atos/{AR}.html"><span class="oculto">Legislativas, </span>2024</a>' in cover
