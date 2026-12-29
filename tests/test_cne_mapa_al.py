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
    Correcoes,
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


def test_the_map_says_which_lists_are_coalitions_and_which_are_groups(mapa_2017: Parsed) -> None:
    tipos = {o.sigla: o.tipo_lista for o in mapa_2017.opcoes}
    assert tipos["CDS-PP.PPM"] == "coligacao"
    assert tipos["PS"] is None and tipos["PCP-PEV"] is None  # columns with a name of their own
    assert "grupo" in tipos.values()


def test_footnote_on_a_concelho_row(mapa_2017: Parsed) -> None:
    row = next(r for r in mapa_2017.resultados if (r.orgao, r.codigo) == ("CM", "080900"))
    assert (row.nome, row.mensagem) == ("MONCHIQUE", "nota (4)")
    assert mapa_2017.notas["nota (4)"].startswith("Monchique")


def _with_legend(*rows: list[object]) -> Tables:
    tables = load_tables("cne_mapa_al_2021.json")
    tables["mapa_iii"].extend([[], *rows])
    return tables


def test_the_legend_below_map_iii_is_not_a_person(mapa_2021: Parsed) -> None:
    parsed = parse(
        _with_legend(
            ["(1) Lugar/A.F. Um – nota do mapa.\nOutra linha.\n(P) Plenário (os nomes).", "", ""],
            ["(2) Lugar Dois – outra nota."],
        )
    )
    assert parsed.eleitos == mapa_2021.eleitos
    added = {key: text for key, text in parsed.notas.items() if key not in mapa_2021.notas}
    # The numbers are those of map III: map I has a legend of its own.
    assert added == {
        "nota mapa III (1)": "Lugar/A.F. Um – nota do mapa. Outra linha.",
        "nota mapa III (P)": "Plenário (os nomes).",
        "nota mapa III (2)": "Lugar Dois – outra nota.",
    }
    assert {key: parsed.notas[key] for key in mapa_2021.notas} == mapa_2021.notas


def test_a_marker_after_a_name_does_not_make_it_a_note(mapa_2021: Parsed) -> None:
    parsed = parse(_with_legend(["PESSOA FICTICIA (1)"]))
    assert len(parsed.eleitos) == len(mapa_2021.eleitos) + 1
    assert parsed.eleitos[-1].nome == "PESSOA FICTICIA (1)"
    assert parsed.notas == mapa_2021.notas


@pytest.mark.parametrize(
    "rows",
    [
        [["(1) Nota."], ["PESSOA FICTICIA"]],
        [["(1) Nota.", "PESSOA FICTICIA"]],
        [["(1) Nota."], [20500.0, "BEJA", "", "CM"]],
    ],
)
def test_the_legend_of_map_iii_is_the_last_thing_in_it(rows: list[list[object]]) -> None:
    with pytest.raises(ParseError, match="not a note, in the legend") as caught:
        parse(_with_legend(*rows))
    assert "PESSOA" not in str(caught.value)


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
    with pytest.raises(ParseError, match="under no list label") as error:
        parse(broken)
    assert "PESSOA" not in str(error.value)  # a name is never quoted

    broken = copy.deepcopy(tables)
    broken["mapa_iii"][block + 2][0] = "MONONYM"
    with pytest.raises(ParseError, match="neither a known list nor a full name") as error:
        parse(broken)
    assert "MONONYM" not in str(error.value)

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


# ------------------------------------------------- the layout of 2013 and corrections

LAGOS_AM = ("AM", "LAGOS", "")


