"""Build the processed tables of one act from its raw source files.

Steps, each failing loudly rather than guessing:

1. every raw file is checked against ``data/manifest.yaml`` (size and sha256);
2. each source is parsed on its own, into rows that keep where they were read;
3. every row is tied to a territory of the reference list (``territorio``);
4. the tables are written as Parquet under ``data/processed/<ato_id>/``.

Sources are never merged: ``resultado_fonte`` and ``resultado_opcao_fonte``
hold what each source publishes, side by side. ``resultado`` and
``resultado_opcao`` repeat, for each organ and territory, the rows of the
source with precedence (definitive over provisional), and say which one it is.

The output is deterministic: same raw files, same bytes.
"""

from __future__ import annotations

import os
import tempfile
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from functools import partial
from pathlib import Path
from typing import Protocol

import pyarrow as pa
import pyarrow.parquet as pq

from eleicoes_pt import (
    cargos,
    catalogue,
    cne_livro_regional,
    cne_mapa_al_colunas,
    cne_mapa_al_eleitos,
    cne_mapa_nacional,
    cne_mapa_referendo,
    cne_mapa_regional,
    cne_presidentes,
    cne_quadro_ar,
    cne_quadro_pe,
    manifest,
    overrides,
    pessoas,
    sgmai_ar,
    sgmai_candidatos,
    sgmai_estrangeiro,
    sgmai_largo,
    sgmai_referendo,
    sgmai_texto,
    transcricao,
    transcricao_deputados,
)
from eleicoes_pt.atos import ATOS, ORGAOS, Ato
from eleicoes_pt.cne_mapa_al import Correcoes, chave_sigla, normalizar, read_archive
from eleicoes_pt.model import Candidato, Lugar, Parsed, Resultado
from eleicoes_pt.nomes import nome_apresentado
from eleicoes_pt.nomes_trocados import destrocar
from eleicoes_pt.sgmai_al import read_workbook
from eleicoes_pt.territorio import (
    ESTRANGEIRO,
    NIVEIS_ESTRANGEIRO,
    NIVEL_CIRCULO,
    Alias,
    Pedido,
    Referencia,
    Territorio,
    TerritorioError,
    chave_nome,
    read_listas,
    read_revisao,
    territorios_de,
)

Linha = dict[str, object]

# Precedence between sources of the same organ and territory.
PRECEDENCIA = {"definitivo": 2, "provisorio": 1}
# Between two counts of the same kind, the workbook of a repeated vote replaces
# the one of the vote that was annulled (ADR 0018).
REPETICAO = "sgmai-repeticao-europa"
SUBSTITUI = {REPETICAO: "sgmai"}  # the role that replaces, and the one it replaces
# The map published in the Diário da República stands before the table of the
# minutes it is made from, which has no seats: both print the national total.
PUBLICADO = (catalogue.MAPA_NACIONAL,)
# The role whose codes start with the constituency, so that a continent hangs from its own.
ESTRANGEIRO_POR_CIRCULO = "sgmai-estrangeiro"
# What the title of a sheet says when it is of the repeated vote.
TITULO_REPETICAO = "Repetição"

# Titles of the sources, as shown to readers of the data (Portuguese).
TITULOS = {
    "sgmai-cm": "Resultados do escrutínio provisório — Câmara Municipal",
    "sgmai-am": "Resultados do escrutínio provisório — Assembleia Municipal",
    "sgmai-af": "Resultados do escrutínio provisório — Assembleia de Freguesia",
    "cne-mapa": "Mapa oficial dos resultados das eleições gerais dos órgãos das autarquias locais",
    "cne-quadro": "Quadro de resultados por círculo eleitoral — Assembleia da República",
    catalogue.MAPA_ELEITOS: (
        "Mapa oficial dos resultados das eleições gerais dos órgãos das autarquias locais"
    ),
    catalogue.RETIFICACAO_DO_MAPA: (
        "Retificação do mapa oficial dos resultados das eleições gerais dos órgãos das "
        "autarquias locais"
    ),
    catalogue.MAPA_NACIONAL: "Mapa oficial dos resultados da eleição",
    catalogue.MAPA_TRANSCRITO: (
        "Mapa oficial dos resultados da eleição — transcrição de uma imagem, feita pelo projeto"
    ),
    catalogue.QUADRO_EUROPEU: (
        "Resultados oficiais por distrito, região e estrangeiro — ata do apuramento geral"
    ),
    catalogue.RELACAO_NACIONAL: "Relação dos deputados eleitos ao Parlamento Europeu",
    catalogue.MAPA_REFERENDO: "Mapa oficial dos resultados do referendo nacional",
    catalogue.MAPA_REGIONAL: (
        "Mapa oficial dos resultados da eleição da assembleia legislativa da região autónoma"
    ),
    catalogue.MAPA_REGIONAL_IMAGEM: (
        "Mapa oficial dos resultados da eleição da assembleia legislativa da região autónoma "
        "— digitalização sem texto"
    ),
    catalogue.PRESIDENTES: "Relação dos eleitos para presidente da câmara municipal",
    catalogue.LIVRO_REGIONAL: (
        "Resultados eleitorais das assembleias legislativas regionais, 1976–1996 — livro da CNE"
    ),
    catalogue.REFERENDO: "Resultados do referendo nacional — páginas do sítio de resultados",
    catalogue.CANDIDATOS: "Listas de candidatos — sítio de resultados do SGMAI",
    "ine-1960-2021": "Código da Divisão Administrativa — comparação 1960-2021",
    "ine-2025": "Código da Divisão Administrativa — revisão de 2025",
}
# Catalogued files of an act that no parser reads yet: they are listed as sources
# without rows, and the quality report says so.
POR_LER = (catalogue.MAPA_REGIONAL_IMAGEM,)
# Sources that may name who was elected and count no votes.
SEM_CONTAGEM = (
    catalogue.PRESIDENTES,
    catalogue.MAPA_NACIONAL,
    catalogue.MAPA_TRANSCRITO,
    catalogue.RELACAO_NACIONAL,
)
# What is recorded when a source does not say which count it publishes (ADR 0004).
APURAMENTO_OMISSO = {"SGMAI": "provisorio"}
NOTA_SITIO = (
    "As listas vêm do sítio de resultados do SGMAI, que publica o apuramento provisório (ADR 0004)."
)
NOTA_APURAMENTO = (
    "O ficheiro não indica o tipo de apuramento; as folhas do SGMAI são tratadas como "
    "apuramento provisório (ADR 0004)."
)

_INT = pa.int64()
_STR = pa.string()
_RESULTADO = [
    ("ato_id", _STR),
    ("orgao", _STR),
    ("territorio_id", _STR),
    ("nivel", _STR),
    ("fonte_id", _STR),
    ("apuramento", _STR),
    ("inscritos", _INT),
    ("votantes", _INT),
    ("brancos", _INT),
    ("nulos", _INT),
    ("mandatos", _INT),
    ("mensagem", _STR),
    ("fonte_local", _STR),
]
_OPCAO = [
    ("ato_id", _STR),
    ("orgao", _STR),
    ("territorio_id", _STR),
    ("fonte_id", _STR),
    ("sigla_chave", _STR),
    ("sigla", _STR),
    ("denominacao", _STR),
    ("tipo_lista", _STR),
    ("votos", _INT),
    ("mandatos", _INT),
    ("fonte_local", _STR),
]
SCHEMAS: dict[str, pa.Schema] = {
    "ato": pa.schema(
        [
            ("ato_id", _STR),
            ("tipo", _STR),
            ("data", pa.date32()),
            ("designacao", _STR),
            ("ambito", _STR),
        ]
    ),
    "fonte": pa.schema(
        [
            ("fonte_id", _STR),
            ("entidade", _STR),
            ("titulo", _STR),
            ("tipo", _STR),
            ("apuramento", _STR),
            ("url", _STR),
            ("ficheiro", _STR),
            ("consultado", _STR),
            ("bytes", _INT),
            ("sha256", _STR),
            ("atualizado", _STR),
        ]
    ),
    "fonte_ficheiro": pa.schema(
        [
            ("fonte_id", _STR),
            ("ficheiro", _STR),
            ("url", _STR),
            ("consultado", _STR),
            ("bytes", _INT),
            ("sha256", _STR),
        ]
    ),
    "fonte_nota": pa.schema([("fonte_id", _STR), ("marcador", _STR), ("texto", _STR)]),
    "territorio": pa.schema(
        [
            ("territorio_id", _STR),
            ("sistema", _STR),
            ("codigo", _STR),
            ("nivel", _STR),
            ("nome", _STR),
            ("pai_id", _STR),
            ("fonte_id", _STR),
            ("fonte_local", _STR),
        ]
    ),
    "territorio_alias": pa.schema(
        [
            ("ato_id", _STR),
            ("fonte_id", _STR),
            ("orgao", _STR),
            ("codigo_fonte", _STR),
            ("nome_fonte", _STR),
            ("territorio_id", _STR),
            ("metodo", _STR),
            ("nome_confere", pa.bool_()),
            ("fonte_local", _STR),
        ]
    ),
    "resultado_fonte": pa.schema(_RESULTADO),
    "resultado_opcao_fonte": pa.schema(_OPCAO),
    "resultado": pa.schema(_RESULTADO),
    "resultado_opcao": pa.schema(_OPCAO),
    "candidatura": pa.schema(
        [
            ("candidatura_id", _STR),
            ("ato_id", _STR),
            ("orgao", _STR),
            ("territorio_id", _STR),
            ("sigla_chave", _STR),
            ("sigla", _STR),
            ("efetivo", pa.bool_()),
            ("ordem", _INT),
            ("nome", _STR),
            ("nome_apresentado", _STR),  # derived: the case only (ADR 0034)
            ("eleito", pa.bool_()),
            ("fonte_id", _STR),
            ("fonte_local", _STR),
        ]
    ),
    cargos.TABELA: cargos.ESQUEMA,
    cargos.PUBLICADO: cargos.ESQUEMA_PUBLICADO,
}


