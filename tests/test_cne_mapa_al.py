"""Tests for the CNE official map parser, on cuts of the real 2017 and 2021 maps.

The names of the elected in the fixtures are placeholders, not the real ones.
"""

from __future__ import annotations

import copy
import zipfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import load_tables

from eleicoes_pt import cne_mapa_al
from eleicoes_pt.cne_mapa_al import (
    chave_sigla,
    normalizar,
    parse_mapa,
    read_archive,
    role_of,
    separar_nota,
)
from eleicoes_pt.model import Parsed, ParseError

Tables = dict[str, list[list[object]]]


def parse(tables: Tables, ato_id: str = "al-2021-09-26") -> Parsed:
    return parse_mapa(
        tables["mapa_i"],
        tables["mapa_ii"],
        tables["mapa_iii"],
        tables["anexo"],
        ato_id=ato_id,
        origens=("I", "II", "III", "A"),
    )


@pytest.fixture(scope="module")
def mapa_2021() -> Parsed:
    return parse(load_tables("cne_mapa_al_2021.json"))


@pytest.fixture(scope="module")
def mapa_2017() -> Parsed:
    return parse(load_tables("cne_mapa_al_2017.json"), "al-2017-10-01")


def lists(parsed: Parsed, orgao: str, codigo: str) -> dict[str, tuple[int | None, int | None]]:
    return {
        o.sigla: (o.votos, o.mandatos)
        for o in parsed.opcoes
        if (o.orgao, o.codigo) == (orgao, codigo)
    }


def elected(parsed: Parsed, orgao: str, codigo: str) -> Counter[str | None]:
    return Counter(e.sigla for e in parsed.eleitos if (e.orgao, e.codigo) == (orgao, codigo))


def test_names_are_compared_without_accents_or_case() -> None:
    assert normalizar("São João do Peso") == "SAO JOAO DO PESO"
    assert normalizar("Calheta (R.A.A.)") == "CALHETA (R A A )"
    assert chave_sigla("ipc") == chave_sigla("IPC")
    assert chave_sigla("UNIDOS PELA CORRELHÃ") == "UNIDOSPELACORRELHA"
    assert separar_nota("MONCHIQUE (4)") == ("MONCHIQUE", "(4)")
    assert separar_nota("São João do Peso (p)") == ("São João do Peso", "(P)")
    assert separar_nota("Beja") == ("Beja", None)


def test_map_is_definitive_and_complete(mapa_2021: Parsed) -> None:
    assert mapa_2021.notas["apuramento"] == "definitivo"
    assert Counter(r.orgao for r in mapa_2021.resultados) == {"CM": 9, "AM": 9, "AF": 11}
    assert {r.nivel for r in mapa_2021.resultados if r.orgao == "AF"} == {"freguesia"}
    assert {r.nivel for r in mapa_2021.resultados if r.orgao != "AF"} == {"concelho"}
    assert all(r.fonte_local.startswith("I!") for r in mapa_2021.resultados)
    assert all(e.fonte_local.startswith("III!") for e in mapa_2021.eleitos)


def test_turnout_votes_and_seats_of_a_row(mapa_2021: Parsed) -> None:
    row = next(r for r in mapa_2021.resultados if (r.orgao, r.codigo) == ("AF", "310802"))
    assert (row.nome, row.nome_pai) == ("CAMACHA", "SANTA CRUZ")
    assert (row.inscritos, row.votantes, row.brancos, row.nulos) == (6348, 3766, 48, 56)
    assert row.mandatos is None  # the map prints seats per list, never a total
    found = lists(mapa_2021, "AF", "310802")
    assert found["JPP"] == (2242, 9)
    assert found["PPD/PSD.CDS-PP"] == (843, 3)
    assert found["PDR.MPT.A"] == (0, 0)  # printed with zero votes, kept as printed
    assert elected(mapa_2021, "AF", "310802") == {"JPP": 9, "PPD/PSD.CDS-PP": 3, "PS": 1}


def test_placeholder_columns_are_decoded_per_row(mapa_2021: Parsed) -> None:
    names = {
        o.sigla: o.denominacao for o in mapa_2021.opcoes if (o.orgao, o.codigo) == ("CM", "030200")
    }
    assert names["PPD/PSD.CDS-PP"] == "BARCELOS MAIS FUTURO"
    assert names["TB"] == "TODOS BARCELOS"
    assert names["PS"] is None
    assert lists(mapa_2021, "CM", "310800")["PDR.MPT.A"] == (144, 0)
    assert lists(mapa_2021, "CM", "310800")["PPD/PSD.CDS-PP"] == (6172, 2)


