"""Data files of the people search: the names of candidates and of the elected.

A name is shown with its case made regular (ADR 0034); the rows of a person also
have it as the source prints it.

The files hold only what the data set holds (ADR 0006, ADR 0011): name, act,
organ, territory, list, position, effective or alternate, elected, the source
of the row and how the candidacy was tied to the person. Rows on the suppression list were left
out when the acts were built, so they are not here either.

The search index is cut by the first two letters of the last word of the name
and the candidacies by the first characters of the identifier of the person,
to keep each file small. An index entry is [person, name, candidacies, year of
the latest act, kinds of act, elected in any]: the last two let the search be
narrowed without loading the candidacies, and say nothing the candidacies do
not. "Elected in any" is true where a source says so, false where every source
says the person was not, and absent where some source does not say.
Without the tables of people (``eleicoes-pt link``) nothing is written and the
site is built without names.

The lists of an act are written beside them, cut as its results are: one
document for the territories at the top of the tree and one for each unit
below a root, with [list, effective, position, elected, source, person, name]
for every name a source gives at a territory, and an index of the territories
that have names: [territory, name, level, name of the parent, document, lists,
rows, rows given as elected]. Nothing is merged: where two sources name the
same seat, both rows are there, each with its source, and both are counted. The
count of elected is absent where no source of the territory says who was.

A document also says, under ``derivados``, which of its rows the project
derives an office for (ADR 0021): [row of the territory, office] by territory.
That is the project's reading of the law and of the count, not what a source
says, and the page shows it apart from the table of the source.

Where the project typed the names from an official map that is an image, the
document says so under ``transcritas``: by territory, for each of its rows, null
or [page of the map, whether a declaration corrected the name] (ADR 0032).

An office a source prints (ADR 0027) is the last column of the index: [name,
list, name of the list, source], or null. It is tied to no candidacy and to no
person, so it is not in the search; a territory whose only name is that one has
no rows, and no document to load.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow.parquet as pq

from eleicoes_pt import cargos, catalogue
from eleicoes_pt.atos import ATOS
from eleicoes_pt.pessoas import PASTA, PessoasError, carregar_supressao
from eleicoes_pt.sitio.dados import ORDEM_NIVEL, Ato, SitioError, escrever, nome_seguro

OUTRAS = "0"  # the index file of names whose last word does not start with two letters
TOPO = "topo"  # the lists document of the territories above every unit
_PAGINA = re.compile(r"#p(\d+)(; .+)?")  # where a transcribed name is, and what corrects it
INDICE = "indice"  # the index of the territories of an organ that have names


def sem_acentos(text: str) -> str:
    """Return a text in lower case and without accents, as the search compares it."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def chave(nome: str) -> str:
    """Return the index file of a name: the first two letters of its last word."""
    words = sem_acentos(nome).split()
    start = words[-1][:2] if words else ""
    return start if len(start) == 2 and start.isalpha() else OUTRAS


def eleito_em_algum(valores: Iterable[object]) -> bool | None:
    """Say whether a person was elected in any candidacy, as far as the sources say.

    True where one says so. Where none does and one does not say, the answer is
    not known: a source that names no elected person does not make anyone "not
    elected".
    """
    seen = list(valores)
    if any(value is True for value in seen):
        return True
    return False if all(value is False for value in seen) else None


@dataclass(frozen=True, slots=True)
class Candidatura:
    """One name a source gives in a list, with what the site shows of it."""

    candidatura_id: str
    ato_id: str
    orgao: str
    territorio_id: str
    lugar: str
    sigla: str | None  # absent where the source names no list
    ordem: int | None
    efetivo: bool | None
    eleito: bool | None
    fonte_id: str
    nome: str
    apresentado: str  # the same name with its case made regular (ADR 0034)
    transcrita: list[object] | None = None  # page of the image, and whether it was corrected

    def da_pessoa(self, metodo: str) -> list[object]:
        """Return the row of the candidacy among those of its person.

        The name is as the source prints it. After the method of the link come
        the origin of a transcribed name and, where it differs, the name shown.
        """
        row = [
            self.ato_id,
            self.orgao,
            self.lugar,
            self.sigla,
            self.ordem,
            self.efetivo,
            self.eleito,
            self.fonte_id,
            self.nome,
            metodo,
        ]
        if self.apresentado != self.nome:
            return [*row, self.transcrita, self.apresentado]
        return row if self.transcrita is None else [*row, self.transcrita]


