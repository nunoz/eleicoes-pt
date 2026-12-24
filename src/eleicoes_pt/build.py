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
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from eleicoes_pt import catalogue, cne_quadro_ar, manifest, overrides, sgmai_ar, sgmai_largo
from eleicoes_pt.atos import ATOS, ORGAOS, Ato
from eleicoes_pt.cne_mapa_al import Correcoes, chave_sigla, normalizar, read_archive
from eleicoes_pt.model import Parsed, Resultado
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
    read_listas,
    read_revisao,
    territorios_de,
)

Linha = dict[str, object]

# Precedence between sources of the same organ and territory.
PRECEDENCIA = {"definitivo": 2, "provisorio": 1}

# Titles of the sources, as shown to readers of the data (Portuguese).
TITULOS = {
    "sgmai-cm": "Resultados do escrutínio provisório — Câmara Municipal",
    "sgmai-am": "Resultados do escrutínio provisório — Assembleia Municipal",
    "sgmai-af": "Resultados do escrutínio provisório — Assembleia de Freguesia",
    "cne-mapa": "Mapa oficial dos resultados das eleições gerais dos órgãos das autarquias locais",
    "cne-quadro": "Quadro de resultados por círculo eleitoral — Assembleia da República",
    "ine-1960-2021": "Código da Divisão Administrativa — comparação 1960-2021",
    "ine-2025": "Código da Divisão Administrativa — revisão de 2025",
}
# Catalogued files of an act that no parser reads yet: they are listed as sources
# without rows, and the quality report says so.
POR_LER = ("sgmai-estrangeiro", "sgmai-repeticao-europa")
# What is recorded when a source does not say which count it publishes (ADR 0004).
APURAMENTO_OMISSO = {"SGMAI": "provisorio"}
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
            ("ordem", _INT),
            ("nome", _STR),
            ("eleito", pa.bool_()),
            ("fonte_id", _STR),
            ("fonte_local", _STR),
        ]
    ),
}


class BuildError(RuntimeError):
    """The raw files of an act cannot be turned into consistent tables."""


@dataclass(frozen=True, slots=True)
class Fonte:
    """One source file of the act, verified and parsed."""

    fonte_id: str
    item: catalogue.SourceFile
    entry: manifest.Entry
    parsed: Parsed

    @property
    def apuramento(self) -> str:
        """Return whether the source is a provisional or a definitive count."""
        stated = self.parsed.notas.get("apuramento")
        return stated if stated is not None else APURAMENTO_OMISSO[self.item.source]

    @property
    def notas(self) -> dict[str, str]:
        """Return the notes of the source, with what the build assumed about it."""
        if "apuramento" in self.parsed.notas:
            return self.parsed.notas
        return {
            **self.parsed.notas,
            "apuramento": self.apuramento,
            "nota apuramento": NOTA_APURAMENTO,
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
    return correcoes


def _ler(
    item: catalogue.SourceFile,
    ato: Ato,
    path: Path,
    correcoes: overrides.Correcoes | None = None,
) -> Parsed:
    if item.role == "sgmai" and ato.leitor == "sgmai-ar":
        return sgmai_ar.read_workbook(
            path, ato_id=ato.ato_id, data_ato=ato.data, orgao=ato.orgaos[0], origem=item.path
        )
    if item.role == "sgmai" and ato.leitor == "sgmai-largo":
        return sgmai_largo.read_workbook(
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
                correcoes=_correcoes_do_mapa(item, correcoes or overrides.Correcoes()),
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


def _resolver_da_fonte(
    rows: Sequence[Resultado], orgao: str, ref: Referencia
) -> dict[Chave, Alias]:
    """Tie the rows of the levels only the source defines: abroad, and constituencies."""
    aliases: dict[Chave, Alias] = {}
    above: dict[str, str] = {}
    for nivel, cut in zip(NIVEIS_ESTRANGEIRO, (0, 2, 4), strict=True):
        group = [row for row in rows if (row.orgao, row.nivel) == (orgao, nivel)]
        parents = _pais_no_estrangeiro(group, above, cut)
        above = {}
        for row, pai_id in zip(group, parents, strict=True):
            pedido = Pedido(row.codigo, row.nome, pai_id, row.fonte_local)
            alias = ref.da_fonte(pedido, nivel, sistema="SGMAI")
            aliases[_chave(row)] = alias
            above[row.codigo] = alias.territorio_id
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
        aliases.update(_resolver_da_fonte(rows, orgao, ref))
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


def _resolver(fonte: Fonte, ref: Referencia) -> dict[Chave, Alias]:
    """Tie every row of a source to a territory; no two rows may share one."""
    rows = fonte.parsed.resultados
    repeated = [key for key, n in Counter(_chave(r) for r in rows).items() if n > 1]
    if repeated:
        raise BuildError(
            f"{fonte.fonte_id}: printed codes repeated within an organ: {repeated[:5]}"
        )
    try:
        if fonte.item.role == "cne-mapa":
            aliases = _resolver_cne(fonte, ref)
        elif fonte.item.role == "cne-quadro":
            aliases = _resolver_quadro(fonte, ref)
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
                "votos": option.votos,
                "mandatos": option.mandatos,
                "fonte_local": option.fonte_local,
            }
        )
    for person in fonte.parsed.eleitos:
        nivel = ORGAOS[person.orgao].elege[0]
        territorio_id = aliases[(person.orgao, nivel, person.codigo)].territorio_id
        key = chave_sigla(person.sigla) if person.sigla else None
        tables["candidatura"].append(
            {
                "candidatura_id": "/".join(
                    (person.ato_id, person.orgao, territorio_id, key or "-", f"{person.ordem:03d}")
                ),
                "ato_id": person.ato_id,
                "orgao": person.orgao,
                "territorio_id": territorio_id,
                "sigla_chave": key,
                "sigla": person.sigla,
                "ordem": person.ordem,
                "nome": person.nome,
                "eleito": True,
                "fonte_id": fonte.fonte_id,
                "fonte_local": person.fonte_local,
            }
        )
    return tables


