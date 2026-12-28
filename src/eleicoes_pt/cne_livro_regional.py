"""Parser for the CNE's book of results of the regional elections of 1976 to 1996.

The book is a PDF with text. For each region it has a page of totals ("Totais
gerais") followed by one page for each constituency (an island in the Açores, a
concelho in Madeira). Every such page is a table with one column for each of
the six acts, under their day, month and year, and these rows: electors, voters,
blank votes, null votes and, for each list, its votes, its percentage and its
seats ("md"). The column of an act is found by its date.

What the book says, and this parser keeps:

* it gives only the lists that won a seat in some act and some constituency;
  the votes of the others are not in it, so the votes of a row add up to less
  than its voters;
* a list has one sigla for the six acts, which may not be the one of the act;
* in 1976 blank and null votes were counted together: the row has neither, and
  the joint figure is kept as a note;
* a dash under an act means the list has no votes there, and no row is made.

The pages of the constituencies of Madeira print "AÇORES" over the name of the
concelho. A page of a constituency therefore belongs to the region of the page
of totals it follows, which is how the book is ordered.

The narrow columns of the tables are drawn as one run of characters spread by
character spacing, so the text the library extracts has their cells glued
together ("412244" for six counts). The cells are instead taken from the
drawing operators: two characters belong to one cell when the gap between them
is small. Percentages and the pages of charts and of text are passed over. The
pages of names of the elected are read by ``cne_eleitos_regionais``.
"""

from __future__ import annotations

import io
import logging
import re
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date

from pypdf import PdfReader
from pypdf.generic import ContentStream

from eleicoes_pt.cne_eleitos_regionais import NOTA_ORDEM, NOTA_REGIAO, ler_livro
from eleicoes_pt.cne_mapa_regional import CODIGO_TOTAL, ILEGIVEL, NIVEIS, ORGAOS
from eleicoes_pt.model import Eleito, Parsed, ParseError, Resultado, ResultadoOpcao, curto
from eleicoes_pt.sgmai_al import MESES

Linha = tuple[str, ...]
Pagina = tuple[Linha, ...]

MAX_PAGINAS = 150
MAX_CONTEUDO = 2_000_000  # bytes of drawing instructions on one page; the fullest has some 66 000
MAX_OPERADORES = 20_000  # drawing operators on one page; the fullest has some 2 000
MAX_LISTAS = 30
ATOS_POR_PAGINA = 6
TITULO = "Região Autónoma"
TOTAIS = "Totais gerais"
REGIOES = {"AÇORES": "Açores", "MADEIRA": "Madeira"}
FIGURAS = {
    "Inscritos": "inscritos",
    "Votantes": "votantes",
    "Brancos": "brancos",
    "Nulos": "nulos",
}
PASSADAS = ("Abstenção",)
JUNTOS = "(a)"  # where the null votes would be, in the act that counted them with the blank
OUTRAS = "Concorreram ainda"
NOTA_LISTAS = (
    "O livro só dá as forças políticas que obtiveram mandatos em algum dos atos de 1976 a 1996 "
    "e em algum círculo. Os votos das restantes não constam, pelo que a soma dos votos das "
    "listas com os brancos e os nulos fica abaixo dos votantes."
)
NOTA_SIGLAS = (
    "Cada lista vem com a sigla que o livro usa para os seis atos de 1976 a 1996, que pode não "
    "ser a sigla com que concorreu neste ato."
)
NOTA_CABECALHO = (
    'As páginas dos círculos da Madeira têm "AÇORES" no cabeçalho; pertencem à Madeira pela '
    "ordem do livro, a seguir à página dos totais da região."
)

# Two characters are of one cell when the gap between them, in units of the
# text, is under this: the gaps the book draws are under 1 or over 4.
_LIMIAR = 2.0
_DIA = re.compile(r"\d{2}")
_ANO = re.compile(r"(?:19|20)\d{2}")
# A count; a few come without the dot of the thousands, or with a comma for it.
_CONTAGEM = re.compile(r"\d{1,3}(?:[.,]\d{3}){0,3}|\d{1,12}")
_MANDATOS = re.compile(r"\d{1,3}")
# A percentage is not kept, and some lack their comma: figures are all that is asked of one.
_PERCENTAGEM = re.compile(r"\d[\d.,]{0,11}")
_SIGLA = re.compile(r"[A-Z][A-Z/.\-]*[A-Z]")
_SEM = "-"
_INCERTO = "?"  # seats a row does not tie to an act

