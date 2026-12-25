"""The pages of the site: plain HTML, in Portuguese, written with escaped text.

Every page is a whole document with the same header, navigation and footer.
No page has inline scripts or styles: the content security policy in its head
allows only the site's own files. What a page shows without scripts is real
content; the scripts add search and the walk through territories.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from html import escape

from eleicoes_pt.atos import MESES, ORGAOS
from eleicoes_pt.sitio.dados import Ato, Fonte, Linha, cobertura
from eleicoes_pt.sitio.mapas import Origem
from eleicoes_pt.sitio.markdown import rolar

NOME = "Eleições em Portugal"
REPOSITORIO = "https://github.com/nunoz/eleicoes-pt"
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'self'"
)
NAVEGACAO = (
    ("index.html", "Atos eleitorais"),
    ("consulta.html", "Consultar"),
    ("territorios.html", "Territórios"),
    ("partidos.html", "Partidos e listas"),
    ("pessoas.html", "Candidatos"),
    ("fontes.html", "Fontes"),
    ("cobertura.html", "Cobertura"),
    ("qualidade/index.html", "Qualidade"),
    ("sobre.html", "Sobre"),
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


def pagina(
    titulo: str,
    corpo: str,
    *,
    raiz: str = "",
    descricao: str = "",
    indexar: bool = True,
    atual: str = "",
) -> str:
    """Return a whole page; ``raiz`` is the relative path from it to the site's root."""
    links = "".join(
        f'<li><a href="{raiz}{href}"{' aria-current="page"' if href == atual else ""}>'
        f"{escape(label)}</a></li>"
        for href, label in NAVEGACAO
    )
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
<link rel="stylesheet" href="{raiz}assets/estilo.css">
<link rel="icon" type="image/svg+xml" href="{raiz}assets/icone.svg">
</head>
<body data-raiz="{raiz}">
<a class="saltar" href="#conteudo">Saltar para o conteúdo</a>
<header class="topo">
<p class="marca"><a href="{raiz}index.html">{NOME} <span>desde 1974</span></a></p>
<nav aria-label="Principal"><ul>{links}</ul></nav>
</header>
<main id="conteudo">
{corpo}
</main>
<footer class="rodape">
<p>Dados de fontes oficiais, identificadas junto de cada resultado. Compilação sob
<a href="https://creativecommons.org/licenses/by/4.0/deed.pt" rel="noopener noreferrer">CC BY 4.0</a>;
código sob licença MIT. <a href="{raiz}privacidade.html">Privacidade e retificação</a> ·
<a href="{REPOSITORIO}" rel="noopener noreferrer">Repositório</a></p>
</footer>
<script type="module" src="{raiz}assets/app.js"></script>
</body>
</html>
"""


def _fonte_texto(fonte: Fonte) -> str:
    """Return how a source is named next to a result, as plain text."""
    kind = f", apuramento {APURAMENTO[fonte.apuramento]}" if fonte.apuramento in APURAMENTO else ""
    mark = "" if fonte.oficial else " (fonte não oficial)"
    return f"{fonte.entidade} — {fonte.titulo}{kind}{mark}"


def _fonte_curta(fonte: Fonte) -> str:
    kind = f", apuramento {APURAMENTO[fonte.apuramento]}" if fonte.apuramento in APURAMENTO else ""
    mark = "" if fonte.oficial else ' <strong class="selo">fonte não oficial</strong>'
    return f"{escape(fonte.entidade)} — {escape(fonte.titulo)}{kind}{mark}"


def _resumo(ato: Ato, orgao: str, row: Linha) -> str:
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
    head = f'<th scope="col">{OPCAO.get(ato.tipo, "Lista")}</th>'
    head += '<th scope="col" class="n">Votos</th><th scope="col" class="n">% dos votantes</th>'
    head += '<th scope="col" class="n">Mandatos</th>' if seats else ""
    body = "".join(
        "<tr>"
        f'<th scope="row">{escape(str(option["sigla"]) or "(sem sigla)")}'
        + (
            f' <span class="menor">{escape(str(option["denominacao"]))}</span>'
            if option["denominacao"]
            else ""
        )
        + f'</th><td class="n">{numero(option["votos"])}</td>'
        f'<td class="n">{percentagem(option["votos"], row["votantes"])}</td>'
        + (f'<td class="n">{numero(option["mandatos"])}</td>' if seats else "")
        + "</tr>"
        for option in options
    )
    figures = "".join(
        f"<div><dt>{label}</dt><dd>{numero(row[key])}</dd></div>"
        for key, label in (
            ("inscritos", "Inscritos"),
            ("votantes", "Votantes"),
            ("brancos", "Brancos"),
            ("nulos", "Nulos"),
            ("mandatos", "Mandatos"),
        )
        if row[key] is not None
    )
    note = f'<p class="nota">{escape(str(row["mensagem"]))}</p>' if row["mensagem"] else ""
    source = (
        f'<p class="fonte">Fonte: <a href="#fontes">{_fonte_curta(fonte)}</a></p>'
        if fonte is not None
        else ""
    )
    return (
        f'<section class="resumo"><h3>{escape(place.nome)} '
        f'<span class="menor">{escape(NIVEIS.get(place.nivel, place.nivel))}</span></h3>'
        f'<dl class="numeros">{figures}</dl>{note}'
        f"{rolar(f'Votos em {place.nome}')}<table>"
        f'<caption class="oculto">Votos em {escape(place.nome)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>{source}</section>"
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
        "<h3>Que fonte dá o quê</h3>"
        f'{rolar("Que fonte dá o quê")}<table><thead><tr><th scope="col">Órgão</th><th scope="col">Nível</th>'
        '<th scope="col">Fonte</th><th scope="col" class="n">Territórios</th></tr></thead>'
        f"<tbody>{cover}</tbody></table></div></section>"
    )


def pagina_do_ato(ato: Ato, *, com_relatorio: bool, com_pessoas: bool = True) -> str:
    """Return the page of one act; it lives in ``atos/``.

    Without ``com_pessoas`` the page does not point to lists the site does not have.
    """
    parts = [f"<h1>{escape(ato.designacao)}</h1>"]
    if dia(ato) not in ato.designacao:
        parts.append(f'<p class="menor">{dia(ato)}</p>')
    for orgao in ato.orgaos:
        parts.append(f"<h2>{escape(ORGAOS[orgao].nome)}</h2>")
        parts.extend(_resumo(ato, orgao, row) for row in ato.raizes(orgao))
    parts.append(
        "<section><h2>Por território</h2>"
        "<p>Escolha o órgão e o território; os indicadores, a lista de territórios e a evolução "
        "acompanham a escolha, e o endereço da página guarda-a.</p>"
        f'<div id="consulta" class="consulta" data-ato="{escape(ato.ato_id)}" data-nivel="3">'
        f"{_SEM_SCRIPT}</div>"
        "</section>"
    )
    parts.append(_fontes_do_ato(ato))
    extra = []
    if com_relatorio:
        extra.append(
            f'<a href="../qualidade/{escape(ato.ato_id)}.html">Relatório de qualidade deste ato</a>'
        )
    if ato.candidaturas and com_pessoas:
        extra.append(
            f"{numero(ato.candidaturas)} candidaturas com nome: "
            f'<a href="../listas.html?ato={escape(ato.ato_id)}">ver por território</a> ou '
            '<a href="../pessoas.html">procurar por nome</a>'
        )
    if extra:
        parts.append("<p>" + " · ".join(extra) + "</p>")
    return pagina(
        ato.designacao,
        "\n".join(parts),
        raiz="../",
        descricao=f"Resultados e fontes: {ato.designacao}.",
    )


_SEM_SCRIPT = (
    "<noscript><p>A consulta por território precisa de JavaScript. Os mesmos dados estão nos "
    "ficheiros descritos em «Sobre».</p></noscript>"
)


def pagina_de_consulta() -> str:
    """Return the page where any act is consulted by organ and territory."""
    body = (
        "<h1>Consultar resultados</h1>"
        '<p class="lead">Escolha a eleição, o ato, o órgão e o território. O endereço da página '
        "guarda a escolha, para a poder partilhar.</p>"
        f'<div id="consulta" class="consulta">{_SEM_SCRIPT}</div>'
    )
    return pagina(
        "Consultar resultados",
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
    return pagina("Listas e eleitos", body, atual="pessoas.html", indexar=False)


def pagina_inicial(atos: Sequence[tuple[str, str, str, str]], linhas: int) -> str:
    """Return the first page; ``atos`` are (act, family, date in words, name), oldest first."""
    groups = []
    for tipo, label in TIPOS:
        mine = [ato for ato in atos if ato[1] == tipo]
        if not mine:
            continue
        items = "".join(
            f'<li><a href="atos/{escape(ato_id)}.html">{escape(when)}</a></li>'
            for ato_id, _, when, _ in reversed(mine)
        )
        groups.append(
            f'<section class="familia"><h2>{escape(label)} <span class="menor">{len(mine)}</span></h2>'
            f"<ul>{items}</ul></section>"
        )
    intro = (
        f"<h1>{NOME} desde 25 de abril de 1974</h1>"
        f'<p class="lead">{len(atos)} atos eleitorais e {numero(linhas)} resultados por território, '
        "até à freguesia onde a fonte os dá. Cada número vem de uma fonte oficial identificada, e "
        'o que não existe nas fontes está dito em <a href="cobertura.html">Cobertura</a>.</p>'
        '<p><a class="botao" href="consulta.html">Consultar resultados com filtros</a></p>'
        '<form class="procura" role="search" id="procura-territorio" action="territorios.html">'
        '<label for="q">Procurar um território</label>'
        '<input id="q" name="q" type="search" autocomplete="off" placeholder="concelho, freguesia, distrito">'
        "<button>Procurar</button></form>"
    )
    return pagina(
        "Atos eleitorais",
        intro + '<div class="familias">' + "".join(groups) + "</div>",
        descricao="Resultados de todas as eleições e referendos em Portugal desde 1974.",
        atual="index.html",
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
        "<h1>Fontes</h1><p>Todas as fontes usadas, por ato. Os ficheiros originais não são "
        "redistribuídos: cada linha diz de onde vieram e quando foram consultados. As fontes "
        "comunitárias, quando existirem, levam o selo «não oficial».</p>"
        f'{rolar("Fontes por ato")}<table><thead><tr><th scope="col">Ato</th><th scope="col">Entidade</th>'
        '<th scope="col">Fonte</th><th scope="col">Apuramento</th><th scope="col">Origem</th>'
        f'<th scope="col">Consultada em</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        + _limites(origens)
        + _correspondencia(documentos)
    )
    return pagina("Fontes", body, descricao="Fontes oficiais de cada ato.", atual="fontes.html")


def pagina_de_documento(titulo: str, html: str, *, raiz: str = "", atual: str = "") -> str:
    """Return a page whose body is a converted document of the project."""
    return pagina(titulo, f'<article class="documento">{html}</article>', raiz=raiz, atual=atual)


def pagina_dinamica(
    titulo: str,
    introducao: str,
    identificador: str,
    *,
    atual: str,
    indexar: bool = True,
    so_com_script: bool = False,
) -> str:
    """Return a page that a script fills: a search box, its filters and an empty region.

    With ``so_com_script`` the form starts disabled and the script enables it,
    so that what is typed can never be sent to the server as a query string.
    """
    off = " disabled" if so_com_script else ""
    body = (
        f"<h1>{escape(titulo)}</h1>{introducao}"
        f'<form class="procura" role="search" id="procura-{identificador}">'
        f'<label for="q">Procurar</label>'
        f'<input id="q" name="q" type="search" autocomplete="off"{off}>'
        f"<button{off}>Procurar</button></form>"
        f'<div id="filtros-{identificador}" class="filtros"></div>'
        f'<div id="{identificador}" aria-live="polite">'
        "<noscript><p>Esta página precisa de JavaScript.</p></noscript></div>"
    )
    return pagina(titulo, body, atual=atual, indexar=indexar)