@dataclass(slots=True)
class Nomes:
    """Every candidacy the site may show, by act, and the person each is tied to."""

    por_ato: dict[str, list[Candidatura]] = field(default_factory=dict)
    ligacoes: dict[str, tuple[str, str]] = field(default_factory=dict)
    cargos: dict[str, str] = field(default_factory=dict)  # office derived, by candidacy
    # office a source prints, by act and by organ and territory: name, list, its name, source
    publicados: dict[str, dict[tuple[str, str], list[object]]] = field(default_factory=dict)


def _transcrita(fonte_id: str, fonte_local: str) -> list[object] | None:
    """Return the page a name was typed from and whether a declaration corrected it."""
    if fonte_id.rpartition("/")[2] != catalogue.MAPA_TRANSCRITO:
        return None
    found = _PAGINA.search(fonte_local)
    if found is None:
        raise SitioError(f"{fonte_id}: a transcribed name without its page")
    return [int(found[1]), found[2] is not None]


def _candidaturas(data: Path) -> dict[str, list[Candidatura]]:
    """Return the candidacies of every act.

    An act built before the suppression list last changed still has the names
    the list removes: it stops the site, as it stops the linking.
    """
    try:
        supressao = carregar_supressao(data / "overrides" / "supressao.yaml")
    except PessoasError as error:
        raise SitioError(str(error)) from error
    stale: set[str] = set()
    old: list[str] = []
    found: dict[str, list[Candidatura]] = {}
    for path in sorted((data / "processed").glob("*/candidatura.parquet")):
        ato_id = path.parent.name
        if ato_id not in ATOS:
            continue
        places = {
            str(t["territorio_id"]): str(t["nome"])
            for t in pq.read_table(path.with_name("territorio.parquet")).to_pylist()
        }
        rows = found.setdefault(ato_id, [])
        if "nome_apresentado" not in pq.read_schema(path).names:
            old.append(ato_id)
            continue
        for row in pq.read_table(path).to_pylist():
            if supressao.abrange(ato_id, str(row["nome"])):
                stale.add(ato_id)
            tid = str(row["territorio_id"])
            rows.append(
                Candidatura(
                    candidatura_id=str(row["candidatura_id"]),
                    ato_id=ato_id,
                    orgao=str(row["orgao"]),
                    territorio_id=tid,
                    lugar=places.get(tid, tid),
                    sigla=None if row["sigla"] is None else str(row["sigla"]),
                    ordem=row["ordem"],
                    efetivo=row["efetivo"],
                    eleito=row["eleito"],
                    fonte_id=str(row["fonte_id"]),
                    nome=str(row["nome"]),
                    apresentado=str(row["nome_apresentado"]),
                    transcrita=_transcrita(str(row["fonte_id"]), str(row["fonte_local"])),
                )
            )
    if old:
        raise SitioError(f"acts built before the names shown; rebuild {old}")
    if stale:
        raise SitioError(f"acts built before the suppression list changed; rebuild {sorted(stale)}")
    return found


def _cargos(data: Path, atos: Iterable[str]) -> dict[str, str]:
    """Return the office the project derives for a candidacy, for every act with names."""
    found: dict[str, str] = {}
    old: list[str] = []
    for ato_id in atos:
        path = data / "processed" / ato_id / f"{cargos.TABELA}.parquet"
        if not path.is_file():
            old.append(ato_id)
            continue
        for row in pq.read_table(path, columns=["candidatura_id", "cargo"]).to_pylist():
            found[str(row["candidatura_id"])] = str(row["cargo"])
    if old:
        raise SitioError(f"acts built before the derived offices; rebuild {sorted(old)}")
    return found


