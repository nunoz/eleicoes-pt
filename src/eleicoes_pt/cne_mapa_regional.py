"""Parser for the official maps of the regional elections (CNE, 1996 to 2020).

Each map is a few pages of the Diário da República that the CNE keeps as a PDF
with text. A file may hold pages of other acts, and the maps of both regions of
1996 share pages, so a table is read only under a title that names the region
of the organ; the date in that title is checked.

The table has one constituency on each row (an island in the Açores, a concelho
in Madeira), a row of totals and, since 2008, the constituency of compensation
of the Açores. It is printed sideways, in one or two halves; each half has a
line that names its lists and a line that says what every column is ("N.º",
"%", "md"), and that line is the layout the rows are read against. The map of
2020 is turned the other way: one column for each constituency and three rows
for each list.

The text of these files is not clean, and three repairs are made, each of them
checked against the seats the map prints:

* a count the text gives in two cells ("23" and "141") is joined when the row
  does not fit its columns otherwise;
* the maps of 2000 and 2004 leave the seats of a list without seats blank, and
  the row is read with those cells missing; zero is what the row then says;
* in 2020 the seats of a list come as one run of digits and dashes, which is
  cut in the only way that gives one figure to each constituency and makes them
  add up to the total at its end.

Every row must have one reading for which the seats of the lists add up to the
total of seats it prints; a row with none, or with more than one, fails.

The constituency of compensation has seats and no votes of its own: the figures
printed on its row are totals of the region or quotients, and are not read.
Percentages are passed over. The names of the elected, which the maps also
give, are read by ``cne_eleitos_regionais``.
"""

from __future__ import annotations

import io
import logging
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date

from pypdf import PdfReader, PdfWriter
from pypdf.errors import DependencyError, PyPdfError

from eleicoes_pt.cne_eleitos_regionais import COMPENSACAO, ler_mapa, notas_dos_eleitos
from eleicoes_pt.cne_mapa_al import normalizar
from eleicoes_pt.model import Eleito, Parsed, ParseError, Resultado, ResultadoOpcao, curto
from eleicoes_pt.sgmai_al import MESES

ORGAOS = {"ALRAA": "Açores", "ALRAM": "Madeira"}
NIVEIS = {"ALRAA": "ilha", "ALRAM": "concelho"}
CODIGO_TOTAL, CODIGO_COMPENSACAO = "TOTAL", "COMPENSACAO"
MAX_PAGINAS = 8
MAX_TEXTO = 400_000  # characters; the largest map has some 60 000
MAX_LISTAS = 30
MAX_CIRCULOS = 30  # rows or columns of constituencies; the fullest map has eleven
MAX_METADES = 6  # the widest table is printed in three halves
MAX_LINHA = 4_000  # characters in one line of a page; the longest has some 600
MAX_DENOMINACAO = 200  # characters in the name the legend gives a list
MAX_PASSOS = 50_000  # steps to read one row; the hardest row of a map takes under a thousand
NOTA_COMPENSACAO = (
    "O círculo regional de compensação tem mandatos e não tem votos próprios: os números que o "
    "mapa imprime na sua linha são totais da região ou quocientes, e não são lidos."
)
NOTA_EM_BRANCO = (
    "O mapa deixa em branco os mandatos das listas que não os tiveram; lê-se zero, e a soma "
    "dos mandatos de cada círculo é conferida com o total que o mapa imprime."
)
NOTA_SO_ELEITAS = (
    "O mapa só imprime a linha de mandatos das listas que elegeram deputados; às restantes "
    "lê-se zero."
)

_TITULO = re.compile(
    r"AssembleiaLegislativa(?:Regional|daRegiãoAutónoma)d(?:os|a)(Açores|Madeira)"
    r"(?:rea-?lizadas?em|de)(\d{1,2})de([A-Za-zç]+?)de(\d{4})"
)
_COLUNA = re.compile(r"n\.[oº]|%vve|%v|%|md", re.IGNORECASE)
_INTEIRO = re.compile(r"\d{1,3}(?: \d{3}){0,3}|\d{1,12}")
_GRUPO = re.compile(r"\d{3}")
_MANDATOS = re.compile(r"\d{1,3}")
_DECIMAL = re.compile(r"[\d ]*\d,\d[\d ]*")
_SEM_VIRGULA = re.compile(r"\d{2} \d{2}")  # a percentage whose comma the text lost
_SEM_SEPARADOR = re.compile(r"\d{3,5}")  # the same, in a column that can only be a percentage
_NC = re.compile(r"n\.\s*c\.")
_TRACO = re.compile(r"[-–—]")
_PONTOS = re.compile(r"(?:\.\s*){2,}")
_CELULA = re.compile(r"\s{2,}")
_SO_PALAVRAS = re.compile(r"[A-Za-zÀ-ÿ]+(?: [A-Za-zÀ-ÿ]+){0,4}")  # the start of a long name
_ANTES = 8  # pieces of text looked at before a header line for the line of the lists
_CELULAS_DE_UMA_LINHA = 3  # the fewest cells a row of the table has
_FIGURAS_DE_UMA_LINHA = 6  # figures that make a line a row of the table, not a sentence
_SIGLA = re.compile(r"[A-Z][A-Z./\-– ]*[A-Z.]|[A-Z]")
_CABECALHO = re.compile(
    r"inscritos|incritos|votantes|votos|brancos|nulos|validamente|expressos|eleitores|"
    r"c[ií]rculos|total|mandatos|\(v\)|\(vve\)|^de$|^md$",
    re.IGNORECASE,
)
_FIM = re.compile(r"Comissão\s*Nacional\s*de\s*Eleições\s*,")
_NUMERO = re.compile(r"^(?P<rotulo>.+?)\s*(?:\.\s+){2,}Número\s+(?P<resto>.+)$")
_MD = re.compile(r"^M ?D(?P<resto>[\d\s–—-]+)$")