# The library reports fonts it cannot fully describe; the text is read all the same.
logging.getLogger("pypdf").setLevel(logging.ERROR)


@dataclass(slots=True)
class _Pena:
    """Where the next text of a page is drawn, and how its characters are spread."""

    matriz: tuple[float, float, float, float, float, float] = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    espaco: float = 0.0  # character spacing
    avanco: float = 0.0  # leading
    textos: list[tuple[int, float, list[str]]] = field(default_factory=list)

    def mover(self, tx: float, ty: float) -> None:
        a, b, c, d, e, f = self.matriz
        self.matriz = (a, b, c, d, e + tx * a + ty * c, f + tx * b + ty * d)

    def mostrar(self, items: Sequence[object]) -> None:
        """Keep the cells of one text: characters with a large gap between them part."""
        cells: list[str] = []
        current, gap = "", 0.0
        for item in items:
            if isinstance(item, int | float):
                gap -= float(item) / 1000
                continue
            text = item.decode("latin-1") if isinstance(item, bytes) else str(item)
            for char in text:
                if current and gap > _LIMIAR:
                    cells.append(current)
                    current = ""
                current += char
                gap = self.espaco
        if current:
            cells.append(current)
        self.textos.append((round(self.matriz[5]), self.matriz[4], cells))


def _numeros(operands: Sequence[object], count: int) -> list[float]:
    if len(operands) != count:
        raise ValueError("unexpected operands")
    return [float(value) for value in operands]  # pyright: ignore[reportArgumentType]


def _nova_linha(pena: _Pena, operands: Sequence[object]) -> None:
    tx, ty = _numeros(operands, 2)
    pena.avanco = -ty
    pena.mover(tx, ty)


def _matriz(pena: _Pena, operands: Sequence[object]) -> None:
    a, b, c, d, e, f = _numeros(operands, 6)
    pena.matriz = (a, b, c, d, e, f)


def _avanco(pena: _Pena, operands: Sequence[object]) -> None:
    (pena.avanco,) = _numeros(operands, 1)


def _espaco(pena: _Pena, operands: Sequence[object]) -> None:
    (pena.espaco,) = _numeros(operands, 1)


def _mostrar_abaixo(pena: _Pena, operands: Sequence[object]) -> None:
    pena.mover(0.0, -pena.avanco)
    pena.mostrar(operands[:1])


# What each operator that places or shows text does; the others draw nothing read here.
_OPERADORES: dict[bytes, Callable[[_Pena, Sequence[object]], None]] = {
    b"BT": lambda pena, _: setattr(pena, "matriz", (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)),
    b"Tm": _matriz,
    b"Td": lambda pena, operands: pena.mover(*_numeros(operands, 2)),
    b"TD": _nova_linha,
    b"TL": _avanco,
    b"T*": lambda pena, _: pena.mover(0.0, -pena.avanco),
    b"Tc": _espaco,
    b"Tj": lambda pena, operands: pena.mostrar(operands[:1]),
    b"TJ": lambda pena, operands: pena.mostrar(operands[0]),  # pyright: ignore[reportArgumentType]
    b"'": _mostrar_abaixo,
}


def _linhas(operations: Sequence[tuple[Sequence[object], bytes]]) -> Pagina:
    """Return the cells of each line of a page, top to bottom, from its drawing operators."""
    pena = _Pena()
    for operands, operator in operations:
        handler = _OPERADORES.get(operator)
        if handler is not None:
            handler(pena, operands)
    by_height: dict[int, list[tuple[float, list[str]]]] = defaultdict(list)
    for height, left, cells in pena.textos:
        by_height[height].append((left, cells))
    lines: list[Linha] = []
    for height in sorted(by_height, reverse=True):
        parts = sorted(by_height[height], key=lambda part: part[0])
        cells = tuple(" ".join(cell.split()) for _, part in parts for cell in part)
        line = tuple(cell for cell in cells if cell)
        if line:
            lines.append(line)
    return tuple(lines)


