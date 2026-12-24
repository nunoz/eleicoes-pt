"""Link the names on the lists of every act into people, conservatively.

A link says that two rows of ``candidatura`` are the same person. It is an
inference of this project, never a fact of a source, and it is only made on
strong evidence (``docs/adr/0006-dados-pessoais.md``): the same name **and** a
context that fits. A name alone never links two rows; where there is doubt,
nothing is linked.

The rules, each a method recorded on the link:

``mesma-candidatura`` (confidence ``alta``)
    Two sources give the same name on the same list, for the same organ and
    territory of the same act.

``mesmo-ato-e-lista`` (``media``)
    In one act, the same full name stands for two organs of the same concelho
    on lists that share a party, or on the same list of a regional organ for
    an island and for the constituency of compensation.

``mesmo-territorio-e-lista`` (``media``)
    In two acts no more than twelve years apart, the same full name stands in
    the same place (the concelho for local organs, the constituency for the
    others) on lists that share a party.

``manual``
    A reviewed link from ``data/overrides/pessoas.yaml``; a reviewed separation
    there removes a link the rules made.

A full name has at least three words, not counting particles ("de", "da"). A name that stands twice in a context
where one person could stand only once (twice on a list, or for the same
organ in two territories of an act) is the name of two people there: nothing
is inferred about it in that place. National lists (the European Parliament)
have no place narrow enough to count as context, so they are only linked
within the act.

Nothing here scores, ranks or predicts anything about anyone.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from eleicoes_pt.atos import ATOS

PASTA = "_pessoas"
ANOS = 12  # the longest gap between two candidacies linked across acts
PALAVRAS = 3  # the fewest words of a name that links rows beyond one candidacy
LOCAIS = ("CM", "AM", "AF")
GENERICAS = frozenset({"IND", "INDEPENDENTE", "INDEPENDENTES"})  # labels, not parties
PARTICULAS = frozenset({"DE", "DA", "DO", "DAS", "DOS", "E"})  # not words of a name
MESMA, ATO, TERRITORIO, MANUAL, SEM = (
    "mesma-candidatura",
    "mesmo-ato-e-lista",
    "mesmo-territorio-e-lista",
    "manual",
    "sem-ligacao",
)
CONFIANCA = {MESMA: "alta", ATO: "media", TERRITORIO: "media", MANUAL: "revista"}
# The method a row reports is the least certain of those it is linked by.
_ORDEM = (MANUAL, TERRITORIO, ATO, MESMA)

_STR = pa.string()
SCHEMAS: dict[str, pa.Schema] = {
    "pessoa": pa.schema([("pessoa_id", _STR), ("nome_normalizado", _STR)]),
    "pessoa_ligacao": pa.schema(
        [
            ("candidatura_id", _STR),
            ("pessoa_id", _STR),
            ("metodo", _STR),
            ("confianca", _STR),
            ("revista", pa.bool_()),
        ]
    ),
}


log = logging.getLogger(__name__)


class PessoasError(RuntimeError):
    """The candidacies cannot be linked: a table is missing or a correction does not fit."""


def nome_normalizado(name: str) -> str:
    """Return the key two spellings of a person's name share: no accents, case or marks."""
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).upper()
    return " ".join(re.sub(r"[^A-Z]+", " ", plain).split())


def partidos(sigla_chave: str | None) -> frozenset[str]:
    """Return the parties a list key names; a run of single letters is one sigla.

    ``PPD/PSD.CDS-PP`` names two parties and ``B.E.`` one. The key of a group
    of citizens names only itself, and a label any list of independents may
    carry names nobody.
    """
    if not sigla_chave:
        return frozenset()
    found: list[str] = []
    letters: list[str] = []
    for token in [*sigla_chave.split("."), ""]:
        if len(token) == 1:
            letters.append(token)
            continue
        if len(letters) > 1:
            found.append("".join(letters))
        else:
            found.extend(letters)
        letters = []
        if token:
            found.append(token)
    return frozenset(found) - GENERICAS