def mapa_2013() -> Tables:
    """Four tables in the layout of 2013, with one row that cannot be read as printed.

    The row of the assembly has votes under [A], [C] and [D], two coalition
    siglas and one of a group; the annex names lists under [A], [B] and [C].
    """
    siglas = ["SIGLAS COLIGAÇÕES", "SIGLAS GCE"]
    mapa_i: list[list[object]] = [
        [],
        ["I - RESULTADOS DA VOTAÇÃO"],
        [
            "ELEIÇÃO",
            "",
            "",
            "",
            "INSC",
            "VOT",
            "BR",
            "NUL",
            "PARTIDOS",
            "",
            "COLIGAÇÕES",
            "",
            "GCE",
            "",
            *siglas,
        ],
        ["CÓD", "CONC", "FREG", "ÓRG", "", "", "", "", "PS", "PCP-PEV", "[A]", "[B]", "[C]", "[D]"],
        [80000.0, "FARO"],
        [
            80700.0,
            "LAGOS",
            "",
            "CM",
            1000.0,
            600.0,
            10.0,
            10.0,
            300.0,
            80.0,
            120.0,
            "",
            80.0,
            "",
            "[X.Y]",
            "[gce]",
        ],
        [
            80700.0,
            "LAGOS",
            "",
            "AM",
            1000.0,
            600.0,
            10.0,
            10.0,
            300.0,
            80.0,
            100.0,
            "",
            70.0,
            30.0,
            "[X.Y],[W/Z]",
            "[gce]",
        ],
        [80703.0, "LAGOS", "LUZ (1)", "AF", 400.0, 200.0, 5.0, 5.0, 100.0, 90.0],
        [80704.0, "LAGOS", "SÃO JOÃO", "AF", 50.0, "(P)"],
        [],
        ["Observações:"],
        ["1) Erro na atribuição de mandatos."],
    ]
    pairs = ["%", "M"] * 6
    mapa_ii: list[list[object]] = [
        [],
        ["II - PERCENTAGENS DE VOTOS EXPRESSOS NAS CANDIDATURAS E MANDATOS ATRIBUÍDOS"],
        [
            "ELEIÇÃO",
            "",
            "",
            "",
            "PARTIDOS",
            "",
            "",
            "",
            "COLIGAÇÕES",
            "",
            "",
            "",
            "GCE",
            "",
            "",
            "",
            "SIGLAS COLIGAÇÕES",
            "",
        ],
        [
            "CÓD",
            "CONC",
            "FREG",
            "ÓRG",
            "PS",
            "",
            "PCP-PEV",
            "",
            "[A]",
            "",
            "[B]",
            "",
            "[C]",
            "",
            "[D]",
            "",
            "",
            "SIGLAS GCE",
        ],
        ["", "", "", "", *pairs],
        [80000.0, "FARO"],
        [
            80700.0,
            "LAGOS",
            "",
            "CM",
            51.72,
            3.0,
            13.79,
            0.0,
            20.69,
            1.0,
            "",
            "",
            13.79,
            1.0,
            "",
            "",
            "[X.Y]",
            "[gce]",
        ],
        [
            80700.0,
            "LAGOS",
            "",
            "AM",
            51.72,
            1.0,
            13.79,
            0.0,
            17.24,
            1.0,
            "",
            "",
            12.07,
            1.0,
            5.17,
            0.0,
            "[X.Y],[W/Z]",
            "[gce]",
        ],
        [80703.0, "LAGOS", "LUZ", "AF", 52.63, 3.0, 47.37, 2.0],
        # The same freguesia under another name, with the same code.
        [80704.0, "LAGOS", "SÃO PEDRO", "AF"],
    ]

    def people(label: str, first: int, count: int) -> str:
        names = [f"PESSOA FICTICIA {number:04d}" for number in range(first, first + count)]
        return "\n".join([label, *names]) + "\n"

    mapa_iii: list[list[object]] = [
        ["III - ELEITOS"],
        ["CÓD", "CONC", "FREG", "ÓRG"],
        [80700.0, "LAGOS", "", "CM"],
        [people("PS", 1, 3), people("X.Y", 4, 1), people("gce", 5, 1)],
        [80700.0, "LAGOS", "", "AM"],
        [people("PS", 6, 1), people("X.Y", 7, 1)],
        [people("W/Z", 8, 1)],
        # A heading printed without its code cell.
        ["LAGOS", "LUZ", "AF"],
        [people("PS", 9, 3), people("PCP-PEV", 12, 2)],
    ]
    junto = [f"[{letter}] SIGLA - DENOMINAÇÃO" for letter in "ABCD"]
    anexo: list[list[object]] = [
        ["CÓD", "CONC", "FREG", "ÓRG", *junto],
        [80700.0, "Lagos", "", "CM", "[X.Y - LISTA FICTICIA UM]", "", "[gce - Grupo Ficticio]"],
        [
            80700.0,
            "Lagos",
            "",
            "AM",
            "[X.Y - LISTA FICTICIA UM]",
            "[W/Z - LISTA FICTICIA DOIS]",
            "[gce - Grupo Ficticio]",
        ],
    ]
    return {"mapa_i": mapa_i, "mapa_ii": mapa_ii, "mapa_iii": mapa_iii, "anexo": anexo}


