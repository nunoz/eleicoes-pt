"""Tests of the reader of those elected in the official map of 2005, and of how it is built."""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
import yaml
from conftest import pilot_data, write_manifest
from test_cne_mapa_al_tabelas import Pagina, desenhar, quadros_dos_eleitos

from eleicoes_pt import catalogue
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import BuildError, build
from eleicoes_pt.cne_mapa_al_eleitos import parse_mapa, parse_paginas
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.validate import passou, validate

ATO, DIA = "al-2005-10-09", date(2005, 10, 9)
ITEM = "cne/al/2005/mapa_oficial.pdf"
TITULO = (
    "Mapa Oficial n.º 1-A/2006:",
    "Mapa oficial do resultado das eleições para os",
    "órgãos das autarquias locais de 9 de Outubro",
    "de 2005 ..........",
)
JORNAL = "Diário da República — I Série-B N.º 26 — 6 de Fevereiro de 2006 910-(20)"
QUADROS = (
    "ASSEMBLEIA MUNICIPAL CÂMARA MUNICIPAL ASSEMBLEIA DE FREGUESIA",
    "INSCRITOS 1000 INSCRITOS 1000 INSCRITOS 500",
    "• Ver em ELEITOS legenda com denominação",
    "ASSEMBLEIA DE FREGUESIA ASSEMBLEIA DE FREGUESIA",
    "PSXXXXXX 300 60,00 4 PSXXXXXX 200 55,00 3",
)


def resultados(distrito: str, *concelhos: str) -> list[str]:
    """Return the pages of results of a district, which the reader of the text leaves alone."""
    lines = [f"DISTRITO: {distrito}"]
    for concelho in concelhos:
        lines += [f"CONCELHO: {concelho}", *QUADROS]
    return lines


AGUEDA = (
    "CONCELHO: ÁGUEDA",
    "ASSEMBLEIA MUNICIPAL",
    "Pessoa Ficticia Um PS",
    "Pessoa Ficticia Dois PPD/PSD",
    "Pessoa Ficticia Tres PS",
    "CÂMARA MUNICIPAL",
    "Pessoa Ficticia Quatro PPD/PSD",
    "Pessoa de Ficticia Cinco PS",
    "Assembleia de Freguesia :Agadão",
    "Pessoa Ficticia Seis III",
    "Pessoa Ficticia Sete PS",
    "Pessoa Ficticia Oito III",
    "III - Força para a Mudança da Freguesia de Agadão (FPM)",
    "Assembleia de Freguesia :Macieira de Alcoba",
    "PLENÁRIO DE CIDADÃOS",
    "Assembleia de Freguesia :Trofa",
    "Pessoa Ficticia Nove B.E.",
)
MAPA = (*TITULO, *resultados("AVEIRO", "ÁGUEDA"), "DISTRITO: AVEIRO", *AGUEDA)


def ler(*lines: str, dia: date = DIA) -> Parsed:
    parsed, _ = parse_paginas(["\n".join(lines)], ato_id=ATO, data_ato=dia, origem=ITEM)
    return parsed


def mapa_em_pdf(lines: Sequence[str], ato: str = ATO, dia: date = DIA) -> bytes:
    """Return the map as a file, with the tables of results its elected would come from.

    ``OITO`` stands for a sigla cut from the end of a name, which no table prints.
    """
    parsed, _ = parse_paginas(["\n".join(lines)], ato_id=ato, data_ato=dia, origem=ITEM)
    parsed.eleitos = [
        dataclasses.replace(e, sigla="PPD/PSD") if e.sigla == "OITO" else e for e in parsed.eleitos
    ]
    first = next(i for i, line in enumerate(lines) if line.startswith("DISTRITO"))
    is_elected = [
        i for i in range(len(lines) - 1) if lines[i + 1] == "ASSEMBLEIA MUNICIPAL"
    ]  # the first concelho with elected, under its district
    title: Pagina = [[(50.3, line)] for line in lines[:first]]
    elected: Pagina = [[(50.3, line)] for line in lines[is_elected[0] - 1 :]]
    return desenhar(title, *quadros_dos_eleitos(parsed), elected)


def eleitos(parsed: Parsed) -> list[tuple[str, str, str | None, int, str]]:
    return [(e.orgao, e.codigo, e.sigla, e.ordem, e.nome) for e in parsed.eleitos]