def paginas(conteudo: bytes, origem: str) -> list[Pagina]:
    """Return the lines of cells of every page of the book."""
    found: list[Pagina] = []
    try:
        reader = PdfReader(io.BytesIO(conteudo))
        if not 0 < len(reader.pages) <= MAX_PAGINAS:
            raise ParseError(f"{origem}: {len(reader.pages)} pages")
        for number, page in enumerate(reader.pages, start=1):
            contents = page.get_contents()
            if contents is None:
                found.append(())
                continue
            size = len(contents.get_data())
            if size > MAX_CONTEUDO:
                raise ParseError(f"{origem}: page {number} has {size} bytes of drawing")
            operations = ContentStream(contents, reader).operations
            if len(operations) > MAX_OPERADORES:
                raise ParseError(f"{origem}: page {number} has {len(operations)} operators")
            found.append(_linhas(operations))
    except ILEGIVEL as error:
        if isinstance(error, ParseError):
            raise
        raise ParseError(f"{origem}: not a PDF this reader takes") from error
    return found


@dataclass(slots=True)
class _Quadro:
    """The table of one page: a constituency, or the totals of a region."""

    cabecalho: str  # the region the page prints over the name
    nome: str
    datas: tuple[date, ...]
    figuras: dict[str, Linha] = field(default_factory=dict)
    listas: dict[str, tuple[Linha, Linha]] = field(default_factory=dict)  # votes, seats
    outras: str | None = None  # the lists the page says stood and won nothing


def _datas(lines: Sequence[Linha], where: str) -> tuple[date, ...]:
    """Return the dates of the acts from the lines of their days, months and years."""
    if len(lines) != 3 or any(len(line) != ATOS_POR_PAGINA for line in lines):
        raise ParseError(f"{where}: no day, month and year of six acts over the table")
    days, months, years = lines
    if not all(_DIA.fullmatch(day) for day in days) or not all(_ANO.fullmatch(y) for y in years):
        raise ParseError(f"{where}: unexpected days or years over the table")
    numbers = [MESES.get(month.lower()) for month in months]
    if any(number is None for number in numbers):
        raise ParseError(f"{where}: unknown month among {curto(' '.join(months))}")
    try:
        found = tuple(
            date(int(year), number or 0, int(day))
            for day, number, year in zip(days, numbers, years, strict=True)
        )
    except ValueError as error:
        raise ParseError(f"{where}: a date that does not exist") from error
    if len(set(found)) != len(found):
        raise ParseError(f"{where}: an act is in the table twice")
    return found


def _celulas(line: Linha, padrao: re.Pattern[str], where: str, extra: str = "") -> Linha:
    """Return the six cells of a row, each a dash or a figure of the kind the row holds."""
    cells = line[1:]
    for cell in cells:
        if cell not in (_SEM, extra) and not padrao.fullmatch(cell):
            raise ParseError(f"{where}: unexpected figure {curto(cell)} under {curto(line[0])}")
    return cells


@dataclass(slots=True)
class _Leitor:
    """The rows of one table while they are read."""

    quadro: _Quadro
    where: str
    ultima: str | None = None  # the list whose percentage and seats come next
    contada: bool = False  # a row of counts came, and its percentage may follow

    def linha(self, line: Linha) -> bool:
        """Read one row; return False where the table ends."""
        label = line[0]
        # A row of seats that lacks a cell does not say which act each cell is of.
        short = label == "md" and 1 < len(line) <= ATOS_POR_PAGINA
        if len(line) != ATOS_POR_PAGINA + 1 and not short:
            return False
        if label == "%":
            self.percentagem(line)
        elif label == "md":
            self.mandatos(line, short)
        elif label in FIGURAS or label in PASSADAS:
            self.figura(line)
        elif _SIGLA.fullmatch(label):
            self.lista(line)
        else:
            raise ParseError(f"{self.where}: unexpected row {curto(label)}")
        return True

    def percentagem(self, line: Linha) -> None:
        if not self.contada:
            raise ParseError(f"{self.where}: a percentage of nothing")
        _celulas(line, _PERCENTAGEM, self.where)
        self.contada = False

    def mandatos(self, line: Linha, short: bool) -> None:
        listas = self.quadro.listas
        if self.ultima is None or listas[self.ultima][1]:
            raise ParseError(f"{self.where}: seats that belong to no list")
        seats = _celulas(line, _MANDATOS, self.where)
        if short:
            seats = (_INCERTO,) * ATOS_POR_PAGINA
        listas[self.ultima] = (listas[self.ultima][0], seats)

    def figura(self, line: Linha) -> None:
        role = FIGURAS.get(line[0])
        cells = _celulas(line, _CONTAGEM, self.where, JUNTOS if role == "nulos" else "")
        if role is not None and self.quadro.figuras.setdefault(role, cells) is not cells:
            raise ParseError(f"{self.where}: {line[0]} is in the table twice")
        self.ultima, self.contada = None, True

    def lista(self, line: Linha) -> None:
        listas = self.quadro.listas
        if line[0] in listas or len(listas) >= MAX_LISTAS:
            raise ParseError(f"{self.where}: the list {curto(line[0])} is in the table twice")
        listas[line[0]] = (_celulas(line, _CONTAGEM, self.where), ())
        self.ultima, self.contada = line[0], True

    def depois(self, lines: Sequence[Linha]) -> None:
        """Check what follows the table, and that the table had all it must have."""
        for line in lines:
            if len(line) == ATOS_POR_PAGINA + 1 and line[0] not in ("%", "md"):
                raise ParseError(
                    f"{self.where}: a row of the table after its end: {curto(line[0])}"
                )
            if line[0].startswith(OUTRAS):
                self.quadro.outras = " ".join(line)
        missing = set(FIGURAS.values()) - set(self.quadro.figuras)
        if missing:
            raise ParseError(f"{self.where}: no {min(missing)} in the table")
        unseated = [sigla for sigla, (_, seats) in self.quadro.listas.items() if not seats]
        if not self.quadro.listas or unseated:
            raise ParseError(f"{self.where}: a table without lists, or a list without its seats")