def test_alphanumeric_codes_stay_text(mapa_2021: Parsed) -> None:
    rows = {r.codigo: r.nome for r in mapa_2021.resultados if r.codigo.startswith("0302F")}
    assert rows == {
        "0302FB": "UNIÃO DAS FREGUESIAS DE NEGREIROS E CHAVÃO",
        "0302FH": "UNIÃO DAS FREGUESIAS DE VILA COVA E FEITOS",
    }
    # Map III prints another code for these rows; the join is on names.
    assert elected(mapa_2021, "AF", "0302FB") == {"PS": 5, "PPD/PSD.CDS-PP": 4}


def test_plenary_has_no_ballot_and_names_without_a_list(mapa_2021: Parsed) -> None:
    row = next(r for r in mapa_2021.resultados if r.codigo == "051002")
    assert (row.inscritos, row.votantes, row.brancos, row.nulos) == (106, None, None, None)
    assert (row.mandatos, row.mensagem) == (None, "nota (P)")
    assert lists(mapa_2021, "AF", "051002") == {}
    people = [e for e in mapa_2021.eleitos if e.codigo == "051002"]
    assert [(e.sigla, e.ordem) for e in people] == [(None, 1), (None, 2), (None, 3)]


def test_footnotes_are_kept_with_their_legend(mapa_2021: Parsed) -> None:
    row = next(r for r in mapa_2021.resultados if r.codigo == "011710")
    assert row.mensagem == "nota (1)"
    assert mapa_2021.notas["nota (1)"].startswith("Sever do Vouga/A.F. Cedrim e Paradela")
    # The seats are the ones the map prints, even where the note says they are wrong.
    assert lists(mapa_2021, "AF", "011710") == {
        "CDS-PP": (89, 0),
        "PPD/PSD": (294, 3),
        "PS": (491, 6),
        "PCP-PEV": (26, 0),
    }


def test_labels_of_the_elected_map_are_matched_to_the_lists(mapa_2021: Parsed) -> None:
    # "+ PNT" in map III is the list "PNT" of map I.
    assert elected(mapa_2021, "AF", "010304") == {"PNT": 6, "MIAP": 2, "PS": 1}
    # "IPC" in map III is the list map I prints as "ipc".
    assert elected(mapa_2021, "AF", "030405") == {"PS": 4, "ipc": 3}
    assert lists(mapa_2021, "AF", "030405")["ipc"] == (168, 3)


def test_disagreements_between_the_maps_are_not_reconciled(mapa_2021: Parsed) -> None:
    # Sangalhos: map II gives the PS no seat, map III names one elected for it.
    assert lists(mapa_2021, "AF", "010309")["PS"] == (231, 0)
    assert elected(mapa_2021, "AF", "010309")["PS"] == 1
    # Beja: map III labels the coalition with one party more than maps I and II.
    assert lists(mapa_2021, "CM", "020500")["PPD/PSD.CDS-PP.IL.A"] == (3000, 1)
    assert elected(mapa_2021, "CM", "020500") == {
        "PS": 3,
        "PCP-PEV": 3,
        "PPD/PSD.CDS-PP.PPM.IL.A": 1,
    }


def test_more_than_four_lists_wrap_to_a_second_label_row(mapa_2017: Parsed) -> None:
    assert elected(mapa_2017, "AM", "110600") == {
        "PS": 22,
        "CDS-PP.MPT.PPM": 9,
        "PPD/PSD": 8,
        "PCP-PEV": 6,
        "B.E.": 4,
        "PAN": 2,
    }
    seats = {s: m for s, (_, m) in lists(mapa_2017, "AM", "110600").items() if m}
    assert seats == dict(elected(mapa_2017, "AM", "110600"))
    positions = [
        e.ordem
        for e in mapa_2017.eleitos
        if (e.orgao, e.codigo, e.sigla) == ("AM", "110600", "PAN")
    ]
    assert positions == [1, 2]


