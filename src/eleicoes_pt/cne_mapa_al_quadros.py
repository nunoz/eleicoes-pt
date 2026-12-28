"""Reader of the tables of results in the official map of local elections printed in columns.

The map of 2009 (Mapa Oficial n.º 1-A/2010) prints, for each district:

* **I — Resultados da votação**: registered, voters, blank, null and the votes
  of each list, one row per organ and territory;
* **II — Percentagens … e mandatos**: the percentage and the seats of each list;
* **III — Eleitos**, read by ``cne_mapa_al_colunas``;
* **ANEXO**: the sigla and the name of the coalitions and groups of citizens
  that stand in the columns ``[A]``, ``[B]`` and ``[C]`` of each row.

A list that did not stand leaves its cell empty, which the text of a page
loses: every figure is therefore read by where the file draws it, under the
column whose heading it is centred on. Two groups may share a column; the
second is printed in the line below, in the tables and in the annex alike.

What is read is checked against the map itself: the votes of a row with its
blank and null must be its voters, and the percentages of table II must be
those of the votes of table I over the valid votes. The rows that fail either
are counted in the notes and kept as printed. The percentages are not loaded.

The codes of the rows are not trusted (table II drops their first zero, and
some are of another place): rows are matched by the names of the concelho and
the freguesia and, where the two tables write a name in different ways, by the
code only when their percentages agree.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from eleicoes_pt.cne_mapa_al import chave_sigla, normalizar
from eleicoes_pt.model import (
    ORGAOS_LOCAIS,
    Lugar,
    Parsed,
    ParseError,
    Resultado,
    ResultadoOpcao,
    forma,
)
from eleicoes_pt.pdf_celulas import Celula

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping, Sequence

# Thousandths of the font size between two cells: the columns are close together.
SALTO = 330.0
# Points. Cells of one row are drawn within this of each other down the page.
MESMA_LINHA = 2.5
# A figure is centred within this of the heading of its column, and nearer to it
# than to any other.
CENTRADO = 9.0
# The rest of a row is in the lines right below it.
PERTO = 9.5
# How far a percentage may be from that of its votes, by the decimals it is printed with:
# half of the last one, and a little more, since some are cut and not rounded.
MARGENS = {2: 0.011, 1: 0.061, 0: 0.51}

# A heading has some 40 cells and the longest note under 300 characters.
MAX_CABECALHO = 400
MAX_NOTA = 5_000

ANEXO = "ANEXO"
NOTA_TROCA = "nota colunas trocadas"
RESULTADOS = "I"
MANDATOS = "II"
AFLUENCIA = ("INSC", "VOT", "BR", "NUL")

Chave = tuple[str, str, str, str]  # (district, organ, concelho, freguesia), names normalised

_JORNAL = "Diário da República"
_SECCAO = re.compile(r"^(I|II|III|IV) — ")
_DISTRITO = re.compile(r"^\d{6} — (\S.*)$")
_CODIGO = re.compile(r"^\d{5,6}$")
_ORGAO = re.compile(r"^(CM|AM|AF)(?: ?\((\d)\))?$")
_OBSERVACOES = re.compile(r"^Observaç")
_MARCA = re.compile(r" ?\((\d)\)$")
_LETRA = re.compile(r"^\[([A-C]) ?\]?$")
_LETRA_DO_ANEXO = re.compile(r"^\[([A-C]) ?\]? ?sigla$", re.IGNORECASE)
_NUMERO = re.compile(r"^\d{1,7}$")
_PERCENTAGEM = re.compile(r"^\d{1,3}(?:,\d{1,2})?-?$")
_FIGURAS = re.compile(r"^[\d,]+(?: +[\d,]+)+$")
_DIVIDIDA = re.compile(r"[^\W\d_]-$")
_PLENARIO = "(P)"


@dataclass(slots=True)
class Lista:
    """One list in one row: its votes, and what the other tables say of it."""

    coluna: str  # the heading of its column, a sigla or a letter in brackets
    votos: int
    mandatos: int | None = None
    sigla: str | None = None  # None: a column no line of the annex explains
    denominacao: str | None = None


@dataclass(slots=True)
class LinhaDoMapa:
    """One organ in one territory, as table I prints it."""

    chave: Chave
    codigo: str  # as printed
    distrito: str
    concelho: str
    freguesia: str
    where: str
    afluencia: dict[str, int] = field(default_factory=dict[str, int])
    listas: list[Lista] = field(default_factory=list[Lista])
    plenario: bool = False
    marca: str | None = None  # the number of a note of table I
    marca_mandatos: str | None = None  # and of one of table II
    trocada: bool = False  # a correction swapped two of its columns
    pelos_eleitos: bool = False  # and only the elected can bear the correction out

    @property
    def orgao(self) -> str:
        """Return the organ of the row."""
        return self.chave[1]

    @property
    def validos(self) -> int:
        """Return the votes in lists, as the row prints them."""
        return sum(lista.votos for lista in self.listas)

    def soma_certa(self) -> bool:
        """Say whether the figures of the row add up to its voters."""
        found = self.afluencia
        return self.plenario or self.validos + found["BR"] + found["NUL"] == found["VOT"]


@dataclass(slots=True)
class Quadros:
    """What the tables of the map say, and what in them does not agree."""

    linhas: list[LinhaDoMapa] = field(default_factory=list[LinhaDoMapa])
    pelo_codigo: int = 0  # rows of table II matched by code and percentages
    # Rows with a percentage that is not that of its votes.
    percentagens: list[LinhaDoMapa] = field(default_factory=list[LinhaDoMapa])
    trocadas: int = 0  # lists the annex names in another column
    pelos_eleitos: int = 0  # lists whose sigla only the elected give
    # The organs and places of those lists.
    nomeados: set[tuple[str, str]] = field(default_factory=set[tuple[str, str]])
    sem_sigla: int = 0  # lists the map gives a name and no sigla
    notas: dict[str, str] = field(default_factory=dict[str, str])  # by district and mark


@dataclass(slots=True)
class _Impressa:
    """One row of a table while it is read: its names, and what stands in each column."""

    codigo: str
    orgao: str
    distrito: str
    where: str
    concelho: str
    freguesia: str
    colunas: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    marca: str | None = None
    linha: float = 0.0

    @property
    def chave(self) -> Chave:
        return (
            normalizar(self.distrito),
            self.orgao,
            normalizar(self.concelho),
            normalizar(self.freguesia),
        )


@dataclass(slots=True)
class _Entrada:
    """One list in the annex."""

    sigla: str
    denominacao: str


def _centro(cell: Celula) -> float:
    return (cell.inicio + cell.fim) / 2


def linhas(cells: Iterable[Celula]) -> Iterator[list[Celula]]:
    """Yield the cells of a page row by row, each row from left to right."""
    row: list[Celula] = []
    for cell in sorted(cells, key=lambda cell: (cell.linha, cell.inicio)):
        if row and cell.linha - row[0].linha > MESMA_LINHA:
            yield sorted(row, key=lambda cell: cell.inicio)
            row = []
        row.append(cell)
    if row:
        yield sorted(row, key=lambda cell: cell.inicio)


def _figuras(cells: Iterable[Celula]) -> Iterator[Celula]:
    """Yield the cells of a row, with the figures set close together each in its own.

    The digits of a font are all as wide, so each figure of such a cell is
    where its share of the characters puts it.
    """
    for cell in cells:
        if not _FIGURAS.match(cell.texto):
            yield cell
            continue
        step = (cell.fim - cell.inicio) / len(cell.texto)
        for found in re.finditer(r"\S+", cell.texto):
            yield Celula(
                cell.linha,
                cell.inicio + step * found.start(),
                cell.inicio + step * found.end(),
                found.group(),
            )


def _formas(cells: Sequence[Celula]) -> str:
    return " | ".join(forma(cell.texto) for cell in cells[:8])


def _perto(centres: Mapping[str, float], cell: Celula, where: str) -> str:
    """Return the column a figure stands in, or fail: it is never guessed."""
    place = _centro(cell)
    ranked = sorted(centres, key=lambda name: abs(centres[name] - place))
    if not ranked or abs(centres[ranked[0]] - place) > CENTRADO:
        raise ParseError(f"{where}: a figure under no column: {forma(cell.texto)}")
    return ranked[0]


@dataclass(slots=True)
class _Pagina:
    """The columns of a table on one page: where the heading of each is centred."""

    seccao: str
    cabecalho: list[Celula] = field(default_factory=list[Celula])
    centros: dict[str, float] = field(default_factory=dict[str, float])
    freguesia: float = 0.0  # where the names of freguesias start
    ultima: _Impressa | None = None
    entradas: dict[str, list[_Entrada]] = field(default_factory=dict[str, list[_Entrada]])

    def fechar_cabecalho(self, where: str) -> None:
        """Take the columns from the rows printed above the first one with a code."""
        if self.seccao == ANEXO:
            self._do_anexo(where)
            return
        columns: dict[str, float] = {}
        halves = [c for c in self.cabecalho if c.texto in ("PCTP/", "MRPP")]
        for cell in self.cabecalho:
            letter = _LETRA.match(cell.texto)
            name = f"[{letter.group(1)}]" if letter is not None else cell.texto
            if name.upper() in _FORA_DAS_COLUNAS or cell in halves:
                continue
            if name in columns:
                raise ParseError(f"{where}: two columns headed {_titulo_de_coluna(name)}")
            columns[name] = _centro(cell)
        if len(halves) == 2:
            columns["PCTP/MRPP"] = _centro(halves[0])
        self.centros = columns
        if self.seccao == MANDATOS:
            self._dos_mandatos(where)
        expected = set(LISTAS) | (set(AFLUENCIA) if self.seccao == RESULTADOS else set())
        found = {name.partition("|")[0] for name in self.centros}
        if found != expected:
            unknown = [_titulo_de_coluna(name) for name in sorted(found ^ expected)]
            raise ParseError(f"{where}: columns missing or unknown: {', '.join(unknown)}")

    def _dos_mandatos(self, where: str) -> None:
        """Part each list in two columns: its percentage and its seats."""
        marks = {mark: [_centro(c) for c in self.cabecalho if c.texto == mark] for mark in "%M"}
        parted: dict[str, float] = {}
        for name, centre in self.centros.items():
            left = [x for x in marks["%"] if 0 < centre - x < 2 * CENTRADO]
            right = [x for x in marks["M"] if 0 < x - centre < 2 * CENTRADO]
            if len(left) != 1 or len(right) != 1:
                raise ParseError(f"{where}: no single '%' and 'M' under {_titulo_de_coluna(name)}")
            parted[f"{name}|%"], parted[f"{name}|M"] = left[0], right[0]
        self.centros = parted

    def _do_anexo(self, where: str) -> None:
        for cell in sorted(self.cabecalho, key=_centro):
            letter = _LETRA_DO_ANEXO.match(cell.texto)
            if letter is not None:
                self.centros[f"[{letter.group(1)}]"] = _centro(cell)
        if list(self.centros) != ["[A]", "[B]", "[C]"]:
            raise ParseError(f"{where}: an annex without its three columns")


def _titulo_de_coluna(name: str) -> str:
    """Return a heading as an error may quote it: whole only if it is one of the map."""
    return repr(name) if name in LISTAS or name in AFLUENCIA else forma(name)


LISTAS = (
    "B.E.",
    "CDS-PP",
    "MEP",
    "MMS",
    "MPT",
    "P.N.R.",
    "PCTP/MRPP",
    "PND",
    "PPD/PSD",
    "PPM",
    "PS",
    "PTP",
    "PCP-PEV",
    "[A]",
    "[B]",
    "[C]",
)
_FORA_DAS_COLUNAS = frozenset(
    ("CÓD", "CONC", "FREG", "ÓRG", "%", "M", "GCE") + ("ELEIÇÃO", "PARTIDOS", "COLIGAÇÕES")
)


@dataclass(slots=True)
class _Leitura:
    origem: str
    seccao: str | None = None
    distrito: str | None = None
    observacoes: bool = False
    pagina: _Pagina | None = None
    tabelas: dict[str, dict[Chave, _Impressa]] = field(
        default_factory=lambda: {RESULTADOS: {}, MANDATOS: {}, ANEXO: {}}
    )
    entradas: dict[Chave, dict[str, list[_Entrada]]] = field(
        default_factory=dict[Chave, dict[str, list[_Entrada]]]
    )
    notas: dict[str, str] = field(default_factory=dict[str, str])
    aberta: str | None = None  # the note being read


def _nomes(row: _Impressa, cells: Sequence[Celula], where: str, freguesia: float | None) -> None:
    """Take the names between the code and the organ of a row."""
    if row.orgao != "AF":
        row.concelho = " ".join(cell.texto for cell in cells)
        return
    if freguesia is None:
        raise ParseError(f"{where}: where the freguesias are is not known: {_formas(cells)}")
    # The spaces of a name are wide where the line is justified: a name may be several cells.
    row.concelho = " ".join(c.texto for c in cells if c.inicio < freguesia - 1.0)
    row.freguesia = " ".join(c.texto for c in cells if c.inicio >= freguesia - 1.0)


def _sem_marca(row: _Impressa) -> None:
    for name in ("concelho", "freguesia"):
        text: str = getattr(row, name)
        mark = _MARCA.search(text)
        if mark is not None:
            setattr(row, name, text[: mark.start()])
            row.marca = mark.group(1)


def _inicio_das_freguesias(rows: Sequence[Sequence[Celula]]) -> float | None:
    """Return where the names of the freguesias of a page start: the same place in every row."""
    starts: dict[float, int] = defaultdict(int)
    for cells in rows:
        place = _orgao(cells)
        if place is not None and cells[place].texto.startswith("AF"):
            for cell in cells[2:place]:
                starts[cell.inicio] += 1
    if not starts:
        return None
    most = max(starts.values())
    # A concelho printed in several cells may have one of them in every row as well.
    return max(start for start, count in starts.items() if count == most)


def _orgao(cells: Sequence[Celula]) -> int | None:
    """Return which cell of a row is its organ, if the row is one of a table."""
    if not _CODIGO.match(cells[0].texto):
        return None
    found = [index for index, cell in enumerate(cells) if _ORGAO.match(cell.texto)]
    return found[0] if found and found[0] >= 2 else None


def _no_anexo(page: _Pagina, cells: Sequence[Celula], where: str) -> None:
    """Take the siglas and the names of the lists of a row of the annex.

    A sigla is drawn across the middle of its heading, which the name of the
    list before it never reaches; a name starts to the right of it.
    """
    for cell in cells:
        letter = next(
            (
                name
                for name, centre in page.centros.items()
                if cell.inicio <= centre + 2.0 and cell.fim >= centre - 2.0
            ),
            None,
        )
        if letter is not None:
            page.entradas.setdefault(letter, []).append(_Entrada(cell.texto, ""))
            continue
        before = [name for name, centre in page.centros.items() if centre < cell.inicio]
        if not before:
            raise ParseError(f"{where}: text before the first column: {_formas(cells)}")
        # The map did not find the sigla of every group, and says so in its opening.
        listed = page.entradas.setdefault(before[-1], [])
        if not listed:
            listed.append(_Entrada("", ""))
        listed[-1].denominacao = _emendar(listed[-1].denominacao, cell.texto)


def _emendar(before: str, text: str) -> str:
    """Join two pieces of a text; a word divided where a line ends loses its hyphen."""
    return before[:-1] + text if _DIVIDIDA.search(before) else f"{before} {text}".strip()


def _continuar(page: _Pagina, cells: Sequence[Celula], where: str) -> None:
    """Take a line without a code: the rest of the row above it."""
    row = page.ultima
    if row is None or not 0 < cells[0].linha - row.linha <= PERTO:
        raise ParseError(f"{where}: a line that is of no row: {_formas(cells)}")
    row.linha = cells[0].linha
    if page.seccao == ANEXO:
        first = page.centros["[A]"] - 60
        _no_anexo(page, [c for c in cells if c.inicio > first], where)
        cells = [cell for cell in cells if cell.inicio <= first]
    for cell in cells:
        if any(char.isalpha() for char in cell.texto):
            name = "freguesia" if row.freguesia and cell.inicio > page.freguesia - 1 else "concelho"
            setattr(row, name, _emendar(getattr(row, name), cell.texto))
        else:
            row.colunas.setdefault(_perto(page.centros, cell, where), []).append(cell.texto)


def _abrir(leitura: _Leitura, page: _Pagina, cells: Sequence[Celula], place: int, n: int) -> None:
    """Take a row with a code."""
    if leitura.distrito is None:
        raise ParseError(f"{leitura.origem}: page {n}: a row before its district")
    organ = _ORGAO.match(cells[place].texto)
    if organ is None:
        raise ParseError(f"{leitura.origem}: page {n}: a row without an organ")
    where = f"{leitura.origem}: page {n}, {cells[0].texto} {organ.group(1)}"
    row = _Impressa(
        cells[0].texto.zfill(6), organ.group(1), leitura.distrito, where, "", "", linha=0.0
    )
    row.marca, row.linha = organ.group(2), cells[0].linha
    _nomes(row, cells[1:place], where, page.freguesia or None)
    rest = [cell for cell in _figuras(cells[place + 1 :]) if not _ORGAO.match(cell.texto)]
    if page.seccao == ANEXO:
        page.entradas = {}
        _no_anexo(page, rest, where)
    else:
        for cell in rest:
            text = cell.texto
            if text == _PLENARIO:
                row.colunas[_PLENARIO] = [text]
            else:
                row.colunas.setdefault(_perto(page.centros, cell, where), []).append(text)
    page.ultima = row


def _guardar(leitura: _Leitura, page: _Pagina) -> None:
    """Keep the row that ends, with the lines that went on with it."""
    row = page.ultima
    if row is None:
        return
    page.ultima = None
    _sem_marca(row)
    rows = leitura.tabelas[page.seccao]
    if row.chave in rows:
        raise ParseError(f"{row.where}: a row for the second time")
    rows[row.chave] = row
    if page.seccao == ANEXO:
        leitura.entradas[row.chave] = page.entradas


def _nota(leitura: _Leitura, text: str, where: str) -> None:
    """Take a line of the notes that end a table."""
    marked = re.match(r"^\((\d|P)\)\s*[—-]?\s*(.*)$", text)
    if marked is not None:
        leitura.aberta = f"{leitura.seccao} {leitura.distrito} ({marked.group(1)})"
        if leitura.aberta in leitura.notas:
            raise ParseError(f"{where}: note {leitura.aberta} for the second time")
        leitura.notas[leitura.aberta] = marked.group(2)
    elif leitura.aberta is not None:
        leitura.notas[leitura.aberta] += f" {text}"
        if len(leitura.notas[leitura.aberta]) > MAX_NOTA:
            raise ParseError(f"{where}: note {leitura.aberta} does not end")
    else:
        raise ParseError(f"{where}: a line among the notes that is of none: {forma(text)}")


def _titulo(leitura: _Leitura, text: str) -> bool:
    """Take the title of a section or of a district; say whether the line was one."""
    section, district = _SECCAO.match(text), _DISTRITO.match(text)
    if section is not None:
        leitura.seccao, leitura.distrito = section.group(1), None
        leitura.observacoes, leitura.aberta = False, None
    elif text == ANEXO:
        leitura.seccao, leitura.distrito = ANEXO, None
        leitura.observacoes, leitura.aberta = False, None
    elif district is not None:
        leitura.distrito = district.group(1)
    elif _OBSERVACOES.match(text):
        leitura.observacoes = True
    else:
        return False
    return True


def _linha_do_quadro(leitura: _Leitura, page: _Pagina, cells: Sequence[Celula], n: int) -> None:
    """Take a line of a table: of its heading, a row, or the rest of the row above."""
    where = f"{leitura.origem}: page {n}"
    place = _orgao(cells)
    if place is not None:
        if not page.centros:
            page.fechar_cabecalho(where)
        _guardar(leitura, page)
        _abrir(leitura, page, cells, place, n)
    elif not page.centros:
        page.cabecalho.extend(cells)
        if len(page.cabecalho) > MAX_CABECALHO:
            raise ParseError(f"{where}: a heading that does not end")
    else:
        _continuar(page, cells, where)


def _nova(seccao: str, rows: Sequence[Sequence[Celula]]) -> _Pagina:
    """Start the table that is at the top of ``rows``, up to the next section."""
    until = next((i for i, row in enumerate(rows) if _SECCAO.match(row[0].texto)), len(rows))
    return _Pagina(seccao, freguesia=_inicio_das_freguesias(rows[:until]) or 0.0)


def _fechar(leitura: _Leitura, page: _Pagina, n: int) -> None:
    """End a table; only the annex, whose last page is the journal's imprint, may have no row."""
    if not page.centros and page.seccao != ANEXO:
        raise ParseError(f"{leitura.origem}: page {n}: a table without a row")
    _guardar(leitura, page)