class BuildError(RuntimeError):
    """The raw files of an act cannot be turned into consistent tables."""


Ficheiros = tuple[tuple[catalogue.SourceFile, manifest.Entry], ...]


@dataclass(frozen=True, slots=True)
class Fonte:
    """One source of the act, verified and parsed: a file, or the files that make it."""

    fonte_id: str
    item: catalogue.SourceFile  # the file, or the first of them
    entry: manifest.Entry
    parsed: Parsed
    ficheiros: Ficheiros = ()
    # The corrections of the headings of a source that names its territories.
    nomeados: tuple[overrides.TerritorioDeEleitos, ...] = ()
    # Those that set a block aside: the heading names no territory of the list.
    de_parte: tuple[overrides.TerritorioDeEleitos, ...] = ()

    @property
    def partes(self) -> Ficheiros:
        """Return every file of the source with its manifest entry."""
        return self.ficheiros or ((self.item, self.entry),)

    @property
    def apuramento(self) -> str:
        """Return whether the source is a provisional or a definitive count."""
        stated = self.parsed.notas.get("apuramento")
        return stated if stated is not None else APURAMENTO_OMISSO[self.item.source]

    @property
    def notas(self) -> dict[str, str]:
        """Return the notes of the source, with what the build assumed about it."""
        # A list of those elected counts no votes: it is of neither count.
        if "apuramento" in self.parsed.notas or self.item.role in SEM_CONTAGEM:
            return self.parsed.notas
        return {
            **self.parsed.notas,
            "apuramento": self.apuramento,
            "nota apuramento": NOTA_SITIO
            if self.item.role == catalogue.CANDIDATOS
            else NOTA_APURAMENTO,
        }


def _verified(
    item: catalogue.SourceFile, data: Path, entries: dict[str, manifest.Entry]
) -> manifest.Entry:
    entry = entries.get(item.path)
    if entry is None:
        raise BuildError(f"{item.path}: not in the manifest; run `eleicoes-pt fetch {item.group}`")
    try:
        manifest.verify(entry, data / "raw")
    except manifest.ManifestError as error:
        raise BuildError(str(error)) from error
    return entry


def _correcoes_do_mapa(item: catalogue.SourceFile, correcoes: overrides.Correcoes) -> Correcoes:
    """Return the corrections of one official map, keyed as its reader keys rows."""
    rows = [row for row in correcoes.linhas_sem_votos if row.fonte == item.path]
    blocks = [block for block in correcoes.blocos_de_eleitos if block.fonte == item.path]
    printed = [
        (block.orgao, normalizar(block.concelho), normalizar(block.freguesia_no_mapa_iii))
        for block in blocks
    ]
    return Correcoes(
        sem_votos={
            (row.orgao, normalizar(row.concelho), normalizar(row.freguesia)): row.nota()
            for row in rows
        },
        blocos={
            key: (block.orgao, normalizar(block.concelho), normalizar(block.freguesia))
            for key, block in zip(printed, blocks, strict=True)
        },
        motivos={key: block.nota() for key, block in zip(printed, blocks, strict=True)},
    )


def _correcoes_do_ato(
    ato_id: str, data: Path, items: Sequence[catalogue.SourceFile]
) -> overrides.Correcoes:
    """Load the corrections of an act; each must name a file the act uses."""
    try:
        correcoes = overrides.load(data / "overrides", ato_id)
    except overrides.OverrideError as error:
        raise BuildError(str(error)) from error
    unknown = sorted(correcoes.fontes - {item.path for item in items})
    if unknown:
        raise BuildError(f"{ato_id}: corrections for files the act does not use: {unknown}")
    unread = sorted(
        {row.fonte for row in correcoes.colunas_trocadas} - set(catalogue.MAPAS_EM_COLUNAS)
    )
    if unread:
        raise BuildError(f"{ato_id}: corrections of columns for files not read by them: {unread}")
    # The other reader takes the numbers of the groups of citizens from the elected under the
    # same name: there the results cannot trade places without them.
    alone = sorted(
        {row.fonte for row in correcoes.nomes_trocados if row.parte == overrides.SO_RESULTADOS}
        - set(catalogue.MAPAS_EM_COLUNAS)
    )
    if alone:
        raise BuildError(f"{ato_id}: results that trade names without their elected: {alone}")
    return correcoes


class _LeitorDeBytes(Protocol):
    def __call__(
        self, conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str
    ) -> Parsed: ...


# The parsers that need nothing but the file and the act.
LEITORES: dict[str, _LeitorDeBytes] = {
    catalogue.MAPA_NACIONAL: cne_mapa_nacional.parse_mapa,
    catalogue.RELACAO_NACIONAL: cne_mapa_nacional.parse_relacao,
    catalogue.QUADRO_EUROPEU: cne_quadro_pe.parse_quadro,
    catalogue.PRESIDENTES: cne_presidentes.parse_lista,
    catalogue.MAPA_REFERENDO: cne_mapa_referendo.parse_mapa,
    catalogue.MAPA_REGIONAL: cne_mapa_regional.parse_mapa,
    catalogue.LIVRO_REGIONAL: cne_livro_regional.parse_livro,
}


def _leitor_de_bytes(
    item: catalogue.SourceFile, ato: Ato, correcoes: overrides.Correcoes
) -> _LeitorDeBytes | None:
    """Return the parser of a source that is read whole, from its bytes, if it is one."""
    if item.role == catalogue.MAPA_ELEITOS:
        if item.path in catalogue.MAPAS_EM_COLUNAS:
            trocas = {
                row.chave(): (row.coluna, row.lista)
                for row in correcoes.colunas_trocadas
                if row.fonte == item.path
            }
            return partial(cne_mapa_al_colunas.parse_mapa, trocas=trocas)
        return cne_mapa_al_eleitos.parse_mapa
    if item.role == catalogue.RETIFICACAO_DO_MAPA:
        return partial(
            cne_mapa_al_colunas.parse_retificacao,
            distrito=catalogue.DISTRITO_DA_RETIFICACAO[item.path],
        )
    if item.role in LEITORES:
        return LEITORES[item.role]
    if item.role == catalogue.REFERENDO and ato.leitor == "sgmai-referendo":
        return sgmai_referendo.parse_arquivo
    if item.role == "sgmai" and ato.leitor == "sgmai-texto":
        return sgmai_texto.parse_arquivo
    return None


