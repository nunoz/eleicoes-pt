"""Row types shared by every parser, and small helpers to build them safely.

Parsers turn one source into these rows and nothing else: they do not merge
sources, resolve territories or decide which figure is canonical. Each row keeps
``fonte_local``, the place inside the source file where it was read.

Territory codes are text exactly as the source prints them, normalised only to
six characters (``DDCCFF``). They may contain letters and are never integers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ORGAOS_LOCAIS = ("CM", "AM", "AF")
NIVEIS = (
    "total",  # the national territory and abroad together
    "pais",
    "regiao",
    "distrito",
    "ilha",
    "circulo",  # a constituency that is not a territory
    "concelho",
    "freguesia",
    "estrangeiro",
    "continente",
    "pais-estrangeiro",
    "consulado",
)

CODIGO = re.compile(r"^\d{4}[0-9A-Z]{2}$")


class ParseError(ValueError):
    """A source file does not have the layout the parser expects."""


def curto(value: object, limite: int = 40) -> str:
    """Return a piece of source text quoted and cut short, for an error message.

    Source text is untrusted and may be very long; a message says enough with
    its first characters.
    """
    text = str(value)
    return repr(text if len(text) <= limite else text[:limite] + "…")


def forma(line: str) -> str:
    """Return the shape of a line, for an error message: no letter of it is quoted."""
    shape = "".join(char if not char.isalpha() else "X" if char.isupper() else "x" for char in line)
    return repr(shape if len(shape) <= 40 else shape[:40] + "…")


@dataclass(frozen=True, slots=True)
class Resultado:
    """Turnout figures of one organ in one territory, as one source prints them."""

    ato_id: str
    orgao: str
    codigo: str
    nivel: str
    nome: str
    nome_pai: str | None  # name of the concelho, when the source prints it on the row
    inscritos: int | None
    votantes: int | None
    brancos: int | None
    nulos: int | None
    mandatos: int | None
    mensagem: str | None
    fonte_local: str


@dataclass(frozen=True, slots=True)
class ResultadoOpcao:
    """Votes and seats of one list in one territory, as one source prints them."""

    ato_id: str
    orgao: str
    codigo: str
    nivel: str
    sigla: str
    denominacao: str | None
    votos: int | None
    mandatos: int | None
    fonte_local: str
    # "coligacao" or "grupo", only where the source itself says which one the list is.
    tipo_lista: str | None = None


@dataclass(frozen=True, slots=True)
class Eleito:
    """One elected person: the name as published and the position within the list."""

    ato_id: str
    orgao: str
    codigo: str
    sigla: str | None  # None where no list stood (a plenary of electors)
    ordem: int
    nome: str
    fonte_local: str
    # The level of ``codigo``, where it is not the one at which the organ is elected.
    nivel: str | None = None


@dataclass(frozen=True, slots=True)
class Lugar:
    """A territory a source names without a code and without a row of results.

    ``codigo`` is the place of the heading in the source, which its rows of
    elected carry: it is not a code of the territory.
    """

    orgao: str
    nivel: str
    codigo: str
    nome: str  # as printed
    pai: str | None  # name of the concelho of a freguesia, as printed
    acima: str  # the heading of the district or region, as printed
    fonte_local: str
    # The code the source prints with the heading, where it prints one: it may be wrong.
    impresso: str | None = None


@dataclass(frozen=True, slots=True)
class Candidato:
    """One name on a list, as a source that publishes the lists prints it."""

    ato_id: str
    orgao: str
    codigo: str  # the code or number the source gives the territory
    nivel: str
    territorio: str  # name of the territory, as printed
    pai: str | None  # name of the territory above it, when printed
    sigla: str
    tipo: str  # "efetivo" or "suplente"
    ordem: int  # position within the effective or the alternate names
    nome: str
    eleito: bool | None  # None where the source does not say
    fonte_local: str


@dataclass(frozen=True, slots=True)
class Presidente:
    """Who a source gives as elected to an office: president of a câmara, or of the Republic."""

    ato_id: str
    codigo: str  # that of the ``Lugar`` of the concelho, or of the row of results
    sigla: str
    denominacao: str | None  # of a group of citizens, where the source prints it
    nome: str
    fonte_local: str
    orgao: str = "CM"


@dataclass(frozen=True, slots=True)
class BlocoPorLer:
    """A block of elected that its reader could not take apart: none of its names is kept.

    ``codigo`` is that of the ``Lugar`` of the block, and ``motivo`` says what
    the reader found: a word of its own, never a piece of the source.
    """

    orgao: str
    codigo: str
    motivo: str
    fonte_local: str


@dataclass(slots=True)
class Parsed:
    """Everything one source yields for one act."""

    resultados: list[Resultado] = field(default_factory=list)
    opcoes: list[ResultadoOpcao] = field(default_factory=list)
    eleitos: list[Eleito] = field(default_factory=list)
    candidatos: list[Candidato] = field(default_factory=list)
    lugares: list[Lugar] = field(default_factory=list)
    por_ler: list[BlocoPorLer] = field(default_factory=list)
    presidentes: list[Presidente] = field(default_factory=list)
    notas: dict[str, str] = field(default_factory=dict)

    def extend(self, other: Parsed) -> None:
        """Append the rows of ``other``; notes must not contradict each other."""
        self.resultados.extend(other.resultados)
        self.opcoes.extend(other.opcoes)
        self.eleitos.extend(other.eleitos)
        self.candidatos.extend(other.candidatos)
        self.lugares.extend(other.lugares)
        self.por_ler.extend(other.por_ler)
        self.presidentes.extend(other.presidentes)
        for key, value in other.notas.items():
            if self.notas.setdefault(key, value) != value:
                raise ParseError(f"conflicting {key}: {self.notas[key]!r} and {value!r}")


def codigo_de(value: object, where: str) -> str:
    """Return a six-character territory code from a cell, or raise.

    Spreadsheets sometimes store codes as numbers and drop the leading zero, so
    a five-character code gets it back; that is the only repair made here.
    Anything else that is not a valid code is an error, never a guess.
    """
    if isinstance(value, bool):
        raise ParseError(f"{where}: {value!r} is not a territory code")
    if isinstance(value, float):
        if not value.is_integer():
            raise ParseError(f"{where}: {value!r} is not a territory code")
        value = int(value)
    text = str(value).strip().upper()
    if len(text) == 5:
        text = f"0{text}"
    if not CODIGO.match(text) or text.startswith("00"):
        raise ParseError(f"{where}: {value!r} is not a territory code")
    return text


def inteiro(value: object, where: str) -> int | None:
    """Return a non-negative integer from a cell; an empty cell is None."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ParseError(f"{where}: {value!r} is not a count")
    if isinstance(value, float):
        if not value.is_integer():
            raise ParseError(f"{where}: {value!r} is not a whole number")
        value = int(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if not text.isdecimal():
            raise ParseError(f"{where}: {value!r} is not a count")
        value = int(text)
    if not isinstance(value, int) or value < 0:
        raise ParseError(f"{where}: {value!r} is not a count")
    return value


def texto(value: object) -> str:
    """Return a cell as trimmed text with inner whitespace collapsed."""
    return " ".join(str(value).split()) if value is not None else ""