def _ler_pagina(leitura: _Leitura, cells: Sequence[Celula], n: int) -> None:
    rows = [row for row in linhas(cells) if not any(_JORNAL in c.texto for c in row)]
    page: _Pagina | None = None
    # The tables of two sections may share a page, each with its own columns.
    for index, row in enumerate(rows):
        text = " ".join(cell.texto for cell in row)
        if _titulo(leitura, text):
            if page is not None:
                _fechar(leitura, page, n)
            page = None
        elif leitura.seccao not in leitura.tabelas:
            continue
        elif leitura.observacoes:
            where = f"{leitura.origem}: page {n}"
            if _orgao(row) is not None:
                raise ParseError(f"{where}: a row of a table among its notes")
            _nota(leitura, text, where)
        else:
            page = page or _nova(leitura.seccao, rows[index:])
            _linha_do_quadro(leitura, page, row, n)
    if page is not None:
        _fechar(leitura, page, n)


def _numero(row: _Impressa, column: str) -> int:
    texts = row.colunas.get(column, [])
    if len(texts) != 1 or not _NUMERO.match(texts[0]):
        raise ParseError(f"{row.where}: no single number under {column!r}")
    return int(texts[0])


def _linha(row: _Impressa) -> LinhaDoMapa:
    """Turn a row of table I into figures."""
    line = LinhaDoMapa(row.chave, row.codigo, row.distrito, row.concelho, row.freguesia, row.where)
    line.marca = row.marca
    if _PLENARIO in row.colunas:
        line.plenario = True
        # The map prints no more than a zero under the voters of a plenary.
        if any(set(t) != {"0"} for name, t in row.colunas.items() if name != _PLENARIO):
            raise ParseError(f"{row.where}: figures where no list stood")
        return line
    line.afluencia = {name: _numero(row, name) for name in AFLUENCIA}
    for column in LISTAS:
        for text in row.colunas.get(column, []):
            if not _NUMERO.match(text):
                raise ParseError(f"{row.where}: votes that are no number: {forma(text)}")
            line.listas.append(Lista(column, int(text)))
    return line