def parse_2013(tables: Tables, **corrections: object) -> Parsed:
    corrections.setdefault("sem_votos", {LAGOS_AM: "Motivo da correção."})
    return parse_mapa(
        tables["mapa_i"],
        tables["mapa_ii"],
        tables["mapa_iii"],
        tables["anexo"],
        ato_id="al-2013-09-29",
        origens=("I", "II", "III", "A"),
        **corrections,  # type: ignore[arg-type]
    )


def test_the_layout_of_2013_is_read() -> None:
    parsed = parse_2013(mapa_2013())
    assert [(r.orgao, r.codigo) for r in parsed.resultados] == [
        ("CM", "080700"),
        ("AM", "080700"),
        ("AF", "080703"),
        ("AF", "080704"),
    ]
    # The annex gives sigla and name in one cell.
    names = {o.sigla: o.denominacao for o in parsed.opcoes if o.orgao == "CM"}
    assert names == {
        "PS": None,
        "PCP-PEV": None,
        "X.Y": "LISTA FICTICIA UM",
        "gce": "Grupo Ficticio",
    }
    assert lists(parsed, "CM", "080700")["X.Y"] == (120, 1)
    # Each list is one cell of map III: its label, then its elected.
    assert elected(parsed, "CM", "080700") == {"PS": 3, "X.Y": 1, "gce": 1}
    first = [e for e in parsed.eleitos if (e.orgao, e.sigla) == ("CM", "PS")]
    assert [(e.ordem, e.nome) for e in first] == [
        (1, "PESSOA FICTICIA 0001"),
        (2, "PESSOA FICTICIA 0002"),
        (3, "PESSOA FICTICIA 0003"),
    ]
    # A heading without its code is still the heading of a row of map I.
    assert elected(parsed, "AF", "080703") == {"PS": 3, "PCP-PEV": 2}
    # The legend numbers its notes "1)"; the rows refer to them as "(1)".
    luz = next(r for r in parsed.resultados if r.codigo == "080703")
    assert (luz.nome, luz.mensagem) == ("LUZ", "nota (1)")
    assert parsed.notas["nota (1)"] == "Erro na atribuição de mandatos."


def test_a_row_set_aside_keeps_turnout_and_elected_only() -> None:
    parsed = parse_2013(mapa_2013())
    row = next(r for r in parsed.resultados if (r.orgao, r.codigo) == ("AM", "080700"))
    assert (row.inscritos, row.votantes, row.brancos, row.nulos) == (1000, 600, 10, 10)
    assert row.mensagem == "nota correção AM 080700"
    assert parsed.notas["nota correção AM 080700"] == (
        "Votos por lista não carregados. Motivo da correção."
    )
    assert lists(parsed, "AM", "080700") == {}
    # Its list labels are kept as printed, over two rows of labels.
    assert elected(parsed, "AM", "080700") == {"PS": 1, "X.Y": 1, "W/Z": 1}


def test_a_row_that_cannot_be_read_fails_without_a_correction() -> None:
    with pytest.raises(ParseError, match=r"I!7: votes in column \[D\], which no sigla explains"):
        parse_2013(mapa_2013(), sem_votos={})


def test_stale_corrections_fail() -> None:
    with pytest.raises(ParseError, match="reads as printed; its correction is stale"):
        parse_2013(mapa_2013(), sem_votos={LAGOS_AM: "x", ("CM", "LAGOS", ""): "x"})
    with pytest.raises(ParseError, match="corrections for rows the map does not have"):
        parse_2013(mapa_2013(), sem_votos={LAGOS_AM: "x", ("CM", "FARO", ""): "x"})


def test_tables_are_paired_by_code_when_a_name_differs() -> None:
    parsed = parse_2013(mapa_2013())
    row = next(r for r in parsed.resultados if r.codigo == "080704")
    assert (row.nome, row.inscritos, row.mensagem) == ("SÃO JOÃO", 50, "nota (P)")
    assert parsed.notas["nota nome AF 080704"] == (
        "O mapa II chama «SÃO PEDRO» ao território a que o mapa I chama «SÃO JOÃO»; "
        "as duas linhas têm o mesmo código."
    )
    other_code = mapa_2013()
    other_code["mapa_ii"][-1][0] = 80705.0
    with pytest.raises(ParseError, match="is in map I but not in map II"):
        parse_2013(other_code)
    extra = mapa_2013()
    extra["mapa_ii"].append([80706.0, "LAGOS", "OUTRA", "AF"])
    with pytest.raises(
        ParseError, match=r"in map II but not in map I: \[\('AF', 'LAGOS', 'OUTRA'\)"
    ):
        parse_2013(extra)


