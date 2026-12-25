"""Parser for the results site of the national referendum of 11 February 2007.

The site is a tree of static pages, ``C<code>.html``: one for the country
(``C0.html``), one for each district and region, one for each concelho and one
for each freguesia. Every page has up to three menus (district or region,
concelho, freguesia) in which the territory of the page is the selected
option, and the last menu without a selection lists the pages below it. The
fetch step follows those menus and keeps the pages as one archive (ADR 0012);
this module reads the archive.

A page gives the name of its territory, electors, voters, blank and null
votes and the votes of each answer. The pages are those of the comparison with
the referendum of June 1998: they print a second column for 1998, which the
site computes over the freguesias of 2007 that have figures for 1998. That
column is not the result of any territory in 1998 above the freguesia, so it
is checked for its layout and not read. Percentages are not read either.

The pages print the year of the act and no date; the year is checked on every
page. Codes are those of the site: the districts of 1970 for the islands (19
to 22), ``210000`` for the Açores and ``220000`` for Madeira as regions, and
``0`` for the country.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser

from eleicoes_pt import arquivo
from eleicoes_pt.model import CODIGO, Parsed, ParseError, Resultado, ResultadoOpcao, curto

ORGAOS = ("REF",)
ANO = 2007
INICIO = "C0.html"
PAIS = "0"
CODIFICACAO = "iso-8859-1"  # as the pages declare
MAX_PAGINAS = 6000
MAX_BYTES = 500_000  # of one page
MAX_TOTAL = 200_000_000  # of all the pages; they are some 80 MB
MENUS = ("distritoId", "concelhoId", "freguesiaId")
NIVEIS = ("distrito", "concelho", "freguesia")
REGIOES = ("AÇORES", "MADEIRA")
OPCOES = ("Sim", "Não")
RODAPE = "Percentagem calculada sobre votos validamente expressos (brancos e nulos excluídos)"
ALTERACOES = (
    "Ocorreram alterações na divisão administrativa após o Referendo Nacional de Junho de 1998."
)
SEM_1998 = "Circunscrição inexistente em 1998"
NOTA_SEM_DATA = "As páginas trazem o ano do ato e não a data."
NOTA_COMPARATIVO = (
    "As páginas são as do comparativo com o referendo de junho de 1998. A coluna de 1998 é "
    "calculada pelo sítio sobre as freguesias de 2007 que têm valores em 1998, pelo que não é "
    "o resultado de 1998 de nenhum território acima da freguesia; não é lida."
)
NOTA_POR_APURAR = "{n} freguesias por apurar"

_PAGINA = re.compile(r"C([0-9A-Z]+)\.html")
_DIGITOS = re.compile(r"[0-9]{1,12}")
_FIGURAS = ("Inscritos", "Votantes", "Em Branco", "Nulos")
_APURADAS, _POR_APURAR = "Freguesias apuradas", "Freguesias por apurar"


def _limpo(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


class _Leitor(HTMLParser):
    """Collects the title, the menus, the rows of the result tables and the footnotes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.titulo: list[str] = []
        self.codificacao = ""
        self.menus: dict[str, list[tuple[str, str, bool]]] = {}
        self.linhas: list[list[str]] = []
        self.rodapes: list[str] = []
        self._em_titulo = False
        self._menu: list[tuple[str, str, bool]] | None = None
        self._opcao: tuple[str, bool, list[str]] | None = None
        self._principal = False
        self._abertas: list[list[list[str]]] = []  # rows being read, innermost last
        self._celula: list[str] | None = None
        self._rodape: list[str] | None = None

    def _fechar_opcao(self) -> None:
        if self._opcao is not None and self._menu is not None:
            value, selected, parts = self._opcao
            self._menu.append((value, _limpo("".join(parts)), selected))
        self._opcao = None

    def _abrir_menu(self, attributes: Mapping[str, str | None]) -> None:
        name = attributes.get("name") or ""
        if name in self.menus:
            raise ParseError(f"the menu {curto(name)} appears twice")
        self._menu = self.menus.setdefault(name, [])

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "title":
            self._em_titulo = True
        elif tag == "meta" and "charset=" in (attributes.get("content") or ""):
            self.codificacao = (attributes.get("content") or "").rsplit("charset=", 1)[1].strip()
        elif tag == "select":
            self._abrir_menu(attributes)
        elif tag == "option":
            self._fechar_opcao()
            self._opcao = (attributes.get("value") or "", "selected" in attributes, [])
        elif tag == "div" and attributes.get("id") == "mainResultados":
            self._principal = True
        elif tag == "span" and attributes.get("class") == "tblFootnote":
            # The first footnote ends the result tables.
            self._principal, self._abertas, self._celula = False, [], None
            self._rodape = []
        elif self._principal and tag == "tr":
            self._abertas.append([])
            self._celula = None
        elif self._principal and tag in ("td", "th") and self._abertas:
            self._celula = []
            self._abertas[-1].append(self._celula)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._em_titulo = False
        elif tag == "option":
            self._fechar_opcao()
        elif tag == "select":
            self._fechar_opcao()
            self._menu = None
        elif tag == "span" and self._rodape is not None:
            self.rodapes.append(_limpo("".join(self._rodape)))
            self._rodape = None
        elif tag == "tr" and self._abertas:
            row = [_limpo("".join(cell)) for cell in self._abertas.pop()]
            self._celula = None
            if any(row):
                self.linhas.append(row)
        elif tag in ("td", "th"):
            self._celula = None

    def handle_data(self, data: str) -> None:
        if self._em_titulo:
            self.titulo.append(data)
        elif self._opcao is not None:
            self._opcao[2].append(data)
        elif self._rodape is not None:
            self._rodape.append(data)
        elif self._celula is not None:
            self._celula.append(data)


