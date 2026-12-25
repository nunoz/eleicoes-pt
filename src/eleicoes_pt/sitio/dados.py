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
        )
        for t in _tabela(folder, "territorio")
    }
    opcoes: dict[tuple[str, str], list[Linha]] = defaultdict(list)
    for option in _tabela(folder, "resultado_opcao"):
        opcoes[str(option["orgao"]), str(option["territorio_id"])].append(option)
    resultados = _tabela(folder, "resultado")
    present = {str(r["orgao"]) for r in resultados}
    return Ato(
        ato_id=ato_id,
        tipo=str(row["tipo"]),
        data=row["data"],  # type: ignore[arg-type]
        designacao=str(row["designacao"]),
        ambito=str(row["ambito"]),
        orgaos=tuple(orgao for orgao in ORGAOS if orgao in present),
        fontes=_fontes(folder),
        territorios=territorios,
        resultados=resultados,
        opcoes=dict(opcoes),
        candidaturas=len(_tabela(folder, "candidatura")),
    )


def atos_construidos(data: Path) -> list[str]:
    """Return the acts the pipeline knows that have processed tables, oldest first."""
    built = [ato_id for ato_id in ATOS if (data / "processed" / ato_id / "ato.parquet").is_file()]
    return sorted(built, key=lambda ato_id: (ATOS[ato_id].data, ato_id))


def _votos(option: Linha) -> int:
    votes = option["votos"]
    return votes if isinstance(votes, int) else -1


def documento(ato: Ato, orgao: str, rows: Iterable[Linha]) -> dict[str, object]:
    """Return the JSON document of some rows of one organ of an act.

    ``opcoes`` are [sigla, denominacao] and ``fontes`` source identifiers; a
    row is [territory, name, level, parent, electors, voters, blank, null,
    seats, source, message, [[option, votes, seats], ...]], most voted first.
    """
    opcoes: dict[tuple[str, str | None], int] = {}
    fontes: dict[str, int] = {}
    linhas: list[list[object]] = []
    for row in rows:
        tid = str(row["territorio_id"])
        place = ato.territorios[tid]
        votos: list[list[object]] = []
        for option in sorted(ato.opcoes.get((orgao, tid), []), key=lambda o: -_votos(o)):
            key = (
                str(option["sigla"]),
                None if option["denominacao"] is None else str(option["denominacao"]),
            )
            votos.append([opcoes.setdefault(key, len(opcoes)), option["votos"], option["mandatos"]])
        linhas.append(
            [
                tid,
                place.nome,
                place.nivel,
                place.pai_id,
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


def _ordem_do_nivel(nivel: str) -> tuple[int, str]:
    known = ORDEM_NIVEL.index(nivel) if nivel in ORDEM_NIVEL else len(ORDEM_NIVEL)
    return known, nivel


def documentos(ato: Ato) -> dict[str, dict[str, object]]:
    """Return every results document of an act by its path under the data folder.

    ``<orgao>/topo`` holds the roots and the territories just below them;
    ``<orgao>/<territory>`` holds one of those territories and all under it.
    The top document also lists the units and every level the organ has rows
    at, so that a page can offer a level before it loads the units.
    """
    found: dict[str, dict[str, object]] = {}
    for orgao in ato.orgaos:
        rows = [row for row in ato.resultados if row["orgao"] == orgao]
        groups: dict[str | None, list[Linha]] = defaultdict(list)
        for row in sorted(rows, key=lambda row: str(row["territorio_id"])):
            groups[ato.unidade(str(row["territorio_id"]))].append(row)
        top = list(groups.pop(None, []))
        for unit, group in groups.items():
            top.extend(row for row in group if row["territorio_id"] == unit)
            found[f"{orgao}/{unit}"] = documento(ato, orgao, group)
        levels = {ato.territorios[str(row["territorio_id"])].nivel for row in rows}
        found[f"{orgao}/topo"] = documento(ato, orgao, top) | {
            "unidades": sorted(unit for unit in groups if unit is not None),
            "niveis": sorted(levels, key=_ordem_do_nivel),
        }
    return found


@dataclass(slots=True)
class Acumulado:
    """What the pages that span acts need, gathered one act at a time, oldest first.

    ``historico`` has, for each territory with a history, its rows in every
    act and organ: [act, organ, electors, voters, blank, null, seats, count,
    source, [[sigla, votes, seats], ...]]. ``territorios`` is the search
    index: [territory, name, level, name of the parent, latest act, its unit
    there].
    ``partidos`` has [act, organ, sigla, votes, seats, voters of the row] for
    every list of the top row of each organ, in acts where the options are
    lists.
    """

    historico: dict[str, dict[str, object]] = field(default_factory=dict)
    territorios: dict[str, list[object]] = field(default_factory=dict)
    partidos: list[list[object]] = field(default_factory=list)

    def juntar(self, ato: Ato) -> None:
        """Add one act."""
        for row in ato.resultados:
            tid = str(row["territorio_id"])
            place = ato.territorios[tid]
            parent = ato.territorios.get(place.pai_id or "")
            # The latest act wins: its name and its parent are the ones shown.
            self.territorios[tid] = [
                tid,
                place.nome,
                place.nivel,
                parent.nome if parent else None,
                ato.ato_id,
                ato.unidade(tid),
            ]
            if place.nivel in COM_HISTORICO:
                self._historia(ato, row, place)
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
                    ]
                    for option in sorted(options, key=lambda o: -_votos(o))
                )

    def _historia(self, ato: Ato, row: Linha, place: Territorio) -> None:
        tid = place.territorio_id
        entry = self.historico.setdefault(tid, {"territorio": tid, "atos": []})
        entry["nome"], entry["nivel"] = place.nome, place.nivel
        options = ato.opcoes.get((str(row["orgao"]), tid), [])
        rows = entry["atos"]
        if not isinstance(rows, list):  # pragma: no cover - set just above
            raise SitioError(f"{tid}: unexpected history")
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
                    [option["sigla"], option["votos"], option["mandatos"]]
                    for option in sorted(options, key=lambda o: -_votos(o))
                ],
            ]
        )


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