@dataclass(frozen=True, slots=True)
class Supressao:
    """Names their holders asked to have removed, each in every act or in some."""

    nomes: tuple[tuple[str, frozenset[str]], ...] = ()

    def abrange(self, ato_id: str, nome: str) -> bool:
        """Say whether a name on a list of ``ato_id`` is to be left out."""
        key = nome_normalizado(nome)
        return any(name == key and (not atos or ato_id in atos) for name, atos in self.nomes)


def carregar_supressao(path: Path) -> Supressao:
    """Load the suppression list; no file means nobody asked.

    The list is sensitive and stays outside version control. A name is matched
    whatever its accents and case, and with it every person of that name in the
    acts the entry covers: removing too much is the safe side.
    """
    if not path.is_file():
        # Said every time: on a machine without the list, removed names come back.
        log.info("no suppression list at %s: no name is left out", path)
        return Supressao()
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as error:
        raise PessoasError(f"{path.name}: not valid YAML") from error
    entries = loaded.get("nomes") if isinstance(loaded, dict) and set(loaded) == {"nomes"} else None
    if not isinstance(entries, list):
        raise PessoasError(f"{path.name}: expected the list nomes")
    found: list[tuple[str, frozenset[str]]] = []
    for index, entry in enumerate(entries):
        here = f"{path.name}: nomes[{index}]"
        if not isinstance(entry, dict) or not {"nome"} <= set(entry) <= {"nome", "atos"}:
            raise PessoasError(f"{here}: expected nome and, to narrow it, atos")
        name, atos = entry["nome"], entry.get("atos", [])
        if not isinstance(name, str) or not nome_normalizado(name):
            raise PessoasError(f"{here}: needs a name")
        if not isinstance(atos, list) or not all(isinstance(ato, str) for ato in atos):
            raise PessoasError(f"{here}: atos must be a list of act identifiers")
        if set(atos) - set(ATOS):
            # Not echoed: the list is sensitive and anything may have been typed here.
            raise PessoasError(f"{here}: atos names an act that does not exist")
        found.append((nome_normalizado(name), frozenset(atos)))
    return Supressao(tuple(found))


@dataclass(frozen=True, slots=True)
class Registo:
    """One row of ``candidatura`` with the context the rules look at."""

    candidatura_id: str
    ato_id: str
    dia: date
    orgao: str
    territorio_id: str
    nivel: str
    lugar: str | None  # the place that counts as context across acts
    sigla_chave: str | None
    fonte_id: str
    nome: str  # normalised

    @property
    def completo(self) -> bool:
        """Say whether the name has enough words to link beyond one candidacy."""
        return sum(word not in PARTICULAS for word in self.nome.split()) >= PALAVRAS


def _lugar(
    orgao: str, territorio: dict[str, object], acima: dict[str, object] | None
) -> str | None:
    """Return the place of a candidacy: its concelho, or its constituency.

    Identifiers of places abroad change from act to act, so those go by name;
    the others go by identifier and name together, never by either alone.
    """
    nivel = str(territorio["nivel"])
    if orgao == "AF":
        if acima is None or acima["nivel"] != "concelho":
            return None
        territorio, nivel = acima, "concelho"
    if nivel in ("concelho", "distrito", "ilha", "regiao"):
        name = nome_normalizado(str(territorio["nome"]))
        return f"{nivel}/{territorio['territorio_id']}/{name}"
    if nivel == "continente":
        return f"{nivel}/{nome_normalizado(str(territorio['nome']))}"
    return None


