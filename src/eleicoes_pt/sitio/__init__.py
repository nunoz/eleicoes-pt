"""Static site: pages and data files written from the processed tables.

    eleicoes-pt site            write the site to ``site/dist``

The site is plain files: HTML pages, one style sheet, a few script modules and
JSON documents. It needs no server code and loads nothing from other hosts. It is
written from the processed tables and from the documents under ``docs/``, so
it says what the data set says and nothing more.
"""

from __future__ import annotations

import posixpath
import re
import shutil
from importlib import resources
from pathlib import Path

from eleicoes_pt import correspondencia
from eleicoes_pt.atos import ATOS, ORGAOS
from eleicoes_pt.sitio import dados, identidades, mapas, markdown, paginas, pessoas
from eleicoes_pt.sitio.dados import SitioError
from eleicoes_pt.sitio.dados import nome_seguro as _nome

__all__ = ["SitioError", "construir"]

MARCA = ".eleicoes-pt-site"  # says a folder was written by this command
_DOCUMENTOS = {
    "docs/coverage.md": "cobertura.html",
    "docs/privacy.md": "privacidade.html",
    "docs/quality/README.md": "qualidade/index.html",
}
# Pages of the site that a document may link to by their own name.
_PAGINAS = frozenset({"consulta.html"})
SOBRE = """# Sobre

Este sítio mostra o conjunto de dados aberto **eleicoes-pt**: os resultados de todos os atos
eleitorais em Portugal desde 25 de abril de 1974 que as fontes oficiais publicam em formato
legível, até ao território mais pequeno que cada fonte dá.

## Como ler os resultados

- Cada número é o que a fonte publica. Nada é estimado nem recalculado; as percentagens e a
  abstenção (inscritos menos votantes) que o sítio mostra são calculadas no navegador a partir
  desses números e servem só para leitura.
- Em [Explorar resultados](consulta.html) escolhe-se a eleição, o ato, o órgão e o território; as
  tabelas ordenam-se pelo cabeçalho e descarregam-se em CSV, com a fonte em cada linha.
- Na evolução entre atos, cada sigla é a que a fonte escreve: uma coligação ou uma mudança de nome
  é outra lista. Destacar um partido realça também as coligações em que entrou, sem somar votos.
- Junto de cada resultado está a fonte de onde veio. Quando há apuramento provisório e definitivo
  para o mesmo território, mostra-se o definitivo e os dois ficam no conjunto de dados.
- O que as fontes não publicam está em [Cobertura](docs/coverage.md), como lacuna. As incoerências
  das próprias fontes estão nos [relatórios de qualidade](docs/quality/README.md).

## Dados para descarregar

As tabelas completas (Parquet) são publicadas nas
[versões do repositório](https://github.com/nunoz/eleicoes-pt/releases). Os ficheiros originais das
fontes não são redistribuídos: o manifesto diz de onde veio cada um, com data e soma de controlo.

## Licenças

- Compilação e acrescentos do projeto: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.pt),
  com atribuição a cada fonte.
- Código: licença MIT.
- Os nomes de candidatos são dados pessoais publicados pelas fontes oficiais; a licença não concede
  direitos sobre eles. Ver [Privacidade e retificação](docs/privacy.md).

## Erros e contacto

Um erro nos dados ou no sítio comunica-se no
[repositório](https://github.com/nunoz/eleicoes-pt/issues). Um pedido sobre dados pessoais segue o
processo descrito em [Privacidade e retificação](docs/privacy.md).
"""


def _ligar(origem: str, raiz: str) -> markdown.Ligacao:
    """Return how the links of a document of the repository are written in the site."""

    def ligar(url: str) -> str:
        if re.match(r"[a-z][a-z0-9+.-]*:", url, re.IGNORECASE) or url.startswith("#"):
            return url
        path, _, fragment = url.partition("#")
        target = posixpath.normpath(posixpath.join(posixpath.dirname(origem), path))
        if target.startswith(".."):
            return paginas.REPOSITORIO
        anchor = f"#{fragment}" if fragment else ""
        if target in _DOCUMENTOS:
            return raiz + _DOCUMENTOS[target] + anchor
        if target in _PAGINAS:
            return raiz + target + anchor
        report = re.fullmatch(r"docs/quality/([a-z0-9-]+)\.md", target)
        if report is not None:
            return f"{raiz}qualidade/{report.group(1)}.html{anchor}"
        return f"{paginas.REPOSITORIO}/blob/main/{target}{anchor}"

    return ligar


