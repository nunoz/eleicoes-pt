"""Tests of the parser for the pages of the results site of the referendum of 2007."""

from __future__ import annotations

import dataclasses
import io
import zipfile
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

import httpx
import pyarrow.parquet as pq
import pytest
from conftest import write_manifest, write_xlsx
from test_fetch import make
from test_sgmai_ar import comparison

from eleicoes_pt import catalogue, fetch, manifest, sgmai_referendo
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import BuildError, build
from eleicoes_pt.cli import run_fetch
from eleicoes_pt.fetch import FetchError
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.sgmai_referendo import (
    ALTERACOES,
    NOTA_COMPARATIVO,
    NOTA_SEM_DATA,
    RODAPE,
    SEM_1998,
    ligacoes,
    parse_arquivo,
)
from eleicoes_pt.validate import passou, validate

R2007 = "ref-2007-02-11"
D2007 = date(2007, 2, 11)
ITEM = "sgmai/ref/2007/comparativos.zip"
BASE = "https://www.eleicoes.mai.gov.pt/referendoIVG2007"
Opcoes = Sequence[tuple[str, str]]

DISTRITOS: Opcoes = (("110000", "LISBOA"), ("210000", "AÇORES"))
CONCELHOS: Mapping[str, Opcoes] = {
    "110000": (("111000", "OEIRAS"),),
    "210000": (("210100", "LAGOA"),),
}
FREGUESIAS: Mapping[str, Opcoes] = {
    "111000": (("111001", "Amadora"), ("111002", "Barcarena")),
    "210100": (("210101", "Água de Pau"),),
}


def menu(name: str, options: Opcoes, chosen: str | None, first: str) -> str:
    items = "".join(
        f'<option value="{value}"{' selected="selected"' if value == chosen else ""}>{text}</option>'
        for value, text in ((("0", first)), *options)
    )
    return f'<form><select name="{name}" onchange="go(this.value)">{items}</select></form>'


def pagina(
    nome: str,
    path: Sequence[str] = (),
    *,
    figuras: Sequence[object] = (100, 60, 2, 3),
    votos: Sequence[object] = (30, 25),
    com_1998: bool = True,
    por_apurar: int | None = 0,
    titulo: str = ":: Referendo Nacional de 2007 :: ",
    ano: str = "2007",
    charset: str = "iso-8859-1",
    rodape: str = RODAPE,
    mais: str = "",
) -> bytes:
    """Return a page as the site writes it; ``path`` is district, concelho, freguesia."""
    distrito, concelho, freguesia = (*path, None, None, None)[:3]
    menus = menu("distritoId", DISTRITOS, distrito, "Total do País")
    if distrito:
        menus += menu("concelhoId", CONCELHOS[distrito], concelho, "Escolha o Concelho")
    if concelho:
        menus += menu("freguesiaId", FREGUESIAS[concelho], freguesia, "Escolha a Freguesia")
    counted = (
        ("&nbsp;", "&nbsp;", "&nbsp;", "&nbsp;")
        if por_apurar is None
        else ("Freguesias apuradas", 3, "Freguesias por apurar", por_apurar)
    )
    old = '<td class="trBlue" colspan="2">1998</td>' if com_1998 else ""

    def figura(label: str, value: object, percentage: str) -> str:
        then = f'<td class="normalBlue">9</td><td>{percentage}</td>' if com_1998 else ""
        return f'<tr><td class="title-table">{label}</td><td>{value}</td><td>{percentage}</td>{then}</tr>'

    def resposta(label: str, value: object) -> str:
        then = f"<td >{label}</td><td>4</td><td>50.00</td>" if com_1998 else "<td/><td/><td/>"
        return f'<tr class="lightBck"><td >{label}</td><td class="nowrap">{value}</td><td>50.00</td>{then}</tr>'

    text = f"""<html><head>
<meta http-equiv="Content-Type" content="text/html; charset={charset}"/>
<title>{titulo}</title><script>if (a < b) {{ go("<tr><td>x</td></tr>"); }}</script></head><body>
<table><tr><td>P&Aacute;GINA INICIAL</td></tr><tr><td>Distrito/R.A.:{menus}</td></tr></table>
<table><tr><td class="fregapur"><div id="mainResultados">
<table><tr><td width="260"></td><td><span class="trRed">COMPARATIVO:<font>&nbsp;{nome}</font></span></td></tr>
<tr><td><table><tr class="trBlue"><td>{counted[0]}</td><td>{counted[1]}</td></tr>
<tr class="trRed"><td>{counted[2]}</td><td>{counted[3]}</td></tr></table></td>
<td><table><tr><td class="title-table">
Ano</td><td class="trRed" colspan="2">{ano}</td>{old}</tr>
{figura("Inscritos", figuras[0], "")}{figura("Votantes", figuras[1], "60.00%")}
{figura("Em Branco", figuras[2], " 2.00%")}{figura("Nulos", figuras[3], "3.00%")}
</table></td></tr></table><br/><br/>
<table><tr><th colspan="3">{ano}</th><th colspan="3">{"1998" if com_1998 else SEM_1998}</th></tr>
<tr class="trDark"><td>Opções</td><td>Votos</td><td>%</td><td>Opções</td><td>Votos</td><td>%</td></tr>
{resposta("Sim", votos[0])}{resposta("Não", votos[1])}{mais}
</table><span class="tblFootnote">
{rodape}
</span></td></tr></table></td></tr>
<tr><td><span class="tblFootnote">{ALTERACOES}<a href="Alteracoes.html">Ver mais informações...</a></span></td></tr>
<tr><td class="bottom">Developed by<a href="http://example.invalid">Someone</a></td></tr></table>
</body></html>
<script>function go(value){{ document.location.href = "C" + value + ".html"; }}</script>
"""
    return text.encode("iso-8859-1")