def ler_ato(processed: Path, ato_id: str) -> list[Registo]:
    """Read the candidacies of one built act."""
    folder = processed / ato_id
    try:
        rows = pq.read_table(folder / "candidatura.parquet").to_pylist()
        places = pq.read_table(folder / "territorio.parquet").to_pylist()
    except (OSError, pa.ArrowInvalid) as error:
        raise PessoasError(f"{ato_id}: {error}") from error
    by_id = {str(place["territorio_id"]): place for place in places}
    found: list[Registo] = []
    for row in rows:
        place = by_id.get(str(row["territorio_id"]))
        if place is None:
            raise PessoasError(f"{row['candidatura_id']}: unknown territory")
        above = by_id.get(str(place["pai_id"]))
        found.append(
            Registo(
                str(row["candidatura_id"]),
                ato_id,
                ATOS[ato_id].data,
                str(row["orgao"]),
                str(row["territorio_id"]),
                str(place["nivel"]),
                _lugar(str(row["orgao"]), place, above),
                None if row["sigla_chave"] is None else str(row["sigla_chave"]),
                str(row["fonte_id"]),
                nome_normalizado(str(row["nome"])),
            )
        )
    return found


class _Grupos:
    """The links between rows, each with its method; people are what they connect."""

    def __init__(self, ids: Iterable[str]) -> None:
        self.ids = sorted(ids)
        self.ligacoes: list[tuple[str, str, str]] = []

    def ligar(self, one: str, other: str, metodo: str) -> None:
        self.ligacoes.append((one, other, metodo))

    def pessoas(self, separadas: AbstractSet[frozenset[str]] = frozenset()) -> dict[str, str]:
        """Return the first row of the person of every row, leaving some links out."""
        pai = {item: item for item in self.ids}

        def raiz(item: str) -> str:
            while pai[item] != item:
                pai[item] = pai[pai[item]]
                item = pai[item]
            return item

        for one, other, _ in self.ligacoes:
            if frozenset((one, other)) not in separadas:
                first, second = sorted((raiz(one), raiz(other)))
                pai[second] = first
        return {item: raiz(item) for item in self.ids}

    def caminho(self, one: str, other: str, separadas: AbstractSet[frozenset[str]]) -> list[str]:
        """Return the rows that still link ``one`` to ``other``, in order."""
        beside: dict[str, list[str]] = defaultdict(list)
        for a, b, _ in self.ligacoes:
            if frozenset((a, b)) not in separadas:
                beside[a].append(b)
                beside[b].append(a)
        came_from: dict[str, str | None] = {one: None}
        queue = [one]
        for item in queue:
            for other_side in beside[item]:
                if other_side not in came_from:
                    came_from[other_side] = item
                    queue.append(other_side)
        path: list[str] = []
        step: str | None = other
        while step is not None:
            path.append(step)
            step = came_from.get(step)
        return path[::-1]


@dataclass(frozen=True, slots=True)
class _Candidato:
    """What the rules take for one person in one act: rows already linked there."""

    primeira: str  # the identifier of the first of its rows
    lugares: frozenset[str]
    partidos: frozenset[str]


def _relacao(one: Registo, other: Registo) -> bool | None:
    """Say whether two candidacies of one name in one act are of one person.

    ``True`` links them and ``False`` leaves them apart. ``None`` says that they
    stand where one person could not stand twice (two lists for one organ, two
    parishes of one concelho): the name is of two people in that place.
    """
    shared = bool(partidos(one.sigla_chave) & partidos(other.sigla_chave))
    if one.orgao != other.orgao:
        local = one.orgao in LOCAIS and other.orgao in LOCAIS
        return local and one.lugar is not None and one.lugar == other.lugar and shared
    if one.territorio_id == other.territorio_id:
        # Two sources may write the key of one list in two ways; one source never does.
        return True if shared and one.fonte_id != other.fonte_id else None
    if (one.nivel == "circulo") != (other.nivel == "circulo"):
        # An island and the constituency of compensation, on the very same list.
        return one.sigla_chave is not None and one.sigla_chave == other.sigla_chave
    return None if one.lugar is not None and one.lugar == other.lugar else False


