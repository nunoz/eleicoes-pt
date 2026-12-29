"""Data of the site: what the pages show, read from the processed tables.

The processed tables are too large to send to a browser whole, so the results
of each act and organ are cut into small JSON documents: one for the top of
the territory tree and one for each territory just below a root (a district, a
region, a continent abroad), holding everything under it. A document lists its
answers or lists and its sources once, and its rows refer to them by position.

Nothing is computed here: every figure is the one the processed tables hold,
and every row keeps the source it came from.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq

from eleicoes_pt.atos import ATOS, ORGAOS
from eleicoes_pt.correspondencia import Ligacao, Linhagens
from eleicoes_pt.nomes import nome_apresentado
from eleicoes_pt.territorio import data_da_lista

Linha = dict[str, object]
# Levels whose territories have a page of their own history across acts.
COM_HISTORICO = ("pais", "total", "estrangeiro", "regiao", "distrito", "ilha", "concelho")
RAIZ_PREFERIDA = ("TOTAL", "PT")
# Acts whose options are people or answers, not parties or lists.
SEM_PARTIDOS = ("PR", "REF")
# Levels from the widest to the narrowest, as the site orders them.
ORDEM_NIVEL = (
    "total",
    "pais",
    "estrangeiro",
    "continente",
    "pais-estrangeiro",
    "consulado",
    "regiao",
    "distrito",
    "ilha",
    "circulo",
    "concelho",
    "freguesia",
)
# What the sheet of 2025 says of every row it has counted.
TUDO_APURADO = "Resultados Apurados"

_NOME_SEGURO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


class SitioError(RuntimeError):
    """The site cannot be built from the data at hand."""


def nome_seguro(value: str) -> str:
    """Return a value that names a file of the site, or stop the build."""
    if not _NOME_SEGURO.fullmatch(value):
        raise SitioError(f"{value!r} cannot name a file of the site")
    return value


@dataclass(frozen=True, slots=True)
class Fonte:
    """One source of an act, as the site names it."""

    fonte_id: str
    entidade: str
    titulo: str
    oficial: bool
    apuramento: str | None
    url: str
    consultado: str
    notas: tuple[tuple[str, str], ...]
    ficheiros: int


@dataclass(frozen=True, slots=True)
class Territorio:
    """One territory of an act."""

    territorio_id: str
    nome: str
    nivel: str
    pai_id: str | None
    lista: date | None = None  # the date of the INE list it was taken from, if not the act's
    ine: bool = False  # whether it is a territory of a list of the INE


@dataclass(frozen=True, slots=True)
class Lista:
    """What a sigla stands for, as the site names it (ADR 0033)."""

    chave: str  # its identity, or one that holds only in the act where it has none
    nome: str  # across acts: that of a list of one act alone ends with its year
    tipo: str | None = None
    no_ato: str | None = None  # the name in its act; None where it has no identity


@dataclass(slots=True)
class Ato:
    """One act with everything its page shows."""

    ato_id: str
    tipo: str
    data: date
    designacao: str
    ambito: str
    orgaos: tuple[str, ...]
    fontes: tuple[Fonte, ...]
    territorios: dict[str, Territorio]
    resultados: list[Linha]
    opcoes: dict[tuple[str, str], list[Linha]] = field(default_factory=dict)
    candidaturas: int = 0
    presidentes: int = 0  # offices a source prints with a name (ADR 0027)

    def raizes(self, orgao: str) -> list[Linha]:
        """Return the rows of an organ nearest the top of the tree, the widest first."""
        rows = [row for row in self.resultados if row["orgao"] == orgao]
        depth = {id(row): len(self._cadeia(str(row["territorio_id"]))) for row in rows}
        top = min(depth.values(), default=0)
        order = {tid: position for position, tid in enumerate(RAIZ_PREFERIDA)}
        return sorted(
            (row for row in rows if depth[id(row)] == top),
            key=lambda row: (
                order.get(str(row["territorio_id"]), len(order)),
                str(row["territorio_id"]),
            ),
        )

    def _cadeia(self, territorio_id: str) -> list[str]:
        """Return a territory and those above it that the act has, nearest first."""
        chain = [territorio_id]
        while True:
            current = self.territorios.get(chain[-1])
            if current is None or current.pai_id is None or current.pai_id in chain:
                return chain
            if current.pai_id not in self.territorios:
                return chain
            chain.append(current.pai_id)

    def unidade(self, territorio_id: str) -> str | None:
        """Return the territory just below a root that a territory is under.

        A root has none. A territory whose parent is not in the table of the
        act is taken as a root.
        """
        chain = self._cadeia(territorio_id)
        return None if len(chain) == 1 else chain[-2]

    def acima(self, territorio_id: str, presentes: set[str]) -> str | None:
        """Return the nearest territory above one that is among ``presentes``.

        The parent of a concelho of the islands may have no row in an act: the
        concelho is then read under the region. Where nothing above has a row,
        the parent is the one the act gives.
        """
        for above in self._cadeia(territorio_id)[1:]:
            if above in presentes:
                return above
        place = self.territorios.get(territorio_id)
        return None if place is None else place.pai_id


def _tabela(folder: Path, name: str) -> list[Linha]:
    path = folder / f"{name}.parquet"
    return pq.read_table(path).to_pylist() if path.is_file() else []


def _fontes(folder: Path) -> tuple[Fonte, ...]:
    notas: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for row in _tabela(folder, "fonte_nota"):
        notas[str(row["fonte_id"])].append((str(row["marcador"]), str(row["texto"])))
    ficheiros: dict[str, int] = defaultdict(int)
    for row in _tabela(folder, "fonte_ficheiro"):
        ficheiros[str(row["fonte_id"])] += 1
    rows = sorted(_tabela(folder, "fonte"), key=lambda row: str(row["fonte_id"]))
    unsafe = [str(row["fonte_id"]) for row in rows if not str(row["url"]).startswith("https://")]
    if unsafe:
        raise SitioError(f"sources whose address is not https: {unsafe}")
    return tuple(
        Fonte(
            fonte_id=str(row["fonte_id"]),
            entidade=str(row["entidade"]),
            titulo=str(row["titulo"]),
            oficial=row["tipo"] == "oficial",
            apuramento=None if row["apuramento"] is None else str(row["apuramento"]),
            url=str(row["url"]),
            consultado=str(row["consultado"]),
            notas=tuple(sorted(notas[str(row["fonte_id"])])),
            ficheiros=ficheiros[str(row["fonte_id"])] or 1,
        )
        for row in rows
    )


def _mensagem(mensagem: object, notas: Mapping[str, str]) -> str | None:
    """Return what a row says of itself, with each note of the source in words.

    A row of an official map only carries the marks of its notes ("nota (1)"),
    which mean nothing away from the map. A sheet that says that the results
    are in says nothing a reader of the results needs.
    """
    if mensagem is None or mensagem == TUDO_APURADO:
        return None
    parts = [
        notas.get(part.removeprefix("nota "), part) if part.startswith("nota ") else part
        for part in str(mensagem).split("; ")
    ]
    # Two marks of one row may stand for the same text.
    return " ".join(
        part if len(parts) == 1 or part.endswith((".", ";")) else f"{part}."
        for part in dict.fromkeys(parts)
    )


def ler_ato(ato_id: str, data: Path) -> Ato:
    """Read the processed tables of one act."""
    folder = data / "processed" / ato_id
    rows = _tabela(folder, "ato")
    if len(rows) != 1:
        raise SitioError(f"{ato_id}: not built; run `eleicoes-pt build {ato_id}`")
    (row,) = rows
    territorios = {
        str(t["territorio_id"]): Territorio(
            str(t["territorio_id"]),
            str(t["nome"]),
            str(t["nivel"]),
            None if t["pai_id"] is None else str(t["pai_id"]),
            data_da_lista(None if t["fonte_local"] is None else str(t["fonte_local"])),
            t["sistema"] == "INE",
        )
        for t in _tabela(folder, "territorio")
    }
    opcoes: dict[tuple[str, str], list[Linha]] = defaultdict(list)
    for option in _tabela(folder, "resultado_opcao"):
        opcoes[str(option["orgao"]), str(option["territorio_id"])].append(option)
        if row["tipo"] == "PR":  # the options are people (ADR 0034)
            option["apresentado"] = nome_apresentado(str(option["sigla"]))
    resultados = _tabela(folder, "resultado")
    fontes = _fontes(folder)
    notas = {fonte.fonte_id: dict(fonte.notas) for fonte in fontes}
    for result in resultados:
        result["mensagem"] = _mensagem(result["mensagem"], notas.get(str(result["fonte_id"]), {}))
    present = {str(r["orgao"]) for r in resultados}
    return Ato(
        ato_id=ato_id,
        tipo=str(row["tipo"]),
        data=row["data"],  # type: ignore[arg-type]
        designacao=str(row["designacao"]),
        ambito=str(row["ambito"]),
        orgaos=tuple(orgao for orgao in ORGAOS if orgao in present),
        fontes=fontes,
        territorios=territorios,
        resultados=resultados,
        opcoes=dict(opcoes),
        candidaturas=len(_tabela(folder, "candidatura")),
        presidentes=len(_tabela(folder, "cargo_publicado")),
    )


def atos_construidos(data: Path) -> list[str]:
    """Return the acts the pipeline knows that have processed tables, oldest first."""
    built = [ato_id for ato_id in ATOS if (data / "processed" / ato_id / "ato.parquet").is_file()]
    return sorted(built, key=lambda ato_id: (ATOS[ato_id].data, ato_id))


def _votos(option: Linha) -> int:
    votes = option["votos"]
    return votes if isinstance(votes, int) else -1


def mostrada(option: Linha) -> str:
    """Return how a page writes an option: the sigla, or the name of a candidate."""
    return str(option.get("apresentado", option["sigla"]))


def _lista(option: Linha) -> Lista | None:
    found = option.get("lista")
    return found if isinstance(found, Lista) else None


def documento(
    ato: Ato, orgao: str, rows: Iterable[Linha], presentes: set[str]
) -> dict[str, object]:
    """Return the JSON document of some rows of one organ of an act.

    ``presentes`` are the territories the organ has rows for: the parent of a
    row is the nearest one above it among them.

    ``opcoes`` are [sigla, denominacao], with the key and the name of the
    identity after them where the sigla has one (ADR 0033), or no key and the
    name shown where the option is a person whose name the source prints in
    another case (ADR 0034), and ``fontes`` source identifiers; a
    row is [territory, name, level, parent, electors, voters, blank, null,
    seats, source, message, [[option, votes, seats], ...]], most voted first.
    """
    opcoes: dict[tuple[str | None, ...], int] = {}
    fontes: dict[str, int] = {}
    linhas: list[list[object]] = []
    for row in rows:
        tid = str(row["territorio_id"])
        place = ato.territorios[tid]
        votos: list[list[object]] = []
        for option in sorted(ato.opcoes.get((orgao, tid), []), key=lambda o: -_votos(o)):
            key: tuple[str | None, ...] = (
                str(option["sigla"]),
                None if option["denominacao"] is None else str(option["denominacao"]),
            )
            lista = _lista(option)
            if lista is not None and lista.no_ato is not None:
                key += (lista.chave, lista.no_ato)
            elif mostrada(option) != option["sigla"]:
                key += (None, mostrada(option))
            votos.append([opcoes.setdefault(key, len(opcoes)), option["votos"], option["mandatos"]])
        linhas.append(
            [
                tid,
                place.nome,
                place.nivel,
                ato.acima(tid, presentes),
                row["inscritos"],
                row["votantes"],
                row["brancos"],
                row["nulos"],
                row["mandatos"],
                fontes.setdefault(str(row["fonte_id"]), len(fontes)),
                row["mensagem"],
                votos,
            ]
        )
    return {
        "ato": ato.ato_id,
        "orgao": orgao,
        "opcoes": [list(key) for key in opcoes],
        "fontes": list(fontes),
        "linhas": linhas,
    }


def _na_historia(entry: dict[str, object], option: Linha) -> list[int]:
    """Return the position of the list of a row among those of a history, if it has one."""
    lista = _lista(option)
    if lista is None:
        return []
    found = entry.setdefault("listas", [])
    if not isinstance(found, list):  # pragma: no cover - set just above
        raise SitioError("unexpected lists of a history")
    pair = [lista.chave, lista.nome]
    if pair not in found:
        found.append(pair)
    return [found.index(pair)]


def _ordem_do_nivel(nivel: str) -> tuple[int, str]:
    known = ORDEM_NIVEL.index(nivel) if nivel in ORDEM_NIVEL else len(ORDEM_NIVEL)
    return known, nivel


def documentos(ato: Ato) -> dict[str, dict[str, object]]:
    """Return every results document of an act by its path under the data folder.

    ``<orgao>/topo`` holds the roots and the territories just below them;
    ``<orgao>/<territory>`` holds one of those territories and all under it.
    The top document also lists the units and every level the organ has rows
    at, and in ``niveis_de`` how many rows of each level are under each root,
    so that a page can offer a level before it loads the units. A total has
    nothing under it: its levels are those of the act, without the roots'.
    """
    found: dict[str, dict[str, object]] = {}
    for orgao in ato.orgaos:
        rows = [row for row in ato.resultados if row["orgao"] == orgao]
        presentes = {str(row["territorio_id"]) for row in rows}
        groups: dict[str | None, list[Linha]] = defaultdict(list)
        for row in sorted(rows, key=lambda row: str(row["territorio_id"])):
            groups[ato.unidade(str(row["territorio_id"]))].append(row)
        top = list(groups.pop(None, []))
        for unit, group in groups.items():
            top.extend(row for row in group if row["territorio_id"] == unit)
            found[f"{orgao}/{unit}"] = documento(ato, orgao, group, presentes)
        levels = {ato.territorios[str(row["territorio_id"])].nivel for row in rows}
        found[f"{orgao}/topo"] = documento(ato, orgao, top, presentes) | {
            "unidades": sorted(unit for unit in groups if unit is not None),
            "niveis": sorted(levels, key=_ordem_do_nivel),
            "niveis_de": _niveis_de(ato, presentes),
        }
    return found


def _niveis_de(ato: Ato, presentes: set[str]) -> dict[str, dict[str, int]]:
    """Return how many territories of each level are under each root of an organ."""
    above = {tid: ato.acima(tid, presentes) for tid in presentes}
    roots = sorted(tid for tid, parent in above.items() if parent not in presentes)
    of_roots = {ato.territorios[tid].nivel for tid in roots}
    counts: dict[str, dict[str, int]] = {}
    for root in roots:
        total = ato.territorios[root].nivel == "total"
        levels: dict[str, int] = defaultdict(int)
        for tid in presentes.difference(roots):
            nivel = ato.territorios[tid].nivel
            if nivel not in of_roots if total else root in ato._cadeia(tid):
                levels[nivel] += 1
        counts[root] = {nivel: levels[nivel] for nivel in sorted(levels, key=_ordem_do_nivel)}
    return counts


@dataclass(slots=True)
class Acumulado:
    """What the pages that span acts need, gathered one act at a time, oldest first.

    ``historico`` has, for each territory with a history, its rows in every
    act and organ: [act, organ, electors, voters, blank, null, seats, count,
    source, [[sigla, votes, seats, list], ...]], where the list is a position
    in its ``listas`` of [key, name] and is left out where the options are not
    parties or no identity was derived. A history is kept under a key: the
    lineage the documents of the INE give the territory (ADR 0019), which
    follows it through its codes, or its identifier from the concelho up where
    no lineage is known. Below the concelho a territory without a lineage has
    no history, and ``sem_historico`` lists it under the date of its list.
    ``territorios`` is the search index: [territory, name, level, name of the
    parent, latest act, its unit there, key of its history].
    ``partidos`` has [act, organ, sigla, votes, seats, voters of the row, list]
    for every list of the top row of each organ, in acts where the options are
    lists; the list is a position in ``listas``.
    """

    linhagens: Linhagens | None = None
    historico: dict[str, dict[str, object]] = field(default_factory=dict)
    territorios: dict[str, list[object]] = field(default_factory=dict)
    partidos: list[list[object]] = field(default_factory=list)
    listas: dict[str, Lista] = field(default_factory=dict)
    _posicao: dict[str, int] = field(default_factory=dict)
    sem_historico: dict[str, set[str]] = field(default_factory=dict)
    outras_chaves: dict[str, dict[str, str]] = field(default_factory=dict)

    def chave(self, ato: Ato, place: Territorio) -> str | None:
        """Return the key of the history of a territory of an act, if it has one.

        A territory of a list of the INE that no document ties to another list
        is still the same in every act that uses that list: below the concelho
        its key is its identifier with the year of the list. From the concelho
        up a territory without a lineage goes by its identifier.
        """
        tid = place.territorio_id
        if self.linhagens is not None and place.ine:
            day = place.lista or ATOS[ato.ato_id].territorio_data
            key = self.linhagens.chave.get((day, tid))
            if key is not None:
                return key
            if place.nivel not in COM_HISTORICO:
                return f"{tid}-{day.year}"
        return tid if place.nivel in COM_HISTORICO else None

    def juntar(self, ato: Ato) -> None:
        """Add one act."""
        day = ATOS[ato.ato_id].territorio_data.isoformat()
        for row in ato.resultados:
            tid = str(row["territorio_id"])
            place = ato.territorios[tid]
            parent = ato.territorios.get(place.pai_id or "")
            key = self.chave(ato, place)
            # The latest act wins: its name and its parent are the ones shown.
            self.territorios[key or tid] = [
                tid,
                place.nome,
                place.nivel,
                parent.nome if parent else None,
                ato.ato_id,
                ato.unidade(tid),
                key,
            ]
            if key is not None:
                self._historia(ato, row, place, key)
                if key != tid:
                    self.outras_chaves.setdefault(day, {})[tid] = key
            elif self.linhagens is not None:
                self.sem_historico.setdefault(day, set()).add(tid)
        for orgao in ato.orgaos if ato.tipo not in SEM_PARTIDOS else ():
            for root in ato.raizes(orgao)[:1]:
                options = ato.opcoes.get((orgao, str(root["territorio_id"])), [])
                self.partidos.extend(
                    [
                        ato.ato_id,
                        orgao,
                        option["sigla"],
                        option["votos"],
                        option["mandatos"],
                        root["votantes"],
                        self._numerar(option),
                    ]
                    for option in sorted(options, key=lambda o: -_votos(o))
                )

    def _numerar(self, option: Linha) -> int:
        """Return the position of the list of a row; without an identity it goes by its sigla."""
        sigla = str(option["sigla"])
        lista = _lista(option) or Lista(f"sigla:{sigla}", sigla)
        self.listas.setdefault(lista.chave, lista)
        return self._posicao.setdefault(lista.chave, len(self._posicao))

    def _historia(self, ato: Ato, row: Linha, place: Territorio, key: str) -> None:
        tid = place.territorio_id
        entry = self.historico.setdefault(key, {"territorio": key, "atos": []})
        entry["nome"], entry["nivel"] = place.nome, place.nivel
        options = ato.opcoes.get((str(row["orgao"]), tid), [])
        rows = entry["atos"]
        if not isinstance(rows, list):  # pragma: no cover - set just above
            raise SitioError(f"{key}: unexpected history")
        places = entry.setdefault("_lugares", [])
        if isinstance(places, list):
            places.append((tid, ato.unidade(tid)))
        rows.append(
            [
                ato.ato_id,
                row["orgao"],
                row["inscritos"],
                row["votantes"],
                row["brancos"],
                row["nulos"],
                row["mandatos"],
                row["apuramento"],
                row["fonte_id"],
                [
                    [
                        mostrada(option),
                        option["votos"],
                        option["mandatos"],
                        *_na_historia(entry, option),
                    ]
                    for option in sorted(options, key=lambda o: -_votos(o))
                ],
            ]
        )

    def guia(self) -> dict[str, object]:
        """Return what the pages need to find the history of a territory of an act.

        ``chaves`` has, per date of the list of the acts, the territories whose
        key is not their identifier; ``sem`` those that have no history;
        ``freguesias`` says whether the histories go below the concelho.
        """
        return {
            "freguesias": self.linhagens is not None,
            "chaves": {
                day: dict(sorted(found.items()))
                for day, found in sorted(self.outras_chaves.items())
            },
            "sem": {day: sorted(found) for day, found in sorted(self.sem_historico.items())},
        }

    def fechar(self) -> None:
        """Finish the histories: where each row is read, the codes and the ties of the lineage.

        ``id`` and ``unidade`` say where the territory is in its latest act; a
        row of an act that has it under another identifier or in another unit
        ends with the two of that act.
        """
        for entry in self.historico.values():
            places, rows = entry.pop("_lugares", []), entry["atos"]
            if not isinstance(places, list) or not isinstance(rows, list) or not places:
                continue
            entry["id"], entry["unidade"] = places[-1]
            for row, place in zip(rows, places, strict=True):
                if place != places[-1]:
                    row.extend(place)
        if self.linhagens is None:
            return
        for key, entry in self.historico.items():
            nodes = self.linhagens.nos.get(key)
            if nodes is None:
                continue
            codes = _codigos(nodes)
            if len(codes) > 1:
                entry["codigos"] = codes
            links = self.linhagens.vizinhas.get(key, ())
            if links:
                entry["ligacoes"] = self._ligacoes(key, links)

    def _ligacoes(self, key: str, links: Sequence[Ligacao]) -> list[list[object]]:
        """Return [year, relation, side, key of the other, its name, part only] per link.

        The side is "de" where this lineage is the earlier territory of the
        link. The key of the other one is given only if it has a history.
        """
        if self.linhagens is None:  # pragma: no cover - the caller checks
            return []
        found: set[tuple[int, str, str, str, str, bool]] = set()
        for link in links:
            de = self.linhagens.chave[(link.de_data, link.de_id)]
            para = self.linhagens.chave[(link.para_data, link.para_id)]
            side, other, name = ("de", para, link.para_nome)
            if de != key:
                side, other, name = ("para", de, link.de_nome)
            year = link.ano or link.para_data.year
            found.add((year, link.relacao, side, other, name, link.parcial))
        return [
            [year, relacao, side, other if other in self.historico else None, name, parcial]
            for year, relacao, side, other, name, parcial in sorted(found)
        ]


def _codigos(nodes: Sequence[tuple[date, str]]) -> list[list[object]]:
    """Return [identifier, first list year, last list year] per run of the same identifier."""
    runs: list[list[object]] = []
    for day, tid in nodes:
        if runs and runs[-1][0] == tid:
            runs[-1][2] = day.year
        else:
            runs.append([tid, day.year, day.year])
    return runs


def cobertura(ato: Ato) -> list[tuple[str, str, str, int]]:
    """Return (organ, level, source, rows): which source gives what in an act."""
    counts: dict[tuple[str, str, str], int] = defaultdict(int)
    for row in ato.resultados:
        counts[str(row["orgao"]), str(row["nivel"]), str(row["fonte_id"])] += 1
    return [(*key, count) for key, count in sorted(counts.items())]


def escrever(path: Path, content: Mapping[str, object] | Sequence[object]) -> None:
    """Write one JSON document, compact and with the same bytes for the same content."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, ensure_ascii=False, separators=(",", ":"), default=str)
    path.write_text(text + "\n", encoding="utf-8")