def _nossa(folder: Path) -> bool:
    """Say whether a folder may be cleared: absent, empty or written by this command."""
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise SitioError(f"{folder}: not a folder")
    if not folder.exists() or not any(folder.iterdir()):
        return True
    return (folder / MARCA).is_file() and not (folder / ".git").exists()


def _verificar_saida(out: Path, guardar: tuple[Path, ...]) -> None:
    """Refuse an output folder that holds anything this command did not write."""
    if not _nossa(out):
        raise SitioError(f"{out}: not empty and not written by this command; refusing to clear it")
    resolved = out.resolve()
    for other in (*guardar, Path.cwd()):
        if other.resolve().is_relative_to(resolved):
            raise SitioError(f"{out}: holds {other}; refusing to clear it")


def _escrever(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _recursos(out: Path) -> None:
    source = resources.files("eleicoes_pt.sitio") / "assets"
    for item in source.iterdir():
        if item.is_file():
            target = out / "assets" / item.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(item.read_bytes())


def _pagina_de_documento(
    titulo: str,
    texto: str,
    origem: str,
    *,
    raiz: str = "",
    atual: str = "",
    antes: tuple[str, str, str] | None = None,
) -> str:
    """Return the page of a document of the project, with the index of its sections.

    ``antes`` is a section the site adds before the first of the document: its
    anchor, its title and its content.
    """
    titulos: list[markdown.Titulo] = []
    html = markdown.para_html(texto, _ligar(origem, raiz), titulos=titulos)
    index = [(anchor, text) for level, anchor, text in titulos if level == 2]
    if antes is not None:
        anchor, title, content = antes
        if any(anchor == taken for _, taken, _ in titulos):
            raise SitioError(f"{origem}: has a heading named as the section the site adds")
        head, mark, rest = html.partition("<h2")
        html = f'{head}<h2 id="{anchor}">{title}</h2>{content}\n{mark}{rest}'
        index.insert(0, (anchor, title))
    return paginas.pagina_de_dados(titulo, html, index, raiz=raiz, atual=atual)


def _documentos(docs: Path, out: Path, atos: list[tuple[str, str, str, str]]) -> int:
    """Write the pages made from the documents of the repository; return how many.

    The page of coverage opens with the acts the site has, by family.
    """
    written = 0
    for origem, destino in _DOCUMENTOS.items():
        source = docs.parent / origem
        if not source.is_file():
            raise SitioError(f"{origem}: missing")
        raiz = "../" * destino.count("/")
        text = source.read_text(encoding="utf-8")
        title = text.lstrip("# ").splitlines()[0]
        loaded = (
            ("atos-carregados", "Atos carregados", paginas.atos_carregados(atos, raiz))
            if destino == "cobertura.html"
            else None
        )
        page = _pagina_de_documento(title, text, origem, raiz=raiz, atual=destino, antes=loaded)
        _escrever(out / destino, page)
        written += 1
    for source in sorted((docs / "quality").glob("*.md")):
        if source.name == "README.md":
            continue
        origem = f"docs/quality/{source.name}"
        text = source.read_text(encoding="utf-8")
        title = text.lstrip("# ").splitlines()[0]
        page = _pagina_de_documento(title, text, origem, raiz="../", atual="qualidade/index.html")
        _escrever(out / "qualidade" / f"{_nome(source.stem)}.html", page)
        written += 1
    about = _pagina_de_documento("Sobre", SOBRE, "SOBRE.md", atual="sobre.html")
    _escrever(out / "sobre.html", about)
    return written + 1


def _dinamicas(out: Path, com_pessoas: bool, com_freguesias: bool) -> None:
    alcance = (
        "Mostra-se o histórico de cada território em todos os atos, seguindo-o pelos códigos que "
        "teve; os territórios que só uma fonte define (consulados, países) abrem no ato mais "
        "recente em que existem."
        if com_freguesias
        else "Para os concelhos e acima mostra-se o histórico em todos os atos; para as "
        "freguesias, o ato mais recente em que existem."
    )
    _escrever(
        out / "territorios.html",
        paginas.pagina_dinamica(
            "Territórios",
            '<p class="lead">Procure um distrito, uma região, um concelho ou uma freguesia.</p>',
            "territorios",
            atual="territorios.html",
            detalhe=f"<p>{alcance}</p>",
        ),
    )
    _escrever(
        out / "partidos.html",
        paginas.pagina_dinamica(
            "Partidos e listas",
            '<p class="lead">Votos e mandatos de cada partido, coligação ou grupo de cidadãos no resultado '
            "mais abrangente de cada ato.</p>",
            "partidos",
            atual="partidos.html",
            detalhe="<p>As várias grafias de uma sigla estão juntas; os votos são os que cada fonte "
            "publica, e nenhum é somado.</p>",
        ),
    )
    if not com_pessoas:
        # No search box: its script would ask for an index that was not written.
        _escrever(
            out / "pessoas.html",
            paginas.pagina(
                "Candidatos",
                "<h1>Candidatos</h1>"
                "<p>Esta versão do sítio foi construída sem as listas de candidatos.</p>",
                atual="pessoas.html",
                indexar=False,
            ),
        )
        return
    people = (
        '<p class="lead">Nomes que as fontes oficiais publicam nas listas de candidatos e nos '
        "mapas de eleitos.</p>"
    )
    _escrever(
        out / "pessoas.html",
        paginas.pagina_dinamica(
            "Candidatos",
            people,
            "pessoas",
            atual="pessoas.html",
            indexar=False,
            so_com_script=True,
            ligacoes='<a href="listas.html">Listas e eleitos por ato e território</a> · '
            '<a href="privacidade.html">Privacidade e retificação</a>',
            detalhe="<p>A ligação das candidaturas de uma pessoa entre atos é automática e "
            "prudente: em caso de dúvida, não liga.</p>",
        ),
    )


def construir(data: Path, docs: Path, out: Path, *, com_pessoas: bool = True) -> dict[str, int]:
    """Write the whole site to ``out``; return what was written, by kind.

    Without ``com_pessoas`` no list of candidates is written. The candidates
    for President are the options of those acts and are part of the results.
    """
    ids = dados.atos_construidos(data)
    if not ids:
        raise SitioError("no act is built; run `eleicoes-pt build <act>` first")
    _verificar_saida(out, (data, docs))
    # Written beside the output and swapped in at the end: a run that fails
    # leaves the previous site as it was, never half a site.
    novo = out.with_name(out.name + ".novo")
    if not _nossa(novo):
        raise SitioError(f"{novo}: not written by this command; remove it")
    shutil.rmtree(novo, ignore_errors=True)
    try:
        counts = _escrever_sitio(data, docs, novo, ids, com_pessoas)
    except BaseException:
        shutil.rmtree(novo, ignore_errors=True)
        raise
    if out.exists():
        shutil.rmtree(out)
    novo.rename(out)
    return counts


def _escrever_sitio(
    data: Path, docs: Path, out: Path, ids: list[str], com_pessoas: bool
) -> dict[str, int]:
    out.mkdir(parents=True)
    (out / MARCA).write_text("Written by `eleicoes-pt site`; the folder is cleared on every run.\n")
    (out / ".nojekyll").write_text("")
    _recursos(out)
    try:
        ligacoes = correspondencia.ler(data)
        linhagens = correspondencia.linhagens(ligacoes) if ligacoes else None
        documentos = correspondencia.origens(data) if ligacoes else []
    except correspondencia.CorrespondenciaError as error:
        raise SitioError(f"territories across lists: {error}") from error
    acumulado = dados.Acumulado(linhagens)
    indice: list[tuple[str, str, str, str]] = []
    fontes: list[tuple[str, str, tuple[dados.Fonte, ...]]] = []
    resumo: dict[str, list[object]] = {}
    counts = {"atos": 0, "documentos": 0, "resultados": 0}
    gente = pessoas.ler(data) if com_pessoas else None
    limites = mapas.ler(data)
    siglas = identidades.ler(data)
    listas = out / "dados" / "pessoas" / "listas"
    for ato_id in ids:
        ato = dados.ler_ato(ato_id, data)
        if siglas is not None:
            siglas.juntar(ato)
        for name, document in dados.documentos(ato).items():
            orgao, _, part = name.partition("/")
            dados.escrever(
                out / "dados" / "atos" / _nome(ato_id) / _nome(orgao) / f"{_nome(part)}.json",
                document,
            )
            counts["documentos"] += 1
        report = (docs / "quality" / f"{ato_id}.md").is_file()
        page = paginas.pagina_do_ato(ato, com_relatorio=report, com_pessoas=gente is not None)
        _escrever(out / "atos" / f"{ato_id}.html", page)
        acumulado.juntar(ato)
        indice.append((ato_id, ato.tipo, paginas.dia(ato), ato.designacao))
        fontes.append((ato_id, ato.designacao, ato.fontes))
        resumo[ato_id] = [
            ato.designacao,
            ato.data.isoformat(),
            ato.tipo,
            list(ato.orgaos),
            {f.fonte_id: [f"{f.entidade} — {f.titulo}", f.oficial] for f in ato.fontes},
            # the levels at which each organ has lists of names; empty in a site without them
            pessoas.escrever_listas(ato, gente, listas) if gente else {},
            # the layers of the map the act has boundaries for; empty where none were built
            mapas.escrever_guia(ato, limites, out) if limites else [],
            # the date of the list of territories the act uses: the histories go by it
            ATOS[ato_id].territorio_data.isoformat(),
        ]
        counts["atos"] += 1
        counts["resultados"] += len(ato.resultados)
    nomes = {codigo: orgao.nome for codigo, orgao in ORGAOS.items()}
    tipos = [list(tipo) for tipo in paginas.TIPOS]
    dados.escrever(out / "dados" / "atos.json", {"atos": resumo, "orgaos": nomes, "tipos": tipos})
    dados.escrever(out / "dados" / "territorios.json", [*acumulado.territorios.values()])
    dados.escrever(
        out / "dados" / "partidos.json",
        {
            "listas": [
                {"id": lista.chave, "nome": lista.nome}
                | ({"tipo": lista.tipo} if lista.tipo else {})
                | (siglas.descrever(lista.chave) if siglas is not None else {})
                for lista in acumulado.listas.values()
            ],
            "linhas": acumulado.partidos,
        },
    )
    acumulado.fechar()
    dados.escrever(out / "dados" / "linhagens.json", acumulado.guia())
    for tid, history in acumulado.historico.items():
        dados.escrever(out / "dados" / "historico" / f"{_nome(tid)}.json", history)
    counts["historicos"] = len(acumulado.historico)
    counts["pessoas"] = pessoas.escrever_pessoas(gente, out / "dados" / "pessoas") if gente else 0
    _escrever(out / "index.html", paginas.pagina_inicial(indice, counts["resultados"]))
    _escrever(out / "atos.html", paginas.pagina_de_atos(indice))
    counts["limites"] = mapas.copiar(limites, data, out) if limites else 0
    origens = mapas.origens(limites, data) if limites else []
    _escrever(out / "fontes.html", paginas.pagina_de_fontes(fontes, origens, documentos))
    _escrever(out / "consulta.html", paginas.pagina_de_consulta())
    _escrever(out / "listas.html", paginas.pagina_de_listas(gente is not None))
    _dinamicas(out, gente is not None, ligacoes is not None)
    counts["paginas"] = counts["atos"] + _documentos(docs, out, indice) + 8
    # The pages of names stay open to crawlers so that they read their noindex.
    _escrever(out / "robots.txt", "User-agent: *\nDisallow: /dados/pessoas/\n")
    return counts