def test_the_elected_are_read_block_by_block_in_the_order_of_each_list() -> None:
    parsed = ler(*MAPA)

    assert eleitos(parsed) == [
        ("AM", "001", "PS", 1, "Pessoa Ficticia Um"),
        ("AM", "001", "PPD/PSD", 1, "Pessoa Ficticia Dois"),
        ("AM", "001", "PS", 2, "Pessoa Ficticia Tres"),
        ("CM", "001", "PPD/PSD", 1, "Pessoa Ficticia Quatro"),
        ("CM", "001", "PS", 1, "Pessoa de Ficticia Cinco"),
        ("AF", "001-0001", "III", 1, "Pessoa Ficticia Seis"),
        ("AF", "001-0001", "PS", 1, "Pessoa Ficticia Sete"),
        ("AF", "001-0001", "III", 2, "Pessoa Ficticia Oito"),
        ("AF", "001-0003", "B.E.", 1, "Pessoa Ficticia Nove"),
    ]
    assert {e.ato_id for e in parsed.eleitos} == {ATO}
    assert {e.fonte_local for e in parsed.eleitos} == {f"{ITEM}: page 1"}
    assert not parsed.resultados
    assert not parsed.opcoes


def test_each_heading_is_a_place_named_as_printed_and_numbered_by_its_position() -> None:
    parsed = ler(*MAPA)

    assert [(p.orgao, p.nivel, p.codigo, p.nome, p.pai, p.acima) for p in parsed.lugares] == [
        ("AM", "concelho", "001", "ÁGUEDA", None, "AVEIRO"),
        ("CM", "concelho", "001", "ÁGUEDA", None, "AVEIRO"),
        ("AF", "freguesia", "001-0001", "Agadão", "ÁGUEDA", "AVEIRO"),
        ("AF", "freguesia", "001-0002", "Macieira de Alcoba", "ÁGUEDA", "AVEIRO"),
        ("AF", "freguesia", "001-0003", "Trofa", "ÁGUEDA", "AVEIRO"),
    ]


def test_the_map_is_a_definitive_count() -> None:
    notas = ler(*MAPA).notas

    assert notas["apuramento"] == "definitivo"
    assert notas["nota plenarios"].startswith("1 freguesias com plenário")
    assert "dá 1 denominações" in notas["nota marcas"]


def test_a_sigla_cut_at_the_end_of_a_line_is_put_together() -> None:
    block = (
        "Pessoa Ficticia Longa de Nome Comprido PPD/",
        "PSD.CDS-PP",
        "Pessoa Ficticia Outra PPD/PSD.CDS-",
        "PP.PPM",
        "Pessoa Ficticia Partida em",
        "Duas Linhas PS",
        "Pessoa Ficticia Sozinha",
        "PCP-PEV",
    )
    parsed = ler(*MAPA, "Assembleia de Freguesia :Valongo do Vouga", *block)

    assert eleitos(parsed)[-4:] == [
        ("AF", "001-0004", "PPD/PSD.CDS-PP", 1, "Pessoa Ficticia Longa de Nome Comprido"),
        ("AF", "001-0004", "PPD/PSD.CDS-PP.PPM", 1, "Pessoa Ficticia Outra"),
        ("AF", "001-0004", "PS", 1, "Pessoa Ficticia Partida em Duas Linhas"),
        ("AF", "001-0004", "PCP-PEV", 1, "Pessoa Ficticia Sozinha"),
    ]


def test_a_sigla_is_taken_as_printed_glued_or_in_mixed_case() -> None:
    block = (
        "Pessoa Ficticia ColadaPPD/PSD.CDS-PP.MPT",
        "Pessoa Ficticia Minuscula PPD/PSd",
        "Pessoa Ficticia Maiuscula PPD/PSD",
    )
    parsed = ler(*MAPA, "Assembleia de Freguesia :Valongo do Vouga", *block)

    # The reader does not mend a sigla; the two spellings are one list to the order.
    assert eleitos(parsed)[-3:] == [
        ("AF", "001-0004", "PPD/PSD.CDS-PP.MPT", 1, "Pessoa Ficticia Colada"),
        ("AF", "001-0004", "PPD/PSd", 1, "Pessoa Ficticia Minuscula"),
        ("AF", "001-0004", "PPD/PSD", 2, "Pessoa Ficticia Maiuscula"),
    ]


