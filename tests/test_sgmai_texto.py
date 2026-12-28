"""Tests of the parser for the fixed-width text archives of the European elections."""

from __future__ import annotations

import dataclasses
import io
import zipfile
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import write_manifest, write_xlsx
from test_sgmai_ar import comparison

from eleicoes_pt import catalogue, cne_mapa_nacional, sgmai_texto
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import BuildError, build
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.sgmai_texto import (
    LEGENDA,
    NOTA_DOCUMENTOS,
    NOTA_LEGENDA,
    NOTA_MANDATOS,
    NOTA_SEM_DATA,
    parse_arquivo,
)
from eleicoes_pt.validate import passou, validate

P1987, P1999 = "pe-1987-07-19", "pe-1999-06-13"
D1987, D1999 = date(1987, 7, 19), date(1999, 6, 13)
Lista = tuple[str, int, int]
LISTAS: tuple[Lista, ...] = (("AAA", 30, 0), ("PCTP/MRPP", 25, 0))


def antigo(
    code: str,
    name: str,
    figures: Sequence[object] = (100, 60, 2, 3),
    lists: Sequence[Lista] = LISTAS,
    msg: str = "000",
    extra: str = "0",
) -> str:
    """Return one record of 1987 to 1994, with the trailing spaces cut as in the files."""
    head = f"{code:<6}{name:<30}{msg:<3}{'0':<3}{'0':<4}{extra:<3}"
    numbers = "".join(f"{value!s:<7}" for value in figures)
    groups = "".join(f"{sigla:<9}{votos:<7}{seats:<3}" for sigla, votos, seats in lists)
    return (head + numbers + groups).rstrip()


def novo(
    code: str,
    kind: str,
    name: str,
    figures: Sequence[int] = (100, 60, 2, 3),
    lists: Sequence[Lista] = LISTAS,
    msg: str = "000",
    seats: tuple[int, int] = (0, 0),
    day: str = "130699",
    election: str = "PE ",
    announced: int | None = None,
) -> str:
    """Return one record of 1999: 820 characters, numbers padded with zeros."""
    inscritos, votantes, brancos, nulos = figures
    head = f"{code}99{kind}{election}{day} {name:<40}{msg}000{0:04d}{seats[0]:03d}{seats[1]:03d}"
    numbers = f"{inscritos:07d}{votantes:07d}00000{brancos:07d}00000{nulos:07d}00000"
    count = f"{len(lists) if announced is None else announced:02d}"
    groups = "".join(f"{sigla:<15}{votos:07d}00000{won:03d}00000" for sigla, votos, won in lists)
    return (head + numbers + count + groups).ljust(820)


