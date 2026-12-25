"""Tests of the parser for the official maps of the national referendums."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import write_manifest, write_xlsx
from test_sgmai_ar import comparison

from eleicoes_pt import cne_mapa_referendo
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import build
from eleicoes_pt.cne_mapa_referendo import NOTA_REGIONAL, parse_mapa
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.validate import passou, validate

R1998, D1998 = "ref-1998-11-08", date(1998, 11, 8)
ITEM = "cne/ref/1998/resultados_rn_4_98.pdf"
HEAD = "Eleitores Votantes Não votantes Votos brancos Votos nulos Votos válidos Sim Não"
FIGURAS = "8 640 026 4 157 447 48,12 4 482 579 51,88 96 501 2,32 76 395 1,84 3 984 551 95,84 1 453 749 36,48 2 530 802 63,52"
REGIAO = "442 902 199 308 45,00 243 594 55,00 6 376 3,20 4 811 2,41 188 121 94,39 58 416 31,05 129 705 68,95"


def pdf(*pages: Sequence[str]) -> bytes:
    """Return a PDF with one line of text for each string, in the given pages."""
    objects: list[bytes] = [b"", b""]  # the catalogue and the page tree, written last
    kids: list[int] = []
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    objects.append(font)  # object 3
    for lines in pages:
        text = [b"BT /F1 8 Tf 30 800 Td 10 TL"]
        for line in lines:
            raw = line.encode("cp1252")
            for mark in (b"\\", b"(", b")"):
                raw = raw.replace(mark, b"\\" + mark)
            text.append(b"(" + raw + b") Tj T*")
        stream = b"\n".join([*text, b"ET"])
        objects.append(b"<< /Length %d >>\nstream\n%b\nendstream" % (len(stream), stream))
        content = len(objects)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R "
            b"/Resources << /Font << /F1 3 0 R >> >> >>" % content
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


def mapa(
    *,
    numero: str = "Mapa Oficial n.o 2/98",
    quando: str = "nacional de 28 de Junho de 1998:",
    figuras: Sequence[str] = (
        "8 496 089 2 709 503 31,9 5 786 586 68,1 29 057 1,0 15 562 0,6 2 664 884 98,4 1 308 130 49,1 1 356 754 50,9",
    ),
) -> bytes:
    return pdf(
        [
            "3856 DIÁRIO DA REPÚBLICA — I SÉRIE-A N.o 183 — 10-8-1998",
            "Outro acto, de 12 345 unidades e 3,5 por cento.",
            "COMISSÃO NACIONAL DE ELEIÇÕES",
            numero,
            "Nos termos do artigo 170. o da Lei n. o 15-A/98, de 3 de Abril, publica-se o mapa com o resultado do referendo",
            quando,
            HEAD,
            "N.o %N . o %N . o %N . o %N . o %N . o %N . o %",
            *figuras,
            "N.o — número de votos.",
            "Comissão Nacional de Eleições, 21 de Julho de 1998. — O Presidente, Pessoa Ficticia 0001.",
        ]
    )


def de_novembro(nacional: Sequence[str] = (FIGURAS,), regional: Sequence[str] = (REGIAO,)) -> bytes:
    return pdf(
        [
            "Mapa Oficial n.o 4/98",
            "publica-se o mapa com o resultado do referendo",
            "nacional de 8 de Novembro de 1998:",
            "Pergunta de alcance nacional — «Concorda com a instituição em concreto das regiões administrativas?»",
            HEAD,
            *nacional,
            "Pergunta de alcance regional — «Concorda com a instituição em concreto da região administrativa da sua área",
            "de recenseamento eleitoral?»",
            "Região de Trás-os-Montes e Alto Douro",
            HEAD,
        ],
        [*regional, "Comissão Nacional de Eleições, 10 de Dezembro de 1998."],
    )


def ler(content: bytes, dia: date = date(1998, 6, 28), orgao: str = "REF") -> Parsed:
    return parse_mapa(content, ato_id="ref", data_ato=dia, orgao=orgao, origem="mapa.pdf")


def test_the_map_gives_the_country() -> None:
    parsed = ler(mapa())
    (row,) = parsed.resultados
    assert (row.nivel, row.codigo, row.nome) == ("pais", "", "Total nacional")
    assert (row.inscritos, row.votantes, row.brancos, row.nulos) == (8496089, 2709503, 29057, 15562)
    assert (row.mandatos, row.mensagem, row.fonte_local) == (None, None, "mapa.pdf")
    assert [(o.sigla, o.votos, o.mandatos) for o in parsed.opcoes] == [
        ("Sim", 1308130, None),
        ("Não", 1356754, None),
    ]
    assert parsed.notas == {"apuramento": "definitivo", "nota mapa": "Mapa Oficial n.º 2/98"}


def test_electors_and_voters_are_told_apart_by_the_non_voters() -> None:
    # Four groups of three digits: only one split leaves the non-voters printed.
    parsed = ler(mapa(figuras=[REGIAO]))
    (row,) = parsed.resultados
    assert (row.inscritos, row.votantes, row.brancos, row.nulos) == (442902, 199308, 6376, 4811)
    with pytest.raises(ParseError, match="0 ways to tell electors from voters"):
        ler(mapa(figuras=[REGIAO.replace("243 594", "243 595")]))
    # 1 000 and 1, or 1 and 0 001: a group of a count never starts it with a zero.
    small = "1 000 1 0,1 999 99,9 0 0,0 0 0,0 1 100,0 1 100,0 0 0,0"
    (row,) = ler(mapa(figuras=[small])).resultados
    assert (row.inscritos, row.votantes, row.brancos) == (1000, 1, 0)


def test_the_map_with_two_questions_gives_the_national_one() -> None:
    parsed = ler(de_novembro(), D1998)
    (row,) = parsed.resultados
    assert (row.inscritos, row.votantes) == (8640026, 4157447)
    assert [o.votos for o in parsed.opcoes] == [1453749, 2530802]
    assert parsed.notas["nota pergunta"] == (
        "Concorda com a instituição em concreto das regiões administrativas?"
    )
    assert parsed.notas["nota regional"] == NOTA_REGIONAL


@pytest.mark.parametrize(
    ("content", "dia", "message"),
    [
        (b"not a pdf", None, "not a PDF this reader takes"),
        (pdf(), None, "0 pages"),
        (pdf(*[["x"]] * 5), None, "5 pages"),
        (mapa(numero="Mapa"), None, "0 official maps in the file"),
        (pdf(["Mapa Oficial n.o 1/98", "Mapa Oficial n.o 2/98"]), None, "2 official maps"),
        (mapa(quando="nacional de 1998:"), None, "does not say which referendum"),
        (mapa(quando="nacional de 28 de Junio de 1998:"), None, "does not say which referendum"),
        (mapa(quando="nacional de 31 de Junho de 1998:"), None, "a day that does not exist"),
        (mapa(), date(1998, 11, 8), "the map is of 1998-06-28, not 1998-11-08"),
        (mapa(figuras=[]), None, "0 rows of figures in the map"),
        (mapa(figuras=[FIGURAS, REGIAO]), None, "2 rows of figures in the map"),
        (mapa(figuras=["8 496 089 2 709 503 31,9 5 786 586 68,1"]), None, "2 percentages"),
        (mapa(figuras=[FIGURAS.replace("96 501", "96 50")]), None, "'96 50' is not a count"),
        (mapa(figuras=[FIGURAS.replace("96 501", "096 501")]), None, "'096 501' is not a count"),
        (mapa(figuras=[FIGURAS + " 12"]), None, "7 percentages|8 percentages"),
        (de_novembro(nacional=[]), D1998, "0 rows for the question put to the country"),
        (de_novembro(nacional=[FIGURAS, REGIAO]), D1998, "2 rows for the question"),
        (de_novembro(regional=[]), D1998, "1 rows for the question put to the country"),
        (
            pdf(
                [
                    "Mapa Oficial n.o 4/98",
                    "referendo nacional de 8 de Novembro de 1998:",
                    "Pergunta de alcance regional — «Concorda?»",
                    FIGURAS,
                    REGIAO,
                ]
            ),
            D1998,
            "the question put to the whole country is missing",
        ),
    ],
)
def test_unexpected_maps_fail(content: bytes, dia: date | None, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler(content, dia or date(1998, 6, 28))


@pytest.mark.parametrize(
    "error",
    [
        NotImplementedError("filter"),
        IndexError("object"),
        AttributeError("None"),
        KeyError("/Root"),
    ],
)
def test_what_the_library_cannot_read_is_a_layout_error(
    error: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    def reader(_: object) -> object:
        raise error

    monkeypatch.setattr(cne_mapa_referendo, "PdfReader", reader)
    with pytest.raises(ParseError, match="mapa.pdf: not a PDF this reader takes"):
        ler(mapa())


def test_the_text_of_a_map_is_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cne_mapa_referendo, "MAX_TEXTO", 100)
    with pytest.raises(ParseError, match="characters of text, more than a map has"):
        ler(mapa())


def test_other_organs_are_refused() -> None:
    with pytest.raises(ParseError, match="unknown organ 'AR'"):
        ler(mapa(), orgao="AR")
    assert cne_mapa_referendo.MAX_PAGINAS == 4


def test_an_act_with_the_country_alone_is_built_and_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "raw" / ITEM).parent.mkdir(parents=True)
    (tmp_path / "raw" / ITEM).write_bytes(de_novembro())
    list_path = tmp_path / "raw" / "ine" / "codigos_1960_2021.xlsx"
    list_path.parent.mkdir(parents=True)
    write_xlsx(list_path, {"Compara": comparison()})
    write_manifest(
        tmp_path, {ITEM: tmp_path / "raw" / ITEM, "ine/codigos_1960_2021.xlsx": list_path}
    )

    changed = dataclasses.replace(ATOS[R1998], territorio_data=date(1981, 12, 31))
    monkeypatch.setitem(ATOS, R1998, changed)

    build(R1998, tmp_path)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(tmp_path / "processed" / R1998 / f"{name}.parquet").to_pylist()

    (source,) = (f for f in table("fonte") if f["fonte_id"] == f"{R1998}/cne-mapa-referendo")
    assert source["titulo"] == "Mapa oficial dos resultados do referendo nacional"
    assert source["apuramento"] == "definitivo"
    (row,) = table("resultado")
    assert (row["territorio_id"], row["nivel"], row["inscritos"]) == ("PT", "pais", 8640026)
    assert {o["sigla"]: o["votos"] for o in table("resultado_opcao")} == {
        "Sim": 1453749,
        "Não": 2530802,
    }
    notes = {n["marcador"]: n["texto"] for n in table("fonte_nota")}
    assert notes["regional"] == NOTA_REGIONAL
    assert str(notes["pergunta"]).startswith("Concorda com a instituição")
    results = validate(R1998, tmp_path)
    assert passou(results)
    found = {r.id: r for r in results}
    assert found["cobertura"].linhas == []
    assert found["soma-votos"].linhas == []