def test_printed_codes_are_passed_on_untouched(mapa_2017: Parsed) -> None:
    # Map I of 2017 prints wrong codes for Aljustrel; resolving them is not the parser's job.
    rows = {(r.orgao, r.codigo): r.nome for r in mapa_2017.resultados if r.nome_pai == "ALJUSTREL"}
    assert rows[("AF", "050000")] == "ERVIDEL"
    assert elected(mapa_2017, "AF", "050000") == {"PCP-PEV": 4, "PS": 3}


def test_seats_follow_a_list_spelt_differently_in_map_ii(mapa_2017: Parsed) -> None:
    # Map I says "UPC", map II "UNIDOS PELA CORRELHÃ"; the annex ties the two.
    assert lists(mapa_2017, "AF", "160716")["UPC"] == (1141, 7)
    names = {o.sigla: o.denominacao for o in mapa_2017.opcoes if o.codigo == "160716"}
    assert names["UPC"] == "UNIDOS PELA CORRELHÃ"
    assert lists(mapa_2017, "CM", "101500")["ipp"] == (323, 0)


def test_rows_missing_from_the_annex_use_the_siglas_of_the_row(mapa_2017: Parsed) -> None:
    found = lists(mapa_2017, "CM", "060500")
    assert found["CDS-PP.PPM"] == (511, 0)
    assert [o.denominacao for o in mapa_2017.opcoes if o.sigla == "CDS-PP.PPM"] == [None, None]


def test_footnote_on_a_concelho_row(mapa_2017: Parsed) -> None:
    row = next(r for r in mapa_2017.resultados if (r.orgao, r.codigo) == ("CM", "080900"))
    assert (row.nome, row.mensagem) == ("MONCHIQUE", "nota (4)")
    assert mapa_2017.notas["nota (4)"].startswith("Monchique")


def _without(rows: list[list[object]], concelho: str, orgao: str) -> list[list[object]]:
    return [r for r in rows if not (len(r) > 3 and r[1] == concelho and r[3] == orgao)]


def test_tables_that_do_not_fit_fail_loudly() -> None:
    tables = load_tables("cne_mapa_al_2021.json")

    broken = copy.deepcopy(tables)
    broken["mapa_ii"] = _without(broken["mapa_ii"], "BEJA", "CM")
    with pytest.raises(ParseError, match="is in map I but not in map II"):
        parse(broken)

    broken = copy.deepcopy(tables)
    broken["mapa_i"] = _without(broken["mapa_i"], "BEJA", "CM")
    with pytest.raises(ParseError, match="in map II but not in map I"):
        parse(broken)

    broken = copy.deepcopy(tables)
    row = next(r for r in broken["mapa_i"] if len(r) > 3 and r[1] == "BEJA" and r[3] == "CM")
    broken["mapa_i"].append(list(row))
    with pytest.raises(ParseError, match="appears twice"):
        parse(broken)

    broken = copy.deepcopy(tables)
    broken["mapa_i"] = [r for r in broken["mapa_i"] if not (r and r[0] == "CÓD")]
    with pytest.raises(ParseError, match="no header row"):
        parse(broken)


def test_rows_must_say_what_they_are_about() -> None:
    tables = load_tables("cne_mapa_al_2021.json")

    broken = copy.deepcopy(tables)
    row = next(r for r in broken["mapa_i"] if len(r) > 3 and r[3] == "AF")
    row[2] = ""
    with pytest.raises(ParseError, match="AF row without a freguesia name"):
        parse(broken)

    broken = copy.deepcopy(tables)
    row = next(r for r in broken["mapa_i"] if len(r) > 3 and r[3] == "CM")
    row[2] = "SOMEWHERE"
    with pytest.raises(ParseError, match="CM row with a freguesia name"):
        parse(broken)

    broken = copy.deepcopy(tables)
    row = next(r for r in broken["mapa_i"] if len(r) > 3 and r[3] == "CM")
    row[5] = "many"
    with pytest.raises(ParseError, match="is not a count"):
        parse(broken)