# What the head of a first half holds, by the columns its header line names.
_CABECAS: dict[tuple[str, ...], tuple[str, ...]] = {
    ("N", "N", "P", "N", "P", "N", "P"): ("inscritos", "votantes", "", "brancos", "", "nulos", ""),
    # The maps of 1996 put no "n.º" over the column of electors.
    ("N", "P", "N", "P", "N", "P"): ("inscritos", "votantes", "", "brancos", "", "nulos", ""),
    ("N", "N", "P", "N", "P", "N", "P", "N"): (
        "inscritos",
        "votantes",
        "",
        "brancos",
        "",
        "nulos",
        "",
        "vve",
    ),
    ("N", "N", "P", "N", "N", "P", "N", "P"): (
        "inscritos",
        "votantes",
        "",
        "vve",
        "brancos",
        "",
        "nulos",
        "",
    ),
}

# The library reports fonts it cannot fully describe; the text is read all the same.
logging.getLogger("pypdf").setLevel(logging.ERROR)

# What the library raises on a file it cannot read, besides its own errors.
ILEGIVEL = (
    PyPdfError,
    DependencyError,
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    AttributeError,
    NotImplementedError,
    RecursionError,
    OverflowError,
    OSError,
)


@dataclass(frozen=True, slots=True)
class Pagina:
    """The text of one page: as it runs, and line by line as it is laid out."""

    corrido: str
    linhas: tuple[str, ...]
    fragmentos: tuple[str, ...] = ()  # the pieces of text, in the order the file draws them


def paginas(conteudo: bytes, origem: str) -> list[Pagina]:
    """Return the text of every page, with the page turned the way it is read."""
    found: list[Pagina] = []
    size = 0
    try:
        reader = PdfReader(io.BytesIO(conteudo))
        if not 0 < len(reader.pages) <= MAX_PAGINAS:
            raise ParseError(f"{origem}: {len(reader.pages)} pages")
        # A page is turned in a copy of the file: the library edits only pages it writes.
        for page in PdfWriter(clone_from=reader).pages:
            pieces: list[str] = []

            def keep(text: str, *_: object, into: list[str] = pieces) -> None:
                if text.strip():
                    into.append(" ".join(text.split()))

            corrido = page.extract_text(visitor_text=keep) or ""
            # The tables are printed sideways; text left across the turned page
            # is the header of the journal, which the layout leaves out.
            page.transfer_rotation_to_content()
            layout = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
            size += len(corrido) + len(layout)
            if size > MAX_TEXTO:
                raise ParseError(f"{origem}: {size} characters of text, more than a map has")
            found.append(Pagina(corrido, tuple(layout.splitlines()), tuple(pieces)))
    except ILEGIVEL as error:
        if isinstance(error, ParseError):
            raise
        raise ParseError(f"{origem}: not a PDF this reader takes") from error
    return found


def _junto(text: str) -> str:
    return "".join(text.split())


def _titulos(text: str, origem: str) -> Iterator[tuple[str, date]]:
    """Yield the region and the date of every title in a text without spaces."""
    for match in _TITULO.finditer(text):
        month = MESES.get(match.group(3).lower())
        if month is None:
            raise ParseError(f"{origem}: unknown month {curto(match.group(3))}")
        try:
            yield match.group(1), date(int(match.group(4)), month, int(match.group(2)))
        except ValueError as error:
            raise ParseError(f"{origem}: the map names a day that does not exist") from error


def _linhas_da_regiao(
    pages: Sequence[Pagina], regiao: str, data_ato: date, origem: str
) -> list[tuple[int, str]]:
    """Return the laid-out lines under a title of the region of the organ, with their page."""
    stated = {found for page in pages for found in _titulos(_junto(page.corrido), origem)}
    of_region = {day for region, day in stated if region == regiao}
    if not of_region:
        raise ParseError(f"{origem}: no map of the elections of {regiao} in the file")
    if of_region != {data_ato}:
        other = ", ".join(sorted(day.isoformat() for day in of_region))
        raise ParseError(f"{origem}: the map is of {other}, not {data_ato.isoformat()}")
    lines = [(number, line) for number, page in enumerate(pages) for line in page.linhas]
    # Without a title of its own in the laid-out text, a table belongs to the
    # only region the file is about; a file about both must title its tables.
    current: str | None = regiao if {region for region, _ in stated} == {regiao} else None
    kept: list[tuple[int, str]] = []
    for position, (number, line) in enumerate(lines):
        window = _junto(" ".join(text for _, text in lines[position : position + 2]))
        titles = list(_titulos(window, origem))
        if titles:
            current = titles[0][0]
        if current == regiao:
            kept.append((number, line))
    return kept