@dataclass(frozen=True, slots=True)
class _Percentagem:
    valor: float
    margem: float


def _percentagem(text: str) -> _Percentagem:
    whole, _, decimals = text.rstrip("-").partition(",")
    return _Percentagem(float(f"{whole}.{decimals or 0}"), MARGENS[len(decimals)])


def _dos_mandatos(row: _Impressa) -> dict[str, list[tuple[_Percentagem | None, int | None]]]:
    """Return the percentages and the seats of each column of a row of table II."""
    found: dict[str, list[tuple[_Percentagem | None, int | None]]] = {}
    for column in LISTAS:
        shares, seats = row.colunas.get(f"{column}|%", []), row.colunas.get(f"{column}|M", [])
        for text in shares:
            if not _PERCENTAGEM.match(text):
                raise ParseError(f"{row.where}: not a percentage: {forma(text)}")
        for text in seats:
            if not _NUMERO.match(text):
                raise ParseError(f"{row.where}: seats that are no number: {forma(text)}")
        size = max(len(shares), len(seats))
        if len(shares) not in (0, size) or len(seats) not in (0, size):
            raise ParseError(f"{row.where}: percentages and seats that do not pair")
        found[column] = [
            (
                _percentagem(shares[i]) if shares else None,
                int(seats[i]) if seats else None,
            )
            for i in range(size)
        ]
    return found