def sitio(**changed: bytes | None) -> dict[str, bytes]:
    """Return the pages of a small site by name; a page given as None is left out."""
    pages = {
        "C0.html": pagina("Total do País", figuras=(300, 180, 6, 9), votos=(90, 75)),
        "C110000.html": pagina("LISBOA", ["110000"], figuras=(200, 120, 4, 6), votos=(60, 50)),
        "C111000.html": pagina(
            "OEIRAS", ["110000", "111000"], figuras=(200, 120, 4, 6), votos=(60, 50)
        ),
        "C111001.html": pagina("Amadora", ["110000", "111000", "111001"], por_apurar=None),
        "C111002.html": pagina(
            "Barcarena", ["110000", "111000", "111002"], por_apurar=None, com_1998=False
        ),
        "C210000.html": pagina("AÇORES", ["210000"]),
        "C210100.html": pagina("LAGOA", ["210000", "210100"]),
        "C210101.html": pagina("Água de Pau", ["210000", "210100", "210101"], por_apurar=None),
    }
    for name, content in changed.items():
        key = name.replace("__", ".")
        if content is None:
            del pages[key]
        else:
            pages[key] = content
    return pages


def arquivo(pages: Mapping[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in pages.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def ler(pages: Mapping[str, bytes], dia: date = D2007, orgao: str = "REF") -> Parsed:
    return parse_arquivo(arquivo(pages), ato_id=R2007, data_ato=dia, orgao=orgao, origem="c.zip")


def test_every_page_gives_a_territory_and_its_answers() -> None:
    parsed = ler(sitio())
    rows = {(r.nivel, r.codigo): r for r in parsed.resultados}
    assert sorted(rows) == [
        ("concelho", "111000"),
        ("concelho", "210100"),
        ("distrito", "110000"),
        ("freguesia", "111001"),
        ("freguesia", "111002"),
        ("freguesia", "210101"),
        ("pais", "0"),
        ("regiao", "210000"),
    ]
    country = rows["pais", "0"]
    assert (country.nome, country.inscritos, country.votantes) == ("Total do País", 300, 180)
    assert (country.brancos, country.nulos, country.mandatos) == (6, 9, None)
    assert (country.mensagem, country.fonte_local) == (None, "c.zip:C0.html")
    assert rows["freguesia", "210101"].nome == "Água de Pau"
    answers = {(o.nivel, o.codigo, o.sigla): (o.votos, o.mandatos) for o in parsed.opcoes}
    assert answers["pais", "0", "Sim"] == (90, None)
    assert answers["pais", "0", "Não"] == (75, None)
    # The column of 1998 is not read, whether the page has it or not.
    assert answers["freguesia", "111002", "Sim"] == (30, None)
    assert len(answers) == 16
    assert parsed.notas == {"nota data": NOTA_SEM_DATA, "nota comparativo": NOTA_COMPARATIVO}


def test_a_count_still_going_is_said_on_the_row() -> None:
    parsed = ler(sitio(C210000__html=pagina("AÇORES", ["210000"], por_apurar=2)))
    rows = {(r.nivel, r.codigo): r.mensagem for r in parsed.resultados}
    assert rows["regiao", "210000"] == "2 freguesias por apurar"
    assert rows["distrito", "110000"] is None


def test_a_page_leads_to_the_pages_of_its_last_menu() -> None:
    pages = sitio()
    assert ligacoes("C0.html", pages["C0.html"]) == ["C110000.html", "C210000.html"]
    assert ligacoes("C110000.html", pages["C110000.html"]) == ["C111000.html"]
    assert ligacoes("C111000.html", pages["C111000.html"]) == ["C111001.html", "C111002.html"]
    assert ligacoes("C111001.html", pages["C111001.html"]) == []
    with pytest.raises(ParseError, match="the page is of the territory 111000"):
        ligacoes("C111001.html", pages["C111000.html"])


LISBOA = ["110000"]
AMADORA = ["110000", "111000", "111001"]


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ({"leia__me": b"x"}, "unexpected member 'leia.me'"),
        ({"C0__html": None}, "the page of the country is missing"),
        ({"C111002__html": None}, "1 pages of the menus are missing and 0 are in no menu"),
        (
            {"C999999__html": pagina("Amadora", AMADORA, por_apurar=None)},
            "the page is of the territory 111001",
        ),
        ({"C0__html": pagina("Total do País", charset="utf-8")}, "declares the encoding 'utf-8'"),
        (
            {"C0__html": pagina("Total do País", titulo="Referendo Nacional de 1998")},
            "the page is not of the referendum of 2007",
        ),
        ({"C0__html": pagina("Total do País", ano="2006")}, "0 rows 'Ano'|unexpected years"),
        ({"C0__html": pagina("Total do País", rodape="Outra nota")}, "expected footnote"),
        ({"C110000__html": pagina("PORTO", LISBOA)}, "name different territories"),
        ({"C0__html": pagina("Total do País", figuras=(100, "6x", 2, 3))}, "'6x' is not a count"),
        ({"C0__html": pagina("Total do País", votos=("", 25))}, "'' is not a count"),
        (
            {"C0__html": pagina("Total do País", mais="<tr><td>Talvez</td><td>1</td></tr>")},
            "1 rows the parser does not know",
        ),
        (
            {"C0__html": pagina("Total do País", mais="<tr><td>Sim</td><td>1</td></tr>")},
            "2 rows 'Sim'",
        ),
        (
            {
                "C0__html": pagina("Total do País").replace(
                    b"<td >Sim</td><td>4</td>", b"<td >Talvez</td><td>4</td>"
                )
            },
            "unexpected row of the answer 'Sim'",
        ),
        (
            {"C0__html": pagina("Total do País").replace(b"<td>Votos</td>", b"<td>Total</td>", 1)},
            "unexpected header of the answers",
        ),
        (
            {"C0__html": pagina("Total do País").replace(b'colspan="3">1998', b'colspan="3">1999')},
            "unexpected columns",
        ),
        (
            {"C0__html": pagina("Total do País").replace(b"COMPARATIVO:", b"RESULTADOS:")},
            "0 headings of the comparison",
        ),
        (
            {"C0__html": pagina("Total do País").replace(b'name="distritoId"', b'name="outro"')},
            "unexpected menus",
        ),
        (
            {"C0__html": pagina("Total do País").replace(b'value="110000"', b'value="11000"')},
            "'11000' is not a territory code",
        ),
        (
            {"C0__html": pagina("Total do País").replace(b'value="210000"', b'value="110000"')},
            "the menu distritoId lists 2 pages",
        ),
        (
            {
                "C110000__html": pagina("LISBOA", LISBOA).replace(
                    b'<option value="210000">', b'<option value="210000" selected="selected">'
                )
            },
            "2 options selected in the menu distritoId",
        ),
        (
            {
                "C111000__html": pagina("OEIRAS", ["110000", "111000"]).replace(
                    b'<option value="110000" selected="selected">', b'<option value="110000">'
                )
            },
            "0 options selected in the menu distritoId",
        ),
        (
            {
                "C111001__html": pagina("Amadora", AMADORA, por_apurar=None).replace(
                    b'<option value="111001" selected="selected">', b'<option value="111001">'
                )
            },
            "the page is of the territory 111000",
        ),
        (
            {
                "C0__html": pagina("Total do País")
                + b'<select name="distritoId"><option value="0">x</option></select>'
            },
            "the menu 'distritoId' appears twice",
        ),
        (
            {
                "C0__html": pagina("Total do País").replace(
                    b'<tr><td class="bottom">',
                    b'<tr><td><span class="tblFootnote">Outra</span></td></tr><tr><td>',
                )
            },
            "unexpected footnote",
        ),
        (
            {
                "C0__html": pagina("Total do País", figuras=("#", 60, 2, 3)).replace(
                    b'<td>#</td><td></td><td class="normalBlue">9</td><td></td>', b""
                )
            },
            "the row 'Inscritos' has no figure",
        ),
        (
            {"C0__html": pagina("Total do País", figuras=("1" * 13, 60, 2, 3))},
            "'1111111111111' is not a count",
        ),
        (
            {"C0__html": pagina("Total do País", figuras=("9" * 60, 60, 2, 3))},
            f"'{'9' * 40}…' is not a count",
        ),
    ],
)
def test_unexpected_pages_fail(changed: dict[str, bytes | None], message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler(sitio(**changed))


def test_the_tree_of_pages_is_checked() -> None:
    # A freguesia where a concelho is expected.
    pages = sitio()
    odd = dict(pages)
    odd["C111000.html"] = (
        pages["C111001.html"].replace(b"111001", b"111000").replace(b"111002", b"111009")
    )
    with pytest.raises(ParseError, match="pages of the menus are missing|is not a"):
        ler(odd)
    with pytest.raises(ParseError, match="unknown organ 'AR'"):
        ler(pages, orgao="AR")
    with pytest.raises(ParseError, match="the pages are of 2007, not of 1998"):
        ler(pages, dia=date(1998, 6, 28))
    with pytest.raises(ParseError, match="not a ZIP archive"):
        parse_arquivo(b"x", ato_id=R2007, data_ato=D2007, orgao="REF", origem="c.zip")


def serving(pages: Mapping[str, bytes], broken: Sequence[str] = ()) -> httpx.MockTransport | object:
    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[1]
        if name == "robots.txt" or name in broken or name not in pages:
            return httpx.Response(404)
        return httpx.Response(200, content=pages[name])

    return handler


def test_the_site_is_fetched_as_one_archive(tmp_path: Path) -> None:
    pages = sitio()
    fetcher, clock, seen = make(tmp_path, serving(pages, broken=["C111002.html"]))  # type: ignore[arg-type]
    url = f"{BASE}/C0.html"
    with pytest.raises(FetchError, match="C111002.html: HTTP 404"):
        fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20)
    assert not (tmp_path / "raw" / ITEM).exists()
    assert len(list((tmp_path / "raw" / (ITEM + ".paginas")).iterdir())) == 6

    # The second attempt asks only for what is missing, and waits between requests.
    fetcher, clock, seen = make(tmp_path, serving(pages))  # type: ignore[arg-type]
    entry = fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20)
    asked = [request.url.path.rsplit("/", 1)[1] for request in seen]
    assert asked == ["robots.txt", "C111002.html", "C210101.html"]
    assert clock.slept == [1.0] * 2
    target = tmp_path / "raw" / ITEM
    assert (entry.path, entry.url, entry.fetched) == (ITEM, url, "2026-12-24")
    assert (entry.bytes, entry.sha256) == (target.stat().st_size, manifest.sha256_of(target))
    assert not (tmp_path / "raw" / (ITEM + ".paginas")).exists()
    with zipfile.ZipFile(target) as archive:
        assert archive.namelist() == sorted(pages)
        assert archive.read("C0.html") == pages["C0.html"]
    assert len(ler(pages).resultados) == len(
        parse_arquivo(
            target.read_bytes(), ato_id=R2007, data_ato=D2007, orgao="REF", origem=ITEM
        ).resultados
    )

    # The same pages give the same archive, and a known archive is not fetched again.
    first = target.read_bytes()
    target.unlink()
    again = fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20)
    assert (again.sha256, target.read_bytes()) == (entry.sha256, first)
    before = len(seen)
    assert fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20, known=entry) is entry
    assert len(seen) == before