def _classe(cell: str) -> str:
    """Say what a cell is: a count, a number with decimals, a dash, "n.c.", or text."""
    if cell == "–":
        return "-"
    if cell == "n.c.":
        return "nc"
    if _INTEIRO.fullmatch(cell):
        return "N"
    if _DECIMAL.fullmatch(cell) or _SEM_VIRGULA.fullmatch(cell):
        return "D"
    return ""


@dataclass(frozen=True, slots=True)
class _Linha:
    nome: str
    celulas: tuple[str, ...]


def _linha(line: str, where: str) -> _Linha | None:
    """Return a row of the table: a name and cells that are all figures, or None.

    A line with a name and figures, and something else among them, is a row
    this reader does not understand, and fails.
    """
    text = line.replace("(", " ").replace(")", " ")
    text = _TRACO.sub("  –  ", _NC.sub("  n.c.  ", text))
    chunks = [chunk for chunk in _CELULA.split(_PONTOS.sub("  ", text).strip()) if chunk]
    first = next((i for i, chunk in enumerate(chunks) if _classe(chunk)), len(chunks))
    name = " ".join(" ".join(chunks[:first]).replace(".", " ").split())
    cells = tuple(chunks[first:])
    if not name or not name[0].isalpha():
        return None
    figures = sum(1 for cell in cells if _classe(cell))
    if any(c.isdigit() for c in name) or figures != len(cells):
        # Digits in the name are a figure this reader does not take, such as a count too long.
        if figures >= _FIGURAS_DE_UMA_LINHA:
            raise ParseError(f"{where}: a row of figures with text among them: {curto(name)}")
        return None
    return _Linha(name, cells) if figures >= _CELULAS_DE_UMA_LINHA else None


def _colunas(line: str) -> list[str] | None:
    """Return what the columns under a header line are, if the line is one."""
    text = _junto(line)
    kinds: list[str] = []
    position = 0
    while position < len(text):
        match = _COLUNA.match(text, position)
        if match is None:
            return None
        name = match.group(0).lower()
        kinds.append("N" if name.startswith("n") else "M" if name == "md" else "P")
        position = match.end()
    # A header line names at least one list: a count, a percentage and the seats.
    return kinds if {"N", "P", "M"} <= set(kinds) else None


@dataclass(frozen=True, slots=True)
class _Forma:
    """The columns of one half of the table."""

    cabeca: tuple[str, ...]  # what each column before the lists holds; "" is a percentage
    listas: int
    percentagens: int  # percentages printed for each list
    total: bool  # whether the half ends with the total of seats


def _forma(kinds: Sequence[str], total: bool, where: str) -> _Forma:
    """Read the columns a header line names as a head and a number of equal lists."""
    kinds = list(kinds)
    # The label of the column of the total of seats may run into the line.
    if kinds[:2] == ["M", "N"]:
        kinds = kinds[1:]
    blocks: list[int] = []
    while kinds and kinds[-1] == "M":
        kinds.pop()
        percentages = 0
        while kinds and kinds[-1] == "P":
            kinds.pop()
            percentages += 1
        if not percentages or not kinds or kinds.pop() != "N":
            raise ParseError(f"{where}: unexpected columns for a list")
        blocks.append(percentages)
    head = tuple(kinds)
    if not blocks or len(set(blocks)) != 1 or len(blocks) > MAX_LISTAS:
        raise ParseError(f"{where}: the lists do not all have the same columns")
    if head and head not in _CABECAS:
        raise ParseError(f"{where}: unexpected columns before the lists: {'-'.join(head)}")
    return _Forma(_CABECAS[head] if head else (), len(blocks), blocks[0], total)


def _siglas_soltas(piece: str) -> list[str]:
    """Return the lists a piece of text names, if it is the line of the lists of a table."""
    tokens: list[str] = []
    for token in re.sub(r"\bV (?=ot)", "V", piece).split():
        joins = tokens and (
            token[0] in "-–" or (len(token) <= 2 and token.endswith(".") and tokens[-1][-1] == ".")
        )
        if joins:
            tokens[-1] += token
        else:
            tokens.append(token)
    kept = [token for token in tokens if not _CABECALHO.search(token)]
    if not all(_SIGLA.fullmatch(token) for token in kept):
        return []
    return [token.replace("–", "-") for token in kept]


def _listas_desenhadas(page: Pagina) -> list[list[str]]:
    """Return the lists of each half of a table on a page, in the order the file draws them.

    The laid-out text may break the line that names the lists and put its
    pieces out of order; the file draws that line whole, just before the line
    that says what the columns are.
    """
    found: list[list[str]] = []
    pieces = page.fragmentos
    for position, piece in enumerate(pieces):
        if not _colunas(piece):
            continue
        siglas: list[str] = []
        for before in reversed(pieces[max(0, position - _ANTES) : position]):
            if _colunas(before):
                break
            siglas = _siglas_soltas(before)
            if siglas:
                break
        found.append(siglas)
    return found


Lista = tuple[int | None, int] | None  # votes and seats; None for a list that did not stand


@dataclass(frozen=True, slots=True)
class _Leitura:
    """One way to read a row against its columns."""

    juncoes: int
    em_branco: bool
    cabeca: tuple[tuple[str, int], ...]
    listas: tuple[Lista, ...]
    total: int | None