def _confere(
    line: LinhaDoMapa, shares: Mapping[str, Sequence[tuple[_Percentagem | None, int | None]]]
) -> bool:
    """Say whether every percentage of a row is that of the votes in the same column."""
    if not line.validos:
        return False
    for column in LISTAS:
        votes = [lista.votos for lista in line.listas if lista.coluna == column]
        given = [share for share, _ in shares[column]]
        for index in range(max(len(votes), len(given))):
            share = (given[index] if index < len(given) else None) or _Percentagem(0.0, 0.011)
            value = votes[index] if index < len(votes) else 0
            if abs(100 * value / line.validos - share.valor) > share.margem:
                return False
    return True


def _juntar_mandatos(quadros: Quadros, rows: Mapping[Chave, _Impressa]) -> None:
    """Give each list its seats, from the row of table II of the same place."""
    left = dict(rows)
    pending: list[LinhaDoMapa] = []
    for line in quadros.linhas:
        row = left.pop(line.chave, None)
        if row is None:
            pending.append(line)
        else:
            _tomar(quadros, line, row)
    by_code: dict[tuple[str, str, str], list[Chave]] = defaultdict(list)
    for key, row in left.items():
        by_code[(key[0], key[1], row.codigo)].append(key)
    for line in pending:
        if line.plenario:
            continue
        keys = by_code.get((line.chave[0], line.orgao, line.codigo), [])
        if len(keys) == 1 and _confere(line, _dos_mandatos(left[keys[0]])):
            _tomar(quadros, line, left.pop(keys[0]))
            quadros.pelo_codigo += 1
        else:
            raise ParseError(f"{line.where}: a row of results without its row of seats")
    if left:
        first = next(iter(left.values()))
        raise ParseError(f"{first.where}: {len(left)} rows of seats that are of no row of results")