def _publicados(data: Path, atos: Iterable[str]) -> dict[str, dict[tuple[str, str], list[object]]]:
    """Return the offices the sources print, for every act; stale names stop the site."""
    try:
        supressao = carregar_supressao(data / "overrides" / "supressao.yaml")
    except PessoasError as error:
        raise SitioError(str(error)) from error
    found: dict[str, dict[tuple[str, str], list[object]]] = {}
    stale: list[str] = []
    for ato_id in atos:
        path = data / "processed" / ato_id / f"{cargos.PUBLICADO}.parquet"
        if not path.is_file() or "nome_apresentado" not in pq.read_schema(path).names:
            stale.append(ato_id)
            continue
        for row in pq.read_table(path).to_pylist():
            if supressao.abrange(ato_id, str(row["nome"])):
                stale.append(ato_id)
            found.setdefault(ato_id, {})[str(row["orgao"]), str(row["territorio_id"])] = [
                row["nome_apresentado"],
                row["sigla"],
                row["denominacao"],
                row["fonte_id"],
            ]
    if stale:
        raise SitioError(
            "acts built before the published offices or the suppression list changed; "
            f"rebuild {sorted(set(stale))}"
        )
    return found


def ler(data: Path) -> Nomes | None:
    """Read the candidacies and their people; None where the people were not linked."""
    links_path = data / "processed" / PASTA / "pessoa_ligacao.parquet"
    if not links_path.is_file():
        return None
    por_ato = _candidaturas(data)
    return Nomes(
        por_ato=por_ato,
        cargos=_cargos(data, por_ato),
        publicados=_publicados(data, por_ato),
        ligacoes={
            str(link["candidatura_id"]): (str(link["pessoa_id"]), str(link["metodo"]))
            for link in pq.read_table(links_path).to_pylist()
        },
    )


def _ordem(row: Candidatura) -> tuple[str, str, bool, int, str]:
    return (row.sigla or "", row.fonte_id, row.efetivo is False, row.ordem or 0, row.candidatura_id)


def _so_publicados(ato: Ato, publicados: dict[str, list[object]]) -> list[list[object]]:
    """Return the entries of the index for territories whose only name is that of an office."""
    entries: list[list[object]] = []
    for tid, office in publicados.items():
        place = ato.territorios[tid]
        parent = ato.territorios.get(place.pai_id or "")
        document = ato.unidade(tid) or TOPO
        above = parent.nome if parent else None
        entries.append([tid, place.nome, place.nivel, above, document, 0, 0, None, office])
    return entries


def _listas_do_orgao(
    ato: Ato, orgao: str, rows: list[Candidatura], nomes: Nomes
) -> tuple[dict[str, dict[str, object]], list[list[object]]]:
    """Return the lists documents of one organ, by name, and the index of their territories."""
    places: dict[str, dict[str, list[Candidatura]]] = {}
    for row in rows:
        document = ato.unidade(row.territorio_id) or TOPO
        places.setdefault(document, {}).setdefault(row.territorio_id, []).append(row)
    documents: dict[str, dict[str, object]] = {}
    index: list[list[object]] = []
    offices_printed = {
        tid: office
        for (organ, tid), office in nomes.publicados.get(ato.ato_id, {}).items()
        if organ == orgao
    }
    for name, territories in sorted(places.items()):
        fontes: dict[str, int] = {}
        content: dict[str, list[list[object]]] = {}
        derived: dict[str, list[list[object]]] = {}
        typed = {
            tid: [row.transcrita for row in sorted(mine, key=_ordem)]
            for tid, mine in sorted(territories.items())
            if any(row.transcrita for row in mine)
        }
        for tid, mine in sorted(territories.items()):
            offices = [
                [place, nomes.cargos[row.candidatura_id]]
                for place, row in enumerate(sorted(mine, key=_ordem))
                if row.candidatura_id in nomes.cargos
            ]
            if offices:
                derived[tid] = offices
            content[tid] = [
                [
                    row.sigla,
                    row.efetivo,
                    row.ordem,
                    row.eleito,
                    fontes.setdefault(row.fonte_id, len(fontes)),
                    nomes.ligacoes.get(row.candidatura_id, (None, None))[0],
                    row.apresentado,
                ]
                for row in sorted(mine, key=_ordem)
            ]
            place = ato.territorios[tid]
            parent = ato.territorios.get(place.pai_id or "")
            index.append(
                [
                    tid,
                    place.nome,
                    place.nivel,
                    parent.nome if parent else None,
                    name,
                    len({row.sigla for row in mine}),
                    len(mine),
                    # not a count where no source says who was elected
                    None
                    if all(row.eleito is None for row in mine)
                    else sum(row.eleito is True for row in mine),
                    offices_printed.pop(tid, None),
                ]
            )
        documents[name] = {
            "ato": ato.ato_id,
            "orgao": orgao,
            "fontes": list(fontes),
            "territorios": content,
            **({"derivados": derived} if derived else {}),
            **({"transcritas": typed} if typed else {}),
        }
    index += _so_publicados(ato, offices_printed)
    return documents, sorted(index, key=lambda entry: str(entry[0]))