def _ler(
    item: catalogue.SourceFile,
    ato: Ato,
    path: Path,
    correcoes: overrides.Correcoes | None = None,
) -> Parsed:
    correcoes = correcoes or overrides.Correcoes()
    inteiro = _leitor_de_bytes(item, ato, correcoes)
    if inteiro is not None:
        if path.stat().st_size > item.max_bytes:
            raise BuildError(f"{item.path}: larger than the {item.max_bytes} bytes allowed")
        return inteiro(
            path.read_bytes(),
            ato_id=ato.ato_id,
            data_ato=ato.data,
            orgao=ato.orgaos[0],
            origem=item.path,
        )
    if item.role == "sgmai" and ato.leitor == "sgmai-ar":
        return sgmai_ar.read_workbook(
            path, ato_id=ato.ato_id, data_ato=ato.data, orgao=ato.orgaos[0], origem=item.path
        )
    if item.role == "sgmai" and ato.leitor == "sgmai-largo":
        return sgmai_largo.read_workbook(
            path, ato_id=ato.ato_id, data_ato=ato.data, orgao=ato.orgaos[0], origem=item.path
        )
    if item.role == REPETICAO and ato.leitor == "sgmai-largo":
        return sgmai_largo.read_workbook(
            path,
            ato_id=ato.ato_id,
            data_ato=ato.data,
            orgao=ato.orgaos[0],
            origem=item.path,
            so_titulo=TITULO_REPETICAO,
        )
    if item.role == "sgmai-estrangeiro":
        return sgmai_estrangeiro.read_workbook(
            path, ato_id=ato.ato_id, data_ato=ato.data, orgao=ato.orgaos[0], origem=item.path
        )
    if item.role.startswith("sgmai-") and ato.leitor == "sgmai-al":
        return read_workbook(
            path,
            ato_id=ato.ato_id,
            data_ato=ato.data,
            orgao=item.role.removeprefix("sgmai-").upper(),
            origem=item.path,
        )
    if item.role == "cne-mapa":
        with tempfile.TemporaryDirectory() as workdir:
            return read_archive(
                path,
                ato_id=ato.ato_id,
                origem=item.path,
                workdir=Path(workdir),
                correcoes=_correcoes_do_mapa(item, correcoes),
            )
    if item.role == "cne-quadro":
        with tempfile.TemporaryDirectory() as workdir:
            return cne_quadro_ar.read_archive(
                path,
                ato_id=ato.ato_id,
                data_ato=ato.data,
                orgao=ato.orgaos[0],
                origem=item.path,
                workdir=Path(workdir),
            )
    raise BuildError(f"{item.path}: no parser for the role {item.role!r}")


def _ler_candidatos(parts: Ficheiros, ato: Ato, data: Path) -> Parsed:
    """Read the lists of candidates of an act from every file of its site."""
    ficheiros: list[sgmai_candidatos.Ficheiro] = []
    for item, _ in parts:
        path = data / "raw" / item.path
        if path.stat().st_size > item.max_bytes:
            raise BuildError(f"{item.path}: larger than the {item.max_bytes} bytes allowed")
        # The pages of one request are the files whose names differ only in the number.
        pedido = item.path.removesuffix(".json").rpartition("-")[0]
        ficheiros.append(
            sgmai_candidatos.Ficheiro(item.path, item.parte, pedido, path.read_bytes())
        )
    # The sites of the local elections name only who heads each list for the câmara.
    orgao = "CM" if "CM" in ato.orgaos else ato.orgaos[0]
    return sgmai_candidatos.parse(ficheiros, ato_id=ato.ato_id, data_ato=ato.data, orgao=orgao)


Chave = tuple[str, str, str]  # organ, level, printed code


def _chave(row: Resultado) -> Chave:
    return (row.orgao, row.nivel, row.codigo)


def _grupo(
    rows: Sequence[Resultado],
    pais: Sequence[str | None],
    nivel: str,
    ref: Referencia,
    *,
    sistema: str,
    antigo: bool = False,
) -> dict[Chave, Alias]:
    """Tie the rows of one organ and level, each under its parent."""
    pedidos = [
        Pedido(row.codigo, row.nome, pai_id, row.fonte_local)
        for row, pai_id in zip(rows, pais, strict=True)
    ]
    aliases = ref.resolver_grupo(pedidos, nivel, sistema=sistema, antigo=antigo)
    return {_chave(row): alias for row, alias in zip(rows, aliases, strict=True)}


def _referencia(ato: Ato, item: catalogue.SourceFile, path: Path) -> Referencia:
    """Return the reference list of the act from its INE file."""
    if item.role == "ine-1960-2021":
        listas = read_listas(path, item.path)
        return Referencia(
            territorios_de(listas, ato.territorio_data),
            listas,
            ato.territorio_data,
            ato.concelhos_da_fonte,
        )
    if item.role == "ine-2025":
        return Referencia(read_revisao(path, item.path))
    raise BuildError(f"{item.path}: no parser for the territory list {item.role!r}")


