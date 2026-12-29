"""The pages of the site: plain HTML, in Portuguese, written with escaped text.

Every page is a whole document with the same header, navigation and footer.
No page has inline scripts or styles: the content security policy in its head
allows only the site's own files. What a page shows without scripts is real
content; the scripts add search, the theme and the walk through territories.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from html import escape

from eleicoes_pt.atos import MESES, ORGAOS
from eleicoes_pt.sitio.dados import Ato, Fonte, Linha, cobertura, mostrada
from eleicoes_pt.sitio.mapas import Origem
from eleicoes_pt.sitio.markdown import rolar

NOME = "Eleições em Portugal"
REPOSITORIO = "https://github.com/nunoz/eleicoes-pt"
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'self'"
)
NAVEGACAO = (
    ("atos.html", "Eleições"),
    ("territorios.html", "Territórios"),
    ("partidos.html", "Partidos"),
    ("pessoas.html", "Candidatos"),
    ("sobre.html", "Dados"),
)
# The pages about the data set itself; the menu shows them under «Dados».
DADOS = (
    ("sobre.html", "Sobre"),
    ("fontes.html", "Fontes"),
    ("cobertura.html", "Cobertura"),
    ("qualidade/index.html", "Qualidade"),
    ("privacidade.html", "Privacidade"),
)
# Families of acts, in the order of the first page.
TIPOS = (
    ("AR", "Assembleia da República"),
    ("AC", "Assembleia Constituinte"),
    ("PR", "Presidente da República"),
    ("PE", "Parlamento Europeu"),
    ("AL", "Autarquias locais"),
    ("ALRAA", "Assembleia Legislativa dos Açores"),
    ("ALRAM", "Assembleia Legislativa da Madeira"),
    ("REF", "Referendos nacionais"),
)
# The everyday name of each family, for cards and lists; the script has the same ones.
CURTOS = {
    "AR": "Legislativas",
    "AC": "Constituinte",
    "PR": "Presidenciais",
    "PE": "Europeias",
    "AL": "Autárquicas",
    "ALRAA": "Regionais dos Açores",
    "ALRAM": "Regionais da Madeira",
    "REF": "Referendo",
}
VOLTAS = {"primeira": "1.ª", "segunda": "2.ª"}
NIVEIS = {
    "total": "Total",
    "pais": "País",
    "estrangeiro": "Estrangeiro",
    "continente": "Continente",
    "pais-estrangeiro": "País",
    "consulado": "Consulado",
    "regiao": "Região autónoma",
    "distrito": "Distrito",
    "ilha": "Ilha",
    "circulo": "Círculo",
    "concelho": "Concelho",
    "freguesia": "Freguesia",
}
APURAMENTO = {"provisorio": "provisório", "definitivo": "definitivo"}
LISTAS_A_VISTA = 8
# A note of a source longer than this is cut to two lines; the whole of it opens in a side panel.
NOTA_CURTA = 220
OPCAO = {"PR": "Candidato", "REF": "Resposta"}


def numero(value: object) -> str:
    """Return a count with a thin space between thousands; an absent one as a dash."""
    if not isinstance(value, int) or isinstance(value, bool):
        return "—"
    return f"{value:,}".replace(",", "\u202f")


def percentagem(part: object, whole: object) -> str:
    """Return a share with two decimals, or a dash where it cannot be taken."""
    if not isinstance(part, int) or not isinstance(whole, int) or whole <= 0:
        return "—"
    return f"{100 * part / whole:.2f}".replace(".", ",") + "\u202f%"


def dia(ato: Ato) -> str:
    """Return the date of an act in words."""
    return f"{ato.data.day} de {MESES[ato.data.month - 1]} de {ato.data.year}"


def _icone(nome: str) -> str:
    """Return a small drawing, hidden from whoever hears the page."""
    return (
        f'<svg class="icone i-{nome}" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">'
        f'<path d="{_TRACOS[nome]}"/></svg>'
    )


_TRACOS = {
    "marca": "M5 12.5l4.5 4.5L19 7",
    "lupa": "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16 16l4.5 4.5",
    "menu": "M4 7h16M4 12h16M4 17h16",
    "sistema": "M3 5h18v11H3zM9 20h6M12 16v4",
    "claro": "M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2v2M12 20v2M2 12h2M20 12h2"
    "M5 5l1.4 1.4M17.6 17.6L19 19M5 19l1.4-1.4M17.6 6.4L19 5",
    "escuro": "M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z",
    "fechar": "M6 6l12 12M18 6L6 18",
}


def gaveta(ident: str, rotulo: str, titulo: str, corpo: str) -> tuple[str, str]:
    """Return a button and the side panel it opens, for a text too long for its place.

    The panel is a popover: it opens and closes without a script. ``corpo`` is
    HTML already escaped; the button may go inside a paragraph, the panel may not.
    """
    button = (
        f'<button type="button" class="ligacao abre-gaveta" popovertarget="{escape(ident)}">'
        f"{escape(rotulo)}</button>"
    )
    panel = (
        f'<div id="{escape(ident)}" class="gaveta" popover role="dialog" '
        f'aria-labelledby="{escape(ident)}-titulo"><div class="gaveta-topo">'
        f'<p id="{escape(ident)}-titulo" class="gaveta-titulo">{escape(titulo)}</p>'
        f'<button type="button" class="so-icone" popovertarget="{escape(ident)}" '
        f'popovertargetaction="hide" aria-label="Fechar">{_icone("fechar")}</button></div>'
        f'<div class="gaveta-corpo">{corpo}</div></div>'
    )
    return button, panel


def _nota(texto: str, ident: str) -> str:
    """Return the note of a source; a long one is cut, with the whole of it a click away."""
    if len(texto) <= NOTA_CURTA:
        return f'<p class="nota">{escape(texto)}</p>'
    button, panel = gaveta(ident, "Ler a nota completa", "Nota da fonte", f"<p>{escape(texto)}</p>")
    return f'<div class="nota longa"><p class="nota-corte">{escape(texto)}</p>{button}</div>{panel}'


def _ligacoes(paginas: Iterable[tuple[str, str]], raiz: str, atual: str, seccao: str = "") -> str:
    """Return list items that link to pages; the one shown, or the section it is in, is marked."""
    items = []
    for href, label in paginas:
        mark = ' aria-current="page"' if href == atual else ""
        if not mark and href == seccao:
            mark = ' aria-current="true"'
        items.append(f'<li><a href="{raiz}{href}"{mark}>{escape(label)}</a></li>')
    return "".join(items)


def _cabecalho(raiz: str, atual: str, seccao: str) -> str:
    """Return the header: on a narrow page the menu is a popover, which needs no script."""
    here = ' aria-current="page"' if atual == "consulta.html" else ""
    return f"""<header class="topo"><div class="topo-dentro">
