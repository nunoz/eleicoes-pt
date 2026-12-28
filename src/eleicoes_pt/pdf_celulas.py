"""Text of a PDF page as cells: each run of text with where it starts and ends.

A table printed in columns reaches the plain text of a page as one line per
row, its cells run together. The file itself says where every piece is drawn:
this module follows the text operators of a page and the widths of its fonts,
and returns the cells of each page with their place along the line and down
the page, whichever way the page is turned.

Only fonts of one byte per glyph are read, with a standard encoding or one that
names its glyphs. Any other text comes out as replacement characters, for the
reader that uses the cells to refuse if it meets them where it reads.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

from pypdf import PdfReader
from pypdf._codecs.adobe_glyphs import adobe_glyphs

from eleicoes_pt.cne_mapa_regional import ILEGIVEL
from eleicoes_pt.model import ParseError

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

MAX_PAGINAS = 1500  # the map of the local elections of 2009 has 1 064
MAX_CELULAS = 600_000
MAX_GLIFOS = 60_000  # in one page; the fullest of that map has under 6 000
MAX_LARGURAS = 256  # a font read here gives a width to each byte
MAX_PILHA = 64  # graphics states saved one inside the other
# Glyphs further apart than this, in thousandths of the font size, are of two cells.
SALTO = 1500.0
# Glyphs of one cell further apart than this part of ``SALTO`` are of two words.
PALAVRA = 0.13
# Glyphs drawn within this of each other down the page, in points, are of one line.
JUNTO = 1.0
# A glyph may start this much before the end of the one it follows, in points.
SOBREPOSTO = 3.0
ILEGIVEL_CHAR = "\ufffd"

_CODECS = {"/WinAnsiEncoding": "cp1252", "/MacRomanEncoding": "mac_roman"}
# Where the standard encoding of PDF is that of ASCII; its other codes are left unread.
_ASCII = frozenset(range(33, 127)) - {ord("'"), ord("`")}
_Matriz = tuple[float, float, float, float, float, float]
_IDENTIDADE: _Matriz = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


@dataclass(frozen=True, slots=True)
class Celula:
    """A run of text drawn at one place of a page, in points."""

    linha: float  # how far down the page it is, the way the text is read
    inicio: float
    fim: float
    texto: str


@dataclass(frozen=True, slots=True)
class _Fonte:
    larguras: tuple[float, ...]
    primeiro: int
    letras: str | None  # of each byte; None: a font this module does not read

    def largura(self, code: int) -> float:
        index = code - self.primeiro
        return self.larguras[index] if 0 <= index < len(self.larguras) else 0.0


@dataclass(slots=True)
class _Peca:
    linha: float
    inicio: float
    fim: float
    partes: list[str]


# What ``q`` saves and ``Q`` restores: the matrix of the page and how the text is set.
_Guardado = tuple[_Matriz, "_Fonte | None", float, float, float, float, float]


def _vezes(m: _Matriz, n: _Matriz) -> _Matriz:
    """Return the product of two transformation matrices, ``m`` applied first."""
    return (
        m[0] * n[0] + m[1] * n[2],
        m[0] * n[1] + m[1] * n[3],
        m[2] * n[0] + m[3] * n[2],
        m[2] * n[1] + m[3] * n[3],
        m[4] * n[0] + m[5] * n[2] + n[4],
        m[4] * n[1] + m[5] * n[3] + n[5],
    )


def _matriz(operands: Sequence[Any]) -> _Matriz:
    a, b, c, d, e, f = (float(value) for value in operands)
    return (a, b, c, d, e, f)


@dataclass(slots=True)
class _Estado:
    """The text state of a page while its operators are followed."""

    fontes: Mapping[str, _Fonte]
    formas: frozenset[str] = frozenset()
    salto: float = SALTO
    ctm: _Matriz = _IDENTIDADE
    pilha: list[_Guardado] = field(default_factory=list[_Guardado])
    tm: _Matriz = _IDENTIDADE
    tlm: _Matriz = _IDENTIDADE
    entrelinha: float = 0.0
    fonte: _Fonte | None = None
    tamanho: float = 0.0
    entre_letras: float = 0.0
    entre_palavras: float = 0.0
    escala: float = 1.0
    espaco: bool = False  # a space was drawn since the last glyph
    glifos: int = 0
    pecas: list[_Peca] = field(default_factory=list[_Peca])

    def guardar(self) -> None:
        """Save the graphics state, as ``q`` does."""
        if len(self.pilha) >= MAX_PILHA:
            raise ParseError(f"more than {MAX_PILHA} graphics states saved")
        self.pilha.append(
            (
                self.ctm,
                self.fonte,
                self.tamanho,
                self.entre_letras,
                self.entre_palavras,
                self.escala,
                self.entrelinha,
            )
        )

    def repor(self) -> None:
        """Restore the graphics state last saved, as ``Q`` does."""
        if self.pilha:
            (
                self.ctm,
                self.fonte,
                self.tamanho,
                self.entre_letras,
                self.entre_palavras,
                self.escala,
                self.entrelinha,
            ) = self.pilha.pop()

    def mover(self, tx: float, ty: float) -> None:
        """Start a new line, moved from the start of the current one."""
        self.tlm = _vezes((1.0, 0.0, 0.0, 1.0, tx, ty), self.tlm)
        self.tm = self.tlm

    def _onde(self) -> tuple[float, float, float]:
        """Return the scale of the text along its line, and where the line starts."""
        a, b, _, _, e, f = _vezes(self.tm, self.ctm)
        norm = math.hypot(a, b)
        if norm == 0.0:
            return 0.0, 0.0, 0.0
        ux, uy = a / norm, b / norm
        return norm, e * ux + f * uy, e * uy - f * ux

    def _glifo(self, linha: float, inicio: float, fim: float, char: str, salto: float) -> None:
        """Add a glyph to the cell it goes on, or start a cell with it."""
        self.glifos += 1
        if self.glifos > MAX_GLIFOS:
            raise ParseError(f"more than {MAX_GLIFOS} glyphs, more than a page of a map has")
        last = self.pecas[-1] if self.pecas else None
        gap = inicio - last.fim if last is not None and abs(last.linha - linha) < JUNTO else None
        if last is None or gap is None or not -SOBREPOSTO < gap <= salto:
            self.pecas.append(_Peca(linha, inicio, fim, [char]))
            return
        if self.espaco or gap > salto * SALTO / self.salto * PALAVRA:
            last.partes.append(" ")
        last.partes.append(char)
        last.fim = fim

    def desenhar(self, items: Sequence[Any]) -> None:
        """Follow one operator that shows strings, with the moves between them."""
        font = self.fonte
        norm, origem, linha = self._onde()
        if font is None or norm == 0.0:
            raise ParseError("text drawn with no font or on a degenerate line")
        pos = 0.0  # along the line, in units of text space
        salto = self.salto / 1000 * self.tamanho * self.escala * norm
        for item in items:
            if isinstance(item, (int, float)):
                pos -= float(item) / 1000 * self.tamanho * self.escala
                continue
            for code in cast("bytes", item.original_bytes):
                width = font.largura(code) / 1000 * self.tamanho * self.escala
                advance = font.largura(code) / 1000 * self.tamanho + self.entre_letras
                if code == 32:
                    advance += self.entre_palavras
                advance *= self.escala
                char = font.letras[code] if font.letras else ILEGIVEL_CHAR
                if char.isspace():
                    self.espaco = True
                else:
                    start = origem + norm * pos
                    # The space set between letters comes after the end of the glyph.
                    self._glifo(linha, start, start + norm * width, char, salto)
                    self.espaco = False
                pos += advance
        a, b, c, d, e, f = self.tm
        self.tm = (a, b, c, d, e + pos * a, f + pos * b)


def _so_numeros(operands: Sequence[Any], n: int) -> list[float]:
    if len(operands) != n:
        raise ParseError(f"a text operator with {len(operands)} operands where {n} were expected")
    return [float(value) for value in operands]


def _posicionar(estado: _Estado, name: str, operands: Sequence[Any]) -> bool:
    """Follow an operator that places the text; say whether it was one."""
    if name == "BT":
        estado.tm = estado.tlm = _IDENTIDADE
        estado.espaco = False
    elif name == "Tm":
        estado.tm = estado.tlm = _matriz(_so_numeros(operands, 6))
    elif name in ("Td", "TD"):
        tx, ty = _so_numeros(operands, 2)
        if name == "TD":
            estado.entrelinha = -ty
        estado.mover(tx, ty)
    elif name == "T*":
        estado.mover(0.0, -estado.entrelinha)
    elif name == "cm":
        estado.ctm = _vezes(_matriz(_so_numeros(operands, 6)), estado.ctm)
    elif name == "q":
        estado.guardar()
    elif name == "Q":
        estado.repor()
    else:
        return False
    return True


def _ajustar(estado: _Estado, name: str, operands: Sequence[Any]) -> bool:
    """Follow an operator that sets how the text is spaced; say whether it was one."""
    if name == "Tf":
        if len(operands) != 2:
            raise ParseError("a font operator without a font and a size")
        estado.fonte = estado.fontes.get(str(operands[0]))
        estado.tamanho = float(operands[1])
    elif name == "Tc":
        (estado.entre_letras,) = _so_numeros(operands, 1)
    elif name == "Tw":
        (estado.entre_palavras,) = _so_numeros(operands, 1)
    elif name == "Tz":
        estado.escala = _so_numeros(operands, 1)[0] / 100
    elif name == "TL":
        (estado.entrelinha,) = _so_numeros(operands, 1)
    else:
        return False
    return True


def _mostrar(estado: _Estado, name: str, operands: Sequence[Any]) -> None:
    """Follow an operator that shows text."""
    if name == "Do":
        if not operands or str(operands[0]) in estado.formas:
            # A form has operators of its own, and they may draw text.
            raise ParseError("a form drawn in the page, which this reader does not open")
    elif name == "TJ":
        estado.desenhar(cast("Sequence[Any]", operands[0]))
    elif name == "Tj":
        estado.desenhar(operands[:1])
    elif name == "'":
        estado.mover(0.0, -estado.entrelinha)
        estado.desenhar(operands[:1])
    elif name == '"':
        estado.entre_palavras, estado.entre_letras = float(operands[0]), float(operands[1])
        estado.mover(0.0, -estado.entrelinha)
        estado.desenhar(operands[2:3])


def _letras(font: Any, ascii_por_omissao: bool) -> str | None:
    """Return the letter of each byte of a font, if its encoding says them all.

    An encoding may name glyphs one by one, over a standard one or over none.
    Over none, the letters it does not name are those of ASCII only if the
    caller knows its files are so: a font may as well use codes of its own.
    """
    encoding = font.get("/Encoding")
    encoding = encoding.get_object() if encoding is not None else None
    named = encoding if isinstance(encoding, dict) else None
    codec = _CODECS.get(str(named.get("/BaseEncoding") if named is not None else encoding))
    if codec is None and named is None:
        return None
    if codec is None and ascii_por_omissao:
        letters = [chr(n) if n in _ASCII or n == 32 else ILEGIVEL_CHAR for n in range(256)]
    else:
        letters = [
            bytes((n,)).decode(codec, "replace") if codec else ILEGIVEL_CHAR for n in range(256)
        ]
    code = 0
    for item in named.get("/Differences", ()) if named is not None else ():
        if isinstance(item, int):
            code = int(item)
            continue
        if not 0 <= code < len(letters):
            raise ParseError("a font that names a glyph beyond its bytes")
        # Longer than one letter only for ligatures, which stay in one glyph.
        letters[code] = adobe_glyphs.get(str(item), ILEGIVEL_CHAR)[:1]
        code += 1
    return "".join(letters)


def _fontes(page: Any, ascii_por_omissao: bool) -> dict[str, _Fonte]:
    """Return the fonts of a page that give the width of each glyph by its byte."""
    resources = page.get("/Resources")
    listed = resources.get_object().get("/Font") if resources is not None else None
    found: dict[str, _Fonte] = {}
    if listed is None:
        return found
    for name, reference in listed.get_object().items():
        font = reference.get_object()
        listed_widths = font.get("/Widths")
        widths = list(listed_widths.get_object()) if listed_widths is not None else None
        if widths is not None and len(widths) > MAX_LARGURAS:
            raise ParseError(f"a font with {len(widths)} widths")
        found[str(name)] = _Fonte(
            tuple(float(width) for width in widths) if widths is not None else (),
            int(font.get("/FirstChar", 0)),
            _letras(font, ascii_por_omissao) if widths is not None else None,
        )
    return found


def _formas(page: Any) -> frozenset[str]:
    """Return the names of what the page may draw that is not an image."""
    resources = page.get("/Resources")
    listed = resources.get_object().get("/XObject") if resources is not None else None
    if listed is None:
        return frozenset()
    return frozenset(
        str(name)
        for name, reference in listed.get_object().items()
        if str(reference.get_object().get("/Subtype")) != "/Image"
    )


def _celulas(page: Any, salto: float, ascii_por_omissao: bool) -> list[Celula]:
    """Return the cells of one page, down the page and then along each line."""
    contents = page.get_contents()
    if contents is None:
        return []
    estado = _Estado(_fontes(page, ascii_por_omissao), _formas(page), salto=salto)
    for operands, operator in contents.operations:
        name = cast("bytes", operator).decode("latin-1")
        if _posicionar(estado, name, operands) or _ajustar(estado, name, operands):
            continue
        _mostrar(estado, name, operands)
    cells = [
        Celula(
            round(piece.linha, 2),
            round(piece.inicio, 2),
            round(piece.fim, 2),
            "".join(piece.partes),
        )
        for piece in estado.pecas
    ]
    return sorted(cells, key=lambda cell: (cell.linha, cell.inicio))


def celulas_das_paginas(
    conteudo: bytes, origem: str, salto: float = SALTO, *, ascii_por_omissao: bool = False
) -> list[list[Celula]]:
    """Return the cells of every page of a file.

    ``salto`` is how far apart, in thousandths of the font size, two glyphs are
    of two cells: a table of numbers set close together needs less than a list
    of names. Glyphs parted by a space and by less than it are of two words.
    ``ascii_por_omissao`` reads as ASCII the letters a font does not name.
    """
    found: list[list[Celula]] = []
    size = 0
    try:
        reader = PdfReader(io.BytesIO(conteudo))
        if not 0 < len(reader.pages) <= MAX_PAGINAS:
            raise ParseError(f"{origem}: {len(reader.pages)} pages")
        for number, page in enumerate(reader.pages, start=1):
            try:
                cells = _celulas(page, salto, ascii_por_omissao)
            except ParseError as error:
                raise ParseError(f"{origem}: page {number}: {error}") from error
            size += len(cells)
            if size > MAX_CELULAS:
                raise ParseError(f"{origem}: {size} cells of text, more than a map has")
            found.append(cells)
    except ILEGIVEL as error:
        if isinstance(error, ParseError):
            raise
        # The cause may quote what the file says: it is not kept.
        raise ParseError(f"{origem}: not a PDF this reader takes") from None
    return found
