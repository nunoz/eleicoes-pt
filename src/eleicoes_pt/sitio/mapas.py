"""The boundaries of the site's maps (ADR 0017).

The shapes are built apart, by ``eleicoes-pt geo``, from the official
administrative map (CAOP). Here each act gets its guide, which says the edition
that draws each group of its territories, and the documents of shapes of the
editions in use are copied into the site. A site built where no boundaries
were built has no maps and says so nowhere: the view is simply not offered.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from eleicoes_pt import geografia, manifest
from eleicoes_pt.geografia import Limites
from eleicoes_pt.sitio.dados import Ato, SitioError, escrever, nome_seguro


@dataclass(frozen=True, slots=True)
class Origem:
    """One file of an edition, as the page of sources lists it."""

    edicao: str
    url: str
    consultado: str


@dataclass(slots=True)
class Mapas:
    """The boundaries at hand and the editions the acts written so far use."""

    limites: Limites
    usadas: set[str] = field(default_factory=set)


def ler(data: Path) -> Mapas | None:
    """Return the boundaries built under ``data``; None when there are none."""
    try:
        limites = geografia.ler_limites(data)
    except geografia.GeografiaError as error:
        raise SitioError(f"boundaries: {error}") from error
    return None if limites is None else Mapas(limites)


def escrever_guia(ato: Ato, mapas: Mapas, out: Path) -> list[str]:
    """Write the map guide of an act and return the layers it has shapes for."""
    rows = [(t.territorio_id, t.nome, t.nivel) for t in ato.territorios.values()]
    guide = geografia.casar(rows, ato.data.year, mapas.limites)
    if not guide:
        return []
    for groups in guide.values():
        mapas.usadas.update(groups.values())
    escrever(out / "dados" / "atos" / nome_seguro(ato.ato_id) / "mapa.json", guide)
    return list(guide)


def copiar(mapas: Mapas, data: Path, out: Path) -> int:
    """Copy the documents of shapes of the editions in use; return how many."""
    count = 0
    for edicao in sorted(mapas.usadas):
        source = data / "processed" / geografia.PASTA / edicao
        target = out / "dados" / "geo" / nome_seguro(edicao)
        target.mkdir(parents=True, exist_ok=True)
        for path in sorted(source.glob("*.json")):
            if path.stem == geografia.INDICE:
                continue
            shutil.copyfile(path, target / f"{nome_seguro(path.stem)}.json")
            count += 1
    return count


def origens(mapas: Mapas, data: Path) -> list[Origem]:
    """Return where the files of the editions in use came from, as the manifest has them."""
    entries = manifest.load(data / "manifest.yaml")
    found: list[Origem] = []
    for edicao, items in sorted(geografia.edicoes().items()):
        if edicao not in mapas.usadas:
            continue
        for item in items:
            entry = entries.get(item.path)
            if entry is None:
                raise SitioError(f"{item.path}: boundaries in use but not in the manifest")
            found.append(Origem(edicao, entry.url, entry.fetched))
    return found