def test_elected_map_must_fit_the_results() -> None:
    tables = load_tables("cne_mapa_al_2021.json")
    block = next(
        i for i, r in enumerate(tables["mapa_iii"]) if len(r) > 3 and r[3] == "CM" and i > 2
    )

    broken = copy.deepcopy(tables)
    broken["mapa_iii"][block][1] = "Nowhere"
    with pytest.raises(ParseError, match="is repeated or is not in map I"):
        parse(broken)

    broken = copy.deepcopy(tables)
    broken["mapa_iii"][block + 2].extend([""] * 8)
    broken["mapa_iii"][block + 2][7] = "PESSOA SEM LISTA"
    with pytest.raises(ParseError, match="under no list label"):
        parse(broken)

    broken = copy.deepcopy(tables)
    broken["mapa_iii"][block + 2][0] = "MONONYM"
    with pytest.raises(ParseError, match="neither a known list nor a full name"):
        parse(broken)

    broken = copy.deepcopy(tables)
    broken["mapa_iii"][block + 1][1] = broken["mapa_iii"][block + 1][0]
    with pytest.raises(ParseError, match="repeated list label"):
        parse(broken)


def test_role_of_names_each_table() -> None:
    assert role_of("al2017/01-mapa_I_vf_r2.ods") == "mapa_i"
    assert role_of("02-mapa_II_perc_mandatos-vf_r2.ods") == "mapa_ii"
    assert role_of("03-mapa_III_eleitos.xlsx") == "mapa_iii"
    assert role_of("mapa_1_resultados.ods") == "mapa_i"
    assert role_of("mapa_2_perc_mandatos.ods") == "mapa_ii"
    assert role_of("mapa_3_eleitos.ods") == "mapa_iii"
    assert role_of("mapa_anexo.ods") == "anexo"
    assert role_of("leia-me.txt") is None


MEMBERS = {
    "mapa_i": "al/mapa_1_resultados.xlsx",
    "mapa_ii": "al/mapa_2_perc_mandatos.xlsx",
    "mapa_iii": "al/mapa_3_eleitos.xlsx",
    "anexo": "al/mapa_anexo.xlsx",
}


def _archive(tmp_path: Path, xlsx: Callable[..., Path], skip: str | None = None) -> Path:
    tables = load_tables("cne_mapa_al_2021.json")
    path = tmp_path / "mapa.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for role, member in MEMBERS.items():
            if role != skip:
                book = xlsx(tmp_path / f"{role}.xlsx", {"Folha1": tables[role]})
                archive.write(book, member)
        archive.writestr("al/leia-me.txt", "not a table")
        archive.writestr("../outside.txt", "a hostile member name")
    return path


def test_read_archive_parses_the_four_tables(
    tmp_path: Path, xlsx: Callable[..., Path], mapa_2021: Parsed
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    parsed = read_archive(
        _archive(tmp_path, xlsx), ato_id="al-2021-09-26", origem="cne/mapa.zip", workdir=work
    )
    assert len(parsed.resultados) == len(mapa_2021.resultados)
    assert len(parsed.opcoes) == len(mapa_2021.opcoes)
    assert len(parsed.eleitos) == len(mapa_2021.eleitos)
    assert parsed.resultados[0].fonte_local.startswith("cne/mapa.zip:al/mapa_1_resultados.xlsx!")
    # Only the tables were extracted, under fixed names.
    assert sorted(p.name for p in work.iterdir()) == [
        "anexo.xlsx",
        "mapa_i.xlsx",
        "mapa_ii.xlsx",
        "mapa_iii.xlsx",
    ]
    assert not (tmp_path / "outside.txt").exists()


def test_read_archive_refuses_unexpected_archives(
    tmp_path: Path, xlsx: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(ParseError, match=r"tables not found in the archive: \['anexo'\]"):
        read_archive(
            _archive(tmp_path, xlsx, skip="anexo"), ato_id="x", origem="mapa.zip", workdir=work
        )
    path = _archive(tmp_path, xlsx)
    monkeypatch.setattr(cne_mapa_al, "MAX_MEMBER_BYTES", 100)
    with pytest.raises(ParseError, match="bytes"):
        read_archive(path, ato_id="x", origem="mapa.zip", workdir=work)
    corrupt = tmp_path / "corrupt.zip"
    corrupt.write_bytes(b"this is not an archive")
    with pytest.raises(ParseError, match="not a readable ZIP archive"):
        read_archive(corrupt, ato_id="x", origem="mapa.zip", workdir=work)
    monkeypatch.setattr(cne_mapa_al, "MAX_MEMBERS", 2)
    with pytest.raises(ParseError, match="members, more than expected"):
        read_archive(path, ato_id="x", origem="mapa.zip", workdir=work)
