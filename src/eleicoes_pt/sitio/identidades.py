"""What the site groups, filters and colours lists by: the identity behind each sigla (ADR 0033).

The pages show the sigla each source prints. What ties a list to the same list
in another territory or act is read from the derived tables ``_partidos``,
never guessed from the sigla: a citizens' group is another one in each act and
concelho, and so is a sigla nothing explains.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow.parquet as pq

from eleicoes_pt import siglas
from eleicoes_pt.atos import ATOS
from eleicoes_pt.sitio.dados import SEM_PARTIDOS, Ato, Lista, SitioError


@dataclass(slots=True)
class Identidades:
    """The derived tables, by act, sigla and concelho."""

    linhas: dict[tuple[str, str, str | None], dict[str, object]] = field(default_factory=dict)
    partidos: dict[str, dict[str, object]] = field(default_factory=dict)
    coligacoes: dict[str, list[str]] = field(default_factory=dict)

    def juntar(self, ato: Ato) -> None:
        """Say in every row of votes of an act which list it is of."""
        for (_, territorio_id), options in ato.opcoes.items():
            for option in options:
                name = option["denominacao"]
                option["lista"] = self.de(
                    ato, territorio_id, str(option["sigla"]), None if name is None else str(name)
                )

    def de(
        self, ato: Ato, territorio_id: str, sigla: str, denominacao: str | None = None
    ) -> Lista | None:
        """Return what a sigla stands for in a territory of an act.

        Without an identity a list is still another one in each concelho, and
        under each denomination there: a numeral is a different group in each.
        None where the options are people or answers, or the row has no sigla. A
        sigla the tables do not have means they are older than the act.
        """
        if ato.tipo in SEM_PARTIDOS or not sigla:
            return None
        place = ato.territorios[territorio_id]
        concelho = {"concelho": territorio_id, "freguesia": place.pai_id}.get(place.nivel)
        row = self.linhas.get((ato.ato_id, sigla, concelho)) or self.linhas.get(
            (ato.ato_id, sigla, None)
        )
        if row is None:
            raise SitioError(f"{ato.ato_id}: siglas not in _partidos; run `eleicoes-pt siglas`")
        tipo = None if row["tipo"] is None else str(row["tipo"])
        year = ATOS[ato.ato_id].data.year
        if row["identidade_id"] is None and concelho is not None:
            key = f"sigla:{ato.ato_id}:{concelho}:{sigla}:{denominacao or ''}"
            return Lista(key, f"{sigla} ({year})", tipo, sigla)
        if row["identidade_id"] is None:
            return Lista(f"sigla:{ato.ato_id}:{sigla}", f"{sigla} ({year})", tipo)
        name = str(row["sigla_normalizada"])
        across = f"{name} ({year})" if tipo == siglas.GRUPO else name
        return Lista(str(row["identidade_id"]), across, tipo, name)

    def descrever(self, chave: str) -> dict[str, object]:
        """Return what the register says of a list, for the page of parties."""
        found: dict[str, object] = {}
        party = self.partidos.get(chave)
        if party is not None:
            found |= {"denominacao": party["nome"], "sucede": party["sucede_a"]}
        if chave in self.coligacoes:
            found["partidos"] = [key.partition(":")[2] for key in self.coligacoes[chave]]
        return {key: value for key, value in found.items() if value is not None}


def _linhas(folder: Path, name: str) -> Iterator[dict[str, object]]:
    path = folder / f"{name}.parquet"
    if not path.is_file():
        raise SitioError(f"{name} is missing; run `eleicoes-pt siglas`")
    yield from pq.read_table(path).to_pylist()


def ler(data: Path) -> Identidades | None:
    """Read the derived tables; None where they were never built."""
    folder = data / "processed" / siglas.PASTA
    if not folder.is_dir():
        return None
    coligacoes: dict[str, list[str]] = defaultdict(list)
    for row in _linhas(folder, "coligacao_partido"):
        coligacoes[str(row["identidade_id"])].append(str(row["partido_id"]))
    return Identidades(
        {
            (
                str(row["ato_id"]),
                str(row["sigla"]),
                None if row["concelho_id"] is None else str(row["concelho_id"]),
            ): row
            for row in _linhas(folder, "lista_identidade")
        },
        {str(row["partido_id"]): row for row in _linhas(folder, "partido")},
        dict(coligacoes),
    )
