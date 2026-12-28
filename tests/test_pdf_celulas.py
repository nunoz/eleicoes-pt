"""Tests of the cells of text of a PDF page, placed by the operators that draw them."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from eleicoes_pt import pdf_celulas
from eleicoes_pt.model import ParseError
from eleicoes_pt.pdf_celulas import ILEGIVEL_CHAR, Celula, celulas_das_paginas

# Every glyph of the test font is half the size of the font wide: 4 points at size 8.
FONTE = (
    b"<< /Type /Font /Subtype /TrueType /BaseFont /Teste /Encoding /WinAnsiEncoding "
    b"/FirstChar 32 /LastChar 255 /Widths [" + b" ".join([b"500"] * 224) + b"] >>"
)
SEM_LARGURAS = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
OUTRA_CODIFICACAO = (
    b"<< /Type /Font /Subtype /Type0 /BaseFont /Teste /Encoding /Identity-H "
    b"/FirstChar 32 /LastChar 255 /Widths [" + b" ".join([b"500"] * 224) + b"] >>"
)


def pdf(*pages: bytes, fonte: bytes = FONTE, desenho: bytes | None = None) -> bytes:
    """Return a PDF whose pages have the given content streams and one font, ``/F1``.

    ``desenho`` is the dictionary of something the pages may draw as ``/X1``.
    """
    objects: list[bytes] = [b"", b"", fonte]  # the catalogue and the page tree, written last
    drawn = b""
    if desenho is not None:
        objects.append(desenho + b"\nstream\n\nendstream")
        drawn = b" /XObject << /X1 4 0 R >>"
    kids: list[int] = []
    for stream in pages:
        objects.append(b"<< /Length %d >>\nstream\n%b\nendstream" % (len(stream), stream))
        content = len(objects)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Contents %d 0 R "
            b"/Resources << /Font << /F1 3 0 R >>%b >> >>" % (content, drawn)
        )
        kids.append(len(objects))
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    refs = b" ".join(b"%d 0 R" % kid for kid in kids)
    objects[1] = b"<< /Type /Pages /Kids [%b] /Count %d >>" % (refs, len(kids))
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%b\nendobj\n" % (number, body)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        start,
    )
    return bytes(out)


def celulas(stream: bytes, fonte: bytes = FONTE) -> list[Celula]:
    (page,) = celulas_das_paginas(pdf(stream, fonte=fonte), "mapa.pdf")
    return page


def textos(cells: Sequence[Celula]) -> list[str]:
    return [cell.texto for cell in cells]


def test_a_string_is_a_cell_with_where_it_starts_and_ends() -> None:
    (cell,) = celulas(b"BT /F1 8 Tf 1 0 0 1 50 700 Tm (Pessoa Um) Tj ET")

    assert cell == Celula(-700.0, 50.0, 86.0, "Pessoa Um")


def test_a_wide_move_between_two_strings_parts_two_cells() -> None:
    # 2 000 thousandths of the size are 16 points; 100 are kerning, within a word.
    cells = celulas(b"BT /F1 8 Tf 1 0 0 1 50 700 Tm [(Pes) 100 (soa Um) -2000 (PS)] TJ ET")

    assert cells == [Celula(-700.0, 50.0, 85.2, "Pessoa Um"), Celula(-700.0, 101.2, 109.2, "PS")]


def test_a_run_of_spaces_parts_two_cells_and_does_not_start_one() -> None:
    cells = celulas(b"BT /F1 8 Tf 1 0 0 1 50 700 Tm (   Pessoa Um      PS) Tj ET")

    assert [(cell.inicio, cell.texto) for cell in cells] == [(62.0, "Pessoa Um"), (122.0, "PS")]


def test_a_small_move_without_a_space_parts_two_words() -> None:
    cells = celulas(b"BT /F1 8 Tf 1 0 0 1 50 700 Tm [(Pessoa) -400 (Um)] TJ ET")

    assert textos(cells) == ["Pessoa Um"]


def test_strings_drawn_one_after_the_other_are_one_cell() -> None:
    cells = celulas(
        b"BT /F1 8 Tf 1 0 0 1 50 700 Tm (Pessoa ) Tj (Ficticia) Tj ET "
        b"BT /F1 8 Tf 1 0 0 1 114.5 700 Tm ( Um) Tj ET"
    )

    assert textos(cells) == ["Pessoa Ficticia Um"]


def test_lines_follow_the_operators_that_move_the_text() -> None:
    cells = celulas(
        b"BT /F1 8 Tf 50 700 Td 10 TL (Um) Tj T* (Dois) Tj 0 -20 TD (Tres) Tj T* (Quatro) Tj "
        b"(Cinco) ' ET"
    )

    assert [(cell.linha, cell.texto) for cell in cells] == [
        (-700.0, "Um"),
        (-690.0, "Dois"),
        (-670.0, "Tres"),
        (-650.0, "Quatro"),
        (-630.0, "Cinco"),
    ]


def test_a_page_turned_on_its_side_reads_the_same() -> None:
    # The text runs up the sheet: a line is further down the page the further right it is.
    cells = celulas(
        b"BT /F1 8 Tf 0 1 -1 0 100 50 Tm [(Pessoa Um) -3000 (PS)] TJ ET "
        b"BT /F1 8 Tf 0 1 -1 0 110 50 Tm (Pessoa Dois) Tj ET"
    )

    assert cells == [
        Celula(100.0, 50.0, 86.0, "Pessoa Um"),
        Celula(100.0, 110.0, 118.0, "PS"),
        Celula(110.0, 50.0, 94.0, "Pessoa Dois"),
    ]


def test_the_matrix_of_the_page_and_the_spacing_of_the_text_count() -> None:
    cells = celulas(
        b"q 2 0 0 2 10 0 cm BT /F1 8 Tf 1 Tc 2 Tw 50 Tz 1 0 0 1 50 300 Tm (A B) Tj ET Q "
        b"BT /F1 8 Tf 100 Tz 0 Tc 0 Tw 1 0 0 1 50 300 Tm (C) Tj ET"
    )

    # Three glyphs of 4 points with 1 between letters and 2 more at the space, at half
    # the width, twice over; the 1 after the last glyph is not of the cell.
    assert cells == [Celula(-600.0, 110.0, 126.0, "A B"), Celula(-300.0, 50.0, 54.0, "C")]


def test_what_is_saved_is_restored_with_the_font_and_the_spacing() -> None:
    cells = celulas(
        b"BT /F1 8 Tf 1 0 0 1 50 700 Tm q /F1 16 Tf 4 Tc 50 Tz 2 0 0 2 0 0 cm Q (AB) Tj ET"
    )

    assert cells == [Celula(-700.0, 50.0, 58.0, "AB")]


def test_text_in_a_font_that_is_not_read_comes_out_as_replacement_characters() -> None:
    for fonte in (SEM_LARGURAS, OUTRA_CODIFICACAO):
        (cell,) = celulas(b"BT /F1 8 Tf 1 0 0 1 50 700 Tm (Um) Tj ET", fonte)

        assert cell.texto == ILEGIVEL_CHAR * 2


def test_accented_letters_are_those_of_the_encoding_of_the_font() -> None:
    (cell,) = celulas(
        b"BT /F1 8 Tf 1 0 0 1 50 700 Tm (" + "CÓD Ílhavo".encode("cp1252") + b") Tj ET"
    )

    assert cell.texto == "CÓD Ílhavo"


def test_a_page_without_text_has_no_cells() -> None:
    assert celulas(b"0 0 10 10 re f") == []


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"not a PDF", "mapa.pdf: not a PDF this reader takes"),
        (pdf(), "mapa.pdf: 0 pages"),
        (pdf(b"BT (Um) Tj ET"), "mapa.pdf: page 1: text drawn with no font"),
        (pdf(b"BT /F1 8 Tf 1 2 3 Tm (Um) Tj ET"), "mapa.pdf: page 1: a text operator with 3"),
    ],
)
def test_what_cannot_be_read_fails(content: bytes, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        celulas_das_paginas(content, "mapa.pdf")


def test_what_the_file_says_is_not_kept_with_the_error() -> None:
    with pytest.raises(ParseError) as error:
        celulas_das_paginas(pdf(b"BT /F1 8 Tf (FICTICIA) Tc (Um) Tj ET"), "mapa.pdf")

    assert str(error.value) == "mapa.pdf: not a PDF this reader takes"
    assert error.value.__cause__ is None and error.value.__suppress_context__


def test_an_image_may_be_drawn_and_a_form_may_not() -> None:
    stream = b"q /X1 Do Q BT /F1 8 Tf 1 0 0 1 50 700 Tm (Um) Tj ET"
    image = b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /Length 0 >>"
    form = b"<< /Type /XObject /Subtype /Form /BBox [0 0 1 1] /Length 0 >>"

    (page,) = celulas_das_paginas(pdf(stream, desenho=image), "mapa.pdf")
    assert [cell.texto for cell in page] == ["Um"]
    with pytest.raises(ParseError, match="mapa.pdf: page 1: a form drawn in the page"):
        celulas_das_paginas(pdf(stream, desenho=form), "mapa.pdf")


def test_a_page_with_more_than_a_page_holds_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf_celulas, "MAX_GLIFOS", 5)
    with pytest.raises(ParseError, match="mapa.pdf: page 1: more than 5 glyphs"):
        celulas(b"BT /F1 8 Tf 1 0 0 1 50 700 Tm (Pessoa Um) Tj ET")

    monkeypatch.setattr(pdf_celulas, "MAX_PILHA", 2)
    with pytest.raises(ParseError, match="mapa.pdf: page 1: more than 2 graphics states saved"):
        celulas(b"q q q BT /F1 8 Tf (Um) Tj ET Q Q Q")

    wide = FONTE.replace(b" ".join([b"500"] * 224), b" ".join([b"500"] * 257))
    with pytest.raises(ParseError, match="mapa.pdf: page 1: a font with 257 widths"):
        celulas(b"BT /F1 8 Tf (Um) Tj ET", wide)


def test_a_file_with_too_many_pages_or_cells_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = b"BT /F1 8 Tf 1 0 0 1 50 700 Tm [(Um) -3000 (Dois) -3000 (Tres)] TJ ET"
    monkeypatch.setattr(pdf_celulas, "MAX_PAGINAS", 2)
    with pytest.raises(ParseError, match="mapa.pdf: 3 pages"):
        celulas_das_paginas(pdf(stream, stream, stream), "mapa.pdf")

    monkeypatch.setattr(pdf_celulas, "MAX_CELULAS", 5)
    with pytest.raises(ParseError, match="mapa.pdf: 6 cells of text"):
        celulas_das_paginas(pdf(stream, stream), "mapa.pdf")


def test_the_gap_that_parts_two_cells_may_be_told() -> None:
    conteudo = pdf(b"BT /F1 8 Tf 1 0 0 1 50 700 Tm [(12) -800 (34)] TJ ET")

    assert [textos(page) for page in celulas_das_paginas(conteudo, "mapa.pdf")] == [["12 34"]]
    assert [textos(p) for p in celulas_das_paginas(conteudo, "mapa.pdf", 330.0)] == [["12", "34"]]


def codificada(differences: bytes, base: bytes = b"") -> bytes:
    """Return the font with an encoding of its own, which names some of its glyphs."""
    return FONTE.replace(
        b"/WinAnsiEncoding", b"<< /Type /Encoding %b /Differences [%b] >>" % (base, differences)
    )


def test_a_font_may_name_its_glyphs_one_by_one() -> None:
    stream = b'BT /F1 8 Tf 1 0 0 1 50 700 Tm (!"#A) Tj ET'
    named = b"33 /Eacute /v /bullet"

    (cell,) = celulas(stream, codificada(named))
    assert cell.texto == f"Év•{ILEGIVEL_CHAR}"
    (cell,) = celulas(stream, codificada(named, b"/BaseEncoding /WinAnsiEncoding"))
    assert cell.texto == "Év•A"
    (cell,) = celulas(stream, codificada(b"33 /g17", b"/BaseEncoding /WinAnsiEncoding"))
    assert cell.texto == f'{ILEGIVEL_CHAR}"#A'

    with pytest.raises(ParseError, match="a glyph beyond its bytes"):
        celulas(stream, codificada(b"255 /A /B"))
