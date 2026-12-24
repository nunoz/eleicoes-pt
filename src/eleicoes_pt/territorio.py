"""Territory reference list, from the INE administrative division codes.

The INE file "Código da Divisão Administrativa, comparação 1960-2021" has one
pair of columns (code, name) per census date. One column is one list in force
at that date: districts and islands (two characters), concelhos (four) and
freguesias (six, the last two possibly letters).

Identifiers used by the pipeline:

* INE territories keep their code, padded with zeros to the six characters the
  electoral sources print (``01`` -> ``010000``, ``0101`` -> ``010100``);
* the country and the two autonomous regions have no INE code in this list and
  get identifiers of the project's own system ``APP``: ``PT``, ``PT-20``
  (Açores) and ``PT-30`` (Madeira), after ISO 3166-2.

Electoral sources are resolved against this list. A code is accepted when it
exists at the right level under the right parent; otherwise the row is
resolved by its name within its parent, and that is recorded. Nothing is ever
resolved by guessing: no unique match is an error.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from python_calamine import CalamineWorkbook

from eleicoes_pt.cne_mapa_al import normalizar
from eleicoes_pt.model import ParseError, texto

Row = Sequence[object]

PAIS = "PT"
ACORES = "PT-20"
MADEIRA = "PT-30"

# Codes the SGMAI workbooks use for the aggregate rows of the district sheet.
SGMAI_AGREGADOS = {"500000": PAIS, "400000": ACORES, "300000": MADEIRA}

_UNIAO = re.compile(r"^(UNIAO|FREGUESIA) (DAS |DE )?(FREGUESIAS )?(DE |DO |DA |DOS |DAS )?")
_REGIAO = re.compile(r" ?\(R A ?(M|A|MADEIRA|ACORES) ?\)$")


@dataclass(frozen=True, slots=True)
class Territorio:
    """One territory of the reference list."""

    territorio_id: str
    sistema: str  # "INE" or "APP"
    codigo: str  # as the system issues it
    nivel: str  # pais, regiao, distrito, ilha, concelho, freguesia
    nome: str
    pai_id: str | None
    fonte_local: str | None


@dataclass(frozen=True, slots=True)
class Alias:
    """How one row of a source was tied to a territory."""

    territorio_id: str
    metodo: str  # "codigo": the printed code; "nome": the name, within the parent
    nome_confere: bool  # the printed name is the reference name, spelling aside


class TerritorioError(ValueError):
    """A source row cannot be tied to exactly one territory."""


def chave_nome(name: str) -> str:
    """Return the key two spellings of the same place name share.

    Accents, case and punctuation are ignored, and so are the prefix "União
    das freguesias de" and the region suffix "(R.A.M.)", which some sources
    print and others do not.
    """
    return _UNIAO.sub("", _REGIAO.sub("", normalizar(name)))


def _pai_de(codigo: str) -> tuple[str, str]:
    """Return (level, parent identifier) of an INE code."""
    if len(codigo) == 6:
        return "freguesia", f"{codigo[:4]}00"
    if len(codigo) == 4:
        return "concelho", f"{codigo[:2]}0000"
    if len(codigo) == 2 and codigo.isdecimal():
        number = int(codigo)
        if 1 <= number <= 18:
            return "distrito", PAIS
        if 31 <= number <= 39:
            return "ilha", MADEIRA
        if 41 <= number <= 49:
            return "ilha", ACORES
    raise ParseError(f"unexpected INE code {codigo!r}")


def parse_ine(rows: Sequence[Row], referencia: date, origem: str) -> list[Territorio]:
    """Return the list in force at ``referencia``, one of the dates in the header row."""
    if len(rows) < 3:
        raise ParseError(f"{origem}: no data rows")
    column = next(
        (i for i, cell in enumerate(rows[0]) if str(cell).startswith(referencia.isoformat())),
        None,
    )
    if column is None:
        raise ParseError(f"{origem}: no column for {referencia.isoformat()}")
    if texto(rows[1][0]).lower() != "código":
        raise ParseError(f"{origem}: unexpected header {rows[1][:3]!r}")
    found: dict[str, Territorio] = {
        PAIS: Territorio(PAIS, "APP", PAIS, "pais", "Portugal", None, None),
        ACORES: Territorio(
            ACORES, "APP", ACORES, "regiao", "Região Autónoma dos Açores", PAIS, None
        ),
        MADEIRA: Territorio(
            MADEIRA, "APP", MADEIRA, "regiao", "Região Autónoma da Madeira", PAIS, None
        ),
    }
    for number, row in enumerate(rows[2:], start=3):
        codigo = texto(row[column]) if len(row) > column else ""
        if not codigo:
            continue
        where = f"{origem}!{number}"
        nome = texto(row[column + 1]) if len(row) > column + 1 else ""
        if not nome or not re.fullmatch(r"\d{2}|\d{4}|\d{4}[0-9A-Z]{2}", codigo):
            raise ParseError(f"{where}: unexpected code {codigo!r} or empty name")
        nivel, pai_id = _pai_de(codigo)
        territorio_id = codigo.ljust(6, "0")
        if territorio_id in found:
            raise ParseError(f"{where}: code {codigo} appears twice")
        found[territorio_id] = Territorio(territorio_id, "INE", codigo, nivel, nome, pai_id, where)
    orphans = sorted(t.territorio_id for t in found.values() if t.pai_id and t.pai_id not in found)
    if orphans:
        raise ParseError(f"{origem}: territories without their parent: {orphans[:5]}")
    return sorted(found.values(), key=lambda t: t.territorio_id)


def read_ine(path: Path, referencia: date, origem: str) -> list[Territorio]:
    """Read the INE comparison workbook. ``origem`` is its manifest path."""
    book = CalamineWorkbook.from_path(str(path))
    if len(book.sheet_names) != 1:
        raise ParseError(f"{origem}: expected one sheet, found {book.sheet_names}")
    name = book.sheet_names[0]
    rows = book.get_sheet_by_name(name).to_python(skip_empty_area=False)
    return parse_ine(rows, referencia, f"{origem}#{name}")


class Referencia:
    """The reference list of one period, indexed to resolve source rows."""

    def __init__(self, territorios: Iterable[Territorio]) -> None:
        self.por_id = {t.territorio_id: t for t in territorios}
        self._por_nome: dict[tuple[str | None, str, str], list[str]] = defaultdict(list)
        for t in self.por_id.values():
            # Concelho names are looked up nationally, freguesias within their concelho.
            scope = t.pai_id if t.nivel == "freguesia" else None
            self._por_nome[(scope, t.nivel, chave_nome(t.nome))].append(t.territorio_id)

    def contar(self, nivel: str) -> int:
        """Return how many territories of a level the list has."""
        return sum(1 for t in self.por_id.values() if t.nivel == nivel)

    def por_codigo(self, codigo: str, niveis: tuple[str, ...], where: str) -> str:
        """Return the identifier of a printed code, which must exist at one of the levels."""
        territorio_id = SGMAI_AGREGADOS.get(codigo, codigo)
        found = self.por_id.get(territorio_id)
        if found is None or found.nivel not in niveis:
            raise TerritorioError(f"{where}: code {codigo} is not a known {' or '.join(niveis)}")
        return territorio_id

    def resolver(self, codigo: str, nome: str, nivel: str, pai_id: str | None, where: str) -> Alias:
        """Tie a row to a concelho (``pai_id`` None) or to a freguesia of ``pai_id``."""
        key = chave_nome(nome)
        named = self._por_nome.get((pai_id, nivel, key), [])
        found = self.por_id.get(codigo)
        if (
            found is not None
            and found.nivel == nivel
            and (pai_id is None or found.pai_id == pai_id)
        ):
            confere = chave_nome(found.nome) == key
            if not confere and named:
                raise TerritorioError(
                    f"{where}: code {codigo} is {found.nome!r} but the name {nome!r} is {named}"
                )
            return Alias(codigo, "codigo", confere)
        if len(named) != 1:
            raise TerritorioError(
                f"{where}: code {codigo} is not a {nivel} here and the name {nome!r} "
                f"matches {len(named)} territories"
            )
        return Alias(named[0], "nome", True)