def test_the_mark_of_an_independent_is_counted_and_not_kept() -> None:
    parsed = ler(
        *MAPA, "Assembleia de Freguesia :Valongo do Vouga", "Pessoa Ficticia Livre (IND) PS"
    )

    assert eleitos(parsed)[-1] == ("AF", "001-0004", "PS", 1, "Pessoa Ficticia Livre")
    assert parsed.notas["nota marcas"].startswith("O mapa assinala 1 eleitos como independentes")


def test_what_follows_a_legend_is_the_rest_of_it() -> None:
    block = (
        "Pessoa Ficticia Dez X",
        "X - Grupo de Cidadãos – “Unidos por",
        "Valongo”",
        "PPD/PSD.CDS-PP - “Juntos”",
    )
    lines = [*MAPA, "Assembleia de Freguesia :Valongo do Vouga", *block]
    parsed, legends = parse_paginas(["\n".join(lines)], ato_id=ATO, data_ato=DIA, origem=ITEM)

    assert eleitos(parsed)[-1] == ("AF", "001-0004", "X", 1, "Pessoa Ficticia Dez")
    assert legends["AF", "001-0004"] == {
        "X": "Grupo de Cidadãos – “Unidos por Valongo”",
        "PPD/PSD.CDS-PP": "“Juntos”",
    }
    assert "dá 3 denominações" in parsed.notas["nota marcas"]


def test_the_headers_of_the_journal_and_its_colophon_are_not_read() -> None:
    pages = [
        "\n".join((*TITULO, *resultados("AVEIRO", "ÁGUEDA"))),
        "\n".join((JORNAL, "DISTRITO: AVEIRO", *AGUEDA[:4])),
        "\n".join(("DIÁRIO DA REPÚBLICA — I SÉRIE-B N.º 26", "910-(21)", *AGUEDA[4:])),
        "DIÁRIO DA REPÚBLICA\nDepósito legal n.º 8814/85\nToda a correspondência",
    ]

    parsed, _ = parse_paginas(pages, ato_id=ATO, data_ato=DIA, origem=ITEM)

    assert len(parsed.eleitos) == 9
    assert [e.fonte_local for e in parsed.eleitos[:4]] == [
        f"{ITEM}: page 2",
        f"{ITEM}: page 2",
        f"{ITEM}: page 3",
        f"{ITEM}: page 3",
    ]


def test_the_groups_of_islands_of_the_elected_are_one_district_in_the_results() -> None:
    corvo = ("CONCELHO: CORVO", "ASSEMBLEIA MUNICIPAL", "Pessoa Ficticia Um PS")
    camara = ("CÂMARA MUNICIPAL", "Pessoa Ficticia Dois PS")
    parsed = ler(
        *TITULO,
        *resultados("AÇORES", "CORVO"),
        "DISTRITO: AÇORES - GRUPO OCIDENTAL",
        *corvo,
        *camara,
    )

    assert {p.acima for p in parsed.lugares} == {"AÇORES - GRUPO OCIDENTAL"}