def test_a_site_is_fetched_within_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pages = sitio()
    fetcher, _, _ = make(tmp_path, serving(pages))  # type: ignore[arg-type]
    url = f"{BASE}/C0.html"
    with pytest.raises(FetchError, match="more than 3 pages"):
        fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=3)
    with pytest.raises(FetchError, match="the archive exceeds the 100 byte limit"):
        fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20, max_bytes=100)
    assert not (tmp_path / "raw" / ITEM).exists()
    with pytest.raises(FetchError, match=r"unexpected page name '\.\./x\.html'"):
        fetcher.crawl(url, "x.zip", "SGMAI", lambda name, content: ["../x.html"], max_pages=20)

    def failing(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    fetcher, _, _ = make(tmp_path / "other", failing)
    with pytest.raises(FetchError, match="ConnectError"):
        fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20)

    monkeypatch.setattr(fetch, "MAX_TREE_BYTES", 5000)
    fetcher, _, _ = make(tmp_path / "small", serving(pages))  # type: ignore[arg-type]
    with pytest.raises(FetchError, match="the pages exceed the 5000 byte limit"):
        fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20)


def test_a_page_is_not_taken_from_a_redirect(tmp_path: Path) -> None:
    pages = sitio()

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[1]
        if name == "C110000.html":
            return httpx.Response(302, headers={"location": f"{BASE}/C210000.html"})
        return httpx.Response(200, content=pages[name]) if name in pages else httpx.Response(404)

    fetcher, _, _ = make(tmp_path, handler)
    with pytest.raises(FetchError, match=r"C110000\.html: unexpected redirect"):
        fetcher.crawl(f"{BASE}/C0.html", ITEM, "SGMAI", ligacoes, max_pages=20)
    assert not (tmp_path / "raw" / (ITEM + ".paginas") / "C110000.html").exists()


