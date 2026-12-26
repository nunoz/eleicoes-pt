"""Territory reference lists, from the INE administrative division codes.

The INE file "Código da Divisão Administrativa, comparação 1960-2021" has one
pair of columns (code, name) per census date, and one row per territory: the
same row gives the code and the name the territory had at each date. A column
is the list in force at that date: districts and islands (two characters),
concelhos (four) and freguesias (six, the last two possibly letters).

Identifiers used by the pipeline:

* INE territories keep their code at the reference date of the act, padded with
  zeros to the six characters the electoral sources print (``01`` ->
  ``010000``, ``0101`` -> ``010100``);
* the country and the two autonomous regions have no INE code and get
  identifiers of the project's own system ``APP``: ``PT``, ``PT-20`` (Açores)
  and ``PT-30`` (Madeira), after ISO 3166-2;
* a territory a source reports and no INE list has keeps the code of that
  source under a prefix (``SG`` for the SGMAI) and the name of its system.

Electoral sources are resolved against the list of one date (ADR 0008). Rows
are resolved together, by level, in two passes: first the rows whose name
settles the matter (code and name agree, or the name is the name of exactly
one territory of the parent), then the rows whose name matches nothing, which
keep their code if no other row claimed it. Codes of the island districts that
existed until 1976 (prefixes 19 to 22), still used by the SGMAI up to 2005,
are translated through the 1970 column of the same INE row. Nothing is tied
by resemblance, and every tie records how it was made.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from python_calamine import CalamineWorkbook

from eleicoes_pt.cne_mapa_al import normalizar
from eleicoes_pt.model import ParseError, curto, texto

Row = Sequence[object]

PAIS = "PT"
ACORES = "PT-20"
MADEIRA = "PT-30"
TOTAL = "TOTAL"  # the whole count of an act: the national territory and abroad
ESTRANGEIRO = "EST"
# Levels abroad, each under the one before; they exist only as sources print them.
NIVEIS_ESTRANGEIRO = ("continente", "pais-estrangeiro", "consulado")
# A constituency that is no territory of any list (the compensation circle of the Açores).
NIVEL_CIRCULO = "circulo"

# Prefixes of the island districts abolished in 1976, and the date of the INE
# column that still lists their concelhos and freguesias under those codes.
PREFIXOS_ANTIGOS = ("19", "20", "21", "22")
DATA_ANTIGA = date(1970, 12, 31)
# Prefix of the identifier of a territory defined by a source, per system.
PREFIXO_FONTE = {"SGMAI": "SG", "CNE": "CN"}

_UNIAO = re.compile(r"^(UNIAO|FREGUESIA) (DAS |DE )?(FREGUESIAS )?(DE |DO |DA |DOS |DAS )?")
_ILHA = re.compile(r"^ILHA (D[AEO]S? )?")
_REGIAO = re.compile(r" ?\(R A ?(M|A|MADEIRA|ACORES) ?\)$")
_CODIGO_INE = re.compile(r"\d{2}|\d{4}|\d{4}[0-9A-Z]{2}")


@dataclass(frozen=True, slots=True)
class Territorio:
    """One territory of the table of an act."""

    territorio_id: str
    sistema: str  # "INE", "APP", or the system of the source that defines it
    codigo: str  # as the system issues it
    nivel: str  # pais, regiao, distrito, ilha, concelho, freguesia
    nome: str
    pai_id: str | None
    fonte_local: str | None


@dataclass(frozen=True, slots=True)
class Alias:
    """How one row of a source was tied to a territory.

    ``metodo`` is "codigo" (the printed code), "codigo-1970" (the printed code,
    translated from the island districts of 1970), "nome" (the name, within the
    parent), "outra-data" (code and name of an INE list of another date),
    "fonte" (a territory only the source has) or "agregado" (country or region).
    """

    territorio_id: str
    metodo: str
    nome_confere: bool  # the printed name is the reference name, spelling aside


@dataclass(frozen=True, slots=True)
class Pedido:
    """One source row to tie: what it prints, its parent, and where it is."""

    codigo: str
    nome: str
    pai_id: str | None
    where: str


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
    """Return (level, parent identifier) of an INE code.

    Island codes are 21 to 29 (Açores) and 31 to 32 (Madeira) in the lists of
    1981 and 1991, and 41 to 49 for the Açores afterwards.
    """
    if len(codigo) == 6:
        return "freguesia", f"{codigo[:4]}00"
    if len(codigo) == 4:
        return "concelho", f"{codigo[:2]}0000"
    number = int(codigo)
    if 1 <= number <= 18:
        return "distrito", PAIS
    if 31 <= number <= 39:
        return "ilha", MADEIRA
    if 21 <= number <= 29 or 41 <= number <= 49:
        return "ilha", ACORES
    raise ParseError(f"unexpected INE code {codigo!r}")


_DATA_DA_LISTA = re.compile(r" \((\d{4}-\d{2}-\d{2})\)$")


def data_da_lista(fonte_local: str | None) -> date | None:
    """Return the date of the INE list a territory of another date was taken from.

    A territory of the list of the act has none: its place in the source ends
    with the row, not with a date.
    """
    found = _DATA_DA_LISTA.search(fonte_local or "")
    return date.fromisoformat(found.group(1)) if found else None


def nivel_do_codigo(codigo: str) -> str:
    """Return the level of an INE code: distrito, ilha, concelho or freguesia."""
    return _pai_de(codigo)[0]


@dataclass(frozen=True, slots=True)
class Entrada:
    """A territory as one date column of the INE list gives it."""

    territorio_id: str  # the code, padded to six characters
    codigo: str
    nome: str
    linha: int  # 1-based row of the sheet


@dataclass(frozen=True, slots=True)
class Listas:
    """Every date column of the INE comparison list, row-aligned."""

    origem: str
    colunas: dict[date, dict[str, Entrada]]
    # For each sheet row, the identifier the territory has at each date it exists.
    linhas: tuple[dict[date, str], ...]

    def traducao(self, de: date, para: date) -> dict[str, str]:
        """Return identifier at ``de`` -> identifier at ``para`` of the same territory."""
        return {row[de]: row[para] for row in self.linhas if de in row and para in row}


def _celula_codigo(cell: object, where: str) -> str:
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)
    codigo = texto(cell)
    if codigo and not _CODIGO_INE.fullmatch(codigo):
        raise ParseError(f"{where}: unexpected code {codigo!r}")
    return codigo


def _colunas_de_datas(
    rows: Sequence[Row], labels: list[str], origem: str
) -> dict[date, tuple[int, int]]:
    """Return, per date of the first row, the columns of its code and of its name."""
    columns: dict[date, tuple[int, int]] = {}
    for index, cell in enumerate(rows[0]):
        text = str(cell)[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            continue
        # Some dates have a "technical code" between the code and the name.
        name = next(
            (i for i in range(index + 1, min(index + 3, len(labels))) if labels[i] == "designação"),
            None,
        )
        if labels[index] != "código" or name is None:
            raise ParseError(f"{origem}: unexpected columns for {text}")
        columns[date.fromisoformat(text)] = (index, name)
    if not columns:
        raise ParseError(f"{origem}: no date columns")
    return columns


def parse_listas(rows: Sequence[Row], origem: str) -> Listas:
    """Parse the comparison sheet: a row of dates, a row of labels, then the territories."""
    if len(rows) < 3:
        raise ParseError(f"{origem}: no data rows")
    labels = [texto(cell).lower() for cell in rows[1]]
    if not labels or labels[0] != "código":
        raise ParseError(f"{origem}: unexpected header {list(rows[1][:3])!r}")
    columns = _colunas_de_datas(rows, labels, origem)
    colunas: dict[date, dict[str, Entrada]] = {day: {} for day in columns}
    linhas: list[dict[date, str]] = []
    for number, row in enumerate(rows[2:], start=3):
        where = f"{origem}!{number}"
        cells = list(row) + [""] * (len(labels) - len(row))
        aligned: dict[date, str] = {}
        for day, (c_code, c_name) in columns.items():
            codigo = _celula_codigo(cells[c_code], where)
            if not codigo:
                continue
            nome = texto(cells[c_name])
            if not nome:
                raise ParseError(f"{where}: code {codigo} without a name")
            territorio_id = codigo.ljust(6, "0")
            if territorio_id in colunas[day]:
                raise ParseError(f"{where}: code {codigo} appears twice in {day}")
            colunas[day][territorio_id] = Entrada(territorio_id, codigo, nome, number)
            aligned[day] = territorio_id
        if aligned:
            linhas.append(aligned)
    return Listas(origem, colunas, tuple(linhas))


def read_listas(path: Path, origem: str) -> Listas:
    """Read the INE comparison workbook. ``origem`` is its manifest path."""
    book = CalamineWorkbook.from_path(str(path))
    if len(book.sheet_names) != 1:
        raise ParseError(f"{origem}: expected one sheet, found {book.sheet_names}")
    name = book.sheet_names[0]
    rows = book.get_sheet_by_name(name).to_python(skip_empty_area=False)
    return parse_listas(rows, f"{origem}#{name}")


def territorios_de(listas: Listas, referencia: date) -> list[Territorio]:
    """Return the list in force at ``referencia``, with the country and the regions."""
    if referencia not in listas.colunas:
        raise ParseError(f"{listas.origem}: no column for {referencia.isoformat()}")
    found = _raizes()
    for entrada in listas.colunas[referencia].values():
        nivel, pai_id = _pai_de(entrada.codigo)
        found[entrada.territorio_id] = Territorio(
            entrada.territorio_id,
            "INE",
            entrada.codigo,
            nivel,
            entrada.nome,
            pai_id,
            f"{listas.origem}!{entrada.linha}",
        )
    orphans = sorted(t.territorio_id for t in found.values() if t.pai_id and t.pai_id not in found)
    if orphans:
        raise ParseError(f"{listas.origem}: territories without their parent: {orphans[:5]}")
    return sorted(found.values(), key=lambda t: t.territorio_id)


def _raizes() -> dict[str, Territorio]:
    return {
        PAIS: Territorio(PAIS, "APP", PAIS, "pais", "Portugal", None, None),
        ACORES: Territorio(
            ACORES, "APP", ACORES, "regiao", "Região Autónoma dos Açores", PAIS, None
        ),
        MADEIRA: Territorio(
            MADEIRA, "APP", MADEIRA, "regiao", "Região Autónoma da Madeira", PAIS, None
        ),
    }


# Totals beyond the national territory: they exist only in the acts whose sources print them.
_ALEM_DO_PAIS = {
    "total": Territorio(
        TOTAL, "APP", TOTAL, "total", "Território nacional e estrangeiro", None, None
    ),
    "estrangeiro": Territorio(
        ESTRANGEIRO, "APP", ESTRANGEIRO, "estrangeiro", "Estrangeiro", None, None
    ),
}


_CABECALHO_2025 = ("distrito (dt)", "município (mn)", "freguesia (fr)", "designação")


def parse_revisao(rows: Sequence[Row], origem: str) -> list[Territorio]:
    """Parse a single-date revision of the INE list (the layout of the 2025 revision).

    After the explanatory notes comes a header row and one row per territory:
    district, município and freguesia codes in three columns, then the name.
    """
    start = next(
        (
            i
            for i, row in enumerate(rows)
            if tuple(texto(cell).lower() for cell in row[:4]) == _CABECALHO_2025
        ),
        None,
    )
    if start is None:
        raise ParseError(f"{origem}: no header row {_CABECALHO_2025}")
    found = _raizes()
    for number, row in enumerate(rows[start + 1 :], start=start + 2):
        where = f"{origem}!{number}"
        cells = [texto(cell) for cell in list(row[:4]) + [""] * (4 - len(row))]
        if not any(cells):
            continue
        distrito, municipio, freguesia, nome = cells
        codigo = distrito + municipio + freguesia
        if (freguesia and not municipio) or not nome or not _CODIGO_INE.fullmatch(codigo):
            raise ParseError(f"{where}: unexpected row {cells!r}")
        nivel, pai_id = _pai_de(codigo)
        territorio_id = codigo.ljust(6, "0")
        if territorio_id in found:
            raise ParseError(f"{where}: code {codigo} appears twice")
        found[territorio_id] = Territorio(territorio_id, "INE", codigo, nivel, nome, pai_id, where)
    orphans = sorted(t.territorio_id for t in found.values() if t.pai_id and t.pai_id not in found)
    if orphans or len(found) == 3:
        raise ParseError(f"{origem}: territories without their parent: {orphans[:5]}")
    return sorted(found.values(), key=lambda t: t.territorio_id)


def read_revisao(path: Path, origem: str) -> list[Territorio]:
    """Read a single-date revision workbook. ``origem`` is its manifest path."""
    book = CalamineWorkbook.from_path(str(path))
    if len(book.sheet_names) != 1:
        raise ParseError(f"{origem}: expected one sheet, found {book.sheet_names}")
    name = book.sheet_names[0]
    rows = book.get_sheet_by_name(name).to_python(skip_empty_area=False)
    return parse_revisao(rows, f"{origem}#{name}")


def parse_ine(rows: Sequence[Row], referencia: date, origem: str) -> list[Territorio]:
    """Return the list in force at ``referencia``, one of the dates in the header row."""
    return territorios_de(parse_listas(rows, origem), referencia)


def read_ine(path: Path, referencia: date, origem: str) -> list[Territorio]:
    """Read the INE comparison workbook and return the list of one date."""
    return territorios_de(read_listas(path, origem), referencia)


@dataclass(slots=True)
class _Estado:
    """Working state of one group being resolved."""

    aliases: list[Alias | None]
    tomados: dict[str, Pedido] = field(default_factory=dict)


class Referencia:
    """The reference list of one act, indexed to resolve source rows.

    ``listas`` and ``referencia`` give access to the other dates of the INE
    list; without them only the list itself is consulted. ``extra`` collects
    the territories added while resolving: those found in a list of another
    date and those only a source has. ``aceites`` are the codes of the
    concelhos an act is known to count outside every list (Macau in 1976).
    """

    def __init__(
        self,
        territorios: Iterable[Territorio],
        listas: Listas | None = None,
        referencia: date | None = None,
        aceites: Iterable[str] = (),
    ) -> None:
        self.aceites = frozenset(aceites)
        self.por_id = {t.territorio_id: t for t in territorios}
        self.extra: dict[str, Territorio] = {}
        self._listas = listas
        self._por_nome: dict[tuple[str | None, str, str], list[str]] = defaultdict(list)
        for t in self.por_id.values():
            # Concelhos and districts are looked up nationally, freguesias within their concelho.
            scope = t.pai_id if t.nivel == "freguesia" else None
            self._por_nome[(scope, t.nivel, chave_nome(t.nome))].append(t.territorio_id)
        self._antigos: dict[str, str] = {}
        self._outras: list[tuple[date, dict[str, Entrada]]] = []
        if listas is not None and referencia is not None:
            if DATA_ANTIGA in listas.colunas:
                self._antigos = listas.traducao(DATA_ANTIGA, referencia)
            self._outras = sorted(
                ((day, column) for day, column in listas.colunas.items() if day != referencia),
                key=lambda item: (abs((item[0] - referencia).days), item[0]),
            )

    def ilha(self, nome: str, regiao: str, where: str) -> Alias:
        """Tie an island of a region that a source names without the word "Ilha"."""
        key = chave_nome(nome)
        found = [
            t.territorio_id
            for t in self.por_id.values()
            if t.nivel == "ilha" and t.pai_id == regiao and _ILHA.sub("", chave_nome(t.nome)) == key
        ]
        if len(found) != 1:
            raise TerritorioError(f"{where}: {curto(nome)} names {len(found)} islands of {regiao}")
        return Alias(found[0], "nome", True)

    def contar(self, nivel: str) -> int:
        """Return how many territories of a level the list has."""
        return sum(1 for t in self.por_id.values() if t.nivel == nivel)

    def obter(self, territorio_id: str) -> Territorio:
        """Return a territory of the list or one added while resolving."""
        found = self.por_id.get(territorio_id) or self.extra.get(territorio_id)
        if found is None:
            raise TerritorioError(f"unknown territory {territorio_id}")
        return found

    def agregado(self, nivel: str, nome: str, where: str) -> Alias:
        """Tie an aggregate row (country or region) by its level and name."""
        key = normalizar(nome)
        if nivel == "pais":
            return Alias(PAIS, "agregado", True)
        if nivel in _ALEM_DO_PAIS:
            novo = _ALEM_DO_PAIS[nivel]
            self.extra.setdefault(novo.territorio_id, novo)
            return Alias(novo.territorio_id, "agregado", True)
        if nivel == "regiao" and key.endswith("ACORES"):
            return Alias(ACORES, "agregado", True)
        if nivel == "regiao" and key.endswith("MADEIRA"):
            return Alias(MADEIRA, "agregado", True)
        raise TerritorioError(f"{where}: {nome!r} is not a known {nivel}")

    def da_fonte(self, pedido: Pedido, nivel: str, *, sistema: str, variante: str = "") -> Alias:
        """Tie a row of a level only sources define: abroad, or a constituency.

        No official list covers continents, countries and consulates as the
        electoral sources group them, nor constituencies that are not a
        territory, so each is identified by the code of the source.

        A code another source of the act uses under another name is an error,
        unless the caller gives a ``variante``: the row is then a territory of
        its own, with the same printed code and the variant in its identifier
        (the workbook of a repeated vote groups consulates anew, ADR 0018).
        """
        levels = (*NIVEIS_ESTRANGEIRO, NIVEL_CIRCULO)
        if nivel not in levels or sistema not in PREFIXO_FONTE:
            raise TerritorioError(f"{pedido.where}: {nivel!r} is not a level a source defines")
        letter = "C" if nivel == NIVEL_CIRCULO else "E"
        novo = Territorio(
            f"{PREFIXO_FONTE[sistema]}-{letter}{pedido.codigo}",
            sistema,
            pedido.codigo,
            nivel,
            pedido.nome,
            pedido.pai_id,
            pedido.where,
        )
        if not self._acrescentar(novo) and variante:
            novo = replace(novo, territorio_id=f"{novo.territorio_id}-{variante}")
        if not self._acrescentar(novo):
            raise TerritorioError(
                f"{pedido.where}: {pedido.codigo} is {self.extra[novo.territorio_id].nome!r} "
                f"elsewhere in the source and {pedido.nome!r} here"
            )
        return Alias(novo.territorio_id, "fonte", True)

    def ja_definido(self, nivel: str, nome: str, where: str) -> Alias | None:
        """Return the territory another source of the act defined under this name.

        Two sources of one act that both report "Europa" mean the same
        constituency; the second is tied to the territory of the first.
        """
        key = chave_nome(nome)
        found = [
            t.territorio_id
            for t in self.extra.values()
            if t.nivel == nivel and chave_nome(t.nome) == key
        ]
        if len(found) > 1:
            raise TerritorioError(f"{where}: {nome!r} names {len(found)} {nivel}s of the act")
        return Alias(found[0], "nome", True) if found else None

    def ja_definido_com_codigo(self, nivel: str, codigo: str, sistema: str) -> Alias | None:
        """Return the territory a source of the same body defined under this code.

        Two files of one body about one act share its codes, even where they
        word the name differently ("Compensação", "Circulo Compensação").
        """
        found = [
            t
            for t in self.extra.values()
            if (t.nivel, t.codigo, t.sistema) == (nivel, codigo, sistema)
        ]
        return Alias(found[0].territorio_id, "codigo", False) if len(found) == 1 else None

    def por_nome(self, nivel: str, nome: str, acima: str | None, where: str) -> Alias:
        """Tie a row that has no usable code, by its name.

        Where several territories of the level share the name, the one that
        has a territory called ``acima`` above it is meant; a region answers
        to its short name ("Açores").
        """
        found = self._por_nome.get((None, nivel, chave_nome(nome)), [])
        if len(found) > 1 and acima is not None:
            wanted = chave_nome(acima)
            found = [
                territorio_id
                for territorio_id in found
                if any(
                    name == wanted or name.endswith(f" {wanted}")
                    for name in self._nomes_acima(territorio_id)
                )
            ]
        if len(found) != 1:
            raise TerritorioError(
                f"{where}: {nome!r} under {acima!r} names {len(found)} {nivel}s of the list"
            )
        return Alias(found[0], "nome", True)

    def freguesia_por_nome(self, pai_id: str, nome: str, where: str) -> Alias:
        """Tie a freguesia a source names without a code, within its concelho.

        A source may print only what the list gives in brackets ("Sé" for
        "Braga (Sé)"): that is taken where one freguesia of the concelho alone
        has it, and the name is then recorded as not being that of the list.
        """
        key = chave_nome(nome)
        found = self._por_nome.get((pai_id, "freguesia", key), [])
        if len(found) == 1:
            return Alias(found[0], "nome", True)
        if not found:
            partial = [
                territorio_id
                for (scope, nivel, name), ids in self._por_nome.items()
                if scope == pai_id and nivel == "freguesia" and name.endswith(f" ({key})")
                for territorio_id in ids
            ]
            if len(partial) == 1:
                return Alias(partial[0], "nome", False)
            found = partial
        raise TerritorioError(
            f"{where}: {nome!r} names {len(found)} freguesias of {self.obter(pai_id).nome!r}"
        )

    def freguesia_por_codigo(self, pai_id: str, codigo: str) -> Alias | None:
        """Tie a freguesia by the code a source prints beside a name the list does not have.

        The code counts only where it is that of a freguesia of the concelho
        the source names; one of the island districts of 1970 is translated.
        """
        found, metodo = self._candidato(Pedido(codigo, "", pai_id, ""), "freguesia", antigo=True)
        return None if found is None else Alias(found.territorio_id, metodo, False)

    def _nomes_acima(self, territorio_id: str) -> list[str]:
        names: list[str] = []
        current = self.por_id[territorio_id].pai_id
        while current is not None:
            above = self.obter(current)
            names.append(chave_nome(above.nome))
            current = above.pai_id
        return names

    def _candidato(self, pedido: Pedido, nivel: str, antigo: bool) -> tuple[Territorio | None, str]:
        """Return the territory the printed code names at this level, and the method."""
        territorio_id, metodo = pedido.codigo, "codigo"
        if antigo and pedido.codigo[:2] in PREFIXOS_ANTIGOS:
            territorio_id, metodo = self._antigos.get(pedido.codigo, ""), "codigo-1970"
        found = self.por_id.get(territorio_id)
        if found is None or found.nivel != nivel:
            return None, metodo
        if pedido.pai_id is not None and found.pai_id != pedido.pai_id:
            return None, metodo
        return found, metodo

    def resolver_grupo(
        self,
        pedidos: Sequence[Pedido],
        nivel: str,
        *,
        sistema: str,
        antigo: bool = False,
    ) -> list[Alias]:
        """Tie the rows of one level of one source; no two rows may share a territory.

        ``sistema`` names the coding system of the source ("SGMAI", "CNE") and
        ``antigo`` says its island codes are those of the districts of 1970.
        """
        estado = _Estado([None] * len(pedidos))
        pendentes: list[tuple[int, Territorio | None, str]] = []
        for index, pedido in enumerate(pedidos):
            key = chave_nome(pedido.nome)
            scope = pedido.pai_id if nivel == "freguesia" else None
            named = self._por_nome.get((scope, nivel, key), [])
            found, metodo = self._candidato(pedido, nivel, antigo)
            if found is not None and chave_nome(found.nome) == key:
                self._tomar(estado, index, pedido, Alias(found.territorio_id, metodo, True))
            elif len(named) == 1:
                self._tomar(estado, index, pedido, Alias(named[0], "nome", True))
            elif len(named) > 1:
                raise TerritorioError(
                    f"{pedido.where}: the name {pedido.nome!r} matches {len(named)} {nivel}s "
                    f"and the code {pedido.codigo} does not tell which"
                )
            else:
                pendentes.append((index, found, metodo))
        for index, found, metodo in pendentes:
            pedido = pedidos[index]
            if found is not None and found.territorio_id not in estado.tomados:
                alias = Alias(found.territorio_id, metodo, False)
            else:
                alias = self._fora_da_lista(pedido, nivel, sistema, antigo)
            self._tomar(estado, index, pedido, alias)
        return [alias for alias in estado.aliases if alias is not None]

    @staticmethod
    def _tomar(estado: _Estado, index: int, pedido: Pedido, alias: Alias) -> None:
        other = estado.tomados.get(alias.territorio_id)
        if other is not None:
            raise TerritorioError(
                f"{pedido.where}: {pedido.codigo} {pedido.nome!r} and {other.codigo} "
                f"{other.nome!r} ({other.where}) resolve to the same territory "
                f"{alias.territorio_id}"
            )
        estado.tomados[alias.territorio_id] = pedido
        estado.aliases[index] = alias

    def _fora_da_lista(self, pedido: Pedido, nivel: str, sistema: str, antigo: bool) -> Alias:
        """Tie a row no territory of the list answers for.

        A freguesia is first looked up, by code and name, in the INE lists of
        the other dates, nearest first; failing that, and for a district of
        1970, the territory is defined by the source itself. A concelho the
        list does not have is an error, unless the act declares it.
        """
        if nivel == "concelho" and pedido.codigo not in self.aceites:
            raise TerritorioError(
                f"{pedido.where}: {pedido.codigo} {pedido.nome!r} is not a concelho of the "
                "reference list, by code or by name"
            )
        key = chave_nome(pedido.nome)
        translated = antigo and pedido.codigo[:2] in PREFIXOS_ANTIGOS
        if nivel == "freguesia" and not translated and self._listas is not None:
            for day, column in self._outras:
                entrada = column.get(pedido.codigo)
                if entrada is None or chave_nome(entrada.nome) != key:
                    continue
                novo = Territorio(
                    pedido.codigo,
                    "INE",
                    entrada.codigo,
                    nivel,
                    entrada.nome,
                    pedido.pai_id,
                    f"{self._listas.origem}!{entrada.linha} ({day.isoformat()})",  # data_da_lista
                )
                if self._acrescentar(novo):
                    return Alias(novo.territorio_id, "outra-data", True)
        if sistema not in PREFIXO_FONTE:
            raise TerritorioError(f"{pedido.where}: unknown coding system {sistema!r}")
        novo = Territorio(
            PREFIXO_FONTE[sistema] + pedido.codigo,
            sistema,
            pedido.codigo,
            nivel,
            pedido.nome,
            pedido.pai_id if nivel == "freguesia" else self._distrito_de(pedido.codigo, nivel),
            pedido.where,
        )
        if not self._acrescentar(novo):
            raise TerritorioError(
                f"{pedido.where}: {pedido.codigo} is {self.extra[novo.territorio_id].nome!r} "
                f"elsewhere in the source and {pedido.nome!r} here"
            )
        return Alias(novo.territorio_id, "fonte", True)

    def _distrito_de(self, codigo: str, nivel: str) -> str:
        """Return the parent of a source-defined concelho or district."""
        distrito = f"{codigo[:2]}0000"
        return distrito if nivel == "concelho" and distrito in self.por_id else PAIS

    def _acrescentar(self, novo: Territorio) -> bool:
        """Add a territory found outside the list; False if the identifier means another."""
        if novo.territorio_id in self.por_id:
            return False
        known = self.extra.get(novo.territorio_id)
        if known is None:
            self.extra[novo.territorio_id] = novo
            return True
        same = (known.sistema, known.nivel, known.pai_id, chave_nome(known.nome)) == (
            novo.sistema,
            novo.nivel,
            novo.pai_id,
            chave_nome(novo.nome),
        )
        return same
