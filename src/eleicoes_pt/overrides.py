"""Manual corrections (``data/overrides/<ato_id>.yaml``).

A correction never changes processed data and never supplies a value. It says
one of six things about a source, with the reason and the evidence:

- ``linhas_sem_votos``: a row cannot be read as printed, so its votes per list
  are not loaded;
- ``blocos_de_eleitos``: a block of elected names is headed by a name the
  results table does not have, and belongs to the row named here;
- ``territorios_de_eleitos``: a source that names its territories and gives
  them no code heads a block of elected names with a name the list of
  territories of the act does not have; the block is of the territory named
  here, or is not loaded where ``territorio`` is left empty;
- ``blocos_por_ler``: a block of elected names is printed in a way that does
  not say which list each name is of, and none of its names is loaded;
- ``colunas_trocadas``: the figures of a list are printed in the column of
  another list of the same row, and the source itself says so elsewhere;
- ``nomes_trocados``: a table is printed under the name of another freguesia
  of the same concelho, whose own table is under a third name or under its.

Every entry is checked against the source when the act is built: a correction
for something the source does not have, or no longer needs, is an error.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import yaml

from eleicoes_pt.cne_mapa_al import normalizar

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
_TERRITORIOS = ("fonte", "nivel", "acima", "nome", "territorio", "motivo", "evidencia")
_POR_LER = ("fonte", "orgao", "distrito", "concelho", "freguesia", "motivo", "evidencia")
_NOMES = (
    "fonte",
    "concelho",
    "freguesia",
    "territorio",
    "inscritos",
    "parte",
    "motivo",
    "evidencia",
)
# What a table under the name of another freguesia may be of.
COM_ELEITOS = "resultados e eleitos"
SO_RESULTADOS = "resultados"
PARTES = frozenset({COM_ELEITOS, SO_RESULTADOS})
_TROCAS = (
    "fonte",
    "orgao",
    "distrito",
    "concelho",
    "freguesia",
    "coluna",
    "lista",
    "motivo",
    "evidencia",
)
# Fields that may be empty: a row of a concelho has no freguesia, and a block
# that cannot be tied to a territory names none.
_OPCIONAIS = frozenset({"freguesia", "territorio"})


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
class TerritorioDeEleitos:
    """A heading of elected names that the list of territories does not have."""

    fonte: str
    nivel: str  # "concelho" or "freguesia"
    acima: str  # the district of a concelho or the concelho of a freguesia, as printed
    nome: str  # as printed
    territorio: str  # its name in the list of the act; empty where the block is not loaded
    motivo: str
    evidencia: str

    def nota(self) -> str:
        """Return the text published with the heading."""
        return f"{self.motivo} {self.evidencia}"


@dataclass(frozen=True, slots=True)
class BlocoPorLer:
    """A block of elected names that does not say which list each name is of."""

    fonte: str
    orgao: str
    distrito: str  # as the source heads it
    concelho: str  # as printed
    freguesia: str  # as printed; empty for an organ of the concelho
    motivo: str
    evidencia: str

    def chave(self) -> tuple[str, str, str, str]:
        """Return what names the block, whatever the case and the spacing."""
        return (
            self.orgao,
            normalizar(self.distrito),
            normalizar(self.concelho),
            normalizar(self.freguesia),
        )


@dataclass(frozen=True, slots=True)
class ColunaTrocada:
    """A row whose figures the source prints under the column of another list.

    The figures under ``coluna`` are of the list of the column ``lista``, and those under
    ``lista``, if there are any, of the list of ``coluna``. It gives no figure.
    """

    fonte: str
    orgao: str
    distrito: str  # as the source heads it
    concelho: str  # as printed
    freguesia: str  # as printed; empty for an organ of the concelho
    coluna: str
    lista: str
    motivo: str
    evidencia: str

    def chave(self) -> tuple[str, str, str, str]:
        """Return the row as the reader of the map keys it."""
        return (
            normalizar(self.distrito),
            self.orgao,
            normalizar(self.concelho),
            normalizar(self.freguesia),
        )


@dataclass(frozen=True, slots=True)
class NomeTrocado:
    """A table printed under the name of another freguesia of the same concelho."""

    fonte: str
    concelho: str  # as printed
    freguesia: str  # the name it is printed under
    territorio: str  # the name, as printed elsewhere in the source, of the freguesia it is of
    inscritos: str  # printed in the table: another figure there means another table
    parte: str  # what is under the wrong name: the results, or the elected as well
    motivo: str  # published with the rows
    evidencia: str


@dataclass(frozen=True, slots=True)
class Correcoes:
    """The corrections of one act."""

    linhas_sem_votos: tuple[LinhaSemVotos, ...] = ()
    blocos_de_eleitos: tuple[BlocoDeEleitos, ...] = ()
    territorios_de_eleitos: tuple[TerritorioDeEleitos, ...] = ()
    blocos_por_ler: tuple[BlocoPorLer, ...] = ()
    colunas_trocadas: tuple[ColunaTrocada, ...] = ()
    nomes_trocados: tuple[NomeTrocado, ...] = ()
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
    groups = {
        "linhas_sem_votos",
        "blocos_de_eleitos",
        "territorios_de_eleitos",
        "blocos_por_ler",
        "colunas_trocadas",
        "nomes_trocados",
    }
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
    places = tuple(
        TerritorioDeEleitos(
            **_campos(entry, _TERRITORIOS, f"{where}: territorios_de_eleitos[{index}]")
        )
        for index, entry in enumerate(_grupo(content, "territorios_de_eleitos", where))
    )
    unread = tuple(
        BlocoPorLer(**_campos(entry, _POR_LER, f"{where}: blocos_por_ler[{index}]"))
        for index, entry in enumerate(_grupo(content, "blocos_por_ler", where))
    )
    swapped = tuple(
        ColunaTrocada(**_campos(entry, _TROCAS, f"{where}: colunas_trocadas[{index}]"))
        for index, entry in enumerate(_grupo(content, "colunas_trocadas", where))
    )
    names = tuple(
        NomeTrocado(**_campos(entry, _NOMES, f"{where}: nomes_trocados[{index}]"))
        for index, entry in enumerate(_grupo(content, "nomes_trocados", where))
    )
    if any(name.parte not in PARTES for name in names):
        raise OverrideError(
            f"{where}: nomes_trocados of a part that is not one of {sorted(PARTES)}"
        )
    if any(row.coluna == row.lista for row in swapped):
        raise OverrideError(f"{where}: colunas_trocadas with a column swapped with itself")
    odd = sorted({place.nivel for place in places} - {"concelho", "freguesia"})
    if odd:
        raise OverrideError(f"{where}: territorios_de_eleitos of unknown levels {odd}")
    keys = [(row.fonte, row.orgao, row.concelho, row.freguesia) for row in rows]
    keys += [(b.fonte, b.orgao, b.concelho, b.freguesia_no_mapa_iii) for b in blocks]
    # The build ties a heading whatever its case and spacing: so are two of them the same.
    keys += [
        (place.fonte, place.nivel, normalizar(place.acima), normalizar(place.nome))
        for place in places
    ]
    keys += [(block.fonte, *block.chave()) for block in unread]
    keys += [(row.fonte, "coluna", *row.chave()) for row in swapped]
    keys += [
        (name.fonte, "nome", normalizar(name.concelho), normalizar(name.freguesia))
        for name in names
    ]
    if len(set(keys)) != len(keys):
        raise OverrideError(f"{where}: the same row or block is named twice")
    fontes = frozenset(
        {row.fonte for row in rows}
        | {block.fonte for block in blocks}
        | {place.fonte for place in places}
        | {block.fonte for block in unread}
        | {row.fonte for row in swapped}
        | {name.fonte for name in names}
    )
    return Correcoes(rows, blocks, places, unread, swapped, names, fontes)
