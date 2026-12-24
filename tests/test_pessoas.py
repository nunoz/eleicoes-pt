"""Tests of the linking of candidacies into people."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from test_sgmai_candidatos import ACORES, _act, documentos

from eleicoes_pt.build import BuildError, build
from eleicoes_pt.cli import main
from eleicoes_pt.pessoas import (
    ATO,
    MANUAL,
    MESMA,
    SEM,
    TERRITORIO,
    PessoasError,
    Registo,
    Revisoes,
    Supressao,
    atos_com_candidaturas,
    carregar_revisoes,
    carregar_supressao,
    construir,
    ler_ato,
    ligar,
    nome_normalizado,
    partidos,
    resumo,
)

pytestmark = pytest.mark.candidatos

NOME = "PESSOA FICTICIA UM"
D2017, D2021, D2025, D2001 = (
    date(2017, 10, 1),
    date(2021, 9, 26),
    date(2025, 10, 12),
    date(2001, 12, 16),
)
AGUEDA, ANADIA = "concelho/010100/AGUEDA", "concelho/010300/ANADIA"


def linha(
    key: str,
    dia: date = D2021,
    orgao: str = "CM",
    lugar: str | None = AGUEDA,
    sigla: str | None = "PS",
    *,
    territorio: str | None = None,
    fonte: str = "cne-mapa",
    nome: str = NOME,
    nivel: str = "concelho",
) -> Registo:
    ato_id = f"al-{dia.isoformat()}"
    place = territorio or (lugar or "x").split("/")[1 if lugar else 0]
    return Registo(key, ato_id, dia, orgao, place, nivel, lugar, sigla, f"{ato_id}/{fonte}", nome)


def pessoas(*rows: Registo, revisoes: Revisoes | None = None) -> dict[str, tuple[str, str]]:
    """Return, for each row, a label of its person and the method of its link."""
    tables = ligar(rows, revisoes)
    assert len(tables["pessoa_ligacao"]) == len(rows)
    assert len({p["pessoa_id"] for p in tables["pessoa"]}) == len(tables["pessoa"])
    first: dict[object, str] = {}
    found: dict[str, tuple[str, str]] = {}
    for link in sorted(tables["pessoa_ligacao"], key=lambda item: str(item["candidatura_id"])):
        label = first.setdefault(link["pessoa_id"], str(link["candidatura_id"]))
        found[str(link["candidatura_id"])] = (label, str(link["metodo"]))
    return found


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("José  António d'Almeida-Santos", "JOSE ANTONIO D ALMEIDA SANTOS"),
        ("MARIA DA CONCEIÇÃO", "MARIA DA CONCEICAO"),
        (" ana ", "ANA"),
    ],
)
def test_names_share_a_key_whatever_the_accents_case_and_marks(name: str, key: str) -> None:
    assert nome_normalizado(name) == key


@pytest.mark.parametrize(
    ("sigla", "expected"),
    [
        ("PS", {"PS"}),
        ("PPD/PSD.CDS-PP.PPM", {"PPD/PSD", "CDS-PP", "PPM"}),
        ("B.E.", {"BE"}),
        ("P.N.R.", {"PNR"}),
        ("PCP-PEV", {"PCP-PEV"}),
        ("PPD/PSD.CDS-PP.IL.A", {"PPD/PSD", "CDS-PP", "IL", "A"}),
        ("L", {"L"}),
        ("", set()),
        (None, set()),
        # A label any list of independents may carry is not a party.
        ("IND", set()),
        ("PS.INDEPENDENTES", {"PS"}),
    ],
)
def test_a_list_key_names_its_parties(sigla: str | None, expected: set[str]) -> None:
    assert partidos(sigla) == expected


def test_two_sources_of_one_candidacy_are_one_person() -> None:
    found = pessoas(linha("a"), linha("b", fonte="sgmai-candidatos"))
    assert found == {"a": ("a", MESMA), "b": ("a", MESMA)}
    tables = ligar([linha("a"), linha("b", fonte="sgmai-candidatos")])
    assert tables["pessoa"] == [
        {"pessoa_id": tables["pessoa_ligacao"][0]["pessoa_id"], "nome_normalizado": NOME}
    ]
    assert [(link["confianca"], link["revista"]) for link in tables["pessoa_ligacao"]] == [
        ("alta", False),
        ("alta", False),
    ]


def test_a_name_alone_never_links() -> None:
    found = pessoas(
        linha("a"),
        linha("b", lugar=ANADIA),  # another concelho, same act
        linha("c", D2017, lugar=ANADIA, sigla="CH"),  # same concelho, another party
        linha("d", D2017, "PE", None, nivel="total"),  # a national list
        linha("e", D2021, "PE", None, nivel="total"),
    )
    assert {key: method for key, (_, method) in found.items()} == dict.fromkeys("abcde", SEM)
    assert len({label for label, _ in found.values()}) == 5
    link = ligar([linha("a")])["pessoa_ligacao"][0]
    assert (link["metodo"], link["confianca"], link["revista"]) == (SEM, None, False)


def test_two_organs_of_one_concelho_in_one_act() -> None:
    found = pessoas(
        linha("a", orgao="CM", sigla="PPD/PSD.CDS-PP"),
        linha("b", orgao="AM", sigla="PPD/PSD"),
        linha("c", orgao="AF", sigla="PS", territorio="010103"),  # no party in common
    )
    assert found == {"a": ("a", ATO), "b": ("a", ATO), "c": ("c", SEM)}
    # A short name is not enough beyond one candidacy.
    short = pessoas(linha("a", nome="ANA SILVA"), linha("b", orgao="AM", nome="ANA SILVA"))
    assert short == {"a": ("a", SEM), "b": ("b", SEM)}


def test_a_name_that_stands_twice_where_one_person_cannot_is_two_people() -> None:
    # Two parishes of one concelho: nobody stands for two parish assemblies.
    rows = [
        linha("a", orgao="AF", territorio="010101"),
        linha("b", orgao="AF", territorio="010102"),
        linha("c", orgao="CM"),
        linha("d", D2017, orgao="CM"),
    ]
    found = pessoas(*rows)
    assert {method for _, method in found.values()} == {SEM}
    assert len({label for label, _ in found.values()}) == 4
    # Two lists for one organ in one territory that share no party.
    lists = pessoas(linha("a", sigla="PS"), linha("b", sigla="CH"), linha("c", D2017, sigla="PS"))
    assert {method for _, method in lists.values()} == {SEM}
    # Twice on one list of one source.
    twice = pessoas(linha("a"), linha("b"), linha("c", fonte="sgmai-candidatos"))
    assert {method for _, method in twice.values()} == {SEM}
    # Elsewhere the same name is still linked.
    elsewhere = pessoas(*rows, linha("e", lugar=ANADIA), linha("f", D2017, lugar=ANADIA))
    assert elsewhere["e"] == elsewhere["f"] == ("e", TERRITORIO)
    assert {elsewhere[key][1] for key in "abcd"} == {SEM}


def test_two_sources_may_write_the_key_of_one_list_in_two_ways() -> None:
    found = pessoas(
        linha("a", sigla="PPD/PSD.CDS-PP"), linha("b", sigla="PPD/PSD", fonte="sgmai-candidatos")
    )
    assert found == {"a": ("a", ATO), "b": ("a", ATO)}
    # One source does not: two lists of it are two people, and the place is doubtful.
    same = pessoas(
        linha("a", sigla="PPD/PSD.CDS-PP"),
        linha("b", sigla="PPD/PSD"),
        linha("c", D2017, sigla="PPD/PSD"),
    )
    assert {method for _, method in same.values()} == {SEM}


def test_rows_without_a_list_and_generic_labels_link_nothing() -> None:
    # The same name, organ and territory in two sources, with no list to share.
    none = pessoas(linha("a", sigla=None), linha("b", sigla=None, fonte="sgmai-candidatos"))
    assert none == {"a": ("a", SEM), "b": ("b", SEM)}
    island = linha("a", orgao="ALRAA", lugar="ilha/490000/CORVO", sigla=None, nivel="ilha")
    comp = linha(
        "b", orgao="ALRAA", lugar=None, sigla=None, territorio="SG-C510000", nivel="circulo"
    )
    assert pessoas(island, comp) == {"a": ("a", SEM), "b": ("b", SEM)}
    labels = pessoas(linha("a", D2017, sigla="IND"), linha("b", D2021, sigla="IND"))
    assert labels == {"a": ("a", SEM), "b": ("b", SEM)}
    # Particles are not words of a name: three words with one of them are not a full name.
    short = "PESSOA DA SILVA"
    assert pessoas(linha("a", D2017, nome=short), linha("b", D2021, nome=short)) == {
        "a": ("a", SEM),
        "b": ("b", SEM),
    }


def test_the_same_place_and_party_in_acts_close_in_time() -> None:
    found = pessoas(
        linha("a", D2017, sigla="PS"),
        linha("b", D2021, sigla="PS.L"),
        linha("c", D2025, "AM", sigla="L"),
        linha("z", D2001, sigla="PS"),  # sixteen years before the next
    )
    assert found == {
        "a": ("a", TERRITORIO),
        "b": ("a", TERRITORIO),
        "c": ("a", TERRITORIO),
        "z": ("z", SEM),
    }
    # The nearest earlier act with a list that shares a party, within the years allowed.
    assert pessoas(
        linha("a", D2017, sigla="PS"), linha("b", D2021, sigla="CH"), linha("c", D2025, sigla="PS")
    ) == {"a": ("a", TERRITORIO), "b": ("b", SEM), "c": ("a", TERRITORIO)}
    # Two people of the earlier act fit, or one fits two of the later: nothing is linked.
    two = pessoas(
        linha("a", D2017, "CM", sigla="PS"),
        linha("b", D2017, "AM", sigla="L"),
        linha("c", D2021, sigla="PS.L"),
    )
    assert {method for _, method in two.values()} == {SEM}
    split = pessoas(
        linha("a", D2017, sigla="PS.L"),
        linha("b", D2021, "CM", sigla="PS"),
        linha("c", D2021, "AM", sigla="L"),
    )
    assert {method for _, method in split.values()} == {SEM}
    assert pessoas(linha("a", D2017, nome="ANA SILVA"), linha("b", D2021, nome="ANA SILVA")) == {
        "a": ("a", SEM),
        "b": ("b", SEM),
    }


def test_an_island_and_the_constituency_of_compensation() -> None:
    island = linha("a", orgao="ALRAA", lugar="ilha/490000/CORVO", nivel="ilha")
    same = linha("b", orgao="ALRAA", lugar=None, territorio="SG-C510000", nivel="circulo")
    other = linha(
        "c", orgao="ALRAA", lugar=None, sigla="CH", territorio="SG-C510000", nivel="circulo"
    )
    assert pessoas(island, same) == {"a": ("a", ATO), "b": ("a", ATO)}
    assert pessoas(island, other) == {"a": ("a", SEM), "c": ("c", SEM)}
    second = linha("d", orgao="ALRAA", lugar="ilha/480000/FLORES", nivel="ilha")
    assert {m for _, m in pessoas(island, same, second).values()} == {SEM}


def test_reviewed_pairs_link_and_separate() -> None:
    rows = [linha("a", D2017), linha("b", D2021), linha("c", D2021, lugar=ANADIA)]
    linked = pessoas(*rows, revisoes=Revisoes(ligar=(frozenset(("b", "c")),)))
    assert linked == {"a": ("a", TERRITORIO), "b": ("a", MANUAL), "c": ("a", MANUAL)}
    tables = ligar(rows, Revisoes(ligar=(frozenset(("b", "c")),)))
    reviewed = {link["candidatura_id"]: link["revista"] for link in tables["pessoa_ligacao"]}
    assert reviewed == {"a": False, "b": True, "c": True}

    apart = pessoas(*rows, revisoes=Revisoes(separar=(frozenset(("a", "b")),)))
    assert {label for label, _ in apart.values()} == {"a", "b", "c"}

    with pytest.raises(PessoasError, match="a candidacy that does not exist: \\['x'\\]"):
        ligar(rows, Revisoes(ligar=(frozenset(("a", "x")),)))
    with pytest.raises(PessoasError, match="no rule links a and c: the separation is not needed"):
        ligar(rows, Revisoes(separar=(frozenset(("a", "c")),)))
    with pytest.raises(PessoasError, match="the rules already link a and b"):
        ligar(rows, Revisoes(ligar=(frozenset(("a", "b")),)))
    chain = [linha("a", D2017), linha("b", D2021), linha("c", D2025)]
    with pytest.raises(PessoasError, match="a and c stay linked; separate a pair of: a — b — c"):
        ligar(chain, Revisoes(separar=(frozenset(("a", "c")),)))
    with pytest.raises(PessoasError, match="identifier comes twice"):
        ligar([linha("a"), linha("a")])


def test_reviews_are_read_from_a_versioned_file(tmp_path: Path) -> None:
    path = tmp_path / "pessoas.yaml"
    assert carregar_revisoes(path) == Revisoes()
    path.write_text(
        "ligar:\n  - candidaturas: [a, b]\n    motivo: m\n    evidencia: e\nseparar: []\n",
        encoding="utf-8",
    )
    assert carregar_revisoes(path) == Revisoes(ligar=(frozenset(("a", "b")),))
    for text, message in (
        ("ligar: [", "pessoas.yaml"),
        ("outro: []", "expected the lists ligar and separar"),
        ("- a", "expected the lists ligar and separar"),
        ("ligar: 3", "ligar must be a list"),
        ("ligar: [3]", "expected candidaturas, motivo and evidencia"),
        ("ligar:\n  - {candidaturas: [a], motivo: m, evidencia: e}", "needs two candidacies"),
        ("ligar:\n  - {candidaturas: [a, a], motivo: m, evidencia: e}", "needs two candidacies"),
        ("ligar:\n  - {candidaturas: [a, b], motivo: ' ', evidencia: e}", "a reason and its"),
        ("separar:\n  - {candidaturas: a, motivo: m, evidencia: e}", "needs two candidacies"),
    ):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(PessoasError, match=message):
            carregar_revisoes(path)
    path.write_text("", encoding="utf-8")
    assert carregar_revisoes(path) == Revisoes()


def test_built_acts_are_linked_and_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = _act(tmp_path, documentos(), monkeypatch)
    build(ACORES, data)
    assert atos_com_candidaturas(data / "processed") == [ACORES]
    rows = ler_ato(data / "processed", ACORES)
    places = {(row.nivel, row.lugar) for row in rows}
    assert places == {("ilha", "ilha/490000/ILHA DO CORVO"), ("circulo", None)}
    assert {row.dia for row in rows} == {date(2024, 2, 4)}
    assert {row.nome for row in rows if row.sigla_chave == "B"} == {"PESSOA CINCO"}

    assert construir(data) == {"pessoa": 6, "pessoa_ligacao": 6}
    links = pq.read_table(data / "processed" / "_pessoas" / "pessoa_ligacao.parquet").to_pylist()
    # Two words are not a full name: the island and the compensation rows stay apart.
    assert {link["metodo"] for link in links} == {SEM}
    assert resumo(data) == {
        "candidaturas": 6,
        "pessoas": 6,
        "pessoas com várias candidaturas": 0,
        MESMA: 0,
        ATO: 0,
        TERRITORIO: 0,
        MANUAL: 0,
        SEM: 6,
    }
    assert construir(data) == {"pessoa": 6, "pessoa_ligacao": 6}  # the same again

    (data / "processed" / "nao-e-ato").mkdir()
    (data / "processed" / "nao-e-ato" / "candidatura.parquet").write_bytes(b"x")
    with pytest.raises(PessoasError, match="folders that are not acts"):
        construir(data)
    with pytest.raises(PessoasError, match="pe-2024-06-09"):
        ler_ato(data / "processed", "pe-2024-06-09")
    with pytest.raises(PessoasError, match="_pessoas"):
        resumo(tmp_path / "empty")


def test_the_suppression_list_is_read_and_matched_by_name(tmp_path: Path) -> None:
    path = tmp_path / "supressao.yaml"
    assert carregar_supressao(path) == Supressao()
    path.write_text(
        "nomes:\n  - nome: Pessoa Fictícia Um\n  - nome: PESSOA DOIS\n    atos: [al-2021-09-26]\n",
        encoding="utf-8",
    )
    found = carregar_supressao(path)
    assert found.abrange("al-2017-10-01", "PESSOA  FICTICIA UM")
    assert found.abrange("al-2021-09-26", "pessoa dois")
    assert not found.abrange("al-2017-10-01", "PESSOA DOIS")
    assert not found.abrange("al-2021-09-26", "PESSOA TRES")
    for text, message in (
        ("nomes: [", "not valid YAML"),
        ("- a", "expected the list nomes"),
        ("nomes: 3", "expected the list nomes"),
        ("nomes: []\noutros: []", "expected the list nomes"),
        ("nomes: [a]", "expected nome and, to narrow it, atos"),
        ("nomes:\n  - {nome: A, idade: 3}", "expected nome and, to narrow it, atos"),
        ("nomes:\n  - {nome: '...'}", "needs a name"),
        ("nomes:\n  - {nome: A, atos: al-2021-09-26}", "atos must be a list"),
        ("nomes:\n  - {nome: A, atos: [al-1900-01-01]}", "names an act that does not exist"),
    ):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(PessoasError, match=message):
            carregar_supressao(path)


def test_a_suppressed_name_leaves_every_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _act(tmp_path, documentos(), monkeypatch)
    build(ACORES, data)
    folder = data / "processed" / ACORES
    before = pq.read_table(folder / "candidatura.parquet").to_pylist()
    assert sum(row["nome"] == "PESSOA CINCO" for row in before) == 1

    (data / "overrides").mkdir(exist_ok=True)
    listed = data / "overrides" / "supressao.yaml"
    listed.write_text("nomes:\n  - nome: pessoa cinco\n", encoding="utf-8")
    with pytest.raises(PessoasError, match="rebuild \\['alraa-2024-02-04'\\]"):
        construir(data)
    build(ACORES, data)
    after = pq.read_table(folder / "candidatura.parquet").to_pylist()
    assert len(after) == len(before) - 1
    assert not any(row["nome"] == "PESSOA CINCO" for row in after)
    notes = pq.read_table(folder / "fonte_nota.parquet").to_pylist()
    assert [(n["fonte_id"], n["texto"]) for n in notes if n["marcador"] == "supressao"] == [
        (
            f"{ACORES}/sgmai-candidatos",
            "1 nome(s) das listas não são publicados, a pedido dos titulares (docs/privacy.md).",
        )
    ]
    assert construir(data) == {"pessoa": 5, "pessoa_ligacao": 5}
    # A rebuilt act leaves no table of people made from what it replaced.
    build(ACORES, data)
    assert not list((data / "processed" / "_pessoas").glob("*.parquet"))

    # The command prints counts, never a name.
    assert main(["--data", str(data), "link"]) == 0
    listed.write_text("nomes: 3", encoding="utf-8")
    with pytest.raises(BuildError, match="expected the list nomes"):
        build(ACORES, data)
    assert main(["--data", str(data), "link"]) == 1