def trocar(old: str, new: Sequence[str]) -> list[str]:
    """Return the lines of the map with one line replaced by others."""
    lines = list(MAPA)
    index = lines.index(old)
    lines[index : index + 1] = new
    return lines


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (trocar("CÂMARA MUNICIPAL", []), "a freguesia before the organs of its concelho"),
        (trocar("ASSEMBLEIA MUNICIPAL", ["CÂMARA MUNICIPAL"]), "CM where AM was expected"),
        (
            trocar("Assembleia de Freguesia :Trofa", ["Assembleia de Freguesia :Agadão"]),
            "heads two blocks",
        ),
        (trocar("PLENÁRIO DE CIDADÃOS", []), "must have names or be a plenary"),
        (
            trocar("PLENÁRIO DE CIDADÃOS", ["PLENÁRIO DE CIDADÃOS", "Pessoa Ficticia Dez PS"]),
            "a line under a plenary",
        ),
        (
            trocar("Pessoa Ficticia Sete PS", ["PLENÁRIO DE CIDADÃOS"]),
            "a plenary where no assembleia de freguesia begins",
        ),
        (trocar("Pessoa Ficticia Nove B.E.", ["Pessoa Ficticia Nove"]), "a line cut short"),
        (trocar("Pessoa Ficticia Nove B.E.", ["Pessoa B.E."]), "a line cut short"),
        (trocar("Pessoa Ficticia Nove B.E.", ["Pessoa Ficticia 9 B.E."]), "a line cut short"),
        (trocar("Pessoa Ficticia Nove B.E.", ["Ficticia"]), "neither a name nor a heading"),
        (
            trocar("Pessoa Ficticia Nove B.E.", ["Pessoa Ficticia Livre(IND) B.E."]),
            "brackets left in a name",
        ),
        (
            trocar("Pessoa Ficticia Nove B.E.", ["Pessoa Ficticia Livre (Ind) B.E."]),
            "brackets left in a name",
        ),
        (
            [*MAPA, "III - Lista de Cidadãos", "Pessoa Ficticia Dez PS"],
            "a name after the legend of its block",
        ),
        ([*MAPA, "III - Lista", "de Cidadãos", "Ficticia"], "a legend longer than one is"),
        ([*MAPA, "III - " + "Lista " * 25], "a legend longer than one is"),
        ([*MAPA, "III - Lista", "Lista " * 25], "a legend longer than one is"),
        ([*MAPA, "CONCELHO: ANADIA", "Pessoa Ficticia Dez PS"], "unexpected line after a concelho"),
        ([*MAPA, *AGUEDA], "are printed twice"),
        ([*MAPA, *resultados("AVEIRO", "ÁGUEDA")], "are printed twice"),
        (
            [*MAPA, *resultados("AVEIRO", "ANADIA")],
            "concelhos with results or elected, not both",
        ),
        ([*MAPA, "CONCELHO: ANADIA", "ASSEMBLEIA MUNICIPAL", "Pessoa Ficticia Dez PS"], "not both"),
        ([*TITULO, *AGUEDA], "a concelho before its district"),
        ([*TITULO, "DISTRITO: AVEIRO", *AGUEDA[1:]], "no elected in the map"),
        ([*TITULO, *resultados("AVEIRO", "ÁGUEDA")], "no elected in the map"),
        ([*MAPA[4:]], r"the map is of \[\], not of 2005-10-09"),
        (
            ["autarquias locais de 16 de Dezembro de 2001", *MAPA[4:]],
            r"the map is of \['2001-12-16'\]",
        ),
        (["autarquias locais de 9 de Brumário de 2005"], "unknown month"),
    ],
)
def test_unexpected_maps_fail_and_quote_no_name(lines: Sequence[str], message: str) -> None:
    with pytest.raises(ParseError, match=message) as error:
        ler(*lines)

    assert "Ficticia" not in str(error.value)
    assert "Pessoa" not in str(error.value)


def test_a_block_that_ends_the_map_without_its_camara_fails() -> None:
    with pytest.raises(ParseError, match="without both municipal organs"):
        ler(*TITULO, *resultados("AVEIRO", "ÁGUEDA"), "DISTRITO: AVEIRO", *AGUEDA[:5])