def escrever_listas(ato: Ato, nomes: Nomes, out: Path) -> dict[str, list[str]]:
    """Write the lists of one act; return the levels that have names, by organ."""
    by_organ: dict[str, list[Candidatura]] = defaultdict(list)
    for row in nomes.por_ato.get(ato.ato_id, []):
        by_organ[row.orgao].append(row)
    printed = nomes.publicados.get(ato.ato_id, {})
    for orgao, _ in printed:
        by_organ.setdefault(orgao, [])
    levels: dict[str, list[str]] = {}
    for orgao, rows in sorted(by_organ.items()):
        named = {row.territorio_id for row in rows}
        named |= {tid for organ, tid in printed if organ == orgao}
        missing = sorted(named - set(ato.territorios))
        if missing:
            raise SitioError(
                f"{ato.ato_id} {orgao}: candidacies in unknown territories {missing[:5]}"
            )
        folder = out / nome_seguro(ato.ato_id) / nome_seguro(orgao)
        documents, index = _listas_do_orgao(ato, orgao, rows, nomes)
        if INDICE in documents:
            raise SitioError(
                f"{ato.ato_id} {orgao}: a territory is named as the index of the lists"
            )
        for name, document in documents.items():
            escrever(folder / f"{nome_seguro(name)}.json", document)
        escrever(folder / f"{INDICE}.json", index)
        found = {str(entry[2]) for entry in index}
        levels[orgao] = sorted(
            found,
            key=lambda n: (ORDEM_NIVEL.index(n) if n in ORDEM_NIVEL else len(ORDEM_NIVEL), n),
        )
    return levels


def escrever_pessoas(nomes: Nomes, out: Path) -> int:
    """Write the index and the candidacies of every person; return how many people."""
    people: dict[str, list[Candidatura]] = defaultdict(list)
    methods: dict[str, str] = {}
    for rows in nomes.por_ato.values():
        for row in rows:
            link = nomes.ligacoes.get(row.candidatura_id)
            if link is not None:
                people[link[0]].append(row)
                methods[row.candidatura_id] = link[1]
    index: dict[str, list[tuple[str, str, int, int, str, bool | None]]] = defaultdict(list)
    details: dict[str, dict[str, list[list[object]]]] = defaultdict(dict)
    for pessoa_id, candidacies in people.items():
        candidacies.sort(key=lambda row: (ATOS[row.ato_id].data, row.ato_id, row.orgao))
        name = candidacies[-1].apresentado  # that of the latest act
        year = ATOS[candidacies[-1].ato_id].data.year
        kinds = " ".join(sorted({ATOS[row.ato_id].tipo for row in candidacies}))
        elected = eleito_em_algum(row.eleito for row in candidacies)
        index[chave(name)].append((pessoa_id, name, len(candidacies), year, kinds, elected))
        details[pessoa_id[2:4]][pessoa_id] = [
            row.da_pessoa(methods[row.candidatura_id]) for row in candidacies
        ]
    for key, entries in index.items():
        entries.sort(key=lambda entry: (entry[1], entry[0]))
        escrever(out / f"indice-{key}.json", entries)
    for key, group in details.items():
        escrever(out / f"{key}.json", dict(sorted(group.items())))
    escrever(out / "indice.json", sorted(index))
    return len(people)