def _candidaturas(
    rows: Sequence[Registo], grupos: _Grupos
) -> tuple[list[list[Registo]], set[str | None]]:
    """Group the rows of one name in one act by list, organ and territory.

    Rows of different sources there are one candidacy and are linked. Two rows
    of one source are two people of the same name on one list: they stay apart
    and their place is returned as doubtful.
    """
    groups: dict[tuple[str, str, str], list[Registo]] = defaultdict(list)
    for row in rows:
        # A row without a list is a candidacy of its own: there is no list to share.
        lista = row.sigla_chave if row.sigla_chave is not None else f"\0{row.candidatura_id}"
        groups[(row.orgao, row.territorio_id, lista)].append(row)
    sound: list[list[Registo]] = []
    doubtful: set[str | None] = set()
    for group in groups.values():
        if max(Counter(row.fonte_id for row in group).values()) > 1:
            doubtful.add(group[0].lugar)
            continue
        sound.append(group)
        for row in group[1:]:
            grupos.ligar(group[0].candidatura_id, row.candidatura_id, MESMA)
    return sound, doubtful


def _pares(heads: Sequence[Registo], doubtful: set[str | None]) -> list[tuple[Registo, Registo]]:
    """Return the candidacies of one name in one act that are of one person."""
    pairs: list[tuple[Registo, Registo]] = []
    for index, one in enumerate(heads):
        for other in heads[index + 1 :]:
            verdict = _relacao(one, other)
            if verdict is None:
                doubtful.update((one.lugar, other.lugar))
            elif verdict and one.completo:
                pairs.append((one, other))
    # A row of the constituency of compensation that fits two islands fits neither.
    islands = Counter(
        head.candidatura_id
        for one, other in pairs
        if one.orgao == other.orgao
        for head in (one, other)
        if head.nivel == "circulo"
    )
    return [
        (one, other)
        for one, other in pairs
        if not {one.lugar, other.lugar} & doubtful
        and max(islands[one.candidatura_id], islands[other.candidatura_id]) < 2
    ]


def _no_ato(rows: Sequence[Registo], grupos: _Grupos) -> tuple[list[_Candidato], set[str | None]]:
    """Link the rows of one name within one act.

    Return the people the name stands for in the act, as far as the rules can
    tell, and the places where it stands for two people.
    """
    sound, doubtful = _candidaturas(rows, grupos)
    heads = [group[0] for group in sound]
    together = {head.candidatura_id: [head.candidatura_id] for head in heads}
    for one, other in _pares(heads, doubtful):
        grupos.ligar(one.candidatura_id, other.candidatura_id, ATO)
        merged = together[one.candidatura_id]
        if together[other.candidatura_id] is not merged:
            merged.extend(together[other.candidatura_id])
            for key in together[other.candidatura_id]:
                together[key] = merged
    by_head = {group[0].candidatura_id: group for group in sound}
    people: list[_Candidato] = []
    for key, members in together.items():
        if members[0] != key:
            continue
        found = [row for member in members for row in by_head[member]]
        people.append(
            _Candidato(
                key,
                frozenset(row.lugar for row in found if row.lugar is not None),
                frozenset().union(*(partidos(row.sigla_chave) for row in found)),
            )
        )
    return people, doubtful


Presencas = list[tuple[date, str, list[_Candidato]]]


def _entre_atos(acts: Presencas, grupos: _Grupos) -> None:
    """Link the people of one full name in one place across acts.

    Each is tied to the nearest earlier act, within the years allowed, that has
    the name on a list sharing a party. Where two people of an act fit, or one
    fits two, nothing is linked.
    """
    acts = sorted(acts, key=lambda act: act[:2])
    for index, (dia, _, people) in enumerate(acts):
        for person in people:
            for earlier_dia, _, earlier in acts[index - 1 :: -1] if index else ():
                if (dia - earlier_dia).days > ANOS * 365.25:
                    break
                found = [other for other in earlier if other.partidos & person.partidos]
                if not found:
                    continue
                rivals = sum(1 for other in people if other.partidos & found[0].partidos)
                if len(found) == 1 and rivals == 1:
                    grupos.ligar(found[0].primeira, person.primeira, TERRITORIO)
                break


@dataclass(frozen=True, slots=True)
class Revisoes:
    """Reviewed links and separations, each a pair of candidacy identifiers."""

    ligar: tuple[frozenset[str], ...] = ()
    separar: tuple[frozenset[str], ...] = ()