@dataclass(frozen=True, slots=True)
class _Pagina:
    """One page: its territory, its figures of 2007 as printed, and the pages below it."""

    codigo: str
    nivel: str
    nome: str
    figuras: tuple[str, str, str, str]  # electors, voters, blank and null votes
    votos: tuple[tuple[str, str], ...]  # answer and votes
    por_apurar: str | None  # freguesias still to be counted, on pages that say it
    filhas: tuple[str, ...] = field(default=())


def _codigo(value: str, where: str) -> str:
    if not CODIGO.fullmatch(value):
        raise ParseError(f"{where}: {curto(value)} is not a territory code")
    return value


def _lugar(leitor: _Leitor, where: str) -> tuple[str, str, str, tuple[str, ...]]:
    """Return the code, level and name of a page, and the codes of the pages below it."""
    if tuple(leitor.menus) != MENUS[: len(leitor.menus)] or not leitor.menus:
        raise ParseError(f"{where}: unexpected menus {curto(sorted(leitor.menus))}")
    codigo, nivel, nome = PAIS, "pais", ""
    filhas: tuple[str, ...] = ()
    for position, (menu, level) in enumerate(zip(leitor.menus, NIVEIS, strict=False)):
        options = [option for option in leitor.menus[menu] if option[0] != PAIS]
        chosen = [option for option in options if option[2]]
        last = position == len(leitor.menus) - 1
        if len(chosen) > 1 or (not chosen and not last):
            raise ParseError(f"{where}: {len(chosen)} options selected in the menu {menu}")
        if chosen:
            codigo, nome = _codigo(chosen[0][0], where), chosen[0][1]
            nivel = "regiao" if level == "distrito" and nome in REGIOES else level
        else:
            filhas = tuple(_codigo(option[0], where) for option in options)
            if not filhas or len(set(filhas)) != len(filhas):
                raise ParseError(f"{where}: the menu {menu} lists {len(filhas)} pages")
    if nivel != "freguesia" and not filhas:
        raise ParseError(f"{where}: a {nivel} page without a menu of the pages below it")
    return codigo, nivel, nome, filhas