_GRUPOS_A_JUNTAR = 3  # a count of twelve digits has four groups


@dataclass(slots=True)
class _Passos:
    """The steps taken to read one row: a row no map has would take too many."""

    where: str
    dados: int = 0

    def dar(self) -> None:
        self.dados += 1
        if self.dados > MAX_PASSOS:
            raise ParseError(f"{self.where}: too many ways to read the row")


def _contagem(cells: Sequence[str], at: int) -> Iterator[tuple[int, int, int]]:
    """Yield (value, next cell, joins) for a count that starts at a cell."""
    if at >= len(cells) or _classe(cells[at]) != "N":
        return
    text = cells[at]
    if text.startswith("0") and text != "0":
        return  # the later groups of a count, never its start
    yield int(text.replace(" ", "")), at + 1, 0
    # A count the text gives in pieces: its later groups have three digits each.
    if not re.fullmatch(r"\d{1,3}(?: \d{3})*", text):
        return
    joined, end = text, at + 1
    while end < len(cells) and end - at <= _GRUPOS_A_JUNTAR and _GRUPO.fullmatch(cells[end]):
        joined += cells[end]
        end += 1
        yield int(joined.replace(" ", "")), end, end - at - 1


def _nao_concorreu(cells: Sequence[str], at: int, percentagens: int) -> Iterator[int]:
    """Yield where the cells of a list that did not stand may end."""
    if _classe(cells[at]) == "nc":
        # "n.c." alone, or followed by dashes or noughts where its figures would be.
        end = at + 1
        yield end
        for _ in range(percentagens + 1):
            if end >= len(cells) or _classe(cells[end]) not in ("-", "D"):
                return
            end += 1
            yield end
        return
    end = at + 1 + percentagens + 1
    if end <= len(cells) and all(_classe(cell) == "-" for cell in cells[at:end]):
        yield end


def _mandatos_de(cells: Sequence[str], at: int) -> Iterator[tuple[int, int, bool]]:
    """Yield (seats, next cell, left blank) for the seats of a list, which may be missing."""
    yield 0, at, True
    if at < len(cells):
        if _classe(cells[at]) == "-":
            yield 0, at + 1, False
        elif _MANDATOS.fullmatch(cells[at]):
            yield int(cells[at]), at + 1, False


def _lista(
    cells: Sequence[str], at: int, percentagens: int
) -> Iterator[tuple[Lista, int, int, bool]]:
    """Yield (list, next cell, joins, seats left blank) for a list that starts at a cell."""
    if at >= len(cells):
        return
    if _classe(cells[at]) in ("nc", "-"):
        for end in _nao_concorreu(cells, at, percentagens):
            yield None, end, 0, False
        return
    for votes, after, joins in _contagem(cells, at):
        end = after + percentagens
        if end > len(cells) or any(_classe(cell) not in ("D", "-") for cell in cells[after:end]):
            continue
        for seats, following, blank in _mandatos_de(cells, end):
            yield (votes, seats), following, joins, blank


def _percentagem(cell: str) -> bool:
    """Say whether a cell may be a percentage; one whose comma the text lost is figures alone."""
    return _classe(cell) in ("D", "-") or _SEM_SEPARADOR.fullmatch(cell) is not None


Cabeca = tuple[tuple[str, int], ...]


def _cabecas(
    cells: Sequence[str], forma: _Forma, passos: _Passos
) -> Iterator[tuple[int, Cabeca, int]]:
    """Yield (next cell, figures, joins) for every way the cells before the lists fit."""

    def step(at: int, column: int, done: Cabeca, joins: int) -> Iterator[tuple[int, Cabeca, int]]:
        passos.dar()
        if column == len(forma.cabeca):
            yield at, done, joins
            return
        role = forma.cabeca[column]
        if role:
            for value, after, more in _contagem(cells, at):
                yield from step(after, column + 1, (*done, (role, value)), joins + more)
        elif at < len(cells) and _percentagem(cells[at]):
            # A percentage is not kept.
            yield from step(at + 1, column + 1, done, joins)

    yield from step(0, 0, (), 0)


def _listas_de(
    cells: Sequence[str], at: int, forma: _Forma, passos: _Passos
) -> Iterator[tuple[int, tuple[Lista, ...], int, bool]]:
    """Yield (next cell, lists, joins, seats left blank) for every way the lists of a row fit."""

    def step(
        at: int, done: tuple[Lista, ...], joins: int, blank: bool
    ) -> Iterator[tuple[int, tuple[Lista, ...], int, bool]]:
        passos.dar()
        if len(done) == forma.listas:
            yield at, done, joins, blank
            return
        for lista, after, more, empty in _lista(cells, at, forma.percentagens):
            yield from step(after, (*done, lista), joins + more, blank or empty)

    yield from step(at, (), 0, False)


def _fim(cells: Sequence[str], at: int, total: bool) -> tuple[bool, int | None]:
    """Say whether a row ends at a cell, and give the total of seats it ends with."""
    if not total:
        return at == len(cells), None
    if at == len(cells) - 1 and _MANDATOS.fullmatch(cells[at]):
        return True, int(cells[at])
    return False, None