def test_the_file_gives_the_results_and_the_elected_of_each_heading() -> None:
    parsed = parse_mapa(mapa_em_pdf(MAPA), ato_id=ATO, data_ato=DIA, orgao="CM", origem=ITEM)

    assert eleitos(parsed) == eleitos(ler(*MAPA))
    assert {e.fonte_local for e in parsed.eleitos} == {f"{ITEM}: page 3"}
    assert {r.fonte_local for r in parsed.resultados} == {f"{ITEM}: page 2"}
    assert [(r.orgao, r.codigo, r.mandatos) for r in parsed.resultados] == [
        ("AM", "001", 3),
        ("CM", "001", 2),
        ("AF", "001-0001", 3),
        ("AF", "001-0002", None),
        ("AF", "001-0003", 1),
    ]
    assert [(o.sigla, o.denominacao) for o in parsed.opcoes if o.codigo == "001-0001"] == [
        ("III", "Força para a Mudança da Freguesia de Agadão (FPM)"),
        ("PS", None),
    ]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"not a PDF", "not a PDF this reader takes"),
        (desenhar(*([[[(50.3, "x")]]] * 1001)), "1001 pages"),
    ],
)
def test_what_cannot_be_read_fails(content: bytes, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse_mapa(content, ato_id=ATO, data_ato=DIA, orgao="CM", origem=ITEM)


# The same reader, built into an act: the pilot of 2017 with a map of its own.

A2017 = "al-2017-10-01"
ITEM_2017 = "cne/al/2017/eleitos.pdf"
OUTRA_FONTE = next(
    i.path for i in catalogue.CATALOGUE if i.group == A2017 and i.role.startswith("sgmai")
)


def test_the_shape_of_a_line_quotes_no_letter_of_any_alphabet() -> None:
    with pytest.raises(ParseError, match="neither a name nor a heading") as error:
        ler(*trocar("Pessoa Ficticia Nove B.E.", ["Šßłﬁ"]))

    assert str(error.value).endswith("'Xxxx'")


TITULO_2017 = "órgãos das autarquias locais de 1 de Outubro de 2017"
ELEITOS_2017 = (
    "DISTRITO: BEJA",
    "CONCELHO: ALJUSTREL",
    "ASSEMBLEIA MUNICIPAL",
    "Pessoa Ficticia Um PS",
    "Pessoa Ficticia Dois PCP-PEV",
    "CÂMARA MUNICIPAL",
    "Pessoa Ficticia Tres PS",
    "Assembleia de Freguesia :Ervidel",
    "Pessoa Ficticia Quatro PCP-PEV",
    "Assembleia de Freguesia :Aljustrel e Rio de Moinhos",
    "Pessoa Ficticia Cinco PS",
    "DISTRITO: CASTELO BRANCO",
    "CONCELHO: VILA DE REI",
    "ASSEMBLEIA MUNICIPAL",
    "Pessoa Ficticia Seis PPD/PSD",
    "CÂMARA MUNICIPAL",
    "Pessoa Ficticia Sete PPD/PSD",
    "Assembleia de Freguesia :Fundada",
    "Pessoa Ficticia Oito PPD/PSD",
    "Assembleia de Freguesia :S. João do Pezo",
    "PLENÁRIO DE CIDADÃOS",
    "DISTRITO: AÇORES - GRUPO OCIDENTAL",
    "CONCELHO: CORVO",
    "ASSEMBLEIA MUNICIPAL",
    "Pessoa Ficticia Nove PS",
    "CÂMARA MUNICIPAL",
    "Pessoa Ficticia Dez PS",
)
MAPA_2017 = (
    TITULO_2017,
    *resultados("BEJA", "ALJUSTREL"),
    *resultados("CASTELO BRANCO", "VILA DE REI"),
    *resultados("AÇORES", "CORVO"),
    *ELEITOS_2017,
)
CORRECAO = {
    "fonte": ITEM_2017,
    "nivel": "freguesia",
    "acima": "VILA DE REI",
    "nome": "S. João do Pezo",
    "territorio": "São João do Peso",
    "motivo": "O mapa escreve de outro modo.",
    "evidencia": "É a única freguesia do concelho sem bloco.",
}


def preparar(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    lines: Sequence[str] = MAPA_2017,
    correcoes: Sequence[dict[str, str]] = (CORRECAO,),
) -> Path:
    """Lay out the pilot of 2017 with a map of elected and the corrections of its headings."""
    data, concelhos, freguesias = pilot_data(root, "2017")
    item = catalogue.SourceFile(
        A2017, catalogue.MAPA_ELEITOS, "https://www.cne.pt/eleitos.pdf", ITEM_2017, "CNE"
    )
    # Two maps of one act would both be the definitive count: this one takes the place of the other.
    others = (i for i in catalogue.CATALOGUE if (i.group, i.role) != (A2017, "cne-mapa"))
    monkeypatch.setattr(catalogue, "CATALOGUE", (*others, item))
    (data / "raw" / "cne/al/2017/mapa_oficial.zip").unlink()
    monkeypatch.setitem(
        ATOS, A2017, dataclasses.replace(ATOS[A2017], concelhos=concelhos, freguesias=freguesias)
    )
    (data / "raw" / ITEM_2017).write_bytes(mapa_em_pdf(lines, A2017, date(2017, 10, 1)))
    written = {
        str(path.relative_to(data / "raw")): path
        for path in (data / "raw").rglob("*")
        if path.is_file()
    }
    write_manifest(data, written)
    (data / "overrides").mkdir(exist_ok=True)
    (data / "overrides" / f"{A2017}.yaml").write_text(
        yaml.safe_dump({"territorios_de_eleitos": list(correcoes)}, allow_unicode=True),
        encoding="utf-8",
    )
    return data


def tabela(data: Path, name: str) -> list[dict[str, object]]:
    return pq.read_table(data / "processed" / A2017 / f"{name}.parquet").to_pylist()


def test_the_headings_are_tied_by_name_within_the_district_and_the_concelho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = preparar(tmp_path, monkeypatch)

    build(A2017, data)

    fonte_id = f"{A2017}/{catalogue.MAPA_ELEITOS}"
    aliases = {
        (a["orgao"], a["nome_fonte"]): (a["territorio_id"], a["metodo"], a["nome_confere"])
        for a in tabela(data, "territorio_alias")
        if a["fonte_id"] == fonte_id
    }
    assert aliases == {
        ("AM", "ALJUSTREL"): ("020100", "so-nome", True),
        ("CM", "ALJUSTREL"): ("020100", "so-nome", True),
        ("AF", "Ervidel"): ("020102", "so-nome", True),
        # The list calls it "União das freguesias de Aljustrel e Rio de Moinhos".
        ("AF", "Aljustrel e Rio de Moinhos"): ("020106", "so-nome", True),
        ("AM", "VILA DE REI"): ("051000", "so-nome", True),
        ("CM", "VILA DE REI"): ("051000", "so-nome", True),
        ("AF", "Fundada"): ("051001", "so-nome", True),
        ("AF", "S. João do Pezo"): ("051002", "correcao", False),
        ("AM", "CORVO"): ("490100", "so-nome", True),
        ("CM", "CORVO"): ("490100", "so-nome", True),
    }
    names = [c for c in tabela(data, "candidatura") if c["fonte_id"] == fonte_id]
    assert sorted((c["orgao"], c["territorio_id"], c["sigla"], c["ordem"]) for c in names) == [
        ("AF", "020102", "PCP-PEV", 1),
        ("AF", "020106", "PS", 1),
        ("AF", "051001", "PPD/PSD", 1),
        ("AM", "020100", "PCP-PEV", 1),
        ("AM", "020100", "PS", 1),
        ("AM", "051000", "PPD/PSD", 1),
        ("AM", "490100", "PS", 1),
        ("CM", "020100", "PS", 1),
        ("CM", "051000", "PPD/PSD", 1),
        ("CM", "490100", "PS", 1),
    ]
    assert {(c["eleito"], c["efetivo"]) for c in names} == {(True, None)}
    (source,) = (f for f in tabela(data, "fonte") if f["fonte_id"] == fonte_id)
    assert (source["entidade"], source["apuramento"]) == ("CNE", "definitivo")
    # Its votes and its elected are of one source: the presidents are derived from it.
    offices = [c for c in tabela(data, "cargo_derivado") if c["fonte_id"] == fonte_id]
    assert Counter(c["cargo"] for c in offices) == {
        "presidente-da-camara": 3,
        "presidente-da-junta": 3,
    }


def test_the_act_validates_and_reports_the_headings_not_named_as_in_the_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = preparar(tmp_path, monkeypatch)
    build(A2017, data)

    results = {r.id: r for r in validate(A2017, data)}

    assert passou(list(results.values()))
    fonte_id = f"{A2017}/{catalogue.MAPA_ELEITOS}"
    assert [tuple(row[:4]) for row in results["territorio-so-nome"].linhas] == [
        (fonte_id, "AF", "correcao", "S. João do Pezo")
    ]
    assert not [row for row in results["territorio-por-nome"].linhas if row[0] == fonte_id]
    assert not [row for row in results["territorio-nome-diferente"].linhas if row[0] == fonte_id]


def test_a_block_whose_correction_names_no_territory_is_left_out_and_noted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = [*MAPA_2017]
    index = lines.index("PLENÁRIO DE CIDADÃOS")
    lines[index : index + 1] = ["Pessoa Ficticia Onze PS", "Pessoa Ficticia Doze PS"]
    data = preparar(tmp_path, monkeypatch, lines, [CORRECAO | {"territorio": ""}])

    build(A2017, data)

    fonte_id = f"{A2017}/{catalogue.MAPA_ELEITOS}"
    assert "S. João do Pezo" not in {
        a["nome_fonte"] for a in tabela(data, "territorio_alias") if a["fonte_id"] == fonte_id
    }
    assert len([c for c in tabela(data, "candidatura") if c["fonte_id"] == fonte_id]) == 10
    notes = {
        n["marcador"]: str(n["texto"])
        for n in tabela(data, "fonte_nota")
        if n["fonte_id"] == fonte_id
    }
    assert set(notes) == {"eleitos", "plenarios", "marcas", "resultados", "blocos por ligar"}
    note = notes["blocos por ligar"]
    assert note.startswith("1 blocos de eleitos de freguesias, com 2 nomes")
    assert "VILA DE REI / S. João do Pezo: O mapa escreve de outro modo." in note
    assert "Ficticia" not in note


@pytest.mark.parametrize(
    ("lines", "correcoes", "message"),
    [
        (MAPA_2017, [], "'S. João do Pezo' names 0 freguesias of 'Vila de Rei'"),
        (
            MAPA_2017,
            [CORRECAO, CORRECAO | {"nome": "Fundada", "territorio": "Fundada"}],
            "the correction of 'Fundada' is no longer needed",
        ),
        (
            MAPA_2017,
            [CORRECAO, CORRECAO | {"nome": "Outra"}],
            "corrections for headings the source lacks",
        ),
        (
            MAPA_2017,
            [CORRECAO, CORRECAO | {"nome": "Outra", "territorio": ""}],
            "corrections for headings the source lacks",
        ),
        (MAPA_2017, [CORRECAO | {"territorio": "Lugar Nenhum"}], "names 0 freguesias"),
        (
            MAPA_2017,
            [CORRECAO | {"territorio": "Fundada"}],
            "a second heading of AF for one place",
        ),
        (
            MAPA_2017,
            [CORRECAO, CORRECAO | {"nome": "Fundada", "territorio": ""}],
            "'Fundada', set aside under 'VILA DE REI', is a freguesia of the list",
        ),
        (
            [
                line.replace("Pessoa Ficticia Oito PPD/PSD", "Pessoa Ficticia OITO")
                for line in MAPA_2017
            ],
            [CORRECAO],
            "1 elected under a sigla that no list of the act has, the first at",
        ),
        (
            MAPA_2017,
            [
                CORRECAO,
                CORRECAO
                | {"nivel": "concelho", "acima": "BEJA", "nome": "ALJUSTREL", "territorio": ""},
            ],
            "only a freguesia may be left without a territory",
        ),
        (
            [line.replace("DISTRITO: BEJA", "DISTRITO: FARO") for line in MAPA_2017],
            [CORRECAO],
            "'ALJUSTREL' is not in 'FARO'",
        ),
        (
            [
                line.replace("Assembleia de Freguesia :Fundada", "Assembleia de Freguesia :Fundado")
                for line in MAPA_2017
            ],
            [CORRECAO],
            "'Fundado' names 0 freguesias",
        ),
    ],
)
def test_headings_that_cannot_be_tied_fail_the_build(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lines: Sequence[str],
    correcoes: Sequence[dict[str, str]],
    message: str,
) -> None:
    data = preparar(tmp_path, monkeypatch, lines, correcoes)

    with pytest.raises(BuildError, match=message) as error:
        build(A2017, data)

    assert "OITO" not in str(error.value)
    assert "Ficticia" not in str(error.value)


def test_results_alone_do_not_trade_names_in_a_map_that_needs_its_elected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = preparar(tmp_path, monkeypatch)
    swap = {
        "fonte": ITEM_2017,
        "concelho": "VILA DE REI",
        "freguesia": "Fundada",
        "territorio": "S. João do Pezo",
        "inscritos": "9000",
        "parte": "resultados",
        "motivo": "Motivo.",
        "evidencia": "Evidência.",
    }
    (data / "overrides" / f"{A2017}.yaml").write_text(
        yaml.safe_dump({"nomes_trocados": [swap]}), encoding="utf-8"
    )

    with pytest.raises(BuildError, match="trade names without their elected"):
        build(A2017, data)


def test_corrections_of_headings_need_a_source_that_names_its_territories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = CORRECAO | {"fonte": OUTRA_FONTE}
    data = preparar(tmp_path, monkeypatch, MAPA_2017, [CORRECAO, other])

    with pytest.raises(BuildError, match="corrections of headings for a source that has none"):
        build(A2017, data)