def _revistos(loaded: dict[str, object], name: str, where: str) -> tuple[frozenset[str], ...]:
    entries = loaded.get(name, [])
    if not isinstance(entries, list):
        raise PessoasError(f"{where}: {name} must be a list")
    found: list[frozenset[str]] = []
    for index, entry in enumerate(entries):
        here = f"{where}: {name}[{index}]"
        if not isinstance(entry, dict) or set(entry) != {"candidaturas", "motivo", "evidencia"}:
            raise PessoasError(f"{here}: expected candidaturas, motivo and evidencia")
        pair = entry["candidaturas"]
        texts = (entry["motivo"], entry["evidencia"])
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or len(set(pair)) != 2
            or not all(isinstance(item, str) and item for item in pair)
            or not all(isinstance(text, str) and text.strip() for text in texts)
        ):
            raise PessoasError(f"{here}: needs two candidacies, a reason and its evidence")
        found.append(frozenset(pair))
    return tuple(found)


def carregar_revisoes(path: Path) -> Revisoes:
    """Load the reviewed links and separations; no file means there are none."""
    if not path.is_file():
        return Revisoes()
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as error:
        raise PessoasError(f"{path.name}: not valid YAML") from error
    if not isinstance(loaded, dict) or set(loaded) - {"ligar", "separar"}:
        raise PessoasError(f"{path.name}: expected the lists ligar and separar")
    return Revisoes(_revistos(loaded, "ligar", path.name), _revistos(loaded, "separar", path.name))


def _rever(grupos: _Grupos, revisoes: Revisoes) -> dict[str, str]:
    """Apply the reviewed pairs and return the person of every row.

    A reviewed pair that the data no longer needs, or that does not do what it
    says, is an error: corrections do not pile up unread.
    """
    known = set(grupos.ids)
    for pair in (*revisoes.ligar, *revisoes.separar):
        unknown = sorted(pair - known)
        if unknown:
            raise PessoasError(f"a reviewed pair names a candidacy that does not exist: {unknown}")
    before = grupos.pessoas()
    for pair in revisoes.separar:
        one, other = sorted(pair)
        if before[one] != before[other]:
            raise PessoasError(f"no rule links {one} and {other}: the separation is not needed")
    for pair in revisoes.ligar:
        one, other = sorted(pair)
        if before[one] == before[other]:
            raise PessoasError(f"the rules already link {one} and {other}")
        grupos.ligar(one, other, MANUAL)
    apart = set(revisoes.separar)
    after = grupos.pessoas(apart)
    for pair in revisoes.separar:
        one, other = sorted(pair)
        if after[one] == after[other]:
            path = " — ".join(grupos.caminho(one, other, apart))
            raise PessoasError(f"{one} and {other} stay linked; separate a pair of: {path}")
    return after


def ligar(
    registos: Sequence[Registo], revisoes: Revisoes | None = None
) -> dict[str, list[dict[str, object]]]:
    """Return the tables ``pessoa`` and ``pessoa_ligacao`` for every row given."""
    revisoes = revisoes or Revisoes()
    by_id = {row.candidatura_id: row for row in registos}
    if len(by_id) != len(registos):
        raise PessoasError("a candidacy identifier comes twice")
    grupos = _Grupos(by_id)

    by_name_act: dict[tuple[str, str], list[Registo]] = defaultdict(list)
    for row in registos:
        by_name_act[(row.nome, row.ato_id)].append(row)
    doubtful: set[tuple[str, str | None]] = set()  # where a name is of two people
    present: dict[tuple[str, str], Presencas] = defaultdict(list)
    for (name, ato_id), rows in sorted(by_name_act.items()):
        people, places = _no_ato(rows, grupos)
        doubtful.update((name, place) for place in places)
        if not rows[0].completo:
            continue
        for place in sorted({place for person in people for place in person.lugares}):
            here = [person for person in people if place in person.lugares]
            present[(name, place)].append((rows[0].dia, ato_id, here))
    for key, acts in sorted(present.items()):
        if key not in doubtful:
            _entre_atos(acts, grupos)

    people_of = _rever(grupos, revisoes)
    return _tabelas(by_id, grupos, people_of, set(revisoes.separar))