def _leituras(cells: Sequence[str], forma: _Forma, passos: _Passos) -> list[_Leitura]:
    """Return every way the cells of a row fit the columns of its half."""
    found: list[_Leitura] = []
    for at, head, joins in _cabecas(cells, forma, passos):
        for end, listas, more, blank in _listas_de(cells, at, forma, passos):
            ended, total = _fim(cells, end, forma.total)
            if ended:
                found.append(_Leitura(joins + more, blank, head, listas, total))
    return found


def _lista_sem_votos(
    cells: Sequence[str], at: int, percentagens: int, where: str
) -> tuple[Lista, int]:
    """Read a list on the row of compensation: a quotient or "n.c.", dashes and its seats."""
    start = at
    if at < len(cells) and _classe(cells[at]) == "nc":
        at += 1
    else:
        # The seats of the list before are a count too: they were taken already.
        while at < len(cells) and _classe(cells[at]) in ("N", "D"):
            at += 1
    dashes = cells[at : at + percentagens]
    seats = cells[at + percentagens : at + percentagens + 1]
    if at == start or len(dashes) != percentagens or any(c != "–" for c in dashes):
        raise ParseError(f"{where}: unexpected cells for a list")
    if not seats or not (seats[0] == "–" or _MANDATOS.fullmatch(seats[0])):
        raise ParseError(f"{where}: no seats for a list")
    stood = _classe(cells[start]) != "nc"
    if not stood and seats[0] != "–":
        raise ParseError(f"{where}: seats for a list that did not stand")
    won = 0 if seats[0] == "–" else int(seats[0])
    return ((None, won) if stood else None), at + percentagens + 1


def _so_mandatos(cells: Sequence[str], forma: _Forma, where: str) -> _Leitura:
    """Read the row of the constituency of compensation that prints dashes for its counts.

    After the dashes each list has a quotient of votes (or "n.c."), a dash for
    each percentage and its seats.
    """
    at = 0
    while at < len(cells) and _classe(cells[at]) == "-":
        at += 1
    if forma.cabeca and not at:
        raise ParseError(f"{where}: expected dashes before the lists")
    found: list[Lista] = []
    for _ in range(forma.listas):
        lista, at = _lista_sem_votos(cells, at, forma.percentagens, where)
        found.append(lista)
    ended, total = _fim(cells, at, forma.total)
    if not ended:
        raise ParseError(f"{where}: the row does not end with its lists and total of seats")
    return _Leitura(0, False, (), tuple(found), total)


@dataclass(slots=True)
class _Metade:
    """One half of the table: its columns, its lists and its rows, in order."""

    forma: _Forma
    siglas: list[str]
    linhas: list[_Linha] = field(default_factory=list[_Linha])


def _tipo(nome: str) -> str:
    key = normalizar(nome)
    if key.startswith("TOTA"):
        return "total"
    return "compensacao" if "COMPENSA" in key else "circulo"


def _linhas_da_metade(lines: Sequence[str], origem: str) -> tuple[list[_Linha], int]:
    """Return the rows of a half, down to its totals, and how many lines they take."""
    rows: list[_Linha] = []
    above = ""
    for offset, line in enumerate(lines):
        row = _linha(line, origem)
        if row is None:
            above = " ".join(line.split())
            continue
        if row.nome[0].islower() and _SO_PALAVRAS.fullmatch(above):
            # A name too long for its cell starts on the line above the figures.
            row = _Linha(f"{above} {row.nome}", row.celulas)
        above = ""
        rows.append(row)
        if _tipo(row.nome) == "total":
            return rows, offset + 1
    raise ParseError(f"{origem}: a half of the table ends before its totals")


def _metades(
    lines: Sequence[str], soltas: Sequence[list[str]], origem: str
) -> tuple[list[_Metade], list[str]]:
    """Return the halves of the table and the lines of the legend that follows it."""
    kinds_of: list[tuple[int, list[str]]] = [
        (number, kinds) for number, line in enumerate(lines) if (kinds := _colunas(line))
    ]
    if not 0 < len(kinds_of) <= MAX_METADES:
        raise ParseError(f"{origem}: {len(kinds_of)} halves of a table of results under the title")
    if len(soltas) != len(kinds_of):
        raise ParseError(
            f"{origem}: {len(soltas)} lines of lists drawn for {len(kinds_of)} halves of the table"
        )
    halves: list[_Metade] = []
    legend: list[str] = []
    for position, (number, kinds) in enumerate(kinds_of):
        ultima = position == len(kinds_of) - 1
        # The column of the total of seats is named over the lists, where the map has one.
        total = any("Total" in line for line in lines[max(0, number - 3) : number + 1])
        if total and not ultima:
            raise ParseError(f"{origem}: a total of seats before the last half of the table")
        forma = _forma(kinds, total, origem)
        siglas = soltas[position]
        if len(siglas) != forma.listas:
            raise ParseError(
                f"{origem}: {len(siglas)} lists named over the columns of {forma.listas}"
            )
        end = len(lines) if ultima else kinds_of[position + 1][0]
        rows, taken = _linhas_da_metade(lines[number + 1 : end], origem)
        halves.append(_Metade(forma, siglas, rows))
        legend = list(lines[number + 1 + taken :])  # what follows the last half
    return halves, legend


