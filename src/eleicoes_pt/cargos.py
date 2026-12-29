"""Offices the law gives by the result of an election, derived by the project (ADR 0021).

The president of a câmara municipal is the first candidate of the most voted
list, and the president of a junta de freguesia is who heads the most voted
list to the assembleia de freguesia (Lei n.º 169/99, artigos 57.º and 24.º).
No source of the data set prints that as a column, so the project derives it,
in a table of its own, and never writes it into a row of a source.

A row is derived only from one source that gives both things, the votes of
every list and the names of those elected in the order of their list (the
official maps of the CNE): the first elected name of the list with the most
votes. Nothing is derived

* where two lists share the most votes;
* where the source leaves the votes of a list of the place empty: the list
  with the most votes among the others may not be the most voted;
* where the source names no first elected for the most voted list, which
  includes a name left out on request and a list written otherwise in the
  two tables of the source;
* in a freguesia that has a plenary of electors and no list.

The row says who the law designates by the count of the election. It does not
say who took office or who held it afterwards.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence

import pyarrow as pa

TABELA = "cargo_derivado"
CARGOS = {"CM": "presidente-da-camara", "AF": "presidente-da-junta"}
REGRA = "primeiro-eleito-da-lista-mais-votada"

ESQUEMA = pa.schema(
    [
        ("ato_id", pa.string()),
        ("orgao", pa.string()),
        ("territorio_id", pa.string()),
        ("cargo", pa.string()),
        ("candidatura_id", pa.string()),
        ("sigla_chave", pa.string()),
        ("sigla", pa.string()),
        ("votos", pa.int64()),
        ("fonte_id", pa.string()),
        ("regra", pa.string()),
    ]
)

# The office a source prints, with the name as it prints it (ADR 0027): a row of a
# source, tied to no candidacy, and never mixed with those the project derives.
PUBLICADO = "cargo_publicado"
CARGOS_PUBLICADOS = {"CM": CARGOS["CM"], "PR": "presidente-da-republica"}
NIVEL_PUBLICADO = {"CM": "concelho", "PR": "total"}  # where each of them is elected
ESQUEMA_PUBLICADO = pa.schema(
    [
        ("ato_id", pa.string()),
        ("orgao", pa.string()),
        ("territorio_id", pa.string()),
        ("cargo", pa.string()),
        ("nome", pa.string()),
        ("nome_apresentado", pa.string()),  # derived: the case only (ADR 0034)
        ("sigla_chave", pa.string()),
        ("sigla", pa.string()),
        ("denominacao", pa.string()),
        ("fonte_id", pa.string()),
        ("fonte_local", pa.string()),
    ]
)

Linha = Mapping[str, object]
_Lugar = tuple[str, str, str]  # source, organ, territory


def _lugar(row: Linha) -> _Lugar:
    return (str(row["fonte_id"]), str(row["orgao"]), str(row["territorio_id"]))


def _primeiros(candidaturas: Sequence[Linha]) -> dict[_Lugar, dict[str, list[Linha]]]:
    """Return, by place and list, the names a source gives as elected in the first position."""
    first: dict[_Lugar, dict[str, list[Linha]]] = defaultdict(lambda: defaultdict(list))
    for row in candidaturas:
        wanted = row["orgao"] in CARGOS and row["eleito"] is True and row["ordem"] == 1
        if wanted and row["sigla_chave"] is not None:
            first[_lugar(row)][str(row["sigla_chave"])].append(row)
    return first


def _mais_votada(listas: Sequence[Linha]) -> Linha | None:
    """Return the list with the most votes, or None where there is none or more than one."""
    best = max((int(str(row["votos"])) for row in listas), default=0)
    top = [row for row in listas if row["votos"] == best]
    return top[0] if best > 0 and len(top) == 1 else None


def derivar(candidaturas: Sequence[Linha], opcoes: Sequence[Linha]) -> list[dict[str, object]]:
    """Return the offices derived from the rows of one act.

    ``candidaturas`` are the rows of ``candidatura`` and ``opcoes`` those of
    ``resultado_opcao_fonte``: the votes are those of the source of the names.
    """
    first = _primeiros(candidaturas)
    votes: dict[_Lugar, list[Linha]] = defaultdict(list)
    for row in opcoes:
        if _lugar(row) in first:
            votes[_lugar(row)].append(row)
    found: list[dict[str, object]] = []
    for place in sorted(votes):
        if any(row["votos"] is None for row in votes[place]):
            continue
        top = _mais_votada(votes[place])
        names = first[place].get(str(top["sigla_chave"]), []) if top is not None else []
        if top is None or len(names) != 1:
            continue
        found.append(
            {
                "ato_id": names[0]["ato_id"],
                "orgao": place[1],
                "territorio_id": place[2],
                "cargo": CARGOS[place[1]],
                "candidatura_id": names[0]["candidatura_id"],
                "sigla_chave": top["sigla_chave"],
                "sigla": top["sigla"],
                "votos": top["votos"],
                "fonte_id": place[0],
                "regra": REGRA,
            }
        )
    return found