def _tabelas(
    by_id: dict[str, Registo],
    grupos: _Grupos,
    people_of: dict[str, str],
    separadas: set[frozenset[str]],
) -> dict[str, list[dict[str, object]]]:
    methods: dict[str, set[str]] = defaultdict(set)
    for one, other, metodo in grupos.ligacoes:
        if frozenset((one, other)) not in separadas:
            methods[one].add(metodo)
            methods[other].add(metodo)
    members: dict[str, list[str]] = defaultdict(list)
    for candidatura_id in grupos.ids:
        members[people_of[candidatura_id]].append(candidatura_id)
    people: list[dict[str, object]] = []
    links: list[dict[str, object]] = []
    for ids in members.values():
        # The identifier depends only on the first row of the person, by identifier.
        pessoa_id = "p-" + hashlib.sha256(ids[0].encode()).hexdigest()[:16]
        people.append({"pessoa_id": pessoa_id, "nome_normalizado": by_id[ids[0]].nome})
        for candidatura_id in ids:
            metodo = next((m for m in _ORDEM if m in methods[candidatura_id]), SEM)
            links.append(
                {
                    "candidatura_id": candidatura_id,
                    "pessoa_id": pessoa_id,
                    "metodo": metodo,
                    "confianca": CONFIANCA.get(metodo),
                    "revista": metodo == MANUAL,
                }
            )
    return {"pessoa": people, "pessoa_ligacao": links}


def invalidar(data: Path) -> None:
    """Remove the tables of people: an act was rebuilt and they no longer match it."""
    for name in SCHEMAS:
        (data / "processed" / PASTA / f"{name}.parquet").unlink(missing_ok=True)


def atos_com_candidaturas(processed: Path) -> list[str]:
    """Return the built acts, in order; a folder that is not an act is an error."""
    found = sorted(
        path.parent.name for path in processed.glob("*/candidatura.parquet") if path.is_file()
    )
    unknown = [ato_id for ato_id in found if ato_id not in ATOS]
    if unknown:
        raise PessoasError(f"folders that are not acts: {unknown}")
    return found


def construir(data: Path) -> dict[str, int]:
    """Link the candidacies of every built act; write the tables under ``_pessoas``."""
    processed = data / "processed"
    registos = [
        row for ato_id in atos_com_candidaturas(processed) for row in ler_ato(processed, ato_id)
    ]
    supressao = carregar_supressao(data / "overrides" / "supressao.yaml")
    stale = sorted({row.ato_id for row in registos if supressao.abrange(row.ato_id, row.nome)})
    if stale:
        raise PessoasError(f"acts built before the suppression list changed; rebuild {stale}")
    tables = ligar(registos, carregar_revisoes(data / "overrides" / "pessoas.yaml"))
    out = processed / PASTA
    out.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for name, rows in tables.items():
        schema = SCHEMAS[name]
        rows.sort(key=lambda row: tuple(str(row[column]) for column in schema.names))
        partial = out / f"{name}.parquet.part"
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), partial, compression="zstd")
        os.replace(partial, out / f"{name}.parquet")
        counts[name] = len(rows)
    return counts


def resumo(data: Path) -> dict[str, int]:
    """Return how many rows each method links, and how many people have several rows."""
    out = data / "processed" / PASTA
    try:
        links = pq.read_table(out / "pessoa_ligacao.parquet").to_pylist()
    except (OSError, pa.ArrowInvalid) as error:
        raise PessoasError(f"{PASTA}: {error}") from error
    counts = Counter(str(link["metodo"]) for link in links)
    sizes = Counter(str(link["pessoa_id"]) for link in links)
    return {
        "candidaturas": len(links),
        "pessoas": len(sizes),
        "pessoas com várias candidaturas": sum(1 for n in sizes.values() if n > 1),
        **{metodo: counts.get(metodo, 0) for metodo in (MESMA, ATO, TERRITORIO, MANUAL, SEM)},
    }