def _tomar(quadros: Quadros, line: LinhaDoMapa, row: _Impressa) -> None:
    given = _dos_mandatos(row)
    if line.plenario:
        line.marca_mandatos = row.marca
        if any(seats for pairs in given.values() for _, seats in pairs):
            raise ParseError(f"{row.where}: seats where no list stood")
        return
    if line.validos and not _confere(line, given):
        quadros.percentagens.append(line)
    line.marca_mandatos = row.marca
    for column, pairs in given.items():
        lists = [lista for lista in line.listas if lista.coluna == column]
        if 0 < len(pairs) < len(lists):
            raise ParseError(f"{row.where}: fewer seats than lists under {column!r}")
        for lista, (_, seats) in zip(lists, pairs, strict=False):
            lista.mandatos = seats
        if any(seats for _, seats in pairs[len(lists) :]):
            raise ParseError(f"{row.where}: seats in {column!r} for a list without votes")


def _nomear(quadros: Quadros, entries: Mapping[Chave, Mapping[str, Sequence[_Entrada]]]) -> None:
    """Give each list its sigla: that of its column, or that of the annex.

    A few rows have one list in the columns of the annex and the annex names one
    list for them in another column: they can only be the same.
    """
    unknown = set(entries) - {line.chave for line in quadros.linhas}
    if unknown:
        raise ParseError(f"{len(unknown)} rows of the annex that are of no row of results")
    for line in quadros.linhas:
        for lista in line.listas:
            if not lista.coluna.startswith("["):
                lista.sigla = lista.coluna
        named = entries.get(line.chave, {})
        free = [lista for lista in line.listas if lista.sigla is None]
        listed = [(column, entry) for column, found in named.items() for entry in found]
        if len(listed) > len(free):
            raise ParseError(
                f"{line.where}: the annex names {len(listed)} lists and the row has votes for "
                f"{len(free)}"
            )
        if len(free) == len(listed) == 1 and free[0].coluna != listed[0][0]:
            quadros.trocadas += 1
            _dar_nome(free[0], listed[0][1])
            continue
        for column in dict.fromkeys(lista.coluna for lista in free):
            lists = [lista for lista in free if lista.coluna == column]
            if len(named.get(column, ())) == len(lists):
                for lista, entry in zip(lists, named[column], strict=True):
                    _dar_nome(lista, entry)


