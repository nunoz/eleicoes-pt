"""Which territory of one INE list is which territory of the next (ADR 0019).

A territory code does not mean the same place in every year. What ties the
lists of two dates together is what the INE publishes: the comparison list of
1960 to 2021, whose rows align the same territory across the census dates, the
correspondence of the reorganisation of 2013 and the two correspondences of
the revision of 2025. Nothing here is inferred from a name or from a code
alone, with one exception that the sources bound: a territory that the
correspondence of 2025 does not name and that has the same code and the same
name in the lists of 2021 and of 2025 is the same territory.

The parsers are pure: rows in, pairs out. :func:`ligacoes` turns them into
the table, checking each document against the lists it speaks of.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from python_calamine import CalamineWorkbook

from eleicoes_pt import catalogue, manifest
from eleicoes_pt.model import ParseError, texto
from eleicoes_pt.territorio import (
    Listas,
    Row,
    Territorio,
    chave_nome,
    nivel_do_codigo,
    read_listas,
    read_revisao,
)

PASTA = "_territorio"
TABELA = "territorio_correspondencia"

# The first list an act of the data set uses; older columns tie nothing here.
DESDE = date(1981, 12, 31)
ANTES_DE_2013 = date(2011, 12, 31)
DEPOIS_DE_2013 = date(2021, 12, 31)
REVISAO_2025 = date(2025, 3, 15)

IGUAL = "igual"
RENOMEADO = "renomeado"
RECODIFICADO = "recodificado"
AGREGADO = "agregado_em"
DESAGREGADO = "desagregado_em"
REPOSTO = "reposto_em"
# The relations that say both ends are one territory.
MESMO = frozenset({IGUAL, RENOMEADO, RECODIFICADO, REPOSTO})

_PARTE = "(parte)"
_CODIGO_DE_FREGUESIA = re.compile(r"\d{4}[0-9A-Z]{2}")
_FREGUESIA = "freguesia"

_CABECALHO_2013 = (
    "código",
    "freguesias antes da reorganização",
    "freguesias - reorganização de 2013",
    "código novo",
)
_CABECALHO_EXTINTAS = (
    "designação - município",
    "código - freguesias extintas 2025",
    "designação - freguesias extintas 2025",
    "código - freguesias novas 2025",
    "designação - freguesias novas 2025",
)
_CABECALHO_REPOSTAS = (
    "código - freguesias antes da reorganização administrativa de 2013",
    "designação - freguesias antes da reorganização administrativa de 2013",
    "designação - município",
    "código - freguesias repostas em 2025",
    "designação - freguesias repostas em 2025",
)

ESQUEMA = pa.schema(
    [
        ("de_data", pa.date32()),
        ("de_id", pa.string()),
        ("de_nome", pa.string()),
        ("para_data", pa.date32()),
        ("para_id", pa.string()),
        ("para_nome", pa.string()),
        ("nivel", pa.string()),
        ("relacao", pa.string()),
        ("parcial", pa.bool_()),
        ("ano", pa.int16()),
        ("fonte", pa.string()),
        ("fonte_local", pa.string()),
    ]
)


class CorrespondenciaError(RuntimeError):
    """The documents of the INE do not agree with the lists they speak of."""


@dataclass(frozen=True, slots=True)
class Par:
    """One row of a correspondence document: a code before and a code after."""

    de: str
    de_nome: str
    para: str
    para_nome: str
    parcial: bool
    local: str


@dataclass(frozen=True, slots=True)
class Ligacao:
    """One row of the table: a territory of one list and a territory of a later one.

    ``ano`` is the year of the reorganisation, where the document names one.
    """

    de_data: date
    de_id: str
    de_nome: str
    para_data: date
    para_id: str
    para_nome: str
    nivel: str
    relacao: str
    parcial: bool
    ano: int | None
    fonte: str
    fonte_local: str


# --- Parsers ------------------------------------------------------------------------


def _etiqueta(cell: object) -> str:
    return " ".join(texto(cell).lower().split())


def _codigo(cell: object, where: str) -> str:
    """Return the six characters of a freguesia code; some cells hold it as a number."""
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)
    codigo = texto(cell)
    if not _CODIGO_DE_FREGUESIA.fullmatch(codigo):
        raise ParseError(f"{where}: unexpected freguesia code {codigo!r}")
    return codigo


def _linhas(
    rows: Sequence[Row], cabecalho: tuple[str, ...], origem: str
) -> Iterable[tuple[int, Row]]:
    """Check the header row and give the data rows with their 1-based numbers."""
    if not rows:
        raise ParseError(f"{origem}: empty sheet")
    found = tuple(_etiqueta(cell) for cell in rows[0][: len(cabecalho)])
    if found != cabecalho:
        raise ParseError(f"{origem}: unexpected header row {found!r}")
    data = [(number, row) for number, row in enumerate(rows[1:], start=2)]
    if not data:
        raise ParseError(f"{origem}: no data rows")
    for number, row in data:
        if len(row) < len(cabecalho) or not all(texto(cell) for cell in row[: len(cabecalho)]):
            raise ParseError(f"{origem}!{number}: a row with an empty cell")
    return data


def _sem_repetidos(pares: list[Par], origem: str) -> list[Par]:
    seen: set[tuple[str, str]] = set()
    for par in pares:
        if (par.de, par.para) in seen:
            raise ParseError(f"{par.local}: the pair {par.de} -> {par.para} comes twice")
        seen.add((par.de, par.para))
    return pares


def parse_2013(rows: Sequence[Row], origem: str) -> list[Par]:
    """Parse the correspondence of the reorganisation of 2013.

    One row per freguesia of before and freguesia of after that holds it, whole
    or in part: old code, old name, new name, new code. A name that ends in
    "(parte)" says only a part of the old freguesia went to the new one.
    """
    pares: list[Par] = []
    for number, row in _linhas(rows, _CABECALHO_2013, origem):
        where = f"{origem}!{number}"
        nome = texto(row[1])
        parcial = nome.endswith(_PARTE)
        pares.append(
            Par(
                _codigo(row[0], where),
                nome.removesuffix(_PARTE).strip(),
                _codigo(row[3], where),
                texto(row[2]),
                parcial,
                where,
            )
        )
    return _sem_repetidos(pares, origem)


def parse_extintas_2025(rows: Sequence[Row], origem: str) -> list[Par]:
    """Parse the correspondence of 2025 between the freguesias that ended and the new ones.

    One row per new freguesia: município, code and name of the freguesia it
    was taken from, code and name of the new one.
    """
    pares = [
        Par(
            _codigo(row[1], f"{origem}!{number}"),
            texto(row[2]),
            _codigo(row[3], f"{origem}!{number}"),
            texto(row[4]),
            False,
            f"{origem}!{number}",
        )
        for number, row in _linhas(rows, _CABECALHO_EXTINTAS, origem)
    ]
    return _um_por_novo(_sem_repetidos(pares, origem), origem)


def parse_repostas_2025(rows: Sequence[Row], origem: str) -> list[Par]:
    """Parse the correspondence of 2025 between the freguesias of before 2013 and the restored.

    One row per restored freguesia: its code and name before the
    reorganisation of 2013, município, its code and name since 2025. Cells
    beyond the fifth column hold a legend of the sheet, not data.
    """
    pares = [
        Par(
            _codigo(row[0], f"{origem}!{number}"),
            texto(row[1]),
            _codigo(row[3], f"{origem}!{number}"),
            texto(row[4]),
            False,
            f"{origem}!{number}",
        )
        for number, row in _linhas(rows, _CABECALHO_REPOSTAS, origem)
    ]
    olds = Counter(par.de for par in pares)
    twice = sorted(code for code, count in olds.items() if count > 1)
    if twice:
        raise ParseError(f"{origem}: old codes restored twice: {twice[:5]}")
    return _um_por_novo(_sem_repetidos(pares, origem), origem)


def _um_por_novo(pares: list[Par], origem: str) -> list[Par]:
    news = Counter(par.para for par in pares)
    twice = sorted(code for code, count in news.items() if count > 1)
    if twice:
        raise ParseError(f"{origem}: new codes in two rows: {twice[:5]}")
    return pares


def read_folha(path: Path, origem: str) -> tuple[Sequence[Row], str]:
    """Read the single sheet of a correspondence workbook; return its rows and its place."""
    book = CalamineWorkbook.from_path(str(path))
    if len(book.sheet_names) != 1:
        raise ParseError(f"{origem}: expected one sheet, found {book.sheet_names}")
    name = book.sheet_names[0]
    return book.get_sheet_by_name(name).to_python(skip_empty_area=False), f"{origem}#{name}"


# --- From the documents to the table ------------------------------------------------


@dataclass(frozen=True, slots=True)
class Documentos:
    """What the INE publishes, parsed, each with its path in the manifest."""

    listas: Listas
    fonte_listas: str
    revisao: Sequence[Territorio]
    fonte_revisao: str
    de_2013: Sequence[Par]
    fonte_2013: str
    extintas: Sequence[Par]
    fonte_extintas: str
    repostas: Sequence[Par]
    fonte_repostas: str


def _local(listas: Listas, linha: int) -> str:
    return f"{listas.origem}!{linha}"


def _das_listas(docs: Documentos) -> list[Ligacao]:
    """Return the links the comparison list states: the rows that align two dates.

    The freguesias of 2011 and 2021 are left to the correspondence of 2013,
    which is the document of that reorganisation.
    """
    listas = docs.listas
    dates = sorted(day for day in listas.colunas if day >= DESDE)
    found: list[Ligacao] = []
    for before, after in itertools.pairwise(dates):
        for row in listas.linhas:
            if before not in row or after not in row:
                continue
            de = listas.colunas[before][row[before]]
            para = listas.colunas[after][row[after]]
            nivel = nivel_do_codigo(de.codigo)
            if nivel == _FREGUESIA and (before, after) == (ANTES_DE_2013, DEPOIS_DE_2013):
                continue
            found.append(
                Ligacao(
                    before,
                    de.territorio_id,
                    de.nome,
                    after,
                    para.territorio_id,
                    para.nome,
                    nivel,
                    _mesmo(de.territorio_id, de.nome, para.territorio_id, para.nome),
                    False,
                    None,
                    docs.fonte_listas,
                    _local(listas, para.linha),
                )
            )
    return found


def _mesmo(de: str, de_nome: str, para: str, para_nome: str) -> str:
    if de != para:
        return RECODIFICADO
    return IGUAL if chave_nome(de_nome) == chave_nome(para_nome) else RENOMEADO


def _freguesias(codes: Iterable[tuple[str, str]]) -> set[str]:
    return {tid for tid, codigo in codes if nivel_do_codigo(codigo) == _FREGUESIA}


def _conferir(found: set[str], expected: set[str], what: str) -> None:
    if found != expected:
        missing, extra = sorted(expected - found), sorted(found - expected)
        raise CorrespondenciaError(
            f"{what}: {len(missing)} codes of the list are not in the document "
            f"({missing[:5]}) and {len(extra)} of the document are not in the list ({extra[:5]})"
        )


def _de_2013(docs: Documentos) -> list[Ligacao]:
    """Return the links of the reorganisation of 2013, checked against the two lists."""
    before = docs.listas.colunas[ANTES_DE_2013]
    after = docs.listas.colunas[DEPOIS_DE_2013]
    pares = docs.de_2013
    _conferir(
        {par.de for par in pares},
        _freguesias((e.territorio_id, e.codigo) for e in before.values()),
        f"{docs.fonte_2013} against the list of {ANTES_DE_2013.year}",
    )
    _conferir(
        {par.para for par in pares},
        _freguesias((e.territorio_id, e.codigo) for e in after.values()),
        f"{docs.fonte_2013} against the list of {DEPOIS_DE_2013.year}",
    )
    olds, news = Counter(par.de for par in pares), Counter(par.para for par in pares)
    found: list[Ligacao] = []
    for par in pares:
        if news[par.para] > 1:
            relacao = AGREGADO
        elif olds[par.de] > 1:
            relacao = DESAGREGADO
        else:
            relacao = _mesmo(par.de, par.de_nome, par.para, par.para_nome)
        found.append(
            Ligacao(
                ANTES_DE_2013,
                par.de,
                par.de_nome,
                DEPOIS_DE_2013,
                par.para,
                par.para_nome,
                _FREGUESIA,
                relacao,
                par.parcial,
                2013,
                docs.fonte_2013,
                par.local,
            )
        )
    return found


def _de_2025(docs: Documentos) -> list[Ligacao]:
    """Return the links of the revision of 2025, checked against the lists of 2021 and 2025."""
    before = docs.listas.colunas[DEPOIS_DE_2013]
    old = docs.listas.colunas[ANTES_DE_2013]
    after = {t.territorio_id: t for t in docs.revisao if t.sistema == "INE"}
    ended = {par.de for par in docs.extintas}
    new = {par.para for par in docs.extintas}
    if {par.para for par in docs.repostas} != new:
        raise CorrespondenciaError(
            f"{docs.fonte_extintas} and {docs.fonte_repostas} do not name the same new freguesias"
        )
    kept = set(before) - ended
    _conferir(kept | new, set(after), f"{docs.fonte_extintas} against the list of 2025")
    if ended - set(before) or new & set(before):
        raise CorrespondenciaError(
            f"{docs.fonte_extintas}: its codes do not fit the list of {DEPOIS_DE_2013.year}"
        )
    unknown = sorted(par.de for par in docs.repostas if par.de not in old)
    if unknown:
        raise CorrespondenciaError(
            f"{docs.fonte_repostas}: codes that are not in the list of {ANTES_DE_2013.year}: "
            f"{unknown[:5]}"
        )
    renamed = sorted(
        tid for tid in kept if chave_nome(before[tid].nome) != chave_nome(after[tid].nome)
    )
    if renamed:
        # A code the documents of 2025 do not name is the same place only under the same name.
        raise CorrespondenciaError(
            f"{docs.fonte_revisao}: codes with another name than in the list of "
            f"{DEPOIS_DE_2013.year}, which no correspondence names: {renamed[:5]}"
        )
    found = [
        Ligacao(
            DEPOIS_DE_2013,
            tid,
            before[tid].nome,
            REVISAO_2025,
            tid,
            after[tid].nome,
            after[tid].nivel,
            IGUAL,
            False,
            None,
            docs.fonte_revisao,
            after[tid].fonte_local or docs.fonte_revisao,
        )
        for tid in sorted(kept)
    ]
    for pares, day, relacao, fonte in (
        (docs.extintas, DEPOIS_DE_2013, DESAGREGADO, docs.fonte_extintas),
        (docs.repostas, ANTES_DE_2013, REPOSTO, docs.fonte_repostas),
    ):
        found.extend(
            Ligacao(
                day,
                par.de,
                par.de_nome,
                REVISAO_2025,
                par.para,
                par.para_nome,
                _FREGUESIA,
                relacao,
                False,
                2025,
                fonte,
                par.local,
            )
            for par in pares
        )
    return found


def ligacoes(docs: Documentos) -> list[Ligacao]:
    """Return every link the documents state, each checked against the lists."""
    found = [*_das_listas(docs), *_de_2013(docs), *_de_2025(docs)]
    keys = Counter((link.de_data, link.de_id, link.para_data, link.para_id) for link in found)
    twice = sorted(key[1] for key, count in keys.items() if count > 1)
    if twice:
        raise CorrespondenciaError(f"links stated twice, from {twice[:5]}")
    return found


# --- Lineages: one territory through the lists ---------------------------------------

No = tuple[date, str]


@dataclass(frozen=True, slots=True)
class Linhagens:
    """The territories the documents follow from list to list.

    ``chave`` gives, for a territory of one list, the key of its lineage: the
    identifier it has in the last list that has it. ``nos`` gives the
    territories of each lineage, oldest first, and ``vizinhas`` the links that
    tie a lineage to another one (unions, separations).
    """

    chave: Mapping[No, str]
    nos: Mapping[str, tuple[No, ...]]
    vizinhas: Mapping[str, tuple[Ligacao, ...]]


def _raiz(parents: dict[No, No], node: No) -> No:
    while parents[node] != node:
        parents[node] = parents[parents[node]]
        node = parents[node]
    return node


def _grupos(links: Sequence[Ligacao]) -> list[list[No]]:
    """Return the territories tied by the links that say "the same", each group oldest first."""
    parents: dict[No, No] = {}
    for link in links:
        for node in ((link.de_data, link.de_id), (link.para_data, link.para_id)):
            parents.setdefault(node, node)
        if link.relacao in MESMO:
            a = _raiz(parents, (link.de_data, link.de_id))
            b = _raiz(parents, (link.para_data, link.para_id))
            parents[max(a, b)] = min(a, b)
    groups: dict[No, list[No]] = defaultdict(list)
    for node in parents:
        groups[_raiz(parents, node)].append(node)
    found = [sorted(nodes) for nodes in groups.values()]
    for nodes in found:
        if len({day for day, _ in nodes}) != len(nodes):
            raise CorrespondenciaError(f"two territories of one list in the lineage of {nodes[0]}")
    return found


def _com_chave(groups: Sequence[list[No]]) -> dict[str, tuple[No, ...]]:
    """Give each lineage its key: its last identifier, with the year where two share it."""
    by_last: dict[str, list[list[No]]] = defaultdict(list)
    for nodes in groups:
        by_last[nodes[-1][1]].append(nodes)
    nos: dict[str, tuple[No, ...]] = {}
    for tid, lineages in by_last.items():
        # The lineage that reaches the latest list keeps the bare identifier.
        lineages.sort(key=lambda nodes: nodes[-1], reverse=True)
        for index, nodes in enumerate(lineages):
            key = tid if index == 0 else f"{tid}-{nodes[-1][0].year}"
            if key in nos:
                raise CorrespondenciaError(f"two lineages would share the key {key}")
            nos[key] = tuple(nodes)
    return nos


def linhagens(links: Sequence[Ligacao]) -> Linhagens:
    """Group the territories of the lists into lineages, by the links that say "the same"."""
    nos = _com_chave(_grupos(links))
    chave = {node: key for key, nodes in nos.items() for node in nodes}
    vizinhas: dict[str, list[Ligacao]] = defaultdict(list)
    for link in links:
        if link.relacao in MESMO:
            continue
        for key in {chave[(link.de_data, link.de_id)], chave[(link.para_data, link.para_id)]}:
            vizinhas[key].append(link)
    return Linhagens(chave, nos, {key: tuple(found) for key, found in vizinhas.items()})


# --- Files --------------------------------------------------------------------------

_PAPEIS = ("ine-1960-2021", "ine-2025", "ine-2013", "ine-2025-a", "ine-2025-b")


def _verificados(data: Path) -> dict[str, catalogue.SourceFile]:
    entries = manifest.load(data / "manifest.yaml")
    items = {item.role: item for item in catalogue.files_for("territorio")}
    for role in _PAPEIS:
        item = items.get(role)
        entry = entries.get(item.path) if item else None
        if item is None or entry is None:
            raise CorrespondenciaError(
                f"{role}: not fetched; run `eleicoes-pt fetch territorio` first"
            )
        try:
            manifest.verify(entry, data / "raw")
        except manifest.ManifestError as error:
            raise CorrespondenciaError(str(error)) from error
    return items


def origens(data: Path) -> list[tuple[str, str, str]]:
    """Return (role, address, date fetched) of each workbook, as the manifest has them."""
    entries = manifest.load(data / "manifest.yaml")
    items = {item.role: item for item in catalogue.files_for("territorio")}
    found: list[tuple[str, str, str]] = []
    for role in _PAPEIS:
        entry = entries.get(items[role].path) if role in items else None
        if entry is None:
            raise CorrespondenciaError(f"{role}: in use but not in the manifest")
        found.append((role, entry.url, entry.fetched))
    return found


def ler_documentos(data: Path) -> Documentos:
    """Read the five workbooks of the INE, each verified against the manifest."""
    items = _verificados(data)
    raw = data / "raw"
    parsed: dict[str, list[Par]] = {}
    for role, parser in (
        ("ine-2013", parse_2013),
        ("ine-2025-a", parse_extintas_2025),
        ("ine-2025-b", parse_repostas_2025),
    ):
        rows, origem = read_folha(raw / items[role].path, items[role].path)
        parsed[role] = parser(rows, origem)
    lists, revision = items["ine-1960-2021"], items["ine-2025"]
    return Documentos(
        read_listas(raw / lists.path, lists.path),
        lists.path,
        read_revisao(raw / revision.path, revision.path),
        revision.path,
        parsed["ine-2013"],
        items["ine-2013"].path,
        parsed["ine-2025-a"],
        items["ine-2025-a"].path,
        parsed["ine-2025-b"],
        items["ine-2025-b"].path,
    )


def _caminho(data: Path) -> Path:
    return data / "processed" / PASTA / f"{TABELA}.parquet"


def tabela(links: Sequence[Ligacao]) -> pa.Table:
    """Return the links as the table of the data set, in a fixed order."""
    ordered = sorted(links, key=lambda k: (k.de_data, k.de_id, k.para_data, k.para_id))
    columns = {
        name: [getattr(link, name) for link in ordered]
        for name in ESQUEMA.names  # pyright: ignore[reportUnknownMemberType]
    }
    return pa.table(columns, schema=ESQUEMA)


def construir(data: Path) -> list[Ligacao]:
    """Build the table from the fetched workbooks and write it; return its rows."""
    links = ligacoes(ler_documentos(data))
    linhagens(links)  # fails here, not in the site, if the documents contradict each other
    path = _caminho(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(tabela(links), path, compression="zstd")
    return links


def ler(data: Path) -> list[Ligacao] | None:
    """Read the table a build wrote, or nothing if there is none."""
    path = _caminho(data)
    if not path.is_file():
        return None
    rows = pq.read_table(path, schema=ESQUEMA).to_pylist()
    return [Ligacao(**row) for row in rows]


# --- Report -------------------------------------------------------------------------

_RELACOES_PT = {
    IGUAL: "mesmo território, mesmo código e nome",
    RENOMEADO: "mesmo território, nome diferente",
    RECODIFICADO: "mesmo território, código diferente",
    AGREGADO: "agregado noutro, com outros",
    DESAGREGADO: "separado em vários, ou de um que acabou",
    REPOSTO: "freguesia anterior a 2013 reposta em 2025",
}


def desacordos(docs: Documentos) -> dict[str, list[tuple[str, str]]]:
    """Return where the comparison list and the correspondence of 2013 differ on 2011 to 2021.

    The correspondence prevails (ADR 0019); the pairs are (code of 2011, code of 2021).
    """
    before = docs.listas.colunas[ANTES_DE_2013]
    aligned = {
        (old, new)
        for old, new in docs.listas.traducao(ANTES_DE_2013, DEPOIS_DE_2013).items()
        if nivel_do_codigo(before[old].codigo) == _FREGUESIA
    }
    olds, news = Counter(par.de for par in docs.de_2013), Counter(par.para for par in docs.de_2013)
    stated = {(par.de, par.para) for par in docs.de_2013}
    single = {pair for pair in stated if olds[pair[0]] == 1 and news[pair[1]] == 1}
    return {
        "so_na_lista": sorted(aligned - stated),
        "so_na_correspondencia": sorted(single - aligned),
    }


def relatorio(links: Sequence[Ligacao], docs: Documentos) -> str:
    """Return the quality report of the table, in Markdown."""
    counts = Counter((k.de_data.year, k.para_data.year, k.nivel, k.relacao) for k in links)
    lineages = linhagens(links)
    lines = [
        "# Correspondência entre territórios",
        "",
        "Gerado por `uv run just territorios`. Não editar à mão.",
        "",
        f"Linhas: {len(links)}.",
        "",
        f"Linhagens (um território seguido de lista em lista): {len(lineages.nos)}.",
        "",
        "| De | Para | Nível | Relação | Linhas |",
        "|---|---|---|---|---|",
    ]
    lines.extend(
        f"| {de} | {para} | {nivel} | {relacao} ({_RELACOES_PT[relacao]}) | {count} |"
        for (de, para, nivel, relacao), count in sorted(counts.items())
    )
    partial = sum(1 for link in links if link.parcial)
    differ = desacordos(docs)
    lines += [
        "",
        f"Linhas em que só parte do território passou para o seguinte: {partial}.",
        "",
        "## Onde os dois documentos do INE divergem (2011 para 2021)",
        "",
        "Vale a correspondência de 2013 (ADR 0019).",
        "",
        "| Caso | Pares (código de 2011 → código de 2021) |",
        "|---|---|",
    ]
    for label, key in (
        ("Alinhados na lista de comparação, não na correspondência", "so_na_lista"),
        ("Um para um na correspondência, não alinhados na lista", "so_na_correspondencia"),
    ):
        pairs = ", ".join(f"{old} → {new}" for old, new in differ[key]) or "nenhum"
        lines.append(f"| {label} | {pairs} |")
    return "\n".join(lines) + "\n"