def _unica(linhas: list[list[str]], label: str, where: str) -> list[str]:
    found = [row for row in linhas if row[0] == label]
    if len(found) != 1:
        raise ParseError(f"{where}: {len(found)} rows {label!r}")
    return found[0]


def _valor(linhas: list[list[str]], label: str, where: str) -> str:
    """Return the figure of 2007 of a row: the cell after its label."""
    row = _unica(linhas, label, where)
    if len(row) < 2:
        raise ParseError(f"{where}: the row {label!r} has no figure")
    return row[1]


def _tabelas(leitor: _Leitor, nome: str, where: str) -> _Pagina:
    """Check the rows of the result tables of a page and return its figures of 2007."""
    linhas = [row for row in leitor.linhas if not any(c.startswith("COMPARATIVO:") for c in row)]
    titles = [c for row in leitor.linhas for c in row if c.startswith("COMPARATIVO:")]
    if len(titles) != 1 or len(linhas) != len(leitor.linhas) - 1:
        raise ParseError(f"{where}: {len(titles)} headings of the comparison")
    heading = _limpo(titles[0].removeprefix("COMPARATIVO:"))
    if nome and heading != nome:
        raise ParseError(f"{where}: the heading and the menu name different territories")
    anos = _unica(linhas, "Ano", where)
    if anos not in (["Ano", str(ANO), "1998"], ["Ano", str(ANO)]):
        raise ParseError(f"{where}: unexpected years {curto(anos[1:])}")
    com_1998 = len(anos) == 3
    colunas = _unica(linhas, str(ANO), where)
    if colunas != [str(ANO), "1998" if com_1998 else SEM_1998]:
        raise ParseError(f"{where}: unexpected columns {curto(colunas)}")
    if _unica(linhas, "Opções", where) != ["Opções", "Votos", "%"] * 2:
        raise ParseError(f"{where}: unexpected header of the answers")
    figuras = tuple(_valor(linhas, label, where) for label in _FIGURAS)
    votos: list[tuple[str, str]] = []
    for opcao in OPCOES:
        row = _unica(linhas, opcao, where)
        if len(row) != 6 or row[3] != (opcao if com_1998 else ""):
            raise ParseError(f"{where}: unexpected row of the answer {opcao!r}")
        votos.append((opcao, row[1]))
    known = {*_FIGURAS, *OPCOES, "Ano", "Opções", str(ANO), _APURADAS, _POR_APURAR}
    unknown = sum(1 for row in linhas if row[0] not in known)
    if unknown:
        raise ParseError(f"{where}: {unknown} rows the parser does not know")
    counted = [row for row in linhas if row[0] in (_APURADAS, _POR_APURAR)]
    por_apurar = _valor(linhas, _POR_APURAR, where) if counted else None
    if counted:
        _unica(linhas, _APURADAS, where)
    return _Pagina(
        "", "", heading, (figuras[0], figuras[1], figuras[2], figuras[3]), tuple(votos), por_apurar
    )