def _trocar(quadros: Quadros, trocas: Mapping[Chave, tuple[str, str]]) -> None:
    """Swap the columns that a versioned correction says the map swapped."""
    rows = {line.chave: line for line in quadros.linhas}
    for key, (column, other) in trocas.items():
        line = rows.get(key)
        columns = {lista.coluna for lista in line.listas} if line is not None else set[str]()
        if line is None or column not in columns or other not in LISTAS or column == other:
            raise ParseError(f"a correction of columns for a row without that column: {key}")
        for lista in line.listas:
            lista.coluna = {column: other, other: column}.get(lista.coluna, lista.coluna)
        line.trocada = True
        # Where one column is empty the annex contradicts the row; where neither is, the
        # elected have to.
        line.pelos_eleitos = other in columns


def _conferir_troca(line: LinhaDoMapa, elected: Mapping[str, int]) -> None:
    """Fail on a correction of columns that the elected of the row do not bear out."""
    if line.pelos_eleitos and not elected:
        raise ParseError(f"{line.where}: columns swapped, and no elected to say so")
    seats = {chave_sigla(x.sigla): x.mandatos for x in line.listas if x.sigla and x.mandatos}
    if line.trocada and elected and seats != {chave_sigla(k): n for k, n in elected.items()}:
        raise ParseError(f"{line.where}: columns swapped, and the seats are not those elected")


