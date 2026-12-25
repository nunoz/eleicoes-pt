"""Data files of the people search: names as the sources print them.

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
"""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

import pyarrow.parquet as pq

from eleicoes_pt.atos import ATOS
from eleicoes_pt.pessoas import PASTA, PessoasError, carregar_supressao
from eleicoes_pt.sitio.dados import SitioError, escrever

OUTRAS = "0"  # the index file of names whose last word does not start with two letters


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


def _candidaturas(data: Path) -> dict[str, list[object]]:
    """Return, by candidacy, what the site shows of it, with the name last.

    An act built before the suppression list last changed still has the names
    the list removes: it stops the site, as it stops the linking.
    """
    try:
        supressao = carregar_supressao(data / "overrides" / "supressao.yaml")
    except PessoasError as error:
        raise SitioError(str(error)) from error
    stale: set[str] = set()
    found: dict[str, list[object]] = {}
    for path in sorted((data / "processed").glob("*/candidatura.parquet")):
        ato_id = path.parent.name
        if ato_id not in ATOS:
            continue
        places = {
            str(t["territorio_id"]): str(t["nome"])
            for t in pq.read_table(path.with_name("territorio.parquet")).to_pylist()
        }
        for row in pq.read_table(path).to_pylist():
            if supressao.abrange(ato_id, str(row["nome"])):
                stale.add(ato_id)
            tid = str(row["territorio_id"])
            found[str(row["candidatura_id"])] = [
                ato_id,
                row["orgao"],
                places.get(tid, tid),
                row["sigla"],
                row["ordem"],
                row["efetivo"],
                row["eleito"],
                row["fonte_id"],
                str(row["nome"]),
            ]
    if stale:
        raise SitioError(f"acts built before the suppression list changed; rebuild {sorted(stale)}")
    return found


def escrever_pessoas(data: Path, out: Path) -> int:
    """Write the index and the candidacies of every person; return how many people."""
    folder = data / "processed" / PASTA
    links_path = folder / "pessoa_ligacao.parquet"
    if not links_path.is_file():
        return 0
    rows = _candidaturas(data)
    people: dict[str, list[list[object]]] = defaultdict(list)
    for link in pq.read_table(links_path).to_pylist():
        row = rows.get(str(link["candidatura_id"]))
        if row is not None:
            people[str(link["pessoa_id"])].append([*row, link["metodo"]])
    index: dict[str, list[tuple[str, str, int, int, str, bool | None]]] = defaultdict(list)
    details: dict[str, dict[str, list[list[object]]]] = defaultdict(dict)
    for pessoa_id, candidacies in people.items():
        candidacies.sort(key=lambda row: (ATOS[str(row[0])].data, str(row[0]), str(row[1])))
        name = str(candidacies[-1][8])  # as the latest act prints it
        year = ATOS[str(candidacies[-1][0])].data.year
        kinds = " ".join(sorted({ATOS[str(row[0])].tipo for row in candidacies}))
        elected = eleito_em_algum(row[6] for row in candidacies)
        index[chave(name)].append((pessoa_id, name, len(candidacies), year, kinds, elected))
        details[pessoa_id[2:4]][pessoa_id] = candidacies
    for key, entries in index.items():
        entries.sort(key=lambda entry: (entry[1], entry[0]))
        escrever(out / f"indice-{key}.json", entries)
    for key, group in details.items():
        escrever(out / f"{key}.json", dict(sorted(group.items())))
    escrever(out / "indice.json", sorted(index))
    return len(people)