<a class="marca" href="{raiz}index.html"><span class="marca-sinal">{_icone("marca")}</span>{NOME}</a>
<nav id="menu-principal" class="menu" popover aria-label="Principal"><ul>
{_ligacoes(NAVEGACAO, raiz, atual, seccao)}
<li class="so-estreito"><a href="{raiz}consulta.html"{here}>Explorar resultados</a></li></ul></nav>
<div class="topo-acoes">
<button type="button" id="abrir-pesquisa" class="abrir-pesquisa so-com-script" aria-haspopup="dialog">\
{_icone("lupa")}<span>Procurar<span class="oculto"> no sítio</span></span> <kbd>Ctrl K</kbd></button>
<button type="button" id="mudar-tema" class="so-icone so-com-script" aria-label="Mudar o tema">\
{_icone("sistema")}{_icone("claro")}{_icone("escuro")}</button>
<a class="botao so-largo" href="{raiz}consulta.html"{here}>Explorar resultados</a>
<button type="button" class="so-icone so-estreito" popovertarget="menu-principal" aria-label="Menu">\
{_icone("menu")}</button>
</div></div></header>"""


def _rodape(raiz: str) -> str:
    explorar = (("consulta.html", "Explorar resultados"), *NAVEGACAO[:-1])
    return f"""<footer class="rodape"><div class="rodape-dentro">
<div class="rodape-nota"><p><strong>{NOME}</strong></p>
<p>Dados de fontes oficiais, identificadas junto de cada resultado. Compilação sob
<a href="https://creativecommons.org/licenses/by/4.0/deed.pt" rel="noopener noreferrer">CC BY 4.0</a>;
código sob licença MIT.</p></div>
<nav aria-label="Explorar"><p>Explorar</p><ul>{_ligacoes(explorar, raiz, "")}</ul></nav>
<nav aria-label="Dados"><p>Dados</p><ul>{_ligacoes(DADOS, raiz, "")}</ul></nav>
<nav aria-label="Projeto"><p>Projeto</p><ul>
<li><a href="{REPOSITORIO}" rel="noopener noreferrer">Repositório</a></li>
<li><a href="{REPOSITORIO}/releases" rel="noopener noreferrer">Descarregar os dados</a></li>
<li><a href="{REPOSITORIO}/issues" rel="noopener noreferrer">Comunicar um erro</a></li></ul></nav>
</div></footer>"""


def pagina(
    titulo: str,
    corpo: str,
    *,
    raiz: str = "",
    descricao: str = "",
    indexar: bool = True,
    atual: str = "",
    seccao: str = "",
) -> str:
    """Return a whole page; ``raiz`` is the relative path from it to the site's root.

    ``atual`` is the entry of the menu the page is, and ``seccao`` the one it belongs to.
    """
    robots = "" if indexar else '<meta name="robots" content="noindex, nofollow">\n'
    return f"""<!doctype html>