def _quadro(lines: Sequence[Linha], where: str) -> _Quadro | None:
    """Read the table of a page, if the page is one of a region or of a constituency.

    Such a page says "Região Autónoma" over the name of a region; the pages of
    text, of charts and of the elected, and the summary of both regions, do not.
    """
    heads = [number for number, line in enumerate(lines) if line == (TITULO,)]
    if not heads:
        return None
    index = heads[0] + 6
    above = [line[0] for line in lines[heads[0] + 1 : heads[0] + 3] if len(line) == 1]
    if len(heads) != 1 or len(above) != 2 or above[0] not in REGIOES:
        raise ParseError(f"{where}: no region and name over the table")
    quadro = _Quadro(above[0], above[1], _datas(lines[heads[0] + 3 : index], where))
    leitor = _Leitor(quadro, where)
    end = len(lines)
    for number, line in enumerate(lines[index:], start=index):
        if not leitor.linha(line):
            end = number
            break
    leitor.depois(lines[end:])
    return quadro


def _numero(cell: str) -> int | None:
    return None if cell in (_SEM, JUNTOS) else int(cell.replace(".", "").replace(",", ""))


def _da_regiao(pages: Sequence[Pagina], regiao: str, origem: str) -> list[_Quadro]:
    """Return the tables of a region: its totals, then its constituencies."""
    sections: dict[str, list[_Quadro]] = {}
    current: list[_Quadro] | None = None
    for number, lines in enumerate(pages, start=1):
        where = f"{origem}: page {number}"
        quadro = _quadro(lines, where)
        if quadro is None:
            continue
        if quadro.nome == TOTAIS:
            name = REGIOES[quadro.cabecalho]
            if name in sections:
                raise ParseError(f"{where}: the totals of {name} are in the book twice")
            current = sections.setdefault(name, [])
        elif current is None:
            raise ParseError(f"{where}: a constituency before the totals of its region")
        current.append(quadro)
    found = sections.get(regiao)
    if found is None:
        raise ParseError(f"{origem}: no results of {regiao} in the book")
    names = [quadro.nome for quadro in found]
    if len(found) < 2 or len(set(names)) != len(names):
        raise ParseError(f"{origem}: the constituencies of {regiao} are missing or repeated")
    if len({quadro.datas for quadro in found}) != 1:
        raise ParseError(f"{origem}: the tables of {regiao} are not all of the same acts")
    return found


Chave = tuple[str, str, str, str, str]  # act, organ, code, level and place in the source


def _resultado(quadro: _Quadro, column: int, chave: Chave, notas: dict[str, str]) -> Resultado:
    """Return the row of a table for one act."""
    ato_id, orgao, codigo, nivel, where = chave
    figuras = {role: cells[column] for role, cells in quadro.figuras.items()}
    juntos = figuras["nulos"] == JUNTOS
    if juntos:
        # Blank and null votes were counted together: the row has neither.
        notas[f"nota brancos e nulos {codigo}"] = (
            f"{quadro.nome}: {figuras['brancos']} votos brancos e nulos, "
            "que neste ato foram apurados em conjunto."
        )
    return Resultado(
        ato_id=ato_id,
        orgao=orgao,
        codigo=codigo,
        nivel=nivel,
        nome=quadro.nome,
        nome_pai=None,
        inscritos=_numero(figuras["inscritos"]),
        votantes=_numero(figuras["votantes"]),
        brancos=None if juntos else _numero(figuras["brancos"]),
        nulos=_numero(figuras["nulos"]),
        mandatos=None,
        mensagem=None,
        fonte_local=where,
    )