def _ler(nome_do_membro: str, conteudo: bytes, origem: str) -> _Pagina:
    where = f"{origem}:{nome_do_membro}"
    match = _PAGINA.fullmatch(nome_do_membro)
    if match is None:
        raise ParseError(f"{origem}: unexpected member {curto(nome_do_membro)}")
    leitor = _Leitor()
    try:
        leitor.feed(conteudo.decode(CODIFICACAO))
        leitor.close()
    except ParseError as error:
        raise ParseError(f"{where}: {error}") from error
    if leitor.codificacao.lower() != CODIFICACAO:
        raise ParseError(f"{where}: the page declares the encoding {curto(leitor.codificacao)}")
    titulo = _limpo("".join(leitor.titulo))
    if titulo != f":: Referendo Nacional de {ANO} ::":
        raise ParseError(f"{where}: the page is not of the referendum of {ANO}")
    if not leitor.rodapes or leitor.rodapes[0] != RODAPE:
        raise ParseError(f"{where}: the result tables do not end with the expected footnote")
    if any(not note.startswith(ALTERACOES) for note in leitor.rodapes[1:]):
        raise ParseError(f"{where}: unexpected footnote")
    codigo, nivel, nome, filhas = _lugar(leitor, where)
    if match.group(1) != codigo:
        raise ParseError(f"{where}: the page is of the territory {codigo}")
    pagina = _tabelas(leitor, nome, where)
    return _Pagina(
        codigo, nivel, pagina.nome, pagina.figuras, pagina.votos, pagina.por_apurar, filhas
    )


def ligacoes(nome: str, conteudo: bytes) -> list[str]:
    """Return the names of the pages a page leads to; the fetch step follows them."""
    return [f"C{codigo}.html" for codigo in _ler(nome, conteudo, "page").filhas]


def _numero(text: str, where: str) -> int:
    if not _DIGITOS.fullmatch(text):
        raise ParseError(f"{where}: {curto(text)} is not a count")
    return int(text)


def _arvore(paginas: Mapping[str, _Pagina], origem: str) -> None:
    """Check that the archive holds the tree the menus describe, and nothing else."""
    if INICIO not in paginas:
        raise ParseError(f"{origem}: the page of the country is missing")
    announced = {INICIO} | {
        f"C{codigo}.html" for pagina in paginas.values() for codigo in pagina.filhas
    }
    missing, extra = len(announced - set(paginas)), len(set(paginas) - announced)
    if missing or extra:
        raise ParseError(
            f"{origem}: {missing} pages of the menus are missing and {extra} are in no menu"
        )
    below = {"pais": ("distrito", "regiao"), "distrito": ("concelho",), "regiao": ("concelho",)}
    for name, pagina in paginas.items():
        expected = below.get(pagina.nivel, ("freguesia",))
        if any(paginas[f"C{codigo}.html"].nivel not in expected for codigo in pagina.filhas):
            raise ParseError(f"{origem}:{name}: a page below is not a {' or '.join(expected)}")


def parse_arquivo(
    conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Parse the archive of pages; ``origem`` is its path under ``data/raw``."""
    if orgao not in ORGAOS:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    if data_ato.year != ANO:
        raise ParseError(f"{origem}: the pages are of {ANO}, not of {data_ato.year}")
    membros = arquivo.membros(
        conteudo, origem, max_membros=MAX_PAGINAS, max_bytes=MAX_BYTES, max_total=MAX_TOTAL
    )
    paginas = {name: _ler(name, content, origem) for name, content in sorted(membros.items())}
    _arvore(paginas, origem)
    parsed = Parsed(notas={"nota data": NOTA_SEM_DATA, "nota comparativo": NOTA_COMPARATIVO})
    for name, pagina in paginas.items():
        where = f"{origem}:{name}"
        figuras = [_numero(text, where) for text in pagina.figuras]
        waiting = None if pagina.por_apurar is None else _numero(pagina.por_apurar, where)
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=pagina.codigo,
                nivel=pagina.nivel,
                nome=pagina.nome,
                nome_pai=None,
                inscritos=figuras[0],
                votantes=figuras[1],
                brancos=figuras[2],
                nulos=figuras[3],
                mandatos=None,
                mensagem=NOTA_POR_APURAR.format(n=waiting) if waiting else None,
                fonte_local=where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id=ato_id,
                orgao=orgao,
                codigo=pagina.codigo,
                nivel=pagina.nivel,
                sigla=opcao,
                denominacao=None,
                votos=_numero(votos, where),
                mandatos=None,
                fonte_local=where,
            )
            for opcao, votos in pagina.votos
        )
    return parsed