def _resolver_cne(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie the rows of the official map: concelhos first, then freguesias under them.

    The map names the concelho of each freguesia; its codes are not relied on
    to say which concelho a freguesia belongs to.
    """
    rows = fonte.parsed.resultados
    aliases: dict[Chave, Alias] = {}
    concelhos: dict[str, str] = {}
    for orgao in sorted({row.orgao for row in rows if row.orgao != "AF"}):
        group = [row for row in rows if row.orgao == orgao]
        found = _grupo(group, [None] * len(group), "concelho", ref, sistema="CNE")
        for row in group:
            territorio_id = found[_chave(row)].territorio_id
            if concelhos.setdefault(normalizar(row.nome), territorio_id) != territorio_id:
                raise BuildError(f"{row.fonte_local}: {row.nome!r} resolves to two concelhos")
        aliases.update(found)
    parishes = [row for row in rows if row.orgao == "AF"]
    parents: list[str | None] = []
    for row in parishes:
        pai_id = concelhos.get(normalizar(row.nome_pai or ""))
        if pai_id is None:
            raise BuildError(f"{row.fonte_local}: concelho {row.nome_pai!r} has no row")
        parents.append(pai_id)
    aliases.update(_grupo(parishes, parents, "freguesia", ref, sistema="CNE"))
    return aliases


AGREGADOS = ("total", "pais", "regiao", "estrangeiro")


def _pais_no_estrangeiro(rows: Sequence[Resultado], above: dict[str, str], cut: int) -> list[str]:
    """Return the parent of each row abroad: the row above that its code points to.

    The codes of the continents changed with the years and do not always
    prefix those of their countries. When a row of the level finds no row
    above it, the source does not print that hierarchy, and every row of the
    level hangs from "Estrangeiro".
    """
    found = [above.get(row.codigo[:cut].ljust(6, "0")) for row in rows]
    return [parent or ESTRANGEIRO for parent in found] if all(found) else [ESTRANGEIRO] * len(rows)


def _acima_no_codigo(row: Resultado, known: dict[str, str], cut: int) -> str:
    """Return the parent of a row of a workbook of the vote abroad, from its code.

    The first character of the code is the constituency and the second the
    continent. A row hangs from the row of its level above or, where the
    workbook has none (Europa has no continent row), from its constituency;
    a constituency hangs from "Estrangeiro".
    """
    width = len(row.codigo)
    circulo = row.codigo[:1].ljust(width, "0")
    if cut == 0 and row.codigo == circulo:
        return ESTRANGEIRO
    for key in (row.codigo[:cut].ljust(width, "0"), circulo)[: 1 if cut > 2 else 2]:
        if key in known and key != row.codigo:
            return known[key]
    raise BuildError(f"{row.fonte_local}: no row above the code {row.codigo}")


def _resolver_da_fonte(
    rows: Sequence[Resultado], orgao: str, ref: Referencia, papel: str = ""
) -> dict[Chave, Alias]:
    """Tie the rows of the levels only the source defines: abroad, and constituencies.

    A workbook of the vote abroad says in its codes what each row hangs from.
    A workbook that replaces another may use a code under another name: that
    row is a territory of its own.
    """
    aliases: dict[Chave, Alias] = {}
    above: dict[str, str] = {}
    variante = "R" if papel in SUBSTITUI else ""
    por_circulo = papel == ESTRANGEIRO_POR_CIRCULO
    for nivel, cut in zip(NIVEIS_ESTRANGEIRO, (0, 2, 4), strict=True):
        group = [row for row in rows if (row.orgao, row.nivel) == (orgao, nivel)]
        if group:
            # A workbook may give rows abroad and no row for the whole of it.
            ref.agregado("estrangeiro", "", group[0].fonte_local)
        if por_circulo:
            # Constituencies first, so that a continent finds its own.
            group.sort(key=lambda row: row.codigo != row.codigo[:1].ljust(len(row.codigo), "0"))
        parents = [None] * len(group) if por_circulo else _pais_no_estrangeiro(group, above, cut)
        below: dict[str, str] = {}
        for row, parent in zip(group, parents, strict=True):
            pai_id = parent or _acima_no_codigo(row, above | below, cut)
            pedido = Pedido(row.codigo, row.nome, pai_id, row.fonte_local)
            alias = ref.da_fonte(pedido, nivel, sistema="SGMAI", variante=variante)
            aliases[_chave(row)] = alias
            below[row.codigo] = alias.territorio_id
        above = below
    regiao = ORGAOS[orgao].regiao
    for row in rows:
        if (row.orgao, row.nivel) == (orgao, NIVEL_CIRCULO):
            pedido = Pedido(row.codigo, row.nome, regiao, row.fonte_local)
            aliases[_chave(row)] = ref.da_fonte(pedido, NIVEL_CIRCULO, sistema="SGMAI")
    return aliases


def _agregado(row: Resultado, ref: Referencia) -> Alias:
    """Tie a total: by its name, or to the region of the organ in a regional act."""
    regiao = ORGAOS[row.orgao].regiao
    if row.nivel == "regiao" and regiao is not None:
        return Alias(regiao, "agregado", True)
    return ref.agregado(row.nivel, row.nome, row.fonte_local)


def _resolver_quadro(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie the rows of a CNE table by constituency: by name, never by its numbers.

    An emigration constituency is the one an earlier source of the act defined
    under the same name, or else a territory this source defines.
    """
    rows = fonte.parsed.resultados
    aliases = {_chave(row): _agregado(row, ref) for row in rows if row.nivel in AGREGADOS}
    districts = [row for row in rows if row.nivel == "distrito"]
    aliases.update(_grupo(districts, [None] * len(districts), "distrito", ref, sistema="CNE"))
    for row in rows:
        if row.nivel != "continente":
            continue
        alias = ref.ja_definido("continente", row.nome, row.fonte_local)
        if alias is None:
            abroad = ref.agregado("estrangeiro", "", row.fonte_local).territorio_id
            pedido = Pedido(row.codigo, row.nome, abroad, row.fonte_local)
            alias = ref.da_fonte(pedido, "continente", sistema="CNE")
        aliases[_chave(row)] = alias
    return aliases


def _distrito_do_circulo(place: Lugar, ref: Referencia) -> Alias | None:
    """Tie a constituency to its district.

    The islands were districts in 1976, which the list of the INE no longer has: they are those
    the sheet of the CNE defined.
    """
    defined = ref.ja_definido("distrito", place.nome, place.fonte_local)
    return defined or ref.por_nome("distrito", place.nome, None, place.fonte_local)


def _resolver_nacional(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie the national total, or the constituencies of the deputies, by their names.

    The emigration constituencies are those another source of the act defined.
    """
    aliases = {_chave(row): _agregado(row, ref) for row in fonte.parsed.resultados}
    for place in fonte.parsed.lugares:
        alias = None
        if place.nivel == "distrito":
            alias = _distrito_do_circulo(place, ref)
        elif place.nivel == "continente":
            alias = ref.ja_definido("continente", place.nome, place.fonte_local)
        elif place.nivel in AGREGADOS:
            alias = ref.agregado(place.nivel, place.nome, place.fonte_local)
        if alias is None:
            raise BuildError(f"{place.fonte_local}: a constituency no source of the act has")
        aliases[(place.orgao, place.nivel, place.codigo)] = alias
    return aliases


def _acima(ref: Referencia, territorio_id: str) -> list[str]:
    """Return the territories above one, nearest first."""
    found: list[str] = []
    current = ref.obter(territorio_id).pai_id
    while current is not None:
        found.append(current)
        current = ref.obter(current).pai_id
    return found


def _resolver_mapa_regional(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie the rows of a map or of the book of a regional election: by name, within the region.

    The map numbers nothing. An island is named without the word "Ilha"; a
    concelho of Madeira may share its name with one of the Açores; the
    constituency of compensation is a territory only the source has.
    """
    aliases: dict[Chave, Alias] = {}
    for row in fonte.parsed.resultados:
        regiao = ORGAOS[row.orgao].regiao
        if regiao is None:
            raise BuildError(f"{row.fonte_local}: {row.orgao} is not the organ of a region")
        if row.nivel in AGREGADOS:
            alias = _agregado(row, ref)
        elif row.nivel == "ilha":
            alias = ref.ilha(row.nome, regiao, row.fonte_local)
        elif row.nivel == "concelho":
            alias = ref.por_nome("concelho", row.nome, ref.obter(regiao).nome, row.fonte_local)
            if regiao not in _acima(ref, alias.territorio_id):
                raise BuildError(f"{row.fonte_local}: the concelho named is not in {regiao}")
        elif row.nivel == NIVEL_CIRCULO:
            pedido = Pedido(row.codigo, row.nome, regiao, row.fonte_local)
            alias = ref.da_fonte(pedido, NIVEL_CIRCULO, sistema="CNE")
        else:
            raise BuildError(f"{row.fonte_local}: unexpected level {row.nivel!r} in the map")
        aliases[_chave(row)] = alias
    return aliases


def _no_distrito(ref: Referencia, territorio_id: str, distrito: str) -> bool:
    """Say whether a concelho is under the district or the region a source heads it with."""
    wanted = chave_nome(distrito.split(" - ")[0])  # "Açores - Grupo Central"
    names = [chave_nome(ref.obter(above).nome) for above in _acima(ref, territorio_id)]
    return any(name == wanted or name.endswith(f" {wanted}") for name in names)


_Corrigidos = dict[tuple[str, str, str], overrides.TerritorioDeEleitos]


def _corrigidos(fonte: Fonte) -> _Corrigidos:
    return {
        (place.nivel, normalizar(place.acima), normalizar(place.nome)): place
        for place in fonte.nomeados
    }


def _concelhos_nomeados(fonte: Fonte, ref: Referencia) -> dict[tuple[str, str], Alias]:
    """Tie the concelhos a source names, each in the district it is printed under.

    A concelho is named by the heading of its own organs or, where the source
    prints none, by the headings of its freguesias.
    """
    corrected = _corrigidos(fonte)
    found: dict[tuple[str, str], Alias] = {}
    for place in fonte.parsed.lugares:
        nome = place.nome if place.nivel == "concelho" else place.pai or ""
        if (place.acima, nome) in found:
            continue
        correction = corrected.get(("concelho", normalizar(place.acima), normalizar(nome)))
        wanted = correction.territorio if correction is not None else nome
        district = place.acima.split(" - ")[0]
        alias = ref.por_nome("concelho", wanted, district, place.fonte_local)
        if not _no_distrito(ref, alias.territorio_id, place.acima):
            raise BuildError(f"{place.fonte_local}: {nome!r} is not in {place.acima!r}")
        found[(place.acima, nome)] = Alias(
            alias.territorio_id, "so-nome" if correction is None else "correcao", True
        )
    return found


def _freguesia_nomeada(
    ref: Referencia, pai_id: str, nome: str, place: Lugar, corrigida: bool
) -> Alias:
    """Tie a freguesia a source names, within the concelho it names.

    Where the name is not one of the list and the source prints a code with the
    heading, the code is taken if it is that of a freguesia of that concelho.
    """
    try:
        alias = ref.freguesia_por_nome(pai_id, nome, place.fonte_local)
    except TerritorioError:
        coded = None
        if place.impresso is not None and not corrigida:
            coded = ref.freguesia_por_codigo(pai_id, place.impresso)
        if coded is None:
            raise
        return coded
    return Alias(alias.territorio_id, "so-nome", alias.nome_confere)


def _resolver_nomeados(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie the places a source only names: a concelho in its district, a freguesia in its concelho.

    A heading the list of the act does not have needs a correction that names
    the territory, unless it is a freguesia whose printed code is of its
    concelho; a correction the heading does not need, or that names a heading
    the source does not print, is an error. A freguesia whose correction names
    no territory was set aside when the source was read.
    """
    corrected = _corrigidos(fonte)
    concelhos = _concelhos_nomeados(fonte, ref)
    used = {
        ("concelho", normalizar(acima), normalizar(nome))
        for (acima, nome), alias in concelhos.items()
        if alias.metodo == "correcao"
    }
    tied: set[tuple[str, str]] = set()
    aliases: dict[Chave, Alias] = {}
    for place in fonte.parsed.lugares:
        if place.nivel == "concelho":
            alias = concelhos[(place.acima, place.nome)]
            metodo = alias.metodo
        elif place.nivel == "freguesia":
            key = ("freguesia", normalizar(place.pai or ""), normalizar(place.nome))
            correction = corrected.get(key)
            wanted = correction.territorio if correction is not None else place.nome
            pai_id = concelhos[(place.acima, place.pai or "")].territorio_id
            alias = _freguesia_nomeada(ref, pai_id, wanted, place, correction is not None)
            if correction is not None:
                if not alias.nome_confere:
                    raise BuildError(f"{place.fonte_local}: the correction names no freguesia")
                used.add(key)
            metodo = "correcao" if correction is not None else alias.metodo
        else:
            raise BuildError(f"{place.fonte_local}: unexpected level {place.nivel!r}")
        if (place.orgao, alias.territorio_id) in tied:
            raise BuildError(
                f"{place.fonte_local}: a second heading of {place.orgao} for one place"
            )
        tied.add((place.orgao, alias.territorio_id))
        aliases[(place.orgao, place.nivel, place.codigo)] = Alias(
            alias.territorio_id, metodo, alias.nome_confere and metodo == "so-nome"
        )
    unused = sorted(set(corrected) - used)
    if unused:
        raise BuildError(f"{fonte.fonte_id}: corrections for headings the source lacks: {unused}")
    return aliases


def _corrigido_sem_precisar(fonte: Fonte, ref: Referencia, aliases: dict[Chave, Alias]) -> None:
    """Fail on a correction of a heading that the list of the act already answers for."""
    concelhos = {key: alias.territorio_id for key, alias in _concelhos_nomeados(fonte, ref).items()}
    for place in fonte.parsed.lugares:
        alias = aliases[(place.orgao, place.nivel, place.codigo)]
        if alias.metodo != "correcao":
            continue
        try:
            if place.nivel == "concelho":
                plain = ref.por_nome(
                    "concelho", place.nome, place.acima.split(" - ")[0], place.fonte_local
                )
            else:
                pai_id = concelhos[(place.acima, place.pai or "")]
                plain = ref.freguesia_por_nome(pai_id, place.nome, place.fonte_local)
        except TerritorioError:
            continue
        if plain.territorio_id == alias.territorio_id:
            raise BuildError(
                f"{place.fonte_local}: the correction of {place.nome!r} is no longer needed"
            )
    for aside in fonte.de_parte:
        for (_, concelho), pai_id in concelhos.items():
            if normalizar(concelho) != normalizar(aside.acima):
                continue
            try:
                ref.freguesia_por_nome(pai_id, aside.nome, fonte.fonte_id)
            except TerritorioError:
                continue
            raise BuildError(
                f"{fonte.fonte_id}: {aside.nome!r}, set aside under {aside.acima!r}, "
                "is a freguesia of the list"
            )


def _blocos_por_ler(
    parsed: Parsed, confirmados: Sequence[overrides.BlocoPorLer], fonte_id: str
) -> None:
    """Fail unless the blocks a reader could not take apart are those the corrections name."""
    places = {(place.orgao, place.codigo): place for place in parsed.lugares}
    found: Counter[tuple[str, str, str, str]] = Counter()
    for block in parsed.por_ler:
        place = places[(block.orgao, block.codigo)]
        concelho, freguesia = (place.pai, place.nome) if place.pai else (place.nome, "")
        found[
            (block.orgao, normalizar(place.acima), normalizar(concelho), normalizar(freguesia))
        ] += 1
    named = {block.chave() for block in confirmados}
    unconfirmed = sorted(set(found) - named)
    if unconfirmed:
        raise BuildError(
            f"{fonte_id}: {len(unconfirmed)} blocks of elected could not be read and no "
            f"correction names them, the first {unconfirmed[0]}"
        )
    needless = sorted(named - set(found))
    if needless:
        raise BuildError(f"{fonte_id}: corrections for blocks that are read: {needless[:5]}")
    twice = sorted(key for key, count in found.items() if count > 1)
    if twice:
        raise BuildError(f"{fonte_id}: two unread blocks under one heading: {twice[:5]}")


def _por_de_parte(
    parsed: Parsed, nomeados: Sequence[overrides.TerritorioDeEleitos], fonte_id: str
) -> Parsed:
    """Leave out the blocks of elected whose correction names no territory, and say so."""
    aside = {
        (normalizar(place.acima), normalizar(place.nome)): place
        for place in nomeados
        if not place.territorio
    }
    if any(place.nivel != "freguesia" for place in aside.values()):
        raise BuildError(f"{fonte_id}: only a freguesia may be left without a territory")
    out = {
        place.codigo: aside[key]
        for place in parsed.lugares
        if place.nivel == "freguesia"
        and (key := (normalizar(place.pai or ""), normalizar(place.nome))) in aside
    }
    if len(out) != len(aside):
        raise BuildError(f"{fonte_id}: corrections for headings the source lacks")
    if not out:
        return parsed
    names = sum(1 for person in parsed.eleitos if person.codigo in out)
    notas = dict(parsed.notas)
    notas["nota blocos por ligar"] = (
        f"{len(out)} blocos de eleitos de freguesias, com {names} nomes, não são carregados: o "
        "cabeçalho não identifica uma freguesia da lista do ato. "
        + " ".join(
            f"{place.acima} / {place.nome}: {place.nota()}"
            for place in sorted(out.values(), key=lambda place: (place.acima, place.nome))
        )
    )
    return Parsed(
        resultados=[row for row in parsed.resultados if row.codigo not in out],
        opcoes=[option for option in parsed.opcoes if option.codigo not in out],
        eleitos=[person for person in parsed.eleitos if person.codigo not in out],
        lugares=[place for place in parsed.lugares if place.codigo not in out],
        por_ler=[block for block in parsed.por_ler if block.codigo not in out],
        presidentes=list(parsed.presidentes),  # each of a concelho, which is never set aside
        notas=notas,
    )


def _resolver_sgmai(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie the rows of an SGMAI workbook, level by level, following its own codes.

    The codes are hierarchical: the first four characters of a freguesia are
    its concelho. A workbook that has concelhos under the prefixes 19 or 20
    uses the island districts of 1970 for all the islands, and so does one
    whose concelhos are all under 22.
    """
    rows = fonte.parsed.resultados
    prefixes = {row.codigo[:2] for row in rows if row.nivel == "concelho"}
    # A workbook of Madeira alone has every concelho under the old district of Funchal.
    antigo = bool(prefixes & {"19", "20"}) or prefixes == {"22"}
    aliases: dict[Chave, Alias] = {
        _chave(row): _agregado(row, ref) for row in rows if row.nivel in AGREGADOS
    }
    for orgao in sorted({row.orgao for row in rows}):
        aliases.update(_resolver_da_fonte(rows, orgao, ref, fonte.item.role))
        for nivel in ("distrito", "ilha", "concelho"):
            group = [row for row in rows if (row.orgao, row.nivel) == (orgao, nivel)]
            aliases.update(
                _grupo(group, [None] * len(group), nivel, ref, sistema="SGMAI", antigo=antigo)
            )
        parishes = [row for row in rows if (row.orgao, row.nivel) == (orgao, "freguesia")]
        parents: list[str | None] = []
        for row in parishes:
            parent = aliases.get((orgao, "concelho", f"{row.codigo[:4]}00"))
            if parent is None:
                raise BuildError(f"{row.fonte_local}: the concelho of {row.codigo} has no row")
            parents.append(parent.territorio_id)
        aliases.update(_grupo(parishes, parents, "freguesia", ref, sistema="SGMAI", antigo=antigo))
    return aliases


def _lugares(candidatos: Sequence[Candidato]) -> dict[Chave, Candidato]:
    """Return one row for each territory the lists are of, as the source names it."""
    places: dict[Chave, Candidato] = {}
    for row in candidatos:
        first = places.setdefault((row.orgao, row.nivel, row.codigo), row)
        if (first.territorio, first.pai) != (row.territorio, row.pai):
            raise BuildError(
                f"{row.fonte_local}: {row.codigo} is {first.territorio!r} and {row.territorio!r}"
            )
    return places


def _resolver_candidatos(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie the territories of the lists of candidates; none may be new to the act.

    Districts, islands and concelhos follow the codes of the site, which are
    those of the workbooks of the same body; a site that numbers its concelhos
    in its own way is followed by name. A constituency abroad, or one that is
    not a territory, is the one the results of the act already define.
    """
    places = _lugares(fonte.parsed.candidatos)
    aliases: dict[Chave, Alias] = {}
    for nivel in ("distrito", "ilha", "concelho"):
        group = [(key, row) for key, row in places.items() if row.nivel == nivel]
        coded = [(key, row) for key, row in group if len(row.codigo) == 6]
        pedidos = [Pedido(row.codigo, row.territorio, None, row.fonte_local) for _, row in coded]
        found = ref.resolver_grupo(pedidos, nivel, sistema="SGMAI")
        aliases.update({key: alias for (key, _), alias in zip(coded, found, strict=True)})
        for key, row in group:
            if len(row.codigo) != 6:
                aliases[key] = ref.por_nome(nivel, row.territorio, row.pai, row.fonte_local)
    for key, row in places.items():
        regiao = ORGAOS[row.orgao].regiao
        if row.nivel == "regiao" and regiao is not None:
            aliases[key] = Alias(regiao, "agregado", True)
        elif row.nivel in AGREGADOS:
            aliases[key] = ref.agregado(row.nivel, row.territorio, row.fonte_local)
        elif row.nivel in ("continente", NIVEL_CIRCULO):
            alias = ref.ja_definido(
                row.nivel, row.territorio, row.fonte_local
            ) or ref.ja_definido_com_codigo(row.nivel, row.codigo, "SGMAI")
            if alias is None:
                raise BuildError(
                    f"{row.fonte_local}: no result of the act defines the {row.nivel} "
                    f"{row.territorio!r}"
                )
            aliases[key] = alias
    new = sorted(key for key, alias in aliases.items() if alias.metodo == "fonte")
    if new or len(aliases) != len(places):
        raise BuildError(f"{fonte.fonte_id}: territories the act does not have: {new[:5]}")
    return aliases


def _resolver(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie every row of a source to a territory; no two rows may share one."""
    rows = fonte.parsed.resultados
    repeated = [key for key, n in Counter(_chave(r) for r in rows).items() if n > 1]
    if repeated:
        raise BuildError(
            f"{fonte.fonte_id}: printed codes repeated within an organ: {repeated[:5]}"
        )
    try:
        if fonte.item.role == catalogue.CANDIDATOS:
            aliases = _resolver_candidatos(fonte, ref)
        elif fonte.item.role == "cne-mapa":
            aliases = _resolver_cne(fonte, ref)
        elif fonte.item.role in (
            catalogue.MAPA_ELEITOS,
            catalogue.RETIFICACAO_DO_MAPA,
            catalogue.PRESIDENTES,
        ):
            aliases = _resolver_nomeados(fonte, ref)
            _corrigido_sem_precisar(fonte, ref, aliases)
        elif fonte.item.role in ("cne-quadro", catalogue.QUADRO_EUROPEU):
            aliases = _resolver_quadro(fonte, ref)
        elif fonte.item.role in (
            catalogue.MAPA_NACIONAL,
            catalogue.MAPA_TRANSCRITO,
            catalogue.RELACAO_NACIONAL,
        ):
            aliases = _resolver_nacional(fonte, ref)
        elif fonte.item.role in (catalogue.MAPA_REGIONAL, catalogue.LIVRO_REGIONAL):
            aliases = _resolver_mapa_regional(fonte, ref)
        else:
            aliases = _resolver_sgmai(fonte, ref)
    except TerritorioError as error:
        raise BuildError(f"{fonte.fonte_id}: {error}") from error
    shared = [
        key
        for key, n in Counter((o, a.territorio_id) for (o, _, _), a in aliases.items()).items()
        if n > 1
    ]
    if shared:
        raise BuildError(f"{fonte.fonte_id}: two rows resolve to the same territory: {shared[:5]}")
    return aliases


def _linha_resultado(row: Resultado, fonte: Fonte, territorio_id: str) -> Linha:
    return {
        "ato_id": row.ato_id,
        "orgao": row.orgao,
        "territorio_id": territorio_id,
        "nivel": row.nivel,
        "fonte_id": fonte.fonte_id,
        "apuramento": fonte.apuramento,
        "inscritos": row.inscritos,
        "votantes": row.votantes,
        "brancos": row.brancos,
        "nulos": row.nulos,
        "mandatos": row.mandatos,
        "mensagem": row.mensagem,
        "fonte_local": row.fonte_local,
    }


def _linhas_da_fonte(fonte: Fonte, ref: Referencia) -> dict[str, list[Linha]]:
    """Return the rows one source contributes to each table."""
    aliases = _resolver(fonte, ref)
    tables: dict[str, list[Linha]] = {
        "territorio_alias": [],
        "resultado_fonte": [],
        "resultado_opcao_fonte": [],
        "candidatura": [],
        cargos.PUBLICADO: [],
    }
    for row in fonte.parsed.resultados:
        alias = aliases[_chave(row)]
        tables["territorio_alias"].append(
            {
                "ato_id": row.ato_id,
                "fonte_id": fonte.fonte_id,
                "orgao": row.orgao,
                "codigo_fonte": row.codigo,
                "nome_fonte": row.nome,
                "territorio_id": alias.territorio_id,
                "metodo": alias.metodo,
                "nome_confere": alias.nome_confere,
                "fonte_local": row.fonte_local,
            }
        )
        tables["resultado_fonte"].append(_linha_resultado(row, fonte, alias.territorio_id))
    for option in fonte.parsed.opcoes:
        tables["resultado_opcao_fonte"].append(
            {
                "ato_id": option.ato_id,
                "orgao": option.orgao,
                "territorio_id": aliases[(option.orgao, option.nivel, option.codigo)].territorio_id,
                "fonte_id": fonte.fonte_id,
                "sigla_chave": chave_sigla(option.sigla),
                "sigla": option.sigla,
                "denominacao": option.denominacao,
                "tipo_lista": option.tipo_lista,
                "votos": option.votos,
                "mandatos": option.mandatos,
                "fonte_local": option.fonte_local,
            }
        )
    of_results = {_chave(row) for row in fonte.parsed.resultados}
    for place in fonte.parsed.lugares:
        key = (place.orgao, place.nivel, place.codigo)
        if key in of_results:  # the results of the same source already name it
            continue
        alias = aliases[key]
        tables["territorio_alias"].append(
            {
                "ato_id": fonte.fonte_id.partition("/")[0],
                "fonte_id": fonte.fonte_id,
                "orgao": place.orgao,
                "codigo_fonte": place.codigo,
                "nome_fonte": place.nome,
                "territorio_id": alias.territorio_id,
                "metodo": alias.metodo,
                "nome_confere": alias.nome_confere,
                "fonte_local": place.fonte_local,
            }
        )
    for person in fonte.parsed.eleitos:
        nivel = person.nivel or ORGAOS[person.orgao].elege[0]
        territorio_id = aliases[(person.orgao, nivel, person.codigo)].territorio_id
        # A source that names only those elected says neither whether a name was
        # effective nor where on the list it stood: the order is that of the elected.
        tables["candidatura"].append(
            _linha_candidatura(fonte, person.orgao, territorio_id, person.sigla, None, person.ordem)
            | {
                "nome": person.nome,
                "nome_apresentado": nome_apresentado(person.nome),
                "eleito": True,
                "fonte_local": person.fonte_local,
            }
        )
    for president in fonte.parsed.presidentes:
        orgao = president.orgao
        key = (orgao, cargos.NIVEL_PUBLICADO[orgao], president.codigo)
        tables[cargos.PUBLICADO].append(
            {
                "ato_id": president.ato_id,
                "orgao": orgao,
                "territorio_id": aliases[key].territorio_id,
                "cargo": cargos.CARGOS_PUBLICADOS[orgao],
                "nome": president.nome,
                "nome_apresentado": nome_apresentado(president.nome),
                "sigla_chave": chave_sigla(president.sigla),
                "sigla": president.sigla,
                "denominacao": president.denominacao,
                "fonte_id": fonte.fonte_id,
                "fonte_local": president.fonte_local,
            }
        )
    for key, place in _lugares(fonte.parsed.candidatos).items():
        if key in of_results:  # the results of the same source already name it
            continue
        alias = aliases[key]
        tables["territorio_alias"].append(
            {
                "ato_id": place.ato_id,
                "fonte_id": fonte.fonte_id,
                "orgao": place.orgao,
                "codigo_fonte": place.codigo,
                "nome_fonte": place.territorio,
                "territorio_id": alias.territorio_id,
                "metodo": alias.metodo,
                "nome_confere": alias.nome_confere,
                "fonte_local": place.fonte_local,
            }
        )
    for name in fonte.parsed.candidatos:
        territorio_id = aliases[(name.orgao, name.nivel, name.codigo)].territorio_id
        tables["candidatura"].append(
            _linha_candidatura(
                fonte, name.orgao, territorio_id, name.sigla, name.tipo == "efetivo", name.ordem
            )
            | {
                "nome": name.nome,
                "nome_apresentado": nome_apresentado(name.nome),
                "eleito": name.eleito,
                "fonte_local": name.fonte_local,
            }
        )
    return tables


def _linha_candidatura(
    fonte: Fonte,
    orgao: str,
    territorio_id: str,
    sigla: str | None,
    efetivo: bool | None,
    ordem: int,
) -> Linha:
    """Return the identifying columns of one name on a list, as one source gives it."""
    key = chave_sigla(sigla) if sigla else None
    kind = {True: "E", False: "S", None: ""}[efetivo]
    return {
        "candidatura_id": "/".join(
            (fonte.fonte_id, orgao, territorio_id, key or "-", f"{kind}{ordem:03d}")
        ),
        "ato_id": fonte.fonte_id.partition("/")[0],
        "orgao": orgao,
        "territorio_id": territorio_id,
        "sigla_chave": key,
        "sigla": sigla,
        "efetivo": efetivo,
        "ordem": ordem,
        "fonte_id": fonte.fonte_id,
    }


def _papel(row: Linha) -> str:
    """Return the role of the source of a row: its identifier without the act."""
    return str(row["fonte_id"]).partition("/")[2]


def _precedencia(row: Linha) -> tuple[int, int]:
    """Return the rank of a row among the sources of its organ and territory."""
    return PRECEDENCIA[str(row["apuramento"])], int(_papel(row) in (*SUBSTITUI, *PUBLICADO))


def _canonico(resultados: list[Linha], opcoes: list[Linha]) -> tuple[list[Linha], list[Linha]]:
    """Return, per organ and territory, the rows of the source with precedence.

    A workbook that replaces another replaces it whole at the levels it
    reports: a row the replaced one has there and it has not is of no
    territory of the count that stands, and is kept with its source only.
    """
    replaced = {
        (row["orgao"], row["nivel"], SUBSTITUI[_papel(row)])
        for row in resultados
        if _papel(row) in SUBSTITUI
    }
    chosen: dict[tuple[object, object], Linha] = {}
    for row in resultados:
        if (row["orgao"], row["nivel"], _papel(row)) in replaced:
            continue
        key = (row["orgao"], row["territorio_id"])
        current = chosen.get(key)
        rank = _precedencia(row)
        if current is None or rank > _precedencia(current):
            chosen[key] = row
        elif rank == _precedencia(current):
            raise BuildError(
                f"{key}: {row['fonte_id']} and {current['fonte_id']} have the same precedence"
            )
    kept = [
        option
        for option in opcoes
        if (row := chosen.get((option["orgao"], option["territorio_id"]))) is not None
        and row["fonte_id"] == option["fonte_id"]
    ]
    return list(chosen.values()), kept


def _titulo(item: catalogue.SourceFile, ato: Ato) -> str:
    """Return the title of a source, as shown to readers of the data (Portuguese)."""
    if item.role in TITULOS:
        return TITULOS[item.role]
    organs = " e ".join(ORGAOS[o].nome for o in ato.orgaos)
    if item.role == "sgmai":
        return f"Resultados eleitorais — {organs}"
    if item.role == "sgmai-estrangeiro":
        return f"Resultados eleitorais dos residentes no estrangeiro — {organs}"
    if item.role == "sgmai-repeticao-europa":
        return f"Resultados da repetição da votação no círculo da Europa — {organs}"
    raise BuildError(f"{item.path}: no title for the role {item.role!r}")


def _linha_fonte(fonte_id: str, parts: Ficheiros, notas: dict[str, str], titulo: str) -> Linha:
    """Describe a source; one made of several files gives its site and its folder."""
    item, entry = parts[0]
    # A map and its correction are two files, and the source is the map.
    several = len(parts) > 1 and item.role == catalogue.CANDIDATOS
    return {
        "fonte_id": fonte_id,
        "entidade": item.source,
        "titulo": titulo,
        "tipo": "oficial",
        "apuramento": notas.get("apuramento"),
        "url": "/".join(entry.url.split("/")[:4]) + "/" if several else entry.url,
        "ficheiro": entry.path.rpartition("/")[0] + "/" if several else entry.path,
        "consultado": max(str(e.fetched) for _, e in parts),
        "bytes": sum(e.bytes for _, e in parts),
        "sha256": None if several else entry.sha256,
        "atualizado": notas.get("atualizado"),
    }


def _linhas_ficheiros(fonte_id: str, parts: Ficheiros) -> list[Linha]:
    return [
        {
            "fonte_id": fonte_id,
            "ficheiro": entry.path,
            "url": entry.url,
            "consultado": str(entry.fetched),
            "bytes": entry.bytes,
            "sha256": entry.sha256,
        }
        for _, entry in parts
    ]


def _territorios_do_ato(ref: Referencia, aliases: Iterable[Linha]) -> list[Territorio]:
    """Return the territories the sources of the act report, with their ancestors.

    The reference list may hold territories created after the act; only those
    a source row was tied to belong to the table of the act.
    """
    found: dict[str, Territorio] = {}
    pending = sorted({str(alias["territorio_id"]) for alias in aliases})
    while pending:
        territorio = ref.obter(pending.pop())
        if territorio.territorio_id in found:
            continue
        found[territorio.territorio_id] = territorio
        if territorio.pai_id is not None:
            pending.append(territorio.pai_id)
    return sorted(found.values(), key=lambda t: t.territorio_id)


def _linhas_territorio(territorios: Iterable[Territorio], fonte_id: str) -> list[Linha]:
    return [
        {
            "territorio_id": t.territorio_id,
            "sistema": t.sistema,
            "codigo": t.codigo,
            "nivel": t.nivel,
            "nome": t.nome,
            "pai_id": t.pai_id,
            "fonte_id": fonte_id if t.sistema == "INE" else None,
            "fonte_local": t.fonte_local,
        }
        for t in territorios
    ]


def _registar(
    tables: dict[str, list[Linha]],
    fonte_id: str,
    parts: Ficheiros,
    notas: dict[str, str],
    titulo: str,
) -> None:
    """Add a source and its files to the tables."""
    tables["fonte"].append(_linha_fonte(fonte_id, parts, notas, titulo))
    tables["fonte_ficheiro"].extend(_linhas_ficheiros(fonte_id, parts))


def _escrever(out: Path, name: str, rows: list[Linha]) -> int:
    """Write one table, sorted by its leading columns, replacing it atomically."""
    schema = SCHEMAS[name]

    def key(row: Linha) -> tuple[str, ...]:
        return tuple("" if row[column] is None else str(row[column]) for column in schema.names)

    table = pa.Table.from_pylist(sorted(rows, key=key), schema=schema)
    partial = out / f"{name}.parquet.part"
    pq.write_table(table, partial, compression="zstd")
    os.replace(partial, out / f"{name}.parquet")
    return table.num_rows


def _fontes_do_ato(
    ato: Ato, data: Path, entries: dict[str, manifest.Entry], tables: dict[str, list[Linha]]
) -> list[Fonte]:
    """Verify and parse every source of the act; files nothing reads are only listed."""
    ato_id = ato.ato_id
    # The table by constituency and the lists of candidates come last: they reuse
    # the territories abroad that the other sources of the act define.
    catalogued = catalogue.files_for(ato_id)
    if not catalogued:
        raise BuildError(f"{ato_id}: no source files in the catalogue")
    depois = (
        "cne-quadro",
        catalogue.MAPA_NACIONAL,
        catalogue.MAPA_TRANSCRITO,
        catalogue.QUADRO_EUROPEU,
    )
    items = sorted(
        (
            item
            for item in catalogued
            if item.role not in (catalogue.CANDIDATOS, catalogue.RETIFICACAO_NACIONAL)
        ),
        key=lambda item: depois.index(item.role) + 1 if item.role in depois else 0,
    )
    emendas: Ficheiros = tuple(
        (item, _verified(item, data, entries))
        for item in catalogued
        if item.role == catalogue.RETIFICACAO_NACIONAL
    )
    parts: Ficheiros = tuple(
        (item, _verified(item, data, entries))
        for item in catalogued
        if item.role == catalogue.CANDIDATOS
    )
    correcoes = _correcoes_do_ato(ato_id, data, catalogued)
    fontes: list[Fonte] = []
    for item in items:
        entry = _verified(item, data, entries)
        if item.role in POR_LER:
            _registar(tables, f"{ato_id}/{item.role}", ((item, entry),), {}, _titulo(item, ato))
            continue
        fonte_id = f"{ato_id}/{item.role}"
        partes: Ficheiros = ()
        if item.role == catalogue.MAPA_NACIONAL and emendas:
            parsed = _ler_retificado(item, emendas, ato, data)
            partes = ((item, entry), *emendas)
        elif item.role == catalogue.MAPA_TRANSCRITO:
            parsed = _ler_transcrito(item, entry, emendas, ato, data)
            partes = ((item, entry), *emendas) if emendas else ()
        else:
            parsed = _ler(item, ato, data / "raw" / item.path, correcoes)
        nomeados = tuple(c for c in correcoes.territorios_de_eleitos if c.fonte == item.path)
        if nomeados and not parsed.lugares:
            raise BuildError(f"{fonte_id}: corrections of headings for a source that has none")
        parsed = destrocar(
            parsed, [c for c in correcoes.nomes_trocados if c.fonte == item.path], fonte_id
        )
        parsed = _por_de_parte(parsed, nomeados, fonte_id)
        _blocos_por_ler(
            parsed, [b for b in correcoes.blocos_por_ler if b.fonte == item.path], fonte_id
        )
        named = tuple(place for place in nomeados if place.territorio)
        aside = tuple(place for place in nomeados if not place.territorio)
        fontes.append(Fonte(fonte_id, item, entry, parsed, partes, named, aside))
    if parts:
        item, entry = parts[0]
        parsed = _ler_candidatos(parts, ato, data)
        fontes.append(Fonte(f"{ato_id}/{item.role}", item, entry, parsed, parts))
    _siglas_dos_eleitos(fontes)
    _nomes_curtos(fontes)
    return fontes


def _ler_transcrito(
    item: catalogue.SourceFile, entry: manifest.Entry, emendas: Ficheiros, ato: Ato, data: Path
) -> Parsed:
    """Read the map of an act from the transcription of its image."""
    path = data / "transcricoes" / f"{ato.ato_id}.yaml"
    if not path.is_file():
        raise BuildError(f"{ato.ato_id}: no transcription of {item.path}")
    if len(emendas) > 1:
        raise BuildError(f"{item.path}: {len(emendas)} declarations for one map")
    if ato.tipo == "AR":
        return transcricao_deputados.parse_deputados(
            path.read_bytes(),
            ato_id=ato.ato_id,
            data_ato=ato.data,
            mapa=transcricao_deputados.Documento(item.path, entry.sha256),
            retificacao=next(
                (transcricao_deputados.Documento(x.path, e.sha256) for x, e in emendas), None
            ),
            origem=f"data/transcricoes/{path.name}",
        )
    return transcricao.parse_transcricao(
        path.read_bytes(),
        ato_id=ato.ato_id,
        data_ato=ato.data,
        ficheiro=item.path,
        sha256=entry.sha256,
        origem=f"data/transcricoes/{path.name}",
    )


def _ler_retificado(item: catalogue.SourceFile, emendas: Ficheiros, ato: Ato, data: Path) -> Parsed:
    """Read a national map with the declaration that corrects it."""
    if len(emendas) != 1:
        raise BuildError(f"{item.path}: {len(emendas)} declarations for one map")
    ((emenda, _),) = emendas
    for part in (item, emenda):
        if (data / "raw" / part.path).stat().st_size > part.max_bytes:
            raise BuildError(f"{part.path}: larger than the {part.max_bytes} bytes allowed")
    return cne_mapa_nacional.parse_mapa(
        (data / "raw" / item.path).read_bytes(),
        ato_id=ato.ato_id,
        data_ato=ato.data,
        orgao=ato.orgaos[0],
        origem=item.path,
        retificacao=cne_mapa_nacional.Retificacao(
            emenda.path, (data / "raw" / emenda.path).read_bytes()
        ),
    )


def _palavras(name: str) -> list[str]:
    return normalizar(name).split()


def _e_curto(short: str, full: str) -> bool:
    """Say whether every word of a name is in a longer one, in the same order."""
    words = iter(_palavras(full))
    return all(word in words for word in _palavras(short))


def _nomes_curtos(fontes: Sequence[Fonte]) -> None:
    """Give each candidate of the official map the name the provisional count calls them by.

    The map prints the whole name, which stays as the ``denominacao`` of the option.
    Each candidate must match one name of the other source and no other, and none may be left.
    """
    maps = [
        f
        for f in fontes
        if f.item.role in (catalogue.MAPA_NACIONAL, catalogue.MAPA_TRANSCRITO)
        and any(o.orgao == "PR" for o in f.parsed.opcoes)
    ]
    for fonte in maps:
        short = {o.sigla for f in fontes if f is not fonte for o in f.parsed.opcoes}
        names: dict[str, str] = {}
        for option in fonte.parsed.opcoes:
            found = [name for name in short if _e_curto(name, option.sigla)]
            if len(found) != 1:
                raise BuildError(
                    f"{option.fonte_local}: a candidate with {len(found)} names in the other source"
                )
            names[option.sigla] = found[0]
        if set(names.values()) != short:
            raise BuildError(f"{fonte.fonte_id}: not the candidates of the other source")
        fonte.parsed.opcoes[:] = [
            replace(o, sigla=names[o.sigla], denominacao=o.sigla) for o in fonte.parsed.opcoes
        ]
        fonte.parsed.presidentes[:] = [
            replace(p, sigla=names[p.sigla]) for p in fonte.parsed.presidentes
        ]


def _siglas_dos_eleitos(fontes: Sequence[Fonte]) -> None:
    """Fail where a map that ends each name with its sigla has elected under a sigla no list of the act has.

    A line cut before the sigla would give the last word of a name as one. The word is never quoted. A map printed in
    columns is left out: it gives each group of citizens its own sigla, which
    the provisional results do not, and its reader guards its rows of siglas.
    """
    known = {chave_sigla(row.sigla) for fonte in fontes for row in fonte.parsed.opcoes}
    for fonte in fontes:
        if (
            fonte.item.role != catalogue.MAPA_ELEITOS
            or fonte.item.path in catalogue.MAPAS_EM_COLUNAS
        ):
            continue
        odd = [
            person
            for person in fonte.parsed.eleitos
            if person.sigla is not None and chave_sigla(person.sigla) not in known
        ]
        if odd:
            raise BuildError(
                f"{fonte.fonte_id}: {len(odd)} elected under a sigla that no list of the act "
                f"has, the first at {odd[0].fonte_local}"
            )


NOTA_SUPRESSAO = (
    "{n} nome(s) das listas não são publicados, a pedido dos titulares (docs/privacy.md)."
)


def _suprimir(tables: dict[str, list[Linha]], ato_id: str, data: Path) -> None:
    """Leave out the names on the suppression list, and say how many per source.

    The whole row goes: a position on a list still points at its holder.
    """
    try:
        supressao = pessoas.carregar_supressao(data / "overrides" / "supressao.yaml")
    except pessoas.PessoasError as error:
        raise BuildError(str(error)) from error
    removed: Counter[str] = Counter()
    for table in ("candidatura", cargos.PUBLICADO):
        kept = [row for row in tables[table] if not supressao.abrange(ato_id, str(row["nome"]))]
        removed.update(str(row["fonte_id"]) for row in tables[table])
        removed.subtract(str(row["fonte_id"]) for row in kept)
        tables[table] = kept
    tables["fonte_nota"].extend(
        {"fonte_id": fonte_id, "marcador": "supressao", "texto": NOTA_SUPRESSAO.format(n=n)}
        for fonte_id, n in sorted(removed.items())
        if n
    )


def build(ato_id: str, data: Path) -> dict[str, int]:
    """Build the tables of one act under ``data/processed/<ato_id>/``; return row counts."""
    ato = ATOS.get(ato_id)
    if ato is None:
        raise BuildError(f"unknown act {ato_id!r}; known acts: {', '.join(sorted(ATOS))}")
    entries = manifest.load(data / "manifest.yaml")

    # The territory reference list.
    ref_item = next(
        (i for i in catalogue.files_for("territorio") if i.role == ato.territorio_ref), None
    )
    if ref_item is None:
        raise BuildError(
            f"{ato_id}: no catalogue entry for the territory list {ato.territorio_ref!r}"
        )
    ref_entry = _verified(ref_item, data, entries)
    ref_id = f"territorio/{ref_item.role}"
    ref = _referencia(ato, ref_item, data / "raw" / ref_item.path)

    tables: dict[str, list[Linha]] = {name: [] for name in SCHEMAS}
    tables["ato"].append(
        {
            "ato_id": ato.ato_id,
            "tipo": ato.tipo,
            "data": ato.data,
            "designacao": ato.designacao,
            "ambito": ato.ambito,
        }
    )
    _registar(tables, ref_id, ((ref_item, ref_entry),), {}, _titulo(ref_item, ato))

    fontes = _fontes_do_ato(ato, data, entries, tables)
    for fonte in fontes:
        _registar(tables, fonte.fonte_id, fonte.partes, fonte.notas, _titulo(fonte.item, ato))
        tables["fonte_nota"].extend(
            {"fonte_id": fonte.fonte_id, "marcador": key.partition(" ")[2], "texto": text}
            for key, text in fonte.notas.items()
            if key.startswith(("nota ", "mensagem "))
        )
        for name, rows in _linhas_da_fonte(fonte, ref).items():
            tables[name].extend(rows)
    _suprimir(tables, ato_id, data)
    territorios = _territorios_do_ato(ref, tables["territorio_alias"])
    for nivel, expected in (("concelho", ato.concelhos), ("freguesia", ato.freguesias)):
        found = sum(1 for t in territorios if t.nivel == nivel)
        if found != expected:
            raise BuildError(
                f"{ato_id}: the sources cover {found} {nivel}s, the act expects {expected}"
            )
    tables["territorio"] = _linhas_territorio(territorios, ref_id)
    tables["resultado"], tables["resultado_opcao"] = _canonico(
        tables["resultado_fonte"], tables["resultado_opcao_fonte"]
    )

    # After the names left out on request: an office is never derived for one of them.
    tables[cargos.TABELA] = cargos.derivar(tables["candidatura"], tables["resultado_opcao_fonte"])

    out = data / "processed" / ato_id
    out.mkdir(parents=True, exist_ok=True)
    counts = {name: _escrever(out, name, rows) for name, rows in tables.items()}
    # The links between people were made from the tables this build replaced.
    pessoas.invalidar(data)
    return counts