def _opcoes(
    quadro: _Quadro, column: int, chave: Chave, notas: dict[str, str]
) -> Iterator[ResultadoOpcao]:
    """Yield the lists of a table that have votes in one act."""
    ato_id, orgao, codigo, nivel, where = chave
    for sigla, (votes, seats) in quadro.listas.items():
        votos = _numero(votes[column])
        incerto = seats[column] == _INCERTO
        mandatos = None if incerto else _numero(seats[column]) or 0
        if votos is None:
            if mandatos:
                raise ParseError(f"{where}: seats for {curto(sigla)}, which has no votes")
            continue
        if incerto:
            notas[f"nota mandatos {codigo} {sigla}"] = (
                f"{quadro.nome}: a linha de mandatos de {sigla} tem menos células do que "
                "atos, e não se sabe a que ato pertence cada uma; os mandatos desta lista "
                "neste círculo ficam por preencher."
            )
        yield ResultadoOpcao(ato_id, orgao, codigo, nivel, sigla, None, votos, mandatos, where)


def parse_paginas(
    pages: Sequence[Pagina], *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Parse the lines of the pages of the book for one act of one region."""
    if orgao not in ORGAOS:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    regiao = ORGAOS[orgao]
    quadros = _da_regiao(pages, regiao, origem)
    if data_ato not in quadros[0].datas:
        raise ParseError(f"{origem}: the book has no election of {data_ato.isoformat()}")
    column = quadros[0].datas.index(data_ato)
    notas = {"apuramento": "definitivo", "nota listas": NOTA_LISTAS, "nota siglas": NOTA_SIGLAS}
    if quadros[0].outras:
        notas["nota outras listas"] = quadros[0].outras
    if any(REGIOES[quadro.cabecalho] != regiao for quadro in quadros):
        notas["nota cabeçalho"] = NOTA_CABECALHO
    parsed = Parsed(notas=notas)
    for order, quadro in enumerate(quadros):
        total = order == 0
        codigo = CODIGO_TOTAL if total else str(order)
        nivel = "regiao" if total else NIVEIS[orgao]
        chave = (ato_id, orgao, codigo, nivel, f"{origem}#{codigo}")
        parsed.resultados.append(_resultado(quadro, column, chave, notas))
        parsed.opcoes.extend(_opcoes(quadro, column, chave, notas))
    return parsed


def juntar_eleitos(
    parsed: Parsed, pages: Sequence[Pagina], data_ato: date, orgao: str, origem: str
) -> None:
    """Add to the results of an act those the book names as elected, for the whole region."""
    listas, total = ler_livro(pages, ORGAOS[orgao], data_ato, origem)
    # The book uses one sigla for each list in all its pages; a word of a name
    # taken for a sigla stops here, and is not quoted.
    if not {lista.sigla for lista in listas} <= {row.sigla for row in parsed.opcoes}:
        raise ParseError(f"{origem}: someone elected in a list the results do not have")
    parsed.eleitos.extend(
        Eleito(
            parsed.resultados[0].ato_id,
            orgao,
            CODIGO_TOTAL,
            lista.sigla,
            order,
            name,
            lista.where,
            "regiao",
        )
        for lista in listas
        for order, name in enumerate(lista.nomes, start=1)
    )
    parsed.notas["nota eleitos"] = f"{NOTA_REGIAO} {NOTA_ORDEM}"
    if total != len(parsed.eleitos):
        parsed.notas["nota total de eleitos"] = (
            f"A página dos eleitos imprime {total} no total da região; os números que imprime "
            f"para cada lista, e os nomes, somam {len(parsed.eleitos)}."
        )


def parse_livro(conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Parse the book for one act; ``origem`` is its path under ``data/raw``."""
    pages = paginas(conteudo, origem)
    parsed = parse_paginas(pages, ato_id=ato_id, data_ato=data_ato, orgao=orgao, origem=origem)
    juntar_eleitos(parsed, pages, data_ato, orgao, origem)
    return parsed