def test_a_page_the_reader_refuses_is_not_kept(tmp_path: Path) -> None:
    pages = sitio()
    url = f"{BASE}/C0.html"
    folder = tmp_path / "raw" / (ITEM + ".paginas")
    odd = pages | {"C111002.html": b"<html><title>Outra coisa</title></html>"}
    fetcher, _, _ = make(tmp_path, serving(odd))  # type: ignore[arg-type]
    with pytest.raises(ParseError, match=r"page:C111002\.html"):
        fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20)
    assert folder.is_dir()
    assert not (folder / "C111002.html").exists()

    # A file in the folder that is larger than a page is asked for again.
    (folder / "C210101.html").write_bytes(b" " * (fetch.MAX_PAGE_BYTES + 1))
    fetcher, _, seen = make(tmp_path, serving(pages))  # type: ignore[arg-type]
    fetcher.crawl(url, ITEM, "SGMAI", ligacoes, max_pages=20)
    asked = [request.url.path.rsplit("/", 1)[1] for request in seen]
    assert asked == ["robots.txt", "C111002.html", "C210101.html"]
    with zipfile.ZipFile(tmp_path / "raw" / ITEM) as archive:
        assert {name: archive.read(name) for name in archive.namelist()} == pages


def test_the_folder_of_the_pages_is_not_a_link(tmp_path: Path) -> None:
    fetcher, _, seen = make(tmp_path, serving(sitio()))  # type: ignore[arg-type]
    kept = tmp_path / "raw" / "sgmai" / "kept"
    kept.mkdir(parents=True)
    (kept / "file").write_bytes(b"x")
    folder = tmp_path / "raw" / (ITEM + ".paginas")
    folder.parent.mkdir(parents=True)
    folder.symlink_to(kept, target_is_directory=True)
    with pytest.raises(FetchError, match="the folder of the pages is a symbolic link"):
        fetcher.crawl(f"{BASE}/C0.html", ITEM, "SGMAI", ligacoes, max_pages=20)
    assert not seen
    assert (kept / "file").read_bytes() == b"x"