def arquivo(**members: str | Sequence[str]) -> bytes:
    """Return a ZIP archive; a member given as lines gets the line ends of the files."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in members.items():
            text = content if isinstance(content, str) else "\r\n".join([*content, ""])
            archive.writestr(name.replace("__", "."), text.encode("cp850"))
    return buffer.getvalue()


PAIS = antigo(
    "230000", "TOTAL NO PAIS", (300, 180, 6, 9), (("AAA", 90, 2), ("PCTP/MRPP", 75, 1)), "100"
)
DISTRITOS = [
    antigo("110000", "LISBOA", (200, 120, 4, 6), (("AAA", 60, 0), ("PCTP/MRPP", 50, 0))),
    antigo("190000", "R. A. ACORES", (100, 60, 2, 3)),
    PAIS,
]
CONCELHOS = [
    antigo("111000", "OEIRAS", (200, 120, 4, 6), (("AAA", 60, 0), ("PCTP/MRPP", 50, 0))),
    antigo("210100", "LAGOA"),
    antigo(
        "190100", "ANGRA DO HEROISMO", (0, 0, 0, 0), (("AAA", 0, 0), ("PCTP/MRPP", 0, 0)), "600"
    ),
]
FREGUESIAS = [
    antigo("111001", "AMADORA"),
    antigo("111002", "BARCARENA"),
    antigo("111003", "QUELUZ", (0, 0, 0, 0), (), "500"),
    antigo("210101", "AGUA DE PAU"),
]


def de_1987(**changed: Sequence[str]) -> bytes:
    members = {"Pe87d__txt": DISTRITOS, "Pe87c__txt": CONCELHOS, "Pe87f__txt": FREGUESIAS}
    return arquivo(**(members | changed))


def de_1999(*records: str, **more: str) -> bytes:
    lines = records or (
        novo(
            "000000",
            "P",
            "TOTAL PAIS",
            (300, 180, 6, 9),
            (("AAA", 90, 0), ("B.E.", 75, 0)),
            "100",
            (25, 25),
        ),
        novo("110000", "D", "LISBOA", (200, 120, 4, 6), (("AAA", 60, 0), ("B.E.", 50, 0))),
        novo("190000", "R", "ACORES", lists=(("AAA", 30, 0), ("B.E.", 25, 0))),
        novo("111000", "C", "OEIRAS", (200, 120, 4, 6), (("AAA", 60, 0), ("B.E.", 50, 0)), "006"),
        novo("111001", "F", "AMADORA", lists=(("AAA", 30, 0), ("B.E.", 25, 0))),
        novo("111003", "F", "QUELUZ", (0, 0, 0, 0), (), "500"),
    )
    return arquivo(**{"  ELPE": lines}, **more)


def ler(content: bytes, ato_id: str = P1987, dia: date = D1987, orgao: str = "PE") -> Parsed:
    return parse_arquivo(content, ato_id=ato_id, data_ato=dia, orgao=orgao, origem="pe.zip")


def test_the_three_members_give_every_level() -> None:
    parsed = ler(de_1987())
    rows = {(r.nivel, r.codigo): r for r in parsed.resultados}
    assert sorted(rows) == [
        ("concelho", "111000"),
        ("concelho", "190100"),
        ("concelho", "210100"),
        ("distrito", "110000"),
        ("freguesia", "111001"),
        ("freguesia", "111002"),
        ("freguesia", "210101"),
        ("pais", "230000"),
        ("regiao", "190000"),
    ]
    country = rows["pais", "230000"]
    assert (country.inscritos, country.votantes, country.brancos, country.nulos) == (300, 180, 6, 9)
    assert (country.nome, country.mandatos, country.mensagem) == (
        "TOTAL NO PAIS",
        None,
        LEGENDA["100"],
    )
    assert country.fonte_local == "pe.zip:Pe87d.txt!3"
    assert rows["concelho", "190100"].mensagem == "NÃO HOUVE VOTAÇÃO"
    assert rows["freguesia", "111001"].fonte_local == "pe.zip:Pe87f.txt!1"
    # Seats are read on the national record only; elsewhere the zeros are not seats.
    seats = {(o.nivel, o.sigla): (o.votos, o.mandatos) for o in parsed.opcoes}
    assert seats["pais", "AAA"] == (90, 2)
    assert seats["pais", "PCTP/MRPP"] == (75, 1)
    assert seats["distrito", "AAA"] == (60, None)
    assert seats["freguesia", "PCTP/MRPP"] == (25, None)
    assert parsed.notas == {
        "nota legenda": NOTA_LEGENDA,
        "nota data": NOTA_SEM_DATA,
        "mensagem 100": LEGENDA["100"],
        "mensagem 600": LEGENDA["600"],
    }


def test_the_record_of_1999_says_what_it_is() -> None:
    parsed = ler(de_1999(pe99msg__doc="x"), P1999, D1999)
    rows = {(r.nivel, r.codigo): r for r in parsed.resultados}
    assert sorted(rows) == [
        ("concelho", "111000"),
        ("distrito", "110000"),
        ("freguesia", "111001"),
        ("pais", "000000"),
        ("regiao", "190000"),
    ]
    assert rows["pais", "000000"].mandatos == 25
    assert rows["pais", "000000"].fonte_local == "pe.zip:ELPE!1"
    assert rows["concelho", "111000"].mensagem == LEGENDA["006"]
    assert rows["regiao", "190000"].nome == "ACORES"
    # Every seat is still to be allotted: the zeros of the lists are not seats.
    assert {o.mandatos for o in parsed.opcoes} == {None}
    assert parsed.notas["nota mandatos"] == NOTA_MANDATOS.format(total=25, por_atribuir=25)
    assert parsed.notas["nota documentos"] == NOTA_DOCUMENTOS.format(nomes="pe99msg.doc")
    assert "nota data" not in parsed.notas

    allotted = ler(
        de_1999(
            novo("000000", "P", "TOTAL PAIS", lists=(("AAA", 30, 2), ("B.E.", 25, 1)), seats=(3, 0))
        ),
        P1999,
        D1999,
    )
    assert [(o.sigla, o.mandatos) for o in allotted.opcoes] == [("AAA", 2), ("B.E.", 1)]
    assert "nota mandatos" not in allotted.notas


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"not a zip", "not a ZIP archive"),
        (arquivo(), "0 members in the archive"),
        (arquivo(**{f"Pe87{n}__txt": "x" for n in "abcdefghi"}), "9 members in the archive"),
        (de_1987(leia__me="x"), "unexpected member 'leia.me'"),
        (arquivo(Pe89d__txt=DISTRITOS), "the member 'Pe89d.txt' is not for 1987"),
        (arquivo(Pe87d__txt=DISTRITOS, Pe87c__txt=CONCELHOS), "expected the members c, d and f"),
        (de_1987(Pe87f__txt=[]), "Pe87f.txt: no records"),
        (de_1987(Pe87f__txt=["111001AMADORA"]), "a record of 13 characters"),
        (de_1987(Pe87f__txt=[FREGUESIAS[0] + "    X"]), "a record of 118 characters"),
        (de_1987(Pe87f__txt=[antigo("11100", "AMADORA")]), "'11100 ' is not a territory code"),
        (de_1987(Pe87f__txt=[antigo("111000", "AMADORA")]), "111000 is not a freguesia code"),
        (de_1987(Pe87c__txt=[antigo("111001", "OEIRAS")]), "111001 is not a concelho code"),
        (de_1987(Pe87d__txt=[antigo("111000", "LISBOA")]), "111000 is not a distrito code"),
        (de_1987(Pe87f__txt=[antigo("111001", "AMADORA", msg="900")]), "unknown message '900'"),
        (
            de_1987(Pe87f__txt=[antigo("111001", "AMADORA", msg="500")]),
            "figures on a territory that did not exist",
        ),
        (de_1987(Pe87f__txt=[FREGUESIAS[0], FREGUESIAS[0]]), "code 111001 appears twice"),
        (
            de_1987(
                Pe87f__txt=[antigo("111001", "AMADORA", lists=(("AAA", 30, 0), ("AAA", 25, 0)))]
            ),
            "list 'AAA' appears twice",
        ),
        (
            de_1987(Pe87f__txt=[antigo("111001", "AMADORA", lists=(("", 30, 0), ("B", 25, 0)))]),
            "votes without the name of a list",
        ),
        (
            de_1987(Pe87f__txt=[antigo("111001", "AMADORA", lists=(("AAA", 30, 1),))]),
            "1 seats printed where none are allotted",
        ),
        (de_1987(Pe87f__txt=[antigo("111001", "AMADORA", (100, "6x", 2, 3))]), "is not a count"),
        (de_1987(Pe87f__txt=[antigo("111001", "AMADORA", extra="2")]), "unexpected value '2  '"),
        (de_1987(Pe87d__txt=DISTRITOS[:2]), "expected one national record"),
        (de_1987(Pe87c__txt=[CONCELHOS[0]], Pe87d__txt=[PAIS, PAIS]), "code 230000 appears twice"),
        (
            de_1987(
                Pe87d__txt=[PAIS, antigo("220000", "TOTAL NO PAIS")],
            ),
            "expected one national record",
        ),
        (
            de_1987(
                Pe87d__txt=[antigo("230000", "TOTAL NO PAIS", (0, 0, 0, 0), (), "500")],
                Pe87c__txt=[antigo("111000", "OEIRAS", (0, 0, 0, 0), (), "500")],
                Pe87f__txt=[FREGUESIAS[2]],
            ),
            "no data records",
        ),
    ],
)
def test_unexpected_archives_of_the_old_layout_fail(content: bytes, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler(content)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (de_1999(leia__me="x"), "unexpected members \\['leia.me'\\]"),
        (de_1999("x" * 819), "a record of 819 characters, not 820"),
        (de_1999(novo("000000", "P", "TOTAL PAIS", day="120694")), "is of 'PE' on '120694'"),
        (de_1999(novo("000000", "P", "TOTAL PAIS", election="AR ")), "is of 'AR' on '130699'"),
        (de_1999(novo("000000", "X", "TOTAL PAIS")), "unknown kind of row 'X'"),
        (de_1999(novo("000000", "P", "TOTAL PAIS", announced=3)), "03 lists announced, 2 printed"),
        (
            de_1999(
                novo("000000", "P", "TOTAL PAIS", announced=0, lists=())[:118] + "xx" + " " * 700
            ),
            "is not a count",
        ),
        (
            de_1999(novo("110000", "D", "LISBOA", seats=(2, 0))),
            "seats printed on a distrito record",
        ),
        (de_1999(novo("000000", "P", "TOTAL PAIS", seats=(25, 3))), "3 of 25 seats still to be"),
        (
            de_1999(novo("000000", "P", "TOTAL PAIS", lists=(("AAA", 55, 1),), seats=(25, 25))),
            "1 seats printed where none are allotted",
        ),
        (de_1999(novo("110000", "D", "LISBOA")), "expected one national record"),
    ],
)
def test_unexpected_archives_of_the_1999_layout_fail(content: bytes, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        ler(content, P1999, D1999)


def test_archives_are_read_within_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ParseError, match="unknown organ 'AR'"):
        ler(de_1987(), orgao="AR")
    monkeypatch.setattr(sgmai_texto, "MAX_BYTES", 100)
    with pytest.raises(ParseError, match="unexpected member 'Pe87d.txt'"):
        ler(de_1987())
    # A member that says it is small and is not.
    lying = io.BytesIO()
    with zipfile.ZipFile(lying, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Pe87d.txt", b" " * 5000)
    forged = lying.getvalue().replace((5000).to_bytes(4, "little"), (50).to_bytes(4, "little"))
    with pytest.raises(ParseError, match="cannot read the member|is too large"):
        ler(forged)


def test_a_damaged_member_is_a_layout_error() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Pe87d.txt", b" " * 5000)
        info = archive.infolist()[0]
    damaged = bytearray(buffer.getvalue())
    start = info.header_offset + 30 + len(info.filename)
    damaged[start : start + info.compress_size] = b"\xff" * info.compress_size
    with pytest.raises(ParseError, match="cannot read the member 'Pe87d.txt'"):
        ler(bytes(damaged))


def test_the_members_together_are_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sgmai_texto, "MAX_TOTAL", 100)
    with pytest.raises(ParseError, match="the archive unpacks to more than 100 bytes"):
        ler(de_1987())


def test_the_deputies_only_a_list_names_are_tied_to_the_whole_vote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item, lista = "sgmai/pe/1987/pe-1987-07-19_sgmai.zip", "cne/pe/1987-07-19/relacao_deputados.pdf"
    source = catalogue.SourceFile(
        P1987, catalogue.RELACAO_NACIONAL, "https://www.cne.pt/x.pdf", lista, "CNE"
    )
    monkeypatch.setattr(catalogue, "CATALOGUE", (*catalogue.CATALOGUE, source))
    names = [f"Pessoa {chr(65 + n)}fictícia" for n in range(24)]
    text = [
        "Eleição realizada em 19 de Julho de 1987",
        "Partido Fictício (AAA)",
        *names[:21],
        "Outro Partido Fictício (PCTP/MRPP)",
        *names[21:],
    ]
    monkeypatch.setattr(
        cne_mapa_nacional, "texto_das_paginas", lambda _conteudo, _origem: ["\n".join(text)]
    )
    index = "ine/codigos_1960_2021.xlsx"
    raw = tmp_path / "raw"
    for path in (item, lista, index):
        (raw / path).parent.mkdir(parents=True, exist_ok=True)
    (raw / item).write_bytes(de_1987())
    (raw / lista).write_bytes(b"%PDF-")
    write_xlsx(raw / index, {"Compara": comparison()})
    write_manifest(tmp_path, {path: raw / path for path in (item, lista, index)})
    changed = dataclasses.replace(
        ATOS[P1987], concelhos=3, freguesias=3, territorio_data=date(1981, 12, 31)
    )
    monkeypatch.setitem(ATOS, P1987, changed)

    build(P1987, tmp_path)

    rows = pq.read_table(tmp_path / "processed" / P1987 / "candidatura.parquet").to_pylist()
    assert len(rows) == 24
    assert {(row["territorio_id"], row["eleito"], row["efetivo"]) for row in rows} == {
        ("TOTAL", True, None)
    }
    results = validate(P1987, tmp_path)
    assert passou(results)
    found = {r.id: r for r in results}
    # The country gives two seats to one list and one to the other: both are said.
    assert found["deputados-mandatos"].linhas == [("PE", "AAA", 2, 21), ("PE", "PCTP/MRPP", 1, 3)]
    assert found["candidatos-sem-lista"].linhas == []
    assert found["listas-sem-candidatos"].linhas == []


def test_an_act_is_built_and_validated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    item = "sgmai/pe/1987/pe-1987-07-19_sgmai.zip"
    (tmp_path / "raw" / item).parent.mkdir(parents=True)
    (tmp_path / "raw" / item).write_bytes(de_1987())
    list_path = tmp_path / "raw" / "ine" / "codigos_1960_2021.xlsx"
    list_path.parent.mkdir(parents=True)
    write_xlsx(list_path, {"Compara": comparison()})
    write_manifest(
        tmp_path, {item: tmp_path / "raw" / item, "ine/codigos_1960_2021.xlsx": list_path}
    )
    changed = dataclasses.replace(
        ATOS[P1987], concelhos=3, freguesias=3, territorio_data=date(1981, 12, 31)
    )
    monkeypatch.setitem(ATOS, P1987, changed)

    build(P1987, tmp_path)

    def table(name: str) -> list[dict[str, object]]:
        return pq.read_table(tmp_path / "processed" / P1987 / f"{name}.parquet").to_pylist()

    source = next(f for f in table("fonte") if f["fonte_id"] == f"{P1987}/sgmai")
    assert source["titulo"] == "Resultados eleitorais — Parlamento Europeu"
    ties = {a["codigo_fonte"]: (a["territorio_id"], a["metodo"]) for a in table("territorio_alias")}
    assert ties["230000"] == ("PT", "agregado")
    assert ties["190000"] == ("PT-20", "agregado")
    assert ties["210100"] == ("290100", "codigo-1970")
    assert ties["111002"] == ("111002", "codigo")
    seats = {
        o["sigla"]: o["mandatos"] for o in table("resultado_opcao") if o["territorio_id"] == "PT"
    }
    assert seats == {"AAA": 2, "PCTP/MRPP": 1}
    notes = {n["marcador"]: n["texto"] for n in table("fonte_nota")}
    assert notes["legenda"] == NOTA_LEGENDA
    assert notes["100"] == LEGENDA["100"]

    results = validate(P1987, tmp_path)
    assert passou(results)
    found = {r.id: r for r in results}
    assert found["cobertura"].linhas == []
    assert found["soma-votos"].linhas == []

    small = tuple(
        dataclasses.replace(entry, max_bytes=10) if entry.path == item else entry
        for entry in catalogue.CATALOGUE
    )
    monkeypatch.setattr(catalogue, "CATALOGUE", small)
    with pytest.raises(BuildError, match="larger than the 10 bytes allowed"):
        build(P1987, tmp_path)