def test_a_block_under_another_name_needs_a_correction() -> None:
    renamed = mapa_2013()
    renamed["mapa_iii"][7] = [80704.0, "LAGOS", "LUZES", "AF"]
    luzes, luz = ("AF", "LAGOS", "LUZES"), ("AF", "LAGOS", "LUZ")
    with pytest.raises(ParseError, match=r"block \('AF', 'LAGOS', 'LUZES'\) is repeated or is not"):
        parse_2013(renamed)
    parsed = parse_2013(renamed, blocos={luzes: luz}, motivos={luzes: "Motivo do bloco."})
    assert elected(parsed, "AF", "080703") == {"PS": 3, "PCP-PEV": 2}
    assert parsed.notas["nota correção eleitos AF 080703"] == (
        "Os eleitos deste território vêm no mapa III sob outro nome. Motivo do bloco."
    )
    # A correction for a block that is not there, or that names a row of map I.
    with pytest.raises(ParseError, match="corrections for blocks map III does not have"):
        parse_2013(mapa_2013(), blocos={luzes: luz})
    with pytest.raises(ParseError, match="is in map I; its correction is stale"):
        parse_2013(mapa_2013(), blocos={luz: ("AF", "LAGOS", "SAO JOAO")})


def test_other_unexpected_layouts_of_2013_fail() -> None:
    annex = mapa_2013()
    annex["anexo"][1][4] = "[X.Y LISTA FICTICIA UM]"
    with pytest.raises(ParseError, match=r"is not '\[SIGLA - DENOMINAÇÃO\]'"):
        parse_2013(annex)
    # A line of labels ending in a list called AF is not a heading without code.
    labels = mapa_2013()
    labels["mapa_iii"][7] = ["LAGOS", "OUTRA", "AF"]
    with pytest.raises(ParseError, match="repeated list label"):
        parse_2013(labels)


def test_empty_sheets_and_a_marker_column_are_dropped(
    tmp_path: Path, xlsx: Callable[..., Path]
) -> None:
    def archive(
        name: str, sheets_of: Callable[[str, list[list[object]]], dict[str, object]]
    ) -> Path:
        path = tmp_path / name
        with zipfile.ZipFile(path, "w") as packed:
            for role, rows in mapa_2013().items():
                book = xlsx(tmp_path / f"{name}-{role}.xlsx", sheets_of(role, rows))
                packed.write(book, f"al/{MEMBERS[role].removeprefix('al/')}")
        return path

    def read(path: Path) -> Parsed:
        work = tmp_path / f"work-{path.stem}"
        work.mkdir()
        return read_archive(
            path,
            ato_id="al-2013-09-29",
            origem="mapa.zip",
            workdir=work,
            correcoes=Correcoes(sem_votos={LAGOS_AM: "Motivo."}),
        )

    def marked(role: str, rows: list[list[object]]) -> dict[str, object]:
        # A column before the code, with a number on the rows a rectification changed.
        shifted = [[1.0 if row[:1] == [80703.0] else "", *row] for row in rows]
        return {"Sheet1": shifted, "Sheet2": [], "Sheet3": [[""]]}

    parsed = read(archive("marked.zip", marked))
    assert len(parsed.resultados) == 4
    assert parsed.resultados[0].fonte_local == "mapa.zip:al/mapa_1_resultados.xlsx!6"

    def texto(role: str, rows: list[list[object]]) -> dict[str, object]:
        return {"Sheet1": [["nota" if row[:1] == [80703.0] else "", *row] for row in rows]}

    with pytest.raises(ParseError, match="'nota' before the code column"):
        read(archive("text.zip", texto))

    def duas(role: str, rows: list[list[object]]) -> dict[str, object]:
        return {"Sheet1": rows, "Sheet2": [["outra tabela"]]}

    with pytest.raises(ParseError, match="has 2 sheets with content, expected one"):
        read(archive("two.zip", duas))