def _denominacoes(lines: Sequence[str], siglas: Sequence[str]) -> dict[str, str]:
    """Return the name the legend gives each list; a list the legend spells otherwise has none."""
    text = " ".join(" ".join(line.split()) for line in lines)
    signature = _FIM.search(text)
    if signature:
        text = text[: signature.start()]
    names: dict[str, str] = {}
    for sigla in siglas:
        letters = [re.escape(char) for char in sigla if char.isalnum()]
        if not letters:
            continue
        pattern = (
            r"(?<![A-Za-z0-9])"
            + r"[^A-Za-z0-9—]{0,3}".join(letters)
            + r"[^A-Za-z0-9—]{0,3}—\s*([^;]+?)\s*(?:;|\.(?=\s|$)|$)"
        )
        match = re.search(pattern, text)
        if match and len(match.group(1)) <= MAX_DENOMINACAO:
            names[sigla] = " ".join(match.group(1).split())
    return names


@dataclass(slots=True)
class _Circulo:
    codigo: str
    nome: str
    tipo: str
    figuras: dict[str, int] = field(default_factory=dict[str, int])
    listas: dict[str, tuple[int | None, int]] = field(
        default_factory=dict[str, tuple[int | None, int]]
    )
    mandatos: int | None = None


def _escolher(
    candidates: Sequence[Sequence[_Leitura]], passos: _Passos
) -> tuple[list[_Leitura], bool]:
    """Pick the one reading of a row, half by half, whose seats add up to its total."""
    fits: list[list[_Leitura]] = []

    def combine(index: int, chosen: list[_Leitura]) -> None:
        passos.dar()
        if index == len(candidates):
            total = chosen[-1].total
            seats = sum(lista[1] for reading in chosen for lista in reading.listas if lista)
            if total is None or seats == total:
                fits.append(list(chosen))
            return
        for reading in candidates[index]:
            combine(index + 1, [*chosen, reading])

    combine(0, [])
    if not fits:
        raise ParseError(
            f"{passos.where}: no reading of the row has seats that add up to its total"
        )
    fewest = min(sum(reading.juncoes for reading in fit) for fit in fits)
    best = [fit for fit in fits if sum(reading.juncoes for reading in fit) == fewest]
    if len(best) != 1:
        raise ParseError(f"{passos.where}: {len(best)} readings of the row fit its columns")
    return best[0], any(reading.em_branco for reading in best[0])


def _conferir_metades(halves: Sequence[_Metade], origem: str) -> list[str]:
    """Check that the halves are of one table, and return the names of its rows."""
    names = [row.nome for row in halves[0].linhas]
    if len(set(names)) != len(names) or len(names) > MAX_CIRCULOS + 1:
        raise ParseError(f"{origem}: a constituency is in the table twice, or too many of them")
    if any([row.nome for row in half.linhas] != names for half in halves[1:]):
        raise ParseError(f"{origem}: the halves of the table do not have the same rows")
    siglas = [sigla for half in halves for sigla in half.siglas]
    if len(set(siglas)) != len(siglas):
        raise ParseError(f"{origem}: a list is in the table twice")
    if not halves[0].forma.cabeca or any(half.forma.cabeca for half in halves[1:]):
        raise ParseError(f"{origem}: the electors are not in the first half of the table alone")
    return names


def _circulo(
    index: int, name: str, halves: Sequence[_Metade], origem: str
) -> tuple[_Circulo, bool]:
    """Read one row across the halves; say too whether it leaves seats blank."""
    where = f"{origem}: {curto(name)}"
    kind = _tipo(name)
    code = {"total": CODIGO_TOTAL, "compensacao": CODIGO_COMPENSACAO}.get(kind, str(index + 1))
    cells = [half.linhas[index].celulas for half in halves]
    compensation = kind == "compensacao"
    passos = _Passos(where)
    if compensation and _classe(cells[0][0]) == "-":
        options = [
            [_so_mandatos(c, half.forma, where)] for c, half in zip(cells, halves, strict=True)
        ]
    else:
        options = [_leituras(c, half.forma, passos) for c, half in zip(cells, halves, strict=True)]
    if not all(options):
        raise ParseError(f"{where}: the row does not fit the columns of the table")
    chosen, empty = _escolher(options, passos)
    circulo = _Circulo(code, name, kind, mandatos=chosen[-1].total)
    if not compensation:
        circulo.figuras = dict(chosen[0].cabeca)
    for half, reading in zip(halves, chosen, strict=True):
        for sigla, lista in zip(half.siglas, reading.listas, strict=True):
            if lista is not None:
                circulo.listas[sigla] = (None if compensation else lista[0], lista[1])
    return circulo, empty and not compensation


def _por_circulo(
    lines: Sequence[str], soltas: Sequence[list[str]], origem: str
) -> tuple[list[_Circulo], dict[str, str], bool]:
    """Read the table with one row for each constituency."""
    halves, legend = _metades(lines, soltas, origem)
    names = _conferir_metades(halves, origem)
    found = [_circulo(index, name, halves, origem) for index, name in enumerate(names)]
    siglas = [sigla for half in halves for sigla in half.siglas]
    blank = any(empty for _, empty in found)
    return [circulo for circulo, _ in found], _denominacoes(legend, siglas), blank