<html lang="pt-PT">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="no-referrer">
{robots}<title>{escape(titulo)} — {NOME}</title>
<meta name="description" content="{escape(descricao or titulo)}">
<script src="{raiz}assets/tema.js"></script>
<link rel="stylesheet" href="{raiz}assets/estilo.css">
<link rel="icon" type="image/svg+xml" href="{raiz}assets/icone.svg">
</head>
<body data-raiz="{raiz}">
<a class="saltar" href="#conteudo">Saltar para o conteúdo</a>
{_cabecalho(raiz, atual, seccao)}
<main id="conteudo">
{corpo}
</main>
{_rodape(raiz)}
<script type="module" src="{raiz}assets/app.js"></script>
</body>
</html>
"""


def pagina_de_dados(
    titulo: str,
    corpo: str,
    indice: Sequence[tuple[str, str]] = (),
    *,
    raiz: str = "",
    descricao: str = "",
    atual: str = "",
) -> str:
    """Return a page about the data set: its section on one side, its headings on the other.

    ``indice`` are the (anchor, text) of the headings; one alone makes no index.
    """
    here = "".join(
        f'<li><a href="#{escape(anchor)}">{escape(text)}</a></li>' for anchor, text in indice
    )
    index = (
        f'<nav class="indice" aria-labelledby="nesta-pagina"><p id="nesta-pagina">Nesta página</p>'
        f"<ul>{here}</ul></nav>"
        if len(indice) > 1
        else ""
    )
    body = (
        f'<div class="com-lados"><div class="lados"><nav class="lado" aria-label="Sobre os dados">'
        f"<ul>{_ligacoes(DADOS, raiz, atual)}</ul></nav>{index}</div>"
        f'<article class="documento">{corpo}</article></div>'
    )
    return pagina(titulo, body, raiz=raiz, descricao=descricao, atual=atual, seccao="sobre.html")


def _fonte_texto(fonte: Fonte) -> str:
    """Return how a source is named next to a result, as plain text."""
    kind = f", apuramento {APURAMENTO[fonte.apuramento]}" if fonte.apuramento in APURAMENTO else ""
    mark = "" if fonte.oficial else " (fonte não oficial)"
    return f"{fonte.entidade} — {fonte.titulo}{kind}{mark}"


def _fonte_curta(fonte: Fonte) -> str:
    kind = f", apuramento {APURAMENTO[fonte.apuramento]}" if fonte.apuramento in APURAMENTO else ""
    mark = "" if fonte.oficial else ' <strong class="selo">fonte não oficial</strong>'
    return f"{escape(fonte.entidade)} — {escape(fonte.titulo)}{kind}{mark}"


def _barra(votes: object, most: int) -> str:
    """Return a bar against the most voted option; its figure is in the cell beside it."""
    if not isinstance(votes, int) or most <= 0:
        return ""
    return (
        '<svg class="barra" aria-hidden="true">'
        f'<rect class="barra-valor" width="{100 * votes / most:.2f}%" height="100%" rx="3"/></svg>'
    )


def _tabela_de_votos(titulo: str, head: str, rows: Sequence[str]) -> str:
    return (
        f'{rolar(titulo)}<table><caption class="oculto">{escape(titulo)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
    )


def _resumo(ato: Ato, orgao: str, row: Linha, ident: str) -> str:
    """Return the table of one top row: its figures, its lists and where they come from."""
    tid = str(row["territorio_id"])
    place = ato.territorios[tid]
    fontes = {fonte.fonte_id: fonte for fonte in ato.fontes}
    fonte = fontes.get(str(row["fonte_id"]))
    options = sorted(
        ato.opcoes.get((orgao, tid), []),
        key=lambda o: -(o["votos"] if isinstance(o["votos"], int) else -1),
    )
    seats = any(option["mandatos"] is not None for option in options)
    most = max((o["votos"] for o in options if isinstance(o["votos"], int)), default=0)
    head = f'<th scope="col">{OPCAO.get(ato.tipo, "Lista")}</th>'
    head += '<th scope="col" class="n">Votos</th><th scope="col" class="n">% dos votantes</th>'
    head += '<th scope="col" class="so-largo"><span class="oculto">Barra dos votos</span></th>'
    head += '<th scope="col" class="n">Mandatos</th>' if seats else ""
    rows = [
        "<tr>"
        f'<th scope="row">{escape(mostrada(option) or "(sem sigla)")}'
        + (
            f' <span class="menor">{escape(str(option["denominacao"]))}</span>'
            if option["denominacao"]
            else ""
        )
        + f'</th><td class="n">{numero(option["votos"])}</td>'
        f'<td class="n">{percentagem(option["votos"], row["votantes"])}</td>'
        f'<td class="so-largo">{_barra(option["votos"], most)}</td>'
        + (f'<td class="n">{numero(option["mandatos"])}</td>' if seats else "")
        + "</tr>"
        for option in options
    ]
    # Local elections have hundreds of lists: the most voted are open and the others a click away.
    seen = len(rows) if len(rows) <= LISTAS_A_VISTA + 5 else LISTAS_A_VISTA
    tables = _tabela_de_votos(f"Votos em {place.nome}", head, rows[:seen])
    if rows[seen:]:
        others = _tabela_de_votos(f"Votos em {place.nome}: outras", head, rows[seen:])
        tables += (
            f'<details class="mais"><summary>Ver mais {numero(len(rows) - seen)}'
            f"</summary>{others}</details>"
        )
    figures = "".join(
        f'<div class="cartao"><dt>{label}</dt><dd>{numero(row[key])}'
        + (
            f' <span class="menor">{percentagem(row[key], row[whole])} dos {whole}</span>'
            if whole and isinstance(row[whole], int)
            else ""
        )
        + "</dd></div>"
        for key, label, whole in (
            ("inscritos", "Inscritos", ""),
            ("votantes", "Votantes", "inscritos"),
            ("brancos", "Brancos", "votantes"),
            ("nulos", "Nulos", "votantes"),
            ("mandatos", "Mandatos", ""),
        )
        if row[key] is not None
    )
    note = _nota(str(row["mensagem"]), f"nota-{ident}") if row["mensagem"] else ""
    source = (
        f'<p class="fonte">Fonte: <a href="#fontes">{_fonte_curta(fonte)}</a></p>'
        if fonte is not None
        else ""
    )
    return (
        f'<section class="resumo"><h3>{escape(place.nome)} '
        f'<span class="menor">{escape(NIVEIS.get(place.nivel, place.nivel))}</span></h3>'
        f'<dl class="indicadores">{figures}</dl>{note}'
        f"{tables}{source}</section>"
    )


def _fontes_do_ato(ato: Ato) -> str:
    rows = []
    for fonte in ato.fontes:
        notes = "".join(
            f"<li><strong>{escape(mark)}</strong>: {escape(text)}</li>"
            for mark, text in fonte.notas
        )
        files = f" ({fonte.ficheiros} ficheiros)" if fonte.ficheiros > 1 else ""
        rows.append(
            f'<tr id="f-{escape(fonte.fonte_id.rsplit("/", 1)[-1])}" '
            f'data-fonte="{escape(_fonte_texto(fonte))}">'
            f'<th scope="row">{escape(fonte.titulo)}'
            + ("" if fonte.oficial else ' <strong class="selo">fonte não oficial</strong>')
            + f"</th><td>{escape(fonte.entidade)}</td>"
            f"<td>{escape(APURAMENTO.get(fonte.apuramento or '', '—'))}</td>"
            f'<td><a href="{escape(fonte.url)}" rel="noopener noreferrer">endereço</a>{files}</td>'
            f"<td>{escape(fonte.consultado)}</td>"
            f"<td>{f'<ul class="notas">{notes}</ul>' if notes else '—'}</td></tr>"
        )
    names = {fonte.fonte_id: fonte for fonte in ato.fontes}
    cover = "".join(
        f'<tr><th scope="row">{escape(ORGAOS[orgao].nome)}</th>'
        f"<td>{escape(NIVEIS.get(nivel, nivel))}</td>"
        f"<td>{_fonte_curta(names[fonte_id]) if fonte_id in names else escape(fonte_id)}</td>"
        f'<td class="n">{numero(count)}</td></tr>'
        for orgao, nivel, fonte_id, count in cobertura(ato)
    )
    return (
        '<section id="fontes"><h2>Fontes</h2>'
        "<p>Cada resultado vem de uma única fonte. Onde há apuramento provisório e definitivo "
        "para o mesmo território, mostra-se o definitivo; os dois ficam no conjunto de dados.</p>"
        f'{rolar("Fontes do ato")}<table><thead><tr><th scope="col">Fonte</th><th scope="col">Entidade</th>'
        '<th scope="col">Apuramento</th><th scope="col">Origem</th><th scope="col">Consultada em</th>'
        f'<th scope="col">Notas da fonte</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        '<details class="mais"><summary>Que fonte dá o quê</summary>'
        f'{rolar("Que fonte dá o quê")}<table><thead><tr><th scope="col">Órgão</th><th scope="col">Nível</th>'
        '<th scope="col">Fonte</th><th scope="col" class="n">Territórios</th></tr></thead>'
        f"<tbody>{cover}</tbody></table></div></details></section>"
    )


def pagina_do_ato(ato: Ato, *, com_relatorio: bool, com_pessoas: bool = True) -> str:
    """Return the page of one act; it lives in ``atos/``.

    Without ``com_pessoas`` the page does not point to lists the site does not have.
    """
    parts = [
        '<p class="voltar"><a href="../atos.html">Eleições</a></p>',
        f"<h1>{escape(ato.designacao)}</h1>",
    ]
    if dia(ato) not in ato.designacao:
        parts.append(f'<p class="menor">{dia(ato)}</p>')
    several = len(ato.orgaos) > 1
    places = len({row["territorio_id"] for row in ato.resultados})
    facts = []
    if several:
        facts.append(("#resultado", f"<strong>{numero(len(ato.orgaos))}</strong> órgãos"))
    facts.append(
        ("#por-territorio", f"<strong>{numero(places)}</strong> territórios com resultados")
    )
    if ato.candidaturas and com_pessoas:
        facts.append(
            (
                f"../listas.html?ato={escape(ato.ato_id)}",
                f"<strong>{numero(ato.candidaturas)}</strong> candidaturas com nome",
            )
        )
    if ato.presidentes and com_pessoas:
        organ, label = (
            ("PR", "Candidato eleito")
            if ato.tipo == "PR"
            else (
                "CM",
                f"Presidentes eleitos de <strong>{numero(ato.presidentes)}</strong> câmaras",
            )
        )
        facts.append((f"../listas.html?ato={escape(ato.ato_id)}&amp;org={organ}", label))
    sources = len(ato.fontes)
    facts.append(
        ("#fontes", f"<strong>{numero(sources)}</strong> {'fonte' if sources == 1 else 'fontes'}")
    )
    if com_relatorio:
        facts.append((f"../qualidade/{escape(ato.ato_id)}.html", "Relatório de qualidade"))
    parts.append(
        '<ul class="factos" aria-label="O que esta página tem">'
        + "".join(f'<li><a href="{href}">{label}</a></li>' for href, label in facts)
        + "</ul>"
    )
    parts.append(
        '<nav class="seccoes" aria-label="Nesta página"><ul>'
        '<li><a href="#resultado">Resultado</a></li>'
        '<li><a href="#por-territorio">Por território</a></li>'
        '<li><a href="#fontes">Fontes</a></li></ul></nav>'
        # with several organs the script shows one at a time; without it they follow one another
        f'<div id="resultado"{' class="orgaos"' if several else ""}>'
    )
    for orgao in ato.orgaos:
        code = escape(orgao.lower())
        parts.append(
            f'<section class="orgao" id="org-{code}" aria-labelledby="org-{code}-titulo">'
            f'<h2 id="org-{code}-titulo">{escape(ORGAOS[orgao].nome)}</h2>'
        )
        for position, row in enumerate(ato.raizes(orgao)):
            table = _resumo(ato, orgao, row, f"{code}-{position}")
            if position:
                # the narrower results of the same organ are there to open, not to scroll past
                place = ato.territorios[str(row["territorio_id"])]
                table = f'<details class="mais"><summary>{escape(place.nome)}</summary>{table}</details>'
            parts.append(table)
        parts.append("</section>")
    parts.append(
        '</div><section id="por-territorio"><h2>Por território</h2>'
        "<p>Escolha o órgão e o território; os indicadores, a lista de territórios e a evolução "
        "acompanham a escolha, e o endereço da página guarda-a.</p>"
        f'<div id="consulta" class="consulta" data-ato="{escape(ato.ato_id)}" data-nivel="3">'
        f"{_SEM_SCRIPT}</div>"
        "</section>"
    )
    parts.append(_fontes_do_ato(ato))
    return pagina(
        ato.designacao,
        "\n".join(parts),
        raiz="../",
        descricao=f"Resultados e fontes: {ato.designacao}.",
        seccao="atos.html",
    )


_SEM_SCRIPT = (
    "<noscript><p>A consulta por território precisa de JavaScript. Os mesmos dados estão nos "
    "ficheiros descritos em «Sobre».</p></noscript>"
)


def pagina_de_consulta() -> str:
    """Return the page where any act is consulted by organ and territory."""
    body = (
        "<h1>Explorar resultados</h1>"
        '<p class="lead">Escolha a eleição, o ato, o órgão e o território. O endereço da página '
        "guarda a escolha, para a poder partilhar.</p>"
        f'<div id="consulta" class="consulta">{_SEM_SCRIPT}</div>'
    )
    return pagina(
        "Explorar resultados",
        body,
        descricao="Resultados de qualquer ato eleitoral, por órgão e por território, com filtros.",
        atual="consulta.html",
    )


def pagina_de_listas(com_pessoas: bool) -> str:
    """Return the page that shows the lists and the elected of a territory.

    It is the consultation with one more view. The names are on a page of
    their own so that it can ask search engines not to index it.
    """
    intro = (
        '<p class="lead">Nomes que as fontes oficiais publicam nas listas de candidatos e nos '
        "mapas de eleitos, por ato, órgão e território. "
        '<a href="pessoas.html">Procurar por nome</a> · '
        '<a href="privacidade.html">Privacidade e retificação</a>.</p>'
        if com_pessoas
        else '<p class="lead">Esta versão do sítio foi construída sem as listas de candidatos.</p>'
    )
    view = f'<div id="consulta" class="consulta" data-nomes="sim">{_SEM_SCRIPT}</div>'
    body = f"<h1>Listas e eleitos</h1>{intro}{view if com_pessoas else ''}"
    return pagina("Listas e eleitos", body, seccao="pessoas.html", indexar=False)


def _curto(tipo: str, quando: str, nome: str) -> str:
    """Return the everyday name of an act, with the round where there were two."""
    volta = re.search(r"\((primeira|segunda) volta\)", nome)
    suffix = f", {VOLTAS[volta.group(1)]} volta" if volta else ""
    return f"{CURTOS.get(tipo, tipo)} de {quando[-4:]}{suffix}"


def pagina_inicial(atos: Sequence[tuple[str, str, str, str]], linhas: int) -> str:
    """Return the first page; ``atos`` are (act, family, date in words, name), oldest first."""
    cards, latest = [], {}
    for tipo, label in TIPOS:
        mine = [ato for ato in atos if ato[1] == tipo]
        if not mine:
            continue
        ato_id, _, when, _ = latest[tipo] = mine[-1]
        first, last = mine[0][2][-4:], when[-4:]
        years = first if first == last else f"{first} a {last}"
        count = f"{len(mine)} {'ato' if len(mine) == 1 else 'atos'}"
        cards.append(
            f'<li class="cartao-tipo"><h2><a href="atos.html?tipo={escape(tipo)}">{escape(label)}</a></h2>'
            f'<p class="menor">{count} · {years}</p>'
            f'<p>Mais recente: <a href="atos/{escape(ato_id)}.html">{escape(when)}</a></p></li>'
        )
    shortcuts = "".join(
        f'<li><a href="{href}">{escape(label)}</a></li>'
        for href, label in (
            *(
                (f"atos/{escape(latest[t][0])}.html", _curto(t, latest[t][2], latest[t][3]))
                for t in ("AR", "AL", "PR")
                if t in latest
            ),
            ("territorios.html?q=Lisboa", "Lisboa"),
            ("territorios.html?q=Porto", "Porto"),
        )
    )
    intro = (
        '<div class="abertura"><h1>Como votou a sua freguesia?</h1>'
        '<p class="lead">Os resultados das eleições e dos referendos em Portugal desde 25 de abril '
        "de 1974, até à freguesia onde a fonte os dá.</p>"
        '<form class="procura grande" role="search" id="procura-inicial" action="territorios.html">'
        '<label for="q" class="oculto">Procurar uma eleição, um território ou um partido</label>'
        f'{_icone("lupa")}<input id="q" name="q" type="search" autocomplete="off" '
        'placeholder="Concelho, freguesia, partido ou eleição">'
        "<button>Procurar</button></form>"
        f'<ul class="atalhos" aria-label="Exemplos">{shortcuts}</ul></div>'
    )
    promise = (
        '<p class="promessa">'
        f"<strong>{len(atos)} atos eleitorais e {numero(linhas)} resultados por território.</strong> "
        "Cada número vem de uma fonte oficial identificada, e o que não existe nas fontes está dito "
        'em <a href="cobertura.html">Cobertura</a>.</p>'
    )
    return pagina(
        "Início",
        f'{intro}<ul class="tipos">{"".join(cards)}</ul>{promise}',
        descricao="Resultados de todas as eleições e referendos em Portugal desde 1974.",
        atual="index.html",
    )


def atos_carregados(atos: Sequence[tuple[str, str, str, str]], raiz: str = "") -> str:
    """Return every loaded act by family, each a link to its page; ``atos`` as for the first page."""
    rows = []
    for tipo, _ in TIPOS:
        mine = [ato for ato in atos if ato[1] == tipo]
        if not mine:
            continue
        labels = []
        for _, _, when, name in mine:
            volta = re.search(r"\((primeira|segunda) volta\)", name)
            labels.append(when[-4:] + (f" ({VOLTAS[volta.group(1)]})" if volta else ""))
        # two acts of one family in one year are told apart by their day
        labels = [
            when if labels.count(label) > 1 else label
            for label, (_, _, when, _) in zip(labels, mine, strict=True)
        ]
        family = escape(CURTOS.get(tipo, tipo))
        links = "".join(
            f'<li><a href="{raiz}atos/{escape(ato_id)}.html">'
            f'<span class="oculto">{family}, </span>{escape(label)}</a></li>'
            for label, (ato_id, _, _, _) in zip(labels, mine, strict=True)
        )
        rows.append(
            f'<div><dt>{family} <span class="menor">{len(mine)}</span></dt>'
            f"<dd><ul>{links}</ul></dd></div>"
        )
    return (
        f"<p>Os {len(atos)} atos que o sítio tem, por tipo de eleição; cada um leva à sua página.</p>"
        f'<dl class="carregados">{"".join(rows)}</dl>'
    )


def pagina_de_atos(atos: Sequence[tuple[str, str, str, str]]) -> str:
    """Return the list of every act by year, newest first; ``atos`` as for the first page."""
    years: dict[str, list[str]] = {}
    for ato_id, tipo, when, name in reversed(atos):
        day, _, year = when.rpartition(" de ")
        short = _curto(tipo, when, name).replace(f" de {year}", "", 1)
        years.setdefault(year, []).append(
            f'<li data-tipo="{escape(tipo)}"><a href="atos/{escape(ato_id)}.html">'
            f'<strong>{escape(short)}</strong> <span class="menor">{escape(day)}</span></a></li>'
        )
    body = "".join(
        f'<section class="ano"><h2>{year}</h2><ul>{"".join(items)}</ul></section>'
        for year, items in years.items()
    )
    return pagina(
        "Eleições",
        f'<h1>Eleições</h1><p class="lead">{len(atos)} atos eleitorais, do mais recente para o mais '
        "antigo. Cada um tem o resultado, a consulta por território e as fontes.</p>"
        '<div id="filtros-atos" class="segmentos so-com-script" role="group" '
        'aria-label="Tipo de eleição"></div>'
        f'<div id="atos" class="cronologia">{body}</div>',
        descricao="Todos os atos eleitorais em Portugal desde 1974, por ano.",
        atual="atos.html",
    )


def _limites(origens: Sequence[Origem]) -> str:
    """Return the section of the page of sources about the boundaries of the maps."""
    if not origens:
        return ""
    rows = "".join(
        f"<tr><td>CAOP {escape(origem.edicao)}</td><td>Direção-Geral do Território</td>"
        f'<td><a href="{escape(origem.url)}" rel="noopener noreferrer">'
        f"{escape(origem.url.rsplit('/', 1)[-1])}</a></td>"
        f"<td>{escape(origem.consultado)}</td></tr>"
        for origem in origens
    )
    return (
        '<h2 id="limites">Limites dos mapas</h2><p>Os mapas são desenhados com a Carta '
        "Administrativa Oficial de Portugal (CAOP), da Direção-Geral do Território, sob licença "
        "CC BY 4.0. A geometria foi simplificada por este projeto, e as partes de um território a "
        "mais de 50 km da sua parte principal (as ilhas Selvagens) não são desenhadas; os limites "
        "são os da edição indicada em cada mapa, que podem diferir dos da data do ato.</p>"
        f'{rolar("Ficheiros dos limites dos mapas")}<table><thead><tr><th scope="col">Edição</th>'
        '<th scope="col">Entidade</th><th scope="col">Ficheiro</th>'
        f'<th scope="col">Consultado em</th></tr></thead><tbody>{rows}</tbody></table></div>'
    )


_DOCUMENTOS_DO_INE = {
    "ine-1960-2021": "Código da Divisão Administrativa: comparação das listas de 1960 a 2021",
    "ine-2025": "Código da Divisão Administrativa: lista de 2025",
    "ine-2013": "Correspondência das freguesias na reorganização de 2013",
    "ine-2025-a": "Correspondência de 2025 entre as freguesias extintas e as novas",
    "ine-2025-b": "Correspondência de 2025 entre as freguesias anteriores a 2013 e as repostas",
}


def _correspondencia(documentos: Sequence[tuple[str, str, str]]) -> str:
    """Return the section of the page of sources about the territories across acts."""
    if not documentos:
        return ""
    rows = "".join(
        f"<tr><td>{escape(_DOCUMENTOS_DO_INE.get(papel, papel))}</td>"
        "<td>Instituto Nacional de Estatística</td>"
        f'<td><a href="{escape(url)}" rel="noopener noreferrer">endereço</a></td>'
        f"<td>{escape(consultado)}</td></tr>"
        for papel, url, consultado in documentos
    )
    return (
        '<h2 id="territorios">Territórios entre atos</h2><p>A evolução de um território de ato '
        "para ato segue os documentos do Instituto Nacional de Estatística que dizem que "
        "território de uma lista é que território da seguinte: os códigos mudam, e um código "
        "sozinho não liga dois atos. As uniões de 2013 e as freguesias repostas em 2025 são "
        "territórios diferentes dos que as antecederam: os seus resultados nunca são somados nem "
        "repartidos.</p>"
        f"{rolar('Documentos da correspondência entre territórios')}<table><thead><tr>"
        '<th scope="col">Documento</th><th scope="col">Entidade</th><th scope="col">Origem</th>'
        f'<th scope="col">Consultado em</th></tr></thead><tbody>{rows}</tbody></table></div>'
    )


def pagina_de_fontes(
    atos: Iterable[tuple[str, str, Sequence[Fonte]]],
    origens: Sequence[Origem] = (),
    documentos: Sequence[tuple[str, str, str]] = (),
) -> str:
    """Return the page that lists every source of every act, of the maps and of the histories."""
    rows = []
    for ato_id, name, fontes in atos:
        rows.extend(
            f'<tr><td><a href="atos/{escape(ato_id)}.html">{escape(name)}</a></td>'
            f"<td>{escape(fonte.entidade)}"
            + ("" if fonte.oficial else ' <strong class="selo">não oficial</strong>')
            + f"</td><td>{escape(fonte.titulo)}</td>"
            f"<td>{escape(APURAMENTO.get(fonte.apuramento or '', '—'))}</td>"
            f'<td><a href="{escape(fonte.url)}" rel="noopener noreferrer">endereço</a></td>'
            f"<td>{escape(fonte.consultado)}</td></tr>"
            for fonte in fontes
        )
    body = (
        '<h1>Fontes</h1><h2 id="por-ato">Fontes por ato</h2><p>Todas as fontes usadas, por ato. Os ficheiros originais não são '
        "redistribuídos: cada linha diz de onde vieram e quando foram consultados. As fontes "
        "comunitárias, quando existirem, levam o selo «não oficial».</p>"
        f'{rolar("Fontes por ato")}<table><thead><tr><th scope="col">Ato</th><th scope="col">Entidade</th>'
        '<th scope="col">Fonte</th><th scope="col">Apuramento</th><th scope="col">Origem</th>'
        f'<th scope="col">Consultada em</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        + _limites(origens)
        + _correspondencia(documentos)
    )
    index = [("por-ato", "Fontes por ato")]
    if origens:
        index.append(("limites", "Limites dos mapas"))
    if documentos:
        index.append(("territorios", "Territórios entre atos"))
    return pagina_de_dados(
        "Fontes", body, index, descricao="Fontes oficiais de cada ato.", atual="fontes.html"
    )


def pagina_dinamica(
    titulo: str,
    introducao: str,
    identificador: str,
    *,
    atual: str,
    indexar: bool = True,
    so_com_script: bool = False,
    ligacoes: str = "",
    detalhe: str = "",
) -> str:
    """Return a page that a script fills: a search box, its filters and an empty region.

    ``introducao`` is one sentence. ``ligacoes`` are links shown under it, and
    ``detalhe`` what else there is to say of the page, which opens in a side panel.

    With ``so_com_script`` the form starts disabled and the script enables it,
    so that what is typed can never be sent to the server as a query string.
    """
    off = " disabled" if so_com_script else ""
    pointers, panel = [ligacoes] if ligacoes else [], ""
    if detalhe:
        button, panel = gaveta(f"sobre-{identificador}", "Sobre esta página", titulo, detalhe)
        pointers.append(button)
    under = f'<p class="apontadores">{" · ".join(pointers)}</p>{panel}' if pointers else ""
    body = (
        f"<h1>{escape(titulo)}</h1>{introducao}{under}"
        f'<form class="procura" role="search" id="procura-{identificador}">'
        f'<label for="q">Procurar</label>'
        f'<input id="q" name="q" type="search" autocomplete="off"{off}>'
        f"<button{off}>Procurar</button></form>"
        f'<div id="filtros-{identificador}" class="filtros"></div>'
        f'<div id="{identificador}" aria-live="polite">'
        "<noscript><p>Esta página precisa de JavaScript.</p></noscript></div>"
    )
    return pagina(titulo, body, atual=atual, indexar=indexar)