def _canonico(resultados: list[Linha], opcoes: list[Linha]) -> tuple[list[Linha], list[Linha]]:
    """Return, per organ and territory, the rows of the source with precedence."""
    chosen: dict[tuple[object, object], Linha] = {}
    for row in resultados:
        key = (row["orgao"], row["territorio_id"])
        current = chosen.get(key)
        rank = PRECEDENCIA[str(row["apuramento"])]
        if current is None or rank > PRECEDENCIA[str(current["apuramento"])]:
            chosen[key] = row
        elif rank == PRECEDENCIA[str(current["apuramento"])]:
            raise BuildError(
                f"{key}: {row['fonte_id']} and {current['fonte_id']} have the same precedence"
            )
    kept = [
        option
        for option in opcoes
        if chosen[(option["orgao"], option["territorio_id"])]["fonte_id"] == option["fonte_id"]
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


def _linha_fonte(
    fonte_id: str,
    item: catalogue.SourceFile,
    entry: manifest.Entry,
    notas: dict[str, str],
    titulo: str,
) -> Linha:
    return {
        "fonte_id": fonte_id,
        "entidade": item.source,
        "titulo": titulo,
        "tipo": "oficial",
        "apuramento": notas.get("apuramento"),
        "url": entry.url,
        "ficheiro": entry.path,
        "consultado": str(entry.fetched),
        "bytes": entry.bytes,
        "sha256": entry.sha256,
        "atualizado": notas.get("atualizado"),
    }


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
    tables["fonte"].append(_linha_fonte(ref_id, ref_item, ref_entry, {}, _titulo(ref_item, ato)))

    # The table by constituency comes last: it reuses the territories abroad that
    # the other sources of the act define.
    items = sorted(catalogue.files_for(ato_id), key=lambda item: item.role == "cne-quadro")
    if not items:
        raise BuildError(f"{ato_id}: no source files in the catalogue")
    correcoes = _correcoes_do_ato(ato_id, data, items)
    for item in items:
        entry = _verified(item, data, entries)
        if item.role in POR_LER:
            tables["fonte"].append(
                _linha_fonte(f"{ato_id}/{item.role}", item, entry, {}, _titulo(item, ato))
            )
            continue
        fonte = Fonte(
            f"{ato_id}/{item.role}",
            item,
            entry,
            _ler(item, ato, data / "raw" / item.path, correcoes),
        )
        tables["fonte"].append(
            _linha_fonte(fonte.fonte_id, item, entry, fonte.notas, _titulo(item, ato))
        )
        tables["fonte_nota"].extend(
            {"fonte_id": fonte.fonte_id, "marcador": key.partition(" ")[2], "texto": text}
            for key, text in fonte.notas.items()
            if key.startswith(("nota ", "mensagem "))
        )
        for name, rows in _linhas_da_fonte(fonte, ref).items():
            tables[name].extend(rows)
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

    out = data / "processed" / ato_id
    out.mkdir(parents=True, exist_ok=True)
    return {name: _escrever(out, name, rows) for name, rows in tables.items()}