def _cortar(run: str, parts: int, where: str) -> list[int]:
    """Cut a run of digits and dashes into the seats of each constituency and their total."""
    fits: list[list[int]] = []
    passos = _Passos(where)

    def cut(at: int, done: list[int]) -> None:
        passos.dar()
        if len(done) == parts:
            if at == len(run) and done[-1] == sum(done[:-1]):
                fits.append(list(done))
            return
        if at >= len(run):
            return
        if run[at] == "–":
            cut(at + 1, [*done, 0])
            return
        for end in range(at + 1, min(at + 3, len(run)) + 1):
            piece = run[at:end]
            if not piece.isdecimal() or (piece[0] == "0" and piece != "0"):
                break
            cut(end, [*done, int(piece)])

    cut(0, [])
    if len(fits) != 1:
        raise ParseError(f"{where}: {len(fits)} ways to cut the seats {curto(run)}")
    return fits[0]


_FIGURAS = {
    "VOTANTES (VTT)": "votantes",
    "BRANCOS": "brancos",
    "NULOS": "nulos",
    "VOTOS VAL EXP (VVE)": "vve",
}


@dataclass(slots=True)
class _PorLista:
    """The table of 2020 while it is read: its constituencies and the lists met so far."""

    circulos: list[_Circulo]
    siglas: list[str] = field(default_factory=list[str])
    com_mandatos: set[str] = field(default_factory=set[str])
    ultima: str | None = None  # the list whose seats may come next

    def celulas(self, rest: str, where: str) -> list[str]:
        """Return one cell for each constituency and one for the total."""
        text = _TRACO.sub("  –  ", _NC.sub("  n.c.  ", rest))
        cells = [cell for cell in _CELULA.split(text.strip()) if cell]
        if len(cells) != len(self.circulos) or not all(_classe(cell) for cell in cells):
            raise ParseError(f"{where}: {len(cells)} figures for {len(self.circulos)} columns")
        return cells

    def figuras(self, role: str, cells: Sequence[str], where: str) -> None:
        """Keep a count of each constituency: electors, voters, blank or null votes."""
        for circulo, cell in zip(self.circulos, cells, strict=True):
            if circulo.tipo == "compensacao":
                continue
            if _classe(cell) != "N":
                raise ParseError(f"{where}: {curto(cell)} is not a count")
            value = int(cell.replace(" ", ""))
            if circulo.figuras.setdefault(role, value) != value:
                raise ParseError(f"{where}: two different figures for {curto(circulo.nome)}")
        self.ultima = None

    def lista(self, rotulo: str, cells: Sequence[str], where: str) -> None:
        """Keep the votes of a list; "n.c." is a constituency where it did not stand."""
        sigla = _junto(rotulo).replace("–", "-")
        if sigla in self.siglas or len(self.siglas) >= MAX_LISTAS:
            raise ParseError(f"{where}: the list {curto(sigla)} is in the table twice")
        self.siglas.append(sigla)
        self.ultima = sigla
        for circulo, cell in zip(self.circulos, cells, strict=True):
            kind = _classe(cell)
            if kind == "nc":
                continue
            if circulo.tipo == "compensacao":
                circulo.listas[sigla] = (None, 0)
            elif kind == "N":
                circulo.listas[sigla] = (int(cell.replace(" ", "")), 0)
            else:
                raise ParseError(f"{where}: {curto(cell)} is not a count")

    def mandatos(self, run: str, where: str) -> None:
        """Keep the seats of the list above, cut from a run of digits and dashes."""
        sigla = self.ultima
        if sigla is None or sigla in self.com_mandatos:
            raise ParseError(f"{where}: seats that belong to no list")
        seats = _cortar(run, len(self.circulos), where)
        for circulo, won in zip(self.circulos, seats, strict=True):
            if sigla in circulo.listas:
                circulo.listas[sigla] = (circulo.listas[sigla][0], won)
            elif won:
                raise ParseError(f"{where}: seats for a list that did not stand")
        self.com_mandatos.add(sigla)

    def linha(self, text: str, where: str) -> bool:
        """Read one line; return False where the legend starts."""
        if text.split()[:1] == ["Inscritos"]:
            self.figuras("inscritos", self.celulas(text.partition("Inscritos")[2], where), where)
            return True
        counted = _NUMERO.match(text)
        seats = _MD.match(text)
        if counted:
            cells = self.celulas(counted.group("resto"), where)
            label = " ".join(counted.group("rotulo").replace(".", " ").split())
            role = _FIGURAS.get(normalizar(label))
            if role:
                self.figuras(role, cells, where)
            else:
                self.lista(counted.group("rotulo"), cells, where)
        elif seats:
            self.mandatos(_TRACO.sub("–", _junto(seats.group("resto"))), where)
        else:
            return not _junto(text).startswith("%—")
        return True

    def conferir(self, origem: str) -> None:
        """Check that the table had lists and every count of every constituency."""
        if not self.siglas:
            raise ParseError(f"{origem}: no lists in the table")
        for circulo in self.circulos:
            missing = {"inscritos", "votantes", "brancos", "nulos"} - set(circulo.figuras)
            if circulo.tipo != "compensacao" and missing:
                raise ParseError(f"{origem}: no {min(missing)} for {curto(circulo.nome)}")