def _dar_nome(lista: Lista, entry: _Entrada) -> None:
    lista.sigla, lista.denominacao = entry.sigla or None, entry.denominacao or None


def _pelos_eleitos(quadros: Quadros, line: LinhaDoMapa, elected: Mapping[str, int]) -> None:
    """Name what the annex does not, from the siglas over the elected of the same organ.

    Only where one list with seats has no sigla, one sigla of the elected is of no
    list of the row, and it has as many elected as the list has seats.
    """
    known = {chave_sigla(lista.sigla) for lista in line.listas if lista.sigla is not None}
    left = [sigla for sigla in elected if chave_sigla(sigla) not in known]
    free = [lista for lista in line.listas if lista.sigla is None and lista.mandatos]
    if len(left) == len(free) == 1 and elected[left[0]] == free[0].mandatos:
        free[0].sigla = left[0]
        quadros.pelos_eleitos += 1
    for lista in line.listas:
        if lista.sigla is None and lista.denominacao is not None:
            lista.sigla = lista.denominacao
            quadros.sem_sigla += 1
    siglas = [chave_sigla(lista.sigla) for lista in line.listas if lista.sigla is not None]
    if len(siglas) != len(line.listas):
        raise ParseError(f"{line.where}: votes in a column that nothing in the map names")
    if len(set(siglas)) != len(siglas):
        raise ParseError(f"{line.where}: a sigla twice in a row")


def _lugares(parsed: Parsed, quadros: Quadros) -> Iterator[tuple[LinhaDoMapa, Lugar]]:
    """Yield each row with the place of its heading in the section of the elected.

    The names tie them; where the two write one in different ways, the code printed
    with both does, within the organ and the concelho, or where neither knows the
    name the other gives the concelho. A row the elected have no heading for gives a
    place of its own.
    """
    places = {_chave_do_lugar(place): place for place in parsed.lugares}
    concelhos = {(key[0], key[2]): place.codigo.partition("-")[0] for key, place in places.items()}
    headed = set(concelhos)
    ultimo = max((int(code) for code in concelhos.values()), default=0)
    pending: list[LinhaDoMapa] = []
    for line in quadros.linhas:
        place = places.pop(line.chave, None)
        if place is None:
            pending.append(line)
        else:
            yield line, place
    in_rows = {(line.chave[0], line.chave[2]) for line in quadros.linhas}
    by_code: dict[tuple[str, str, str], list[Chave]] = defaultdict(list)
    for key, place in places.items():
        by_code[(key[0], key[1], place.impresso or "")].append(key)
    count = Counter((*line.chave[:2], line.codigo) for line in pending)
    for line in pending:
        wanted = (*line.chave[:2], line.codigo)
        keys = by_code.get(wanted, [])
        if len(keys) == 1 and count[wanted] == 1:
            here, there = (line.chave[0], line.chave[2]), (keys[0][0], keys[0][2])
            if here == there or (here not in headed and there not in in_rows):
                yield line, places.pop(keys[0])
                continue
        here = (line.chave[0], line.chave[2])
        if here not in concelhos:
            ultimo += 1
            concelhos[here] = f"{ultimo:03d}"
        concelho = concelhos[here]
        parish = line.orgao == "AF"
        place = Lugar(
            line.orgao,
            "freguesia" if parish else "concelho",
            f"{concelho}-{line.codigo}" if parish else concelho,
            line.freguesia if parish else line.concelho,
            line.concelho if parish else None,
            line.distrito,
            line.where,
            line.codigo,
        )
        parsed.lugares.append(place)
        yield line, place
    if places:
        first = next(iter(places.values()))
        raise ParseError(f"{first.fonte_local}: {len(places)} headings of elected without results")


def _chave_do_lugar(place: Lugar) -> Chave:
    concelho, freguesia = (place.pai, place.nome) if place.pai else (place.nome, "")
    return normalizar(place.acima), place.orgao, normalizar(concelho), normalizar(freguesia)


