"""What each published sigla stands for (ADR 0033)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from eleicoes_pt import build, cli, siglas
from eleicoes_pt.siglas import (
    COLIGACAO,
    GRUPO,
    PARTIDO,
    Publicada,
    SiglasError,
    derivar,
    ler_registo,
    registo,
)

AL17, AL21, AL25 = "al-2017-10-01", "al-2021-09-26", "al-2025-10-12"
HOJE = date(2025, 10, 12)


def publicada(
    sigla: str,
    concelho: str | None = None,
    *tipos: str | None,
    ato: str = AL25,
    nomes: tuple[str, ...] = (),
) -> Publicada:
    return Publicada(ato, concelho, sigla, frozenset(tipos), frozenset(nomes))


def identidades(*rows: Publicada) -> dict[tuple[str, object], tuple[object, object, object]]:
    return {
        (str(row["sigla"]), row["concelho_id"]): (row["tipo"], row["base"], row["identidade_id"])
        for row in derivar(rows, registo())["lista_identidade"]
    }


@pytest.mark.parametrize(
    ("publicadas", "dia", "tipo", "normalizada"),
    [
        (("B.E.", "BE"), HOJE, PARTIDO, "B.E."),
        (("PPD/PSD", "PSD", "PPD-PSD"), HOJE, PARTIDO, "PPD/PSD"),
        (("PS - PAN", "PS-PAN", "PS.PAN"), HOJE, COLIGACAO, "PS + PAN"),
        (("L.PS", "PS.L", "L-PS"), HOJE, COLIGACAO, "PS + L"),
        (("BE+L+PAN", "BE-L-PAN", "BE.L.PAN"), HOJE, COLIGACAO, "B.E. + PAN + L"),
        (("PCP-PEV", "PCP - PEV", "PCP/PEV", "CDU"), HOJE, COLIGACAO, "CDU"),
        (("PPD/PSD. CDS-PP.A.PPM.",), HOJE, COLIGACAO, "CDS-PP + PPD/PSD + PPM + A"),
        (("PPD/PSD.CDS-PP.A.MPT.PDR.PPM.R.I.R",), HOJE, COLIGACAO, None),
        (("PDC-MIRN/PDP-FN",), date(1980, 10, 5), COLIGACAO, "FN + MIRN/PDP + PDC"),
        (("AD",), date(1980, 10, 5), COLIGACAO, "AD"),
        (("UD",), date(1982, 12, 12), COLIGACAO, "UD"),
    ],
)
def test_spellings_of_one_list_have_one_identity(
    publicadas: tuple[str, ...], dia: date, tipo: str, normalizada: str | None
) -> None:
    found = {registo().identificar(sigla, dia) for sigla in publicadas}
    assert len(found) == 1
    one = found.pop()
    assert one is not None and one.tipo == tipo
    assert normalizada is None or one.sigla == normalizada


@pytest.mark.parametrize("sigla", ["MI", "L.E.I.", "L.A.", "l", "JpP", "PS.XPTO", "PSD2", "AD", ""])
def test_what_the_register_does_not_explain_is_left_alone(sigla: str) -> None:
    assert registo().identificar(sigla, HOJE) is None


def test_a_party_is_not_named_before_it_was_registered() -> None:
    assert registo().identificar("JPP", date(2013, 9, 29)) is None
    assert registo().identificar("JPP", HOJE) is not None


def test_a_change_of_sigla_is_a_succession_and_not_a_spelling() -> None:
    reg = registo()
    assert reg.partidos["CDS-PP"].sucede_a == "CDS"
    assert reg.identificar("CDS", HOJE) != reg.identificar("CDS-PP", HOJE)


def test_a_group_is_identified_only_in_its_act_and_concelho() -> None:
    found = identidades(
        publicada("MI", None, GRUPO),
        publicada("MI", "030700", GRUPO),
        publicada("MI", "080900", GRUPO),
        publicada("MI", None, GRUPO, ato=AL21),
        publicada("MI", "030700", GRUPO, ato=AL17),
        publicada("MI", None, GRUPO, ato=AL17),
    )
    assert found["MI", None] == (GRUPO, "fonte", None)
    rows = derivar(
        [
            publicada("MI", place, GRUPO, ato=ato)
            for ato in (AL17, AL25)
            for place in (None, "030700", "080900")
        ],
        registo(),
    )["lista_identidade"]
    ids = [row["identidade_id"] for row in rows if row["concelho_id"]]
    assert len(set(ids)) == 4 and None not in ids


def test_two_names_for_a_sigla_in_a_concelho_leave_the_group_without_identity() -> None:
    names = ("Unidos por Cima", "Unidos por Baixo")
    found = identidades(publicada("UP", None, GRUPO), publicada("UP", "050400", GRUPO, nomes=names))
    assert found["UP", "050400"] == (GRUPO, "fonte", None)
    same = identidades(
        publicada("UP", None, GRUPO),
        publicada("UP", "050400", GRUPO, nomes=("Unidos por Cima", "UNIDOS POR CIMA")),
    )
    assert same["UP", "050400"][2] == f"grupo:{AL25}:050400:UP"


def test_the_type_of_the_source_prevails_over_the_register() -> None:
    found = identidades(
        publicada("NC", None, None, GRUPO),
        publicada("NC", "061500", GRUPO),
        publicada("NC", "110500", None),
        publicada("MMS", None, GRUPO),  # a party of 2009, and in 2025 only a group
    )
    assert found["NC", None] == (PARTIDO, "registo", "partido:NC")
    assert found["NC", "061500"] == (GRUPO, "fonte", f"grupo:{AL25}:061500:NC")
    assert ("NC", "110500") not in found  # the same as in the act
    assert found["MMS", None] == (GRUPO, "fonte", None)


def test_a_denomination_in_the_maps_of_2005_and_2009_makes_a_coalition_or_a_group() -> None:
    ato = "al-2009-10-11"
    found = identidades(
        publicada("PUP", None, siglas.LEGENDA, ato=ato),
        publicada("PUP", "110700", siglas.LEGENDA, ato=ato, nomes=("Unidos Primeiro",)),
        publicada("PPD/PSD . CDS-PP", None, siglas.LEGENDA, ato=ato),
        publicada("V", None, siglas.LEGENDA, ato=ato),
        publicada("V", "110700", siglas.LEGENDA, ato=ato, nomes=("Pela Vila",)),
    )
    assert found["PUP", "110700"] == (GRUPO, "fonte", f"grupo:{ato}:110700:PUP")
    assert found["PPD/PSD . CDS-PP", None][:2] == (COLIGACAO, "fonte")
    # A numeral is a label, and each source counts the groups its own way.
    assert found["V", "110700"] == (GRUPO, "fonte", None)


def test_what_nobody_explains_has_no_type() -> None:
    found = identidades(
        publicada("XPTO"),
        publicada("II", ato="al-1997-12-14"),
        publicada("NOVA.GENTE", None, COLIGACAO),
        publicada("PAN", None, None, GRUPO),
        publicada("PAN", "010100", None, GRUPO),  # a party and a group in one concelho
    )
    assert found["XPTO", None] == (None, None, None)
    assert found["II", None] == (GRUPO, "rotulo", None)
    assert found["NOVA.GENTE", None] == (COLIGACAO, "fonte", None)
    assert found["PAN", "010100"] == (None, None, None)


def test_a_sigla_missing_from_the_register_fails_outside_the_local_acts() -> None:
    with pytest.raises(SiglasError, match="'XPTO' is not in the register"):
        derivar([publicada("XPTO", ato="ar-2025-05-18")], registo())


def test_the_parties_of_each_coalition_are_given() -> None:
    tables = derivar([publicada("PS.L", None, COLIGACAO)], registo())
    assert [row["partido_id"] for row in tables["coligacao_partido"]] == ["partido:PS", "partido:L"]


BASE = """
fontes: {f: {url: x}}
partidos: [%s]
coligacoes: [%s]
rotulos: [I]
"""


@pytest.mark.parametrize(
    ("texto", "mensagem"),
    [
        ("a: [", "not valid YAML"),
        ("a: 1", "expected fontes"),
        ("{fontes: 1, partidos: [], coligacoes: [], rotulos: []}", "fontes by name"),
        ("{fontes: {}, partidos: 1, coligacoes: [], rotulos: []}", "the list partidos"),
        (BASE % ("{sigla: X, fonte: f, cor: 1}", ""), "expected only"),
        (BASE % ("{fonte: f}", ""), "needs sigla"),
        (BASE % ("{sigla: X, fonte: g}", ""), "not one of the fontes"),
        (BASE % ("{sigla: X, fonte: f, registo: ontem}", ""), "expected a date"),
        (BASE % ("{sigla: X, fonte: f, formas: Y}", ""), "list of texts"),
        (BASE % ("{sigla: X, fonte: f}, {sigla: X, fonte: f}", ""), "a party twice"),
        (BASE % ("{sigla: X, fonte: f}, {sigla: Y, fonte: f, formas: [X]}", ""), "to two parties"),
        (BASE % ("{sigla: X, fonte: f, sucede_a: Z}", ""), "unknown"),
        (BASE % ("", "{sigla: C, fonte: g, desde: 2000-01-01}"), "not one of the fontes"),
        (BASE % ("", "{sigla: C, fonte: f}"), "needs desde"),
    ],
)
def test_a_register_that_is_not_well_formed_is_refused(texto: str, mensagem: str) -> None:
    with pytest.raises(SiglasError, match=mensagem):
        ler_registo(texto)


# --- From the built tables ----------------------------------------------------------------


def _ato(data: Path, opcoes: list[dict[str, object]]) -> Path:
    folder = data / "processed" / AL25
    folder.mkdir(parents=True)
    territorios = [
        {"territorio_id": "PT", "nivel": "pais"},
        {"territorio_id": "010100", "nivel": "concelho", "pai_id": "010000"},
        {"territorio_id": "010103", "nivel": "freguesia", "pai_id": "010100"},
    ]
    for name, rows in (
        ("ato", [{"ato_id": AL25}]),
        ("territorio", territorios),
        ("resultado_opcao_fonte", opcoes),
    ):
        table = pa.Table.from_pylist(rows, schema=build.SCHEMAS[name])
        pq.write_table(table, folder / f"{name}.parquet")
    return folder


def _opcao(
    sigla: str, territorio: str, orgao: str, fonte: str, tipo: str | None = None
) -> dict[str, object]:
    return {
        "ato_id": AL25,
        "orgao": orgao,
        "territorio_id": territorio,
        "fonte_id": f"{AL25}/{fonte}",
        "sigla_chave": sigla.upper(),
        "sigla": sigla,
        "denominacao": "Pessoa Fictícia" if tipo else None,
        "tipo_lista": tipo,
    }


def test_the_command_writes_the_tables_and_a_report_without_the_siglas_of_groups(
    tmp_path: Path,
) -> None:
    _ato(
        tmp_path,
        [
            _opcao("PS", "010100", "CM", "cne-mapa"),
            _opcao("ZEZINHO", "010103", "AF", "cne-mapa", GRUPO),
            _opcao("zezinho", "010103", "AF", "sgmai-af"),  # the same key: the type comes along
            _opcao("PS", "PT", "CM", "sgmai-cm"),
            _opcao("", "010100", "CM", "sgmai-cm"),
        ],
    )
    report = tmp_path / "quality" / "siglas.md"
    assert cli.main(["--data", str(tmp_path), "siglas", "--report", str(report)]) == 0
    folder = tmp_path / "processed" / siglas.PASTA
    assert {path.stem for path in folder.iterdir()} == set(siglas.SCHEMAS)
    rows = pq.read_table(folder / "lista_identidade.parquet").to_pylist()
    group = f"grupo:{AL25}:010100:ZEZINHO"
    assert [(row["sigla"], row["concelho_id"], row["identidade_id"]) for row in rows] == [
        ("PS", None, "partido:PS"),
        ("ZEZINHO", None, None),
        ("ZEZINHO", "010100", group),
        ("zezinho", None, None),
        ("zezinho", "010100", group),
    ]
    text = report.read_text(encoding="utf-8")
    assert "zezinho" not in text.lower() and "Fictícia" not in text


def test_an_act_built_before_the_type_was_kept_has_to_be_built_again(tmp_path: Path) -> None:
    assert cli.main(["--data", str(tmp_path), "siglas"]) == 1  # nothing built
    folder = _ato(tmp_path, [_opcao("PS", "010100", "CM", "cne-mapa")])
    path = folder / "resultado_opcao_fonte.parquet"
    pq.write_table(pq.read_table(path).drop_columns(["tipo_lista"]), path)
    with pytest.raises(SiglasError, match="build it again"):
        siglas.construir(tmp_path)