def _circulos_por_coluna(lines: Sequence[str], origem: str) -> tuple[int, list[_Circulo]]:
    """Return the line of the electors and the constituencies named over it, with the total."""
    first = next((i for i, line in enumerate(lines) if line.split()[:1] == ["Inscritos"]), None)
    if first is None or first == 0:
        raise ParseError(f"{origem}: no row of electors in the table")
    names = [cell for cell in _CELULA.split(lines[first - 1].strip()) if cell]
    if not 1 < len(names) <= MAX_CIRCULOS or any(_classe(name) for name in names):
        raise ParseError(f"{origem}: no names of constituencies over the electors")
    circulos = [_Circulo(str(index + 1), name, _tipo(name)) for index, name in enumerate(names)]
    for circulo in circulos:
        if circulo.tipo == "compensacao":
            circulo.codigo = CODIGO_COMPENSACAO
    if [c.tipo for c in circulos].count("compensacao") > 1:
        raise ParseError(f"{origem}: two constituencies of compensation")
    circulos.append(_Circulo(CODIGO_TOTAL, "Total", "total"))
    return first, circulos


def _por_lista(lines: Sequence[str], origem: str) -> tuple[list[_Circulo], dict[str, str]]:
    """Read the table of 2020: a column for each constituency, three rows for each list."""
    first, circulos = _circulos_por_coluna(lines, origem)
    tabela = _PorLista(circulos)
    end = len(lines)
    for number, line in enumerate(lines[first:], start=first):
        if not tabela.linha(line.strip(), f"{origem}: line {number + 1}"):
            end = number
            break
    tabela.conferir(origem)
    return circulos, _denominacoes(lines[end:], tabela.siglas)


def parse_paginas(
    pages: Sequence[Pagina], *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Parse the text of the pages of one official map."""
    if orgao not in ORGAOS:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    longest = max((len(line) for page in pages for line in page.linhas), default=0)
    if longest > MAX_LINHA:
        raise ParseError(f"{origem}: a line of {longest} characters, more than a map has")
    kept = _linhas_da_regiao(pages, ORGAOS[orgao], data_ato, origem)
    lines = [line for _, line in kept]
    notas = {"apuramento": "definitivo"}
    with_table = sorted({number for number, line in kept if _colunas(line)})
    if with_table:
        soltas = [siglas for number in with_table for siglas in _listas_desenhadas(pages[number])]
        circulos, nomes, blank = _por_circulo(lines, soltas, origem)
        if blank:
            notas["nota mandatos"] = NOTA_EM_BRANCO
    else:
        circulos, nomes = _por_lista(lines, origem)
        notas["nota mandatos"] = NOTA_SO_ELEITAS
    if [c.tipo for c in circulos].count("total") != 1:
        raise ParseError(f"{origem}: expected the totals once")
    if any(c.tipo == "compensacao" for c in circulos):
        notas["nota compensação"] = NOTA_COMPENSACAO
    parsed = Parsed(notas=notas)
    niveis = {"total": "regiao", "compensacao": "circulo", "circulo": NIVEIS[orgao]}
    for circulo in circulos:
        nivel = niveis[circulo.tipo]
        where = f"{origem}#{circulo.codigo}"
        figuras = circulo.figuras
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=circulo.codigo,
                nivel=nivel,
                nome=circulo.nome,
                nome_pai=None,
                inscritos=figuras.get("inscritos"),
                votantes=figuras.get("votantes"),
                brancos=figuras.get("brancos"),
                nulos=figuras.get("nulos"),
                mandatos=circulo.mandatos,
                mensagem=None,
                fonte_local=where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id, orgao, circulo.codigo, nivel, sigla, nomes.get(sigla), votos, md, where
            )
            for sigla, (votos, md) in circulo.listas.items()
        )
    return parsed


def juntar_eleitos(parsed: Parsed, pages: Sequence[Pagina], orgao: str, origem: str) -> None:
    """Add to the results of a map those it names as elected, each in its constituency."""
    places: dict[str, tuple[str, str]] = {}
    for row in parsed.resultados:
        if row.nivel == "regiao":
            continue
        name = COMPENSACAO if row.codigo == CODIGO_COMPENSACAO else row.nome
        if places.setdefault(normalizar(name), (row.codigo, row.nivel))[0] != row.codigo:
            raise ParseError(f"{origem}: two constituencies named {curto(name)}")
    listas = ler_mapa([page.corrido for page in pages], ORGAOS[orgao], origem)
    for lista in listas:
        place = places.get(normalizar(lista.circulo or ""))
        if place is None:
            raise ParseError(f"{lista.where}: elected in a constituency the table does not have")
        parsed.eleitos.extend(
            Eleito(
                parsed.resultados[0].ato_id,
                orgao,
                place[0],
                lista.sigla,
                order,
                name,
                lista.where,
                place[1],
            )
            for order, name in enumerate(lista.nomes, start=1)
        )
    parsed.notas.update(notas_dos_eleitos(listas))


def parse_mapa(conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Parse one official map; ``origem`` is its path under ``data/raw``."""
    pages = paginas(conteudo, origem)
    parsed = parse_paginas(pages, ato_id=ato_id, data_ato=data_ato, orgao=orgao, origem=origem)
    juntar_eleitos(parsed, pages, orgao, origem)
    return parsed