def juntar(parsed: Parsed, quadros: Quadros, ato_id: str) -> None:
    """Add the results to the elected of the same map, each under the place of its heading."""
    elected: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for person in parsed.eleitos:
        elected[(person.orgao, person.codigo)][person.sigla or ""] += 1
    for line, place in _lugares(parsed, quadros):
        here = elected.get((line.orgao, place.codigo), {})
        before = quadros.pelos_eleitos
        _pelos_eleitos(quadros, line, here)
        if quadros.pelos_eleitos > before:
            quadros.nomeados.add((line.orgao, place.codigo))
        _conferir_troca(line, here)
        marks = [
            f"nota {section} {line.distrito} ({mark})"
            for section, mark in (
                (RESULTADOS, "P" if line.plenario else line.marca),
                (MANDATOS, line.marca_mandatos),
            )
            if mark is not None
        ]
        if line.trocada:
            marks.append(NOTA_TROCA)
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=line.orgao,
                codigo=place.codigo,
                nivel=place.nivel,
                nome=line.freguesia or line.concelho,
                nome_pai=line.concelho if line.freguesia else None,
                inscritos=line.afluencia.get("INSC"),
                votantes=line.afluencia.get("VOT"),
                brancos=line.afluencia.get("BR"),
                nulos=line.afluencia.get("NUL"),
                mandatos=None,  # the map prints the seats of each list, never a total
                mensagem="; ".join(marks) or None,
                fonte_local=line.where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id=ato_id,
                orgao=line.orgao,
                codigo=place.codigo,
                nivel=place.nivel,
                sigla=lista.sigla or "",
                denominacao=lista.denominacao,
                votos=lista.votos,
                mandatos=lista.mandatos,
                fonte_local=line.where,
            )
            for lista in line.listas
        )
    swapped = sum(line.trocada for line in quadros.linhas)
    if swapped:
        parsed.notas[NOTA_TROCA] = (
            "O mapa imprime os votos de uma lista desta linha na coluna de outra, o que o seu "
            "próprio anexo ou a sua relação dos eleitos desmentem. Uma correção versionada diz de "
            f"que lista são; os números são os impressos ({swapped} linhas neste ato)."
        )
    missing = {m for row in parsed.resultados for m in (row.mensagem or "").split("; ") if m}
    parsed.notas.update({f"nota {key}": text for key, text in quadros.notas.items()})
    if not missing <= set(parsed.notas):
        raise ParseError(f"marks that no note explains: {sorted(missing - set(parsed.notas))}")
    parsed.notas["nota resultados"] = _nota_dos_resultados(quadros)


def _nota_dos_resultados(quadros: Quadros) -> str:
    wrong = sum(not line.soma_certa() for line in quadros.linhas)
    places = "; ".join(
        f"{line.orgao} {' / '.join(filter(None, (line.concelho, line.freguesia)))}"
        for line in quadros.percentagens
    )
    return (
        f"Os quadros I e II do mapa dão {len(quadros.linhas)} linhas, "
        f"{sum(line.plenario for line in quadros.linhas)} delas de plenários de eleitores, sem "
        f"votação. Em {wrong} linhas os votos, os brancos e os nulos não somam os votantes; o "
        "mapa avisa que corrigiu pela soma alguns totais de votantes da ata. As percentagens "
        f"do mapa só servem para conferir a leitura e em {len(quadros.percentagens)} linhas "
        f"não são as dos votos impressos ({places}). {quadros.trocadas} listas estão noutra "
        f"coluna no anexo, {quadros.pelos_eleitos} só têm sigla na relação dos eleitos e "
        f"{quadros.sem_sigla} só têm denominação. As siglas em minúsculas são iniciais que a "
        "CNE atribuiu a grupos de cidadãos de que não recolheu a sigla."
    )


def ler_quadros(
    paginas: Sequence[Sequence[Celula]],
    origem: str,
    trocas: Mapping[Chave, tuple[str, str]] | None = None,
    orgaos: Sequence[str] = ORGAOS_LOCAIS,
) -> Quadros:
    """Read the tables of results of the map from the cells of its pages.

    ``orgaos`` are the organs the tables must have, no more and no fewer.
    """
    leitura = _Leitura(origem)
    for number, page in enumerate(paginas, start=1):
        _ler_pagina(leitura, page, number)
    quadros = Quadros(notas=leitura.notas)
    quadros.linhas = [_linha(row) for row in leitura.tabelas[RESULTADOS].values()]
    if not quadros.linhas or {line.orgao for line in quadros.linhas} != set(orgaos):
        raise ParseError(f"{origem}: not the results of {', '.join(orgaos)} in the map")
    _juntar_mandatos(quadros, leitura.tabelas[MANDATOS])
    _trocar(quadros, trocas or {})
    _nomear(quadros, leitura.entradas)
    return quadros
