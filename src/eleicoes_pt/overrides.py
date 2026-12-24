"""Manual corrections (``data/overrides/<ato_id>.yaml``).

A correction never changes processed data and never supplies a value. It says
one of two things about a source, with the reason and the evidence:

- ``linhas_sem_votos``: a row cannot be read as printed, so its votes per list
  are not loaded;
- ``blocos_de_eleitos``: a block of elected names is headed by a name the
  results table does not have, and belongs to the row named here.

Every entry is checked against the source when the act is built: a correction
for something the source does not have, or no longer needs, is an error.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import yaml

_SEM_VOTOS = ("fonte", "orgao", "concelho", "freguesia", "motivo", "evidencia")
_BLOCOS = (
    "fonte",
    "orgao",
    "concelho",
    "freguesia_no_mapa_iii",
    "freguesia",
    "motivo",
    "evidencia",
)
# Fields that may be empty: a row of a concelho has no freguesia.
_OPCIONAIS = frozenset({"freguesia"})


class OverrideError(ValueError):
    """The corrections file is malformed."""


@dataclass(frozen=True, slots=True)
class LinhaSemVotos:
    """A row of a source whose votes per list are not loaded."""

    fonte: str  # manifest path of the source file
    orgao: str
    concelho: str
    freguesia: str
    motivo: str
    evidencia: str

    def nota(self) -> str:
        """Return the text published with the row."""
        return f"{self.motivo} {self.evidencia}"


@dataclass(frozen=True, slots=True)
class BlocoDeEleitos:
    """A block of elected names whose heading names no row of the results."""

    fonte: str
    orgao: str
    concelho: str
    freguesia_no_mapa_iii: str
    freguesia: str
    motivo: str
    evidencia: str

    def nota(self) -> str:
        """Return the text published with the block."""
        return f"{self.motivo} {self.evidencia}"


@dataclass(frozen=True, slots=True)
class Correcoes:
    """The corrections of one act."""

    linhas_sem_votos: tuple[LinhaSemVotos, ...] = ()
    blocos_de_eleitos: tuple[BlocoDeEleitos, ...] = ()
    fontes: frozenset[str] = field(default_factory=frozenset[str])


def _campos(entry: object, expected: tuple[str, ...], where: str) -> dict[str, str]:
    if not isinstance(entry, dict):
        raise OverrideError(f"{where}: expected a mapping")
    fields = {str(key): value for key, value in cast("dict[object, object]", entry).items()}
    if set(fields) != set(expected):
        raise OverrideError(f"{where}: expected exactly the fields {sorted(expected)}")
    text: dict[str, str] = {}
    for key, value in fields.items():
        if not isinstance(value, str) or (key not in _OPCIONAIS and not value.strip()):
            raise OverrideError(f"{where}: {key} must be text and cannot be empty")
        text[key] = " ".join(value.split())
    return text


def _grupo(loaded: dict[str, object], name: str, where: str) -> list[object]:
    entries = loaded.get(name) or []
    if not isinstance(entries, list):
        raise OverrideError(f"{where}: {name} must be a list")
    return cast("list[object]", entries)


def load(directory: Path, ato_id: str) -> Correcoes:
    """Return the corrections of one act; none when it has no file."""
    path = directory / f"{ato_id}.yaml"
    if not path.is_file():
        return Correcoes()
    where = path.name
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    groups = {"linhas_sem_votos", "blocos_de_eleitos"}
    if not isinstance(loaded, dict) or set(cast("dict[object, object]", loaded)) - groups:
        raise OverrideError(f"{where}: expected a mapping with the keys {sorted(groups)}")
    content = cast("dict[str, object]", loaded)
    rows = tuple(
        LinhaSemVotos(**_campos(entry, _SEM_VOTOS, f"{where}: linhas_sem_votos[{index}]"))
        for index, entry in enumerate(_grupo(content, "linhas_sem_votos", where))
    )
    blocks = tuple(
        BlocoDeEleitos(**_campos(entry, _BLOCOS, f"{where}: blocos_de_eleitos[{index}]"))
        for index, entry in enumerate(_grupo(content, "blocos_de_eleitos", where))
    )
    keys = [(row.fonte, row.orgao, row.concelho, row.freguesia) for row in rows]
    keys += [(b.fonte, b.orgao, b.concelho, b.freguesia_no_mapa_iii) for b in blocks]
    if len(set(keys)) != len(keys):
        raise OverrideError(f"{where}: the same row or block is named twice")
    fontes = frozenset({row.fonte for row in rows} | {block.fonte for block in blocks})
    return Correcoes(rows, blocks, fontes)