def without_the_official_map(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the act with the pages of the site; the official map has tests of its own."""
    kept = tuple(i for i in catalogue.CATALOGUE if i.role != catalogue.MAPA_REFERENDO)
    monkeypatch.setattr(catalogue, "CATALOGUE", kept)


def test_the_fetch_command_fetches_a_site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    without_the_official_map(monkeypatch)
    pages = sitio()
    fetcher, _, _ = make(tmp_path, serving(pages))  # type: ignore[arg-type]
    assert run_fetch(R2007, tmp_path, fetcher) == 0
    entries = manifest.load(tmp_path / "manifest.yaml")
    assert list(entries) == [ITEM]
    assert entries[ITEM].url == f"{BASE}/C0.html"
    # A page the parser does not take fails the fetch like a network error.
    fetcher, _, _ = make(tmp_path / "other", serving({**pages, "C0.html": b"<html></html>"}))  # type: ignore[arg-type]
    assert run_fetch(R2007, tmp_path / "other", fetcher) == 1


def test_an_act_is_built_and_validated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    without_the_official_map(monkeypatch)
    (tmp_path / "raw" / ITEM).parent.mkdir(parents=True)
    (tmp_path / "raw" / ITEM).write_bytes(arquivo(sitio()))
    list_path = tmp_path / "raw" / "ine" / "codigos_1960_2021.xlsx"
    list_path.parent.mkdir(parents=True)
    write_xlsx(list_path, {"Compara": comparison()})
    write_manifest(
        tmp_path, {ITEM: tmp_path / "raw" / ITEM, "ine/codigos_1960_2021.xlsx": list_path}
    )
    changed = dataclasses.replace(
        ATOS[R2007], concelhos=2, freguesias=3, territorio_data=date(1981, 12, 31)
    )
    monkeypatch.setitem(ATOS, R2007, changed)

    build(R2007, tmp_path)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(tmp_path / "processed" / R2007 / f"{name}.parquet").to_pylist()

    source = next(f for f in table("fonte") if f["fonte_id"] == f"{R2007}/sgmai-referendo")
    assert source["titulo"] == "Resultados do referendo nacional — páginas do sítio de resultados"
    assert source["apuramento"] == "provisorio"
    ties = {a["codigo_fonte"]: (a["territorio_id"], a["metodo"]) for a in table("territorio_alias")}
    assert ties["0"] == ("PT", "agregado")
    assert ties["210000"] == ("PT-20", "agregado")
    # Without the districts 19 and 20 the codes are not taken as those of 1970.
    assert ties["210100"] == ("290100", "nome")
    assert ties["111002"] == ("111002", "codigo")
    answers = {
        o["sigla"]: o["votos"] for o in table("resultado_opcao") if o["territorio_id"] == "PT"
    }
    assert answers == {"Sim": 90, "Não": 75}
    notes = {n["marcador"]: n["texto"] for n in table("fonte_nota")}
    assert notes["comparativo"] == NOTA_COMPARATIVO

    results = validate(R2007, tmp_path)
    assert passou(results)
    found = {r.id: r for r in results}
    assert found["cobertura"].linhas == []
    assert found["soma-votos"].linhas == []

    small = tuple(
        dataclasses.replace(entry, max_bytes=10) if entry.path == ITEM else entry
        for entry in catalogue.CATALOGUE
    )
    monkeypatch.setattr(catalogue, "CATALOGUE", small)
    with pytest.raises(BuildError, match="larger than the 10 bytes allowed"):
        build(R2007, tmp_path)
    assert sgmai_referendo.INICIO == "C0.html"
