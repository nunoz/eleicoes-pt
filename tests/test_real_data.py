"""Slow tests: every act built and validated from the full files in ``data/raw/``.

They are skipped where the raw files are absent (CI, a fresh clone) and never
write into the repository: the build goes to a temporary data directory that
only links to the raw files.
"""

from __future__ import annotations

import shutil
from collections import Counter
from itertools import pairwise
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from eleicoes_pt import correspondencia
from eleicoes_pt.atos import ATOS, ORGAOS
from eleicoes_pt.build import build
from eleicoes_pt.pessoas import Registo, atos_com_candidaturas, construir, ler_ato
from eleicoes_pt.territorio import data_da_lista
from eleicoes_pt.validate import Verificacao, passou, validate

DATA = Path(__file__).parent.parent / "data"

pytestmark = [
    pytest.mark.slow,
    pytest.mark.candidatos,
    pytest.mark.skipif(not (DATA / "raw" / "sgmai").is_dir(), reason="no local raw data"),
]

# What the sources themselves get wrong, per act: rows where the votes do not add
# up to the voters, totals that differ from the sum of their parts, seats that
# differ from d'Hondt without a note, and rows of territories no INE list has at
# the reference date. Any other figure means a source file or the pipeline changed.
# The CNE tables of the legislative elections add rows whose votes do not add up
# (one in 1979, 1983 and 1995, two in 2011, four in 2002, five in 1999, six in 1985
# and 2005), a seat that differs from d'Hondt (1983) and, in 1976, the four island
# districts of the time.
ESPERADO = {
    "pr-1976-06-27": (0, 0, 0, 3),
    "pr-1980-12-07": (0, 0, 0, 0),
    "pr-1986-01-26": (0, 2, 0, 3),
    "pr-1986-02-16": (0, 0, 0, 1),
    "pr-1991-01-13": (0, 0, 0, 0),
    "pr-1996-01-14": (0, 0, 0, 26),
    "pr-2001-01-14": (0, 0, 0, 3),
    "pr-2006-01-22": (0, 0, 0, 3),
    "pr-2011-01-23": (0, 0, 0, 0),
    # The official map counts 30 voters whose votes could not be known, as its note says.
    "pr-2016-01-24": (1, 0, 0, 0),
    "pr-2021-01-24": (0, 0, 0, 0),
    "pr-2026-01-18": (0, 0, 0, 0),
    "pr-2026-02-08": (0, 0, 0, 0),
    "ar-2002-03-17": (4, 0, 0, 3),
    "ar-2005-02-20": (6, 0, 0, 3),
    "ar-2009-09-27": (0, 0, 0, 0),
    "ar-2011-06-05": (2, 0, 0, 0),
    "ar-2015-10-04": (0, 0, 0, 0),
    "ar-2019-10-06": (0, 1, 0, 0),
    "ar-2022-01-30": (0, 0, 0, 0),
    "ar-2024-03-10": (0, 0, 0, 0),
    "ar-2025-05-18": (0, 0, 0, 0),
    "pe-1987-07-19": (0, 0, 0, 1),
    "pe-1989-06-18": (0, 2, 0, 0),
    "pe-1994-06-12": (0, 1, 0, 26),
    "pe-1999-06-13": (0, 0, 0, 3),
    "pe-2004-06-13": (0, 0, 0, 3),
    "pe-2009-06-07": (0, 0, 0, 0),
    "pe-2014-05-25": (0, 0, 0, 0),
    "pe-2019-05-26": (0, 1, 0, 0),
    "pe-2024-06-09": (0, 0, 0, 0),
    "alram-2007-05-06": (0, 0, 0, 0),
    "alram-2011-10-09": (0, 0, 0, 0),
    "alram-2015-03-29": (0, 0, 0, 0),
    "alram-2019-09-22": (0, 0, 0, 0),
    "alram-2023-09-24": (0, 0, 0, 0),
    "alram-2024-05-26": (0, 0, 0, 0),
    "alram-2025-03-23": (0, 0, 0, 0),
    "alraa-2024-02-04": (0, 0, 0, 0),
    "al-1976-12-12": (6, 0, 4, 15),
    "al-1979-12-16": (0, 0, 1, 0),
    "al-1982-12-12": (0, 0, 2, 6),
    "al-1985-12-15": (0, 0, 6, 3),
    "al-1989-12-17": (0, 0, 3, 0),
    "al-1993-12-12": (0, 0, 4, 78),
    "al-1997-12-14": (0, 1, 1, 72),
    "al-2001-12-16": (0, 13, 2, 0),
    "al-2005-10-09": (188, 0, 9, 0),
    "al-2009-10-11": (0, 0, 0, 0),
    "al-2013-09-29": (0, 0, 1, 0),
    "al-2017-10-01": (0, 0, 0, 0),
    "al-2021-09-26": (0, 0, 7, 0),
    "al-2025-10-12": (0, 0, 5, 0),
    "ac-1975-04-25": (0, 0, 0, 1),
    "ar-1976-04-25": (0, 0, 0, 5),
    "ar-1979-12-02": (1, 0, 0, 0),
    "ar-1980-10-05": (0, 0, 0, 0),
    "ar-1983-04-25": (1, 0, 1, 2),
    "ar-1985-10-06": (6, 2, 0, 1),
    "ar-1987-07-19": (0, 0, 0, 1),
    "ar-1991-10-06": (0, 2, 0, 0),
    "ar-1995-10-01": (1, 10, 0, 26),
    "ar-1999-10-10": (5, 0, 0, 3),
    "ref-1998-06-28": (0, 0, 0, 0),
    "ref-1998-11-08": (0, 0, 0, 0),
    "ref-2007-02-11": (0, 0, 0, 0),
    # The CNE book of the regional elections leaves out the lists that never won a
    # seat, so the votes of 1980 to 1992 do not add up where such a list stood; one
    # of its totals differs from the islands (1984) and two rows of seats from
    # d'Hondt (Madeira, 1976). The official maps print one vote too many in a row
    # and in the total (Açores, 2008) and one list wrongly in a row (Madeira, 2000).
    "alraa-1976-06-27": (0, 0, 0, 0),
    "alraa-1980-10-05": (10, 0, 0, 0),
    "alraa-1984-10-14": (9, 1, 0, 0),
    "alraa-1988-10-09": (5, 0, 0, 0),
    "alraa-1992-10-11": (10, 0, 0, 0),
    "alraa-1996-10-13": (0, 0, 0, 0),
    "alraa-2000-10-15": (0, 0, 0, 0),
    "alraa-2004-10-17": (0, 0, 0, 0),
    "alraa-2008-10-19": (2, 0, 0, 0),
    "alraa-2012-10-14": (0, 0, 0, 0),
    "alraa-2016-10-16": (0, 0, 0, 0),
    "alraa-2020-10-25": (0, 0, 0, 0),
    "alram-1976-06-27": (0, 0, 2, 0),
    "alram-1980-10-05": (12, 0, 0, 0),
    "alram-1984-10-14": (12, 0, 0, 0),
    "alram-1988-10-09": (3, 0, 0, 0),
    "alram-1992-10-11": (2, 0, 0, 0),
    "alram-1996-10-13": (0, 0, 0, 0),
    "alram-2000-10-15": (1, 0, 0, 0),
    "alram-2004-10-17": (0, 0, 0, 0),
}
CHECKS = ("soma-votos", "soma-filhos", "dhondt", "territorio-fora-da-referencia")


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("data")
    (root / "raw").symlink_to(DATA / "raw", target_is_directory=True)
    shutil.copy(DATA / "manifest.yaml", root / "manifest.yaml")
    shutil.copytree(DATA / "overrides", root / "overrides")
    shutil.copytree(DATA / "transcricoes", root / "transcricoes")
    return root


def checked(ato_id: str, data: Path) -> dict[str, Verificacao]:
    build(ato_id, data)
    results = validate(ato_id, data)
    assert passou(results)
    return {r.id: r for r in results}


# In 2024 electors could vote away from where they are registered: some
# territories count more voters than electors. The official map of 2013 prints
# one such row (Covelas, 030906: 420 electors and 422 voters).
MAIS_VOTANTES = {"pe-2024-06-09": 21, "al-2013-09-29": 1}


def test_every_act_has_expectations() -> None:
    assert sorted(ESPERADO) == sorted(ATOS)


@pytest.mark.parametrize("ato_id", sorted(ESPERADO))
def test_act_meets_the_gate(ato_id: str, data: Path) -> None:
    found = checked(ato_id, data)
    ato = ATOS[ato_id]
    assert tuple(len(found[check].linhas) for check in CHECKS) == ESPERADO[ato_id]
    assert len(found["votantes-inscritos"].linhas) == MAIS_VOTANTES.get(ato_id, 0)

    chosen = pq.read_table(data / "processed" / ato_id / "resultado.parquet").to_pylist()
    for orgao in ato.orgaos:
        for nivel in ORGAOS[orgao].cobre:
            rows = sum(1 for r in chosen if (r["orgao"], r["nivel"]) == (orgao, nivel))
            assert rows == ato.esperado(nivel)
    # Every source row is tied to a territory, and every territory of the table is used.
    territories = pq.read_table(data / "processed" / ato_id / "territorio.parquet").to_pylist()
    assert sum(1 for t in territories if t["nivel"] == "concelho") == ato.concelhos
    assert sum(1 for t in territories if t["nivel"] == "freguesia") == ato.freguesias


def test_every_ine_freguesia_of_every_act_has_a_lineage_or_is_alone_in_its_list(
    data: Path,
) -> None:
    """The documents of the INE tie the lists the acts use; what they do not tie is counted."""
    docs = correspondencia.ler_documentos(data)
    links = correspondencia.ligacoes(docs)
    found = correspondencia.linhagens(links)
    relations = Counter(link.relacao for link in links)
    assert (len(links), len(found.nos)) == (21985, 5510)
    assert relations[correspondencia.AGREGADO] == 2062
    assert relations[correspondencia.REPOSTO] == relations[correspondencia.DESAGREGADO] - 1 == 302
    assert sum(1 for link in links if link.parcial) == 11
    differ = correspondencia.desacordos(docs)
    assert (len(differ["so_na_lista"]), len(differ["so_na_correspondencia"])) == (2, 10)
    assert [key for key in found.nos if "-" in key] == ["110633-2011"]
    alone: set[tuple[int, str]] = set()
    for ato_id, ato in ATOS.items():
        path = data / "processed" / ato_id / "territorio.parquet"
        if not path.is_file():
            build(ato_id, data)
        for row in pq.read_table(path).to_pylist():
            if row["sistema"] != "INE" or row["nivel"] not in ("freguesia", "concelho"):
                continue
            day = data_da_lista(row["fonte_local"]) or ato.territorio_data
            if (day, row["territorio_id"]) not in found.chave:
                alone.add((day.year, row["territorio_id"]))
    # Freguesias of one list that the comparison list does not align with the next.
    assert sorted(alone) == [
        (1981, "170308"),
        (1981, "310801"),
        (1991, "100117"),
        (1991, "110718"),
        (1991, "110720"),
        (1991, "110721"),
        (1991, "110725"),
    ]


def test_parliament_acts_note_what_the_workbooks_leave_out(data: Path) -> None:
    assert checked("ar-1995-10-01", data)["fonte-por-ler"].linhas == []
    # The national row prints the seats of the whole assembly; its lists, those won at home.
    assert [r[2:5] for r in checked("ar-1979-12-02", data)["soma-mandatos"].linhas] == [
        ("PT", 250, 246)
    ]
    # Until 1979 the Azores were three constituencies, printed as one region.
    assert len(checked("ac-1975-04-25", data)["dhondt-varios-circulos"].linhas) == 1


def test_acts_with_results_abroad_add_up(data: Path) -> None:
    found = checked("ar-2024-03-10", data)
    assert found["soma-total"].linhas == []
    assert found["soma-mandatos"].linhas == []
    assert found["territorio-da-fonte"].linhas == [
        ("ar-2024-03-10/cne-quadro", "continente", 2),
        ("ar-2024-03-10/sgmai", "consulado", 24),
        ("ar-2024-03-10/sgmai", "continente", 2),
        ("ar-2024-03-10/sgmai", "pais-estrangeiro", 15),
        # The lists of the two constituencies abroad, in the territories the results define.
        ("ar-2024-03-10/sgmai-candidatos", "continente", 2),
    ]
    by_source = pq.read_table(data / "processed" / "ar-2024-03-10" / "resultado_fonte.parquet")
    seats = {
        r["nivel"]: r["mandatos"]
        for r in by_source.to_pylist()
        if r["nivel"] in ("total", "pais") and r["fonte_id"] == "ar-2024-03-10/sgmai"
    }
    assert seats == {"total": 230, "pais": 226}
    # The islands of the Azores elect 52 members and the compensation circle 5.
    acores = pq.read_table(data / "processed" / "alraa-2024-02-04" / "resultado.parquet")
    by_level = {
        nivel: sum(r["mandatos"] for r in acores.to_pylist() if r["nivel"] == nivel)
        for nivel in ("ilha", "regiao")
    }
    assert by_level == {"ilha": 52, "regiao": 57}
    # The first round of 1986 prints two rows twice among the freguesias.
    assert len(checked("pr-1986-01-26", data)["soma-filhos"].linhas) == 2


# Per act read from a workbook of the vote abroad: continents, countries and consulates.
EMIGRACAO = [
    ("ar-1995-10-01", 5, 13, 17),
    ("ar-1999-10-10", 5, 12, 17),
    ("ar-2002-03-17", 5, 12, 17),
    ("ar-2005-02-20", 5, 11, 17),
]


@pytest.mark.parametrize(("ato_id", "continentes", "paises", "consulados"), EMIGRACAO)
def test_the_vote_abroad_until_2005_comes_from_its_own_workbook(
    ato_id: str, continentes: int, paises: int, consulados: int, data: Path
) -> None:
    fonte_id = f"{ato_id}/sgmai-estrangeiro"
    territories = {
        t["territorio_id"]: t
        for t in pq.read_table(data / "processed" / ato_id / "territorio.parquet").to_pylist()
    }
    abroad = [t for t in territories.values() if t["territorio_id"].startswith("SG-E")]
    assert Counter(t["nivel"] for t in abroad) == {
        "continente": continentes,
        "pais-estrangeiro": paises,
        "consulado": consulados,
    }
    # The two constituencies hang from the vote abroad, a continent from its constituency,
    # a country from its continent or, in Europe, from the constituency.
    parents = Counter(
        (t["nivel"], territories[t["pai_id"]]["nivel"], t["pai_id"][:5]) for t in abroad
    )
    assert parents["continente", "estrangeiro", "EST"] == 2
    assert parents["continente", "continente", "SG-E2"] == 3
    assert sum(n for key, n in parents.items() if key[:2] == ("consulado", "pais-estrangeiro")) == (
        consulados
    )
    assert not [key for key in parents if key[0] == "pais-estrangeiro" and key[1] != "continente"]
    chosen = {
        r["territorio_id"]: r
        for r in pq.read_table(data / "processed" / ato_id / "resultado.parquet").to_pylist()
    }
    # The definitive count of the CNE stands for the constituencies; the rest is this workbook.
    by_source = Counter(chosen[t["territorio_id"]]["fonte_id"] for t in abroad)
    assert by_source == {f"{ato_id}/cne-quadro": 2, fonte_id: len(abroad) - 2}
    found = checked(ato_id, data)
    for check in ("fonte-por-ler", "sem-definitivo", "fonte-substituida"):
        assert found[check].linhas == [], check


def test_the_repeated_vote_of_2022_replaces_the_first_in_europe(data: Path) -> None:
    ato_id = "ar-2022-01-30"
    first, second = f"{ato_id}/sgmai", f"{ato_id}/sgmai-repeticao-europa"
    by_source = {
        (r["fonte_id"], r["territorio_id"]): r["votantes"]
        for r in pq.read_table(data / "processed" / ato_id / "resultado_fonte.parquet").to_pylist()
    }
    europa, fora = "SG-E800000", "SG-E900000"
    assert (by_source[first, europa], by_source[second, europa]) == (193_349, 109_350)
    assert by_source[first, fora] == by_source[second, fora] == 64_442
    chosen = {
        r["territorio_id"]: r["fonte_id"]
        for r in pq.read_table(data / "processed" / ato_id / "resultado.parquet").to_pylist()
    }
    abroad = Counter(source for key, source in chosen.items() if key.startswith("SG-E"))
    assert abroad == {f"{ato_id}/cne-quadro": 2, second: 47}
    assert chosen["EST"] == second
    # Spain is one row in the second workbook; the first has three consulates and the Netherlands.
    replaced = [r[3] for r in checked(ato_id, data)["fonte-substituida"].linhas]
    assert replaced == ["SG-E810801", "SG-E810803", "SG-E810899", "SG-E811201", "SG-E811200"]
    assert chosen["SG-E810899-R"] == second
    found = checked(ato_id, data)
    for check in ("fonte-por-ler", "soma-circulos", "soma-circulos-listas"):
        assert found[check].linhas == [], check


# The national row of each referendum in the official map of the CNE: electors,
# voters, blank and null votes, Sim and Não.
REFERENDOS = {
    "ref-1998-06-28": (8_496_089, 2_709_503, 29_057, 15_562, 1_308_130, 1_356_754),
    "ref-1998-11-08": (8_640_026, 4_157_447, 96_501, 76_395, 1_453_749, 2_530_802),
    "ref-2007-02-11": (8_814_016, 3_840_176, 48_094, 25_884, 2_231_529, 1_534_669),
}


@pytest.mark.parametrize("ato_id", sorted(REFERENDOS))
def test_referendums_have_the_official_national_row(ato_id: str, data: Path) -> None:
    found = checked(ato_id, data)
    folder = data / "processed" / ato_id
    (row,) = [
        r for r in pq.read_table(folder / "resultado.parquet").to_pylist() if r["nivel"] == "pais"
    ]
    assert (row["fonte_id"], row["apuramento"]) == (f"{ato_id}/cne-mapa-referendo", "definitivo")
    votes = {
        r["sigla"]: r["votos"]
        for r in pq.read_table(folder / "resultado_opcao.parquet").to_pylist()
        if r["territorio_id"] == row["territorio_id"]
    }
    figures = (row["inscritos"], row["votantes"], row["brancos"], row["nulos"])
    assert (*figures, votes["Sim"], votes["Não"]) == REFERENDOS[ato_id]
    assert set(votes) == {"Sim", "Não"} and row["mandatos"] is None
    by_source = Counter(
        (r["nivel"], r["apuramento"])
        for r in pq.read_table(folder / "resultado_fonte.parquet").to_pylist()
    )
    if ato_id == "ref-2007-02-11":
        # The site of the provisional count gives every level; the map, the country.
        assert by_source == {
            ("pais", "definitivo"): 1,
            ("pais", "provisorio"): 1,
            ("regiao", "provisorio"): 2,
            ("distrito", "provisorio"): 18,
            ("concelho", "provisorio"): 308,
            ("freguesia", "provisorio"): 4260,
        }
        assert len(found["provisorio-definitivo"].linhas) == 1
        assert len(found["provisorio-definitivo-listas"].linhas) == 2
    else:
        assert by_source == {("pais", "definitivo"): 1}  # nothing below the country


# Seats of the lists over the constituencies of each CNE table. The table of 1983
# prints one seat too many in the constituency outside Europe.
MANDATOS_AR = {1976: 263, 1979: 250, 1980: 250, 1983: 251, 1985: 250, 1987: 250}
LEGISLATIVAS = sorted(ato_id for ato_id in ESPERADO if ato_id.startswith("ar-"))


@pytest.mark.parametrize("ato_id", LEGISLATIVAS)
def test_parliament_acts_have_the_definitive_count_by_constituency(ato_id: str, data: Path) -> None:
    found = checked(ato_id, data)
    year = ATOS[ato_id].data.year
    fonte_id = f"{ato_id}/cne-quadro"
    chosen = pq.read_table(data / "processed" / ato_id / "resultado.parquet").to_pylist()
    definitive = [r for r in chosen if r["apuramento"] == "definitivo"]
    assert {r["fonte_id"] for r in definitive} == {fonte_id}
    levels = Counter(r["nivel"] for r in definitive)
    # In 1976 the islands were four districts; since 1979 they are two regions.
    expected = {"distrito": 22} if year == 1976 else {"distrito": 18, "regiao": 2}
    assert levels == {**expected, "continente": 2, "total": 1}
    assert found["sem-definitivo"].linhas == []
    assert found["so-provisorio"].linhas == []
    # The table reuses the emigration constituencies of the SGMAI workbooks, if they have them.
    abroad = {r["territorio_id"][:4] for r in definitive if r["nivel"] == "continente"}
    assert abroad == ({"SG-E"} if year >= 1995 else {"CN-E"})
    options = pq.read_table(data / "processed" / ato_id / "resultado_opcao.parquet").to_pylist()
    keys = {r["territorio_id"] for r in definitive if r["nivel"] != "total"}
    seats = sum(o["mandatos"] or 0 for o in options if o["territorio_id"] in keys)
    assert seats == MANDATOS_AR.get(year, 230)


# Per act with an official map: definitive rows of the freguesias, seats that differ
# from the method under a note of the map, rows set aside by a correction, elected.
OFICIAIS = [
    ("al-2013-09-29", 3091, 3, 2, 35726),
    ("al-2017-10-01", 3091, 2, 0, 35548),
    ("al-2021-09-26", 3091, 4, 0, 35204),
    ("al-2025-10-12", 3259, 0, 5, 36353),
]


@pytest.mark.parametrize(("ato_id", "parishes", "noted", "set_aside", "elected"), OFICIAIS)
def test_acts_with_an_official_map_have_the_definitive_count(
    ato_id: str, parishes: int, noted: int, set_aside: int, elected: int, data: Path
) -> None:
    found = checked(ato_id, data)
    chosen = pq.read_table(data / "processed" / ato_id / "resultado.parquet").to_pylist()
    for orgao in ("CM", "AM"):
        rows = [r for r in chosen if (r["orgao"], r["nivel"]) == (orgao, "concelho")]
        assert {r["apuramento"] for r in rows} == {"definitivo"}
    rows = [r for r in chosen if (r["orgao"], r["nivel"]) == ("AF", "freguesia")]
    assert sum(1 for r in rows if r["apuramento"] == "definitivo") == parishes
    assert len(found["dhondt-com-nota"].linhas) == noted
    # The map of 2025 has a row for Corvo, which has no parish assembly; the others do not.
    missing = [] if ato_id == "al-2025-10-12" else [("AF", "490101", "Corvo")]
    assert [r[:3] for r in found["sem-definitivo"].linhas] == missing
    assert found["so-provisorio"].linhas == []
    # Rows a versioned correction sets aside keep their turnout and lose their lists.
    aside = [r for r in chosen if "correção" in (r["mensagem"] or "")]
    assert len(aside) == set_aside
    options = pq.read_table(data / "processed" / ato_id / "resultado_opcao.parquet").to_pylist()
    keys = {(r["fonte_id"], r["orgao"], r["territorio_id"]) for r in aside}
    assert not [o for o in options if (o["fonte_id"], o["orgao"], o["territorio_id"]) in keys]
    assert all(r["inscritos"] is not None for r in aside)
    people = pq.read_table(data / "processed" / ato_id / "candidatura.parquet").to_pylist()
    assert sum(1 for p in people if p["fonte_id"] == f"{ato_id}/cne-mapa") == elected


# Per act whose results site publishes names: the names on its lists, those of
# whom the site says whether they were elected, and those elected. The sites of
# 2015 and 2019 give no names of elected; those of the local elections give the
# head of each list for the câmara and say which list has its president.
CANDIDATOS = {
    "ar-2015-10-04": (4524, 0, 0),
    "ar-2019-10-06": (5979, 0, 0),
    "ar-2022-01-30": (5259, 5259, 230),
    "ar-2024-03-10": (4633, 4633, 230),
    "ar-2025-05-18": (4757, 4757, 230),
    "pe-2019-05-26": (483, 483, 21),
    "pe-2024-06-09": (478, 478, 21),
    "alram-2019-09-22": (1598, 0, 0),
    "alram-2023-09-24": (1222, 1222, 47),
    "alram-2024-05-26": (1316, 1316, 47),
    "alram-2025-03-23": (1316, 1316, 47),
    "alraa-2024-02-04": (976, 976, 57),
    "al-2017-10-01": (1404, 308, 308),
    "al-2021-09-26": (1572, 308, 308),
    "al-2025-10-12": (1583, 308, 308),
}


@pytest.mark.parametrize(
    ("ato_id", "listas"), [("ar-2002-03-17", (10, 9)), ("ar-2005-02-20", (8, 9))]
)
def test_the_lists_of_the_constituencies_abroad_come_from_their_workbook(
    ato_id: str, listas: tuple[int, int], data: Path
) -> None:
    found = checked(ato_id, data)  # builds the act if no earlier test did
    fonte_id = f"{ato_id}/sgmai-estrangeiro"
    names = pq.read_table(data / "processed" / ato_id / "candidatura.parquet").to_pylist()
    # The official map names the deputies elected, and they stay beside the lists.
    assert {p["fonte_id"] for p in names} == {fonte_id, f"{ato_id}/cne-mapa-nacional"}
    people = [p for p in names if p["fonte_id"] == fonte_id]
    by_place = {
        place: {p["sigla"] for p in people if p["territorio_id"] == place}
        for place in ("SG-E100000", "SG-E200000")
    }
    assert (len(by_place["SG-E100000"]), len(by_place["SG-E200000"])) == listas
    # Every list has two effective names and two alternates; the sheet does not say who won.
    total = sum(listas)
    assert Counter((p["efetivo"], p["ordem"]) for p in people) == dict.fromkeys(
        [(True, 1), (True, 2), (False, 1), (False, 2)], total
    )
    assert {p["eleito"] for p in people} == {None}
    # One list is written otherwise than in every source of results of its constituency.
    assert [row[:3] for row in found["candidatos-sem-lista"].linhas] == [
        (fonte_id, "AR", "SG-E100000" if ato_id.startswith("ar-2002") else "SG-E200000")
    ]
    # The sheet names no one as elected, so its seats are not held against its names.
    assert found["eleitos-mandatos"].linhas == []
    assert found["dados-pessoais"].linhas == []
    assert found["chaves-unicas"].linhas == []


# act: presidents of câmara and of junta derived, places left without one, differences from the
# president the results site marks.
PRESIDENTES = {
    "al-2005-10-09": (308, 4135, 0, 0),
    "al-2009-10-11": (308, 4113, 3, 0),
    "al-2013-09-29": (307, 3078, 8, 0),
    "al-2017-10-01": (308, 3078, 7, 1),
    "al-2021-09-26": (306, 3040, 25, 3),
    "al-2025-10-12": (303, 3206, 6, 1),
}


@pytest.mark.parametrize("ato_id", sorted(PRESIDENTES))
def test_the_presidents_are_derived_from_the_official_map(ato_id: str, data: Path) -> None:
    found = checked(ato_id, data)  # builds the act if no earlier test did
    camaras, juntas, por_derivar, diferentes = PRESIDENTES[ato_id]
    derived = pq.read_table(data / "processed" / ato_id / "cargo_derivado.parquet").to_pylist()
    assert Counter(d["cargo"] for d in derived) == {
        "presidente-da-camara": camaras,
        "presidente-da-junta": juntas,
    }
    roles = {"cne-mapa-eleitos"} if ato_id < "al-2013" else {"cne-mapa"}
    if ato_id.startswith("al-2009"):
        roles.add("cne-mapa-retificacao")  # Oeiras and Sintra, which the map left out
    assert {d["fonte_id"] for d in derived} == {f"{ato_id}/{role}" for role in roles}
    people = {
        p["candidatura_id"]: p
        for p in pq.read_table(data / "processed" / ato_id / "candidatura.parquet").to_pylist()
    }
    assert all(
        (people[d["candidatura_id"]]["eleito"], people[d["candidatura_id"]]["ordem"]) == (True, 1)
        for d in derived
    )
    assert found["cargo-derivado"].linhas == []
    assert len(found["presidente-por-derivar"].linhas) == por_derivar
    assert len(found["presidente-derivado-outra-fonte"].linhas) == diferentes


# act: presidents the CNE lists, those of a list that is not the most voted in the count at hand,
# names that differ from the president derived from the official map.
PUBLICADOS = {
    "al-1976-12-12": (304, 0, 0),
    "al-1979-12-16": (305, 10, 0),
    "al-1982-12-12": (305, 0, 0),
    "al-1985-12-15": (305, 0, 0),
    "al-1989-12-17": (305, 0, 0),
    "al-1993-12-12": (305, 0, 0),
    "al-1997-12-14": (305, 0, 0),
    "al-2001-12-16": (308, 0, 0),
    "al-2005-10-09": (308, 1, 2),
}


@pytest.mark.parametrize("ato_id", sorted(PUBLICADOS))
def test_the_presidents_the_cne_lists_are_one_for_each_concelho(ato_id: str, data: Path) -> None:
    found = checked(ato_id, data)
    presidentes, outra_lista, outro_nome = PUBLICADOS[ato_id]
    rows = pq.read_table(data / "processed" / ato_id / "cargo_publicado.parquet").to_pylist()
    assert len(rows) == len({row["territorio_id"] for row in rows}) == presidentes
    assert ATOS[ato_id].concelhos == presidentes
    assert found["presidente-por-publicar"].linhas == []
    assert found["cargo-publicado"].linhas == []
    assert len(found["presidente-publicado-lista"].linhas) == outra_lista
    assert len(found["presidente-publicado-derivado"].linhas) == outro_nome


def test_only_acts_with_an_official_map_of_elected_have_presidents_derived(data: Path) -> None:
    for ato_id in ("al-2001-12-16", "ar-2024-03-10"):
        checked(ato_id, data)
        path = data / "processed" / ato_id / "cargo_derivado.parquet"
        assert pq.read_metadata(path).num_rows == 0


def test_the_map_of_2005_gives_the_elected_and_names_its_territories(data: Path) -> None:
    ato_id = "al-2005-10-09"
    found = checked(ato_id, data)
    fonte_id = f"{ato_id}/cne-mapa-eleitos"
    people = pq.read_table(data / "processed" / ato_id / "candidatura.parquet").to_pylist()
    assert {p["fonte_id"] for p in people} == {fonte_id}
    assert Counter(p["orgao"] for p in people) == {"AF": 34371, "AM": 6885, "CM": 2046}
    assert {(p["eleito"], p["efetivo"]) for p in people} == {(True, None)}
    places = Counter((p["orgao"], p["territorio_id"]) for p in people)
    assert Counter(orgao for orgao, _ in places) == {"AF": 4135, "AM": 308, "CM": 308}
    aliases = pq.read_table(data / "processed" / ato_id / "territorio_alias.parquet").to_pylist()
    tied = Counter((a["metodo"], a["nome_confere"]) for a in aliases if a["fonte_id"] == fonte_id)
    assert tied == {("so-nome", True): 4705, ("so-nome", False): 128, ("correcao", False): 42}
    assert len(found["territorio-so-nome"].linhas) == 170 + 13  # and the list of presidents
    assert found["dados-pessoais"].linhas == []
    notes = pq.read_table(data / "processed" / ato_id / "fonte_nota.parquet").to_pylist()
    marks = {n["marcador"]: str(n["texto"]) for n in notes if n["fonte_id"] == fonte_id}
    assert marks["blocos por ligar"].startswith("1 blocos de eleitos de freguesias, com 7 nomes")
    assert marks["plenarios"].startswith("124 freguesias com plenário")


def test_the_map_of_2005_gives_the_definitive_results(data: Path) -> None:
    ato_id = "al-2005-10-09"
    found = checked(ato_id, data)
    fonte_id = f"{ato_id}/cne-mapa-eleitos"
    folder = data / "processed" / ato_id
    printed = pq.read_table(folder / "resultado_fonte.parquet").to_pylist()
    rows = {(r["orgao"], r["territorio_id"]): r for r in printed if r["fonte_id"] == fonte_id}
    assert Counter(orgao for orgao, _ in rows) == {"AF": 4259, "AM": 308, "CM": 308}
    assert sum(r["votantes"] is None for r in rows.values()) == 124  # plenaries of electors
    options = pq.read_table(folder / "resultado_opcao_fonte.parquet").to_pylist()
    lists = [o for o in options if o["fonte_id"] == fonte_id]
    seats: Counter[str] = Counter()
    for option in lists:
        seats[str(option["orgao"])] += option["mandatos"]
    assert (len(lists), seats) == (14316, {"AF": 34609, "AM": 6885, "CM": 2046})
    assert found["so-provisorio"].linhas == []
    # Corvo has no freguesia: the sheets have a row for its electors and the map has none.
    assert [r[:3] for r in found["sem-definitivo"].linhas] == [("AF", "490101", "Corvo")]
    # Of the 187 rows that do not add up the map itself notes 156, and it notes no other.
    differ = {(r[1], r[2]) for r in found["soma-votos"].linhas if r[0] == fonte_id}
    noted = {key for key, r in rows.items() if "nota votantes a" in (r["mensagem"] or "")}
    assert (len(differ), len(noted)) == (187, 156)
    assert noted < differ
    # The seats of every list are those of its elected, but in the freguesias of Fafe, whose
    # elected the map does not print whole.
    odd = {r[2] for r in found["eleitos-mandatos"].linhas if r[0] == fonte_id}
    assert odd
    assert {str(codigo)[:4] for codigo in odd} == {"0307"}
    # A list without seats whose number nothing tells keeps every reading.
    assert sum(" ou " in str(o["sigla"]) for o in lists) == 33
    # The map prints four freguesias of Évora under the names of one another.
    assert {t: rows["AF", t]["inscritos"] for t in ("070517", "070519", "070520", "070521")} == {
        "070517": 5906,
        "070519": 10264,
        "070520": 2317,
        "070521": 8046,
    }


def test_the_map_of_2009_gives_the_elected_by_where_it_prints_them(data: Path) -> None:
    ato_id = "al-2009-10-11"
    found = checked(ato_id, data)
    fonte_id = f"{ato_id}/cne-mapa-eleitos"
    people = pq.read_table(data / "processed" / ato_id / "candidatura.parquet").to_pylist()
    assert Counter((p["fonte_id"], p["orgao"]) for p in people) == {
        (fonte_id, "AF"): 34731,
        (fonte_id, "AM"): 6817,
        (fonte_id, "CM"): 2056,
        (f"{ato_id}/cne-mapa-retificacao", "AM"): 66,
        (f"{ato_id}/cne-mapa-retificacao", "CM"): 22,
    }
    assert {(p["eleito"], p["efetivo"]) for p in people} == {(True, None)}
    # No cell of two names is left: the longest name has eleven words.
    assert max(len(str(p["nome"]).split()) for p in people) == 11
    places = Counter((p["orgao"], p["territorio_id"]) for p in people)
    assert Counter(orgao for orgao, _ in places) == {"AF": 4116, "AM": 305, "CM": 308}
    aliases = pq.read_table(data / "processed" / ato_id / "territorio_alias.parquet").to_pylist()
    tied = Counter((a["metodo"], a["nome_confere"]) for a in aliases if a["fonte_id"] == fonte_id)
    # Every row of results has a place, those of the 7 blocks that are not read included.
    assert tied == {
        ("so-nome", True): 4558,
        ("so-nome", False): 2,
        ("codigo", False): 281,
        ("codigo-1970", False): 26,
        ("correcao", False): 4,
    }
    notes = pq.read_table(data / "processed" / ato_id / "fonte_nota.parquet").to_pylist()
    marks = {n["marcador"]: str(n["texto"]) for n in notes if n["fonte_id"] == fonte_id}
    assert marks["blocos"].startswith("7 blocos do mapa")
    assert "Outros 78 blocos têm nomes" in marks["blocos"]
    assert "; 2 concelhos não têm" in marks["blocos"]
    assert "78 nomes vêm com uma palavra dividida" in marks["marcas"]
    assert found["dados-pessoais"].linhas == []


def test_the_map_of_2009_gives_the_definitive_results(data: Path) -> None:
    ato_id = "al-2009-10-11"
    found = checked(ato_id, data)
    fonte_id = f"{ato_id}/cne-mapa-eleitos"
    folder = data / "processed" / ato_id
    printed = pq.read_table(folder / "resultado_fonte.parquet").to_pylist()
    rows = [r for r in printed if r["fonte_id"] == fonte_id]
    assert Counter(r["orgao"] for r in rows) == {"AF": 4259, "AM": 306, "CM": 306}
    assert sum(r["votantes"] is None for r in rows) == 139  # plenaries of electors
    options = pq.read_table(folder / "resultado_opcao_fonte.parquet").to_pylist()
    lists = [o for o in options if o["fonte_id"] == fonte_id]
    seats: Counter[str] = Counter()
    for option in lists:
        seats[str(option["orgao"])] += option["mandatos"]
    assert (len(lists), seats) == (14391, {"AF": 34770, "AM": 6880, "CM": 2056})
    assert found["so-provisorio"].linhas == []
    # The municipal organs of Oeiras and Sintra are in the declaration that corrects the map.
    assert [r[:3] for r in found["sem-definitivo"].linhas] == [
        ("AF", "490101", "Corvo"),
    ]
    # Every row adds up, and the seats are those of the method but where the map says it erred.
    assert found["soma-votos"].linhas == []
    assert found["dhondt"].linhas == []
    assert len(found["dhondt-com-nota"].linhas) == 5
    # Seats and elected differ in six organs, besides the 7 blocks that are not read.
    people = pq.read_table(folder / "candidatura.parquet").to_pylist()
    read = {(p["orgao"], p["territorio_id"]) for p in people}
    differ = {(r[1], r[2]) for r in found["eleitos-mandatos"].linhas}
    assert (len(differ & read), len(differ - read)) == (6, 7)
    # The map trades the names of the two freguesias of Carreiras, in the results alone.
    voters = {r["territorio_id"]: r["votantes"] for r in rows if r["orgao"] == "AF"}
    assert (voters["031344"], voters["031348"]) == (261, 357)
    swapped = [r for r in rows if "colunas trocadas" in (r["mensagem"] or "")]
    assert len(swapped) == 58


@pytest.mark.parametrize("ato_id", sorted(CANDIDATOS))
def test_acts_have_the_names_on_their_lists(ato_id: str, data: Path) -> None:
    found = checked(ato_id, data)
    fonte_id = f"{ato_id}/sgmai-candidatos"
    people = pq.read_table(data / "processed" / ato_id / "candidatura.parquet").to_pylist()
    rows = [p for p in people if p["fonte_id"] == fonte_id]
    said = sum(p["eleito"] is not None for p in rows)
    assert (len(rows), said, sum(p["eleito"] is True for p in rows)) == CANDIDATOS[ato_id]
    # Every list with names has results in the same territory, and where the site
    # names those elected they are as many as the seats of the list.
    assert found["candidatos-sem-lista"].linhas == []
    assert found["eleitos-candidatos"].linhas == []
    assert found["dados-pessoais"].linhas == []
    files = pq.read_table(data / "processed" / ato_id / "fonte_ficheiro.parquet").to_pylist()
    assert sum(f["fonte_id"] == fonte_id for f in files) >= 1


# Names of the elected in the maps and in the book of the CNE, by act: the numbers
# the files print beside each list. The book names people by region only.
DEPUTADOS_REGIONAIS = {
    "alraa-1976-06-27": {"regiao": 43},
    "alraa-1980-10-05": {"regiao": 43},
    "alraa-1984-10-14": {"regiao": 44},
    "alraa-1988-10-09": {"regiao": 51},
    "alraa-1992-10-11": {"regiao": 51},
    "alraa-1996-10-13": {"ilha": 52},
    "alraa-2000-10-15": {"ilha": 52},
    "alraa-2004-10-17": {"ilha": 52},
    "alraa-2008-10-19": {"ilha": 52, "circulo": 5},
    "alraa-2012-10-14": {"ilha": 52, "circulo": 5},
    "alraa-2016-10-16": {"ilha": 52, "circulo": 5},
    "alraa-2020-10-25": {"ilha": 52, "circulo": 5},
    "alram-1976-06-27": {"regiao": 41},
    "alram-1980-10-05": {"regiao": 44},
    "alram-1984-10-14": {"regiao": 50},
    "alram-1988-10-09": {"regiao": 53},
    "alram-1992-10-11": {"regiao": 57},
    "alram-1996-10-13": {"concelho": 59},
    "alram-2000-10-15": {"concelho": 61},
    "alram-2004-10-17": {"concelho": 68},
}


@pytest.mark.parametrize("ato_id", sorted(DEPUTADOS_REGIONAIS))
def test_regional_acts_name_as_many_deputies_as_the_region_elects(ato_id: str, data: Path) -> None:
    found = checked(ato_id, data)
    folder = data / "processed" / ato_id
    # Never the names: a failed test prints what it compares.
    people = pq.read_table(
        folder / "candidatura.parquet", columns=["territorio_id", "eleito"]
    ).to_pylist()
    levels = {
        t["territorio_id"]: t["nivel"]
        for t in pq.read_table(folder / "territorio.parquet").to_pylist()
    }
    expected = DEPUTADOS_REGIONAIS[ato_id]
    assert Counter(levels[p["territorio_id"]] for p in people) == expected
    assert all(p["eleito"] is True for p in people)
    options = pq.read_table(folder / "resultado_opcao.parquet").to_pylist()
    seats = sum(o["mandatos"] or 0 for o in options if levels[o["territorio_id"]] == "regiao")
    assert seats == len(people)
    assert found["dados-pessoais"].linhas == []
    # What is left are lists whose sigla the map spells in two ways: as many
    # seats without a name as names without a seat.
    missing = found["eleitos-mandatos"].linhas
    assert sum(int(str(row[4])) for row in missing) == sum(int(str(row[5])) for row in missing)
    assert not missing or "regiao" not in expected


def test_people_are_linked_by_name_and_context_never_by_name_alone(data: Path) -> None:
    acts = ("al-2017-10-01", "al-2021-09-26", "ar-2022-01-30", "ar-2024-03-10", "alraa-2024-02-04")
    for ato_id in acts:
        build(ato_id, data)
    counts = construir(data)
    processed = data / "processed"
    rows = [
        row for ato_id in atos_com_candidaturas(processed) for row in ler_ato(processed, ato_id)
    ]
    assert counts["pessoa_ligacao"] == len(rows)
    by_id = {row.candidatura_id: row for row in rows}
    links = pq.read_table(processed / "_pessoas" / "pessoa_ligacao.parquet").to_pylist()
    people: dict[str, list[Registo]] = {}
    for link in links:
        people.setdefault(link["pessoa_id"], []).append(by_id[link["candidatura_id"]])
        assert (link["metodo"] == "sem-ligacao") == (link["confianca"] is None)
        assert link["revista"] is False
    assert len(people) == counts["pessoa"]
    several = [found for found in people.values() if len(found) > 1]
    assert len(several) > 10_000
    for found in several:
        # One name; one place, or an island with the constituency of compensation.
        assert len({row.nome for row in found}) == 1
        assert len({row.lugar for row in found if row.lugar is not None}) == 1
        for ato_id in {row.ato_id for row in found}:
            here = [row for row in found if row.ato_id == ato_id]
            for orgao in {row.orgao for row in here}:
                places = {(row.territorio_id, row.nivel) for row in here if row.orgao == orgao}
                assert len(places) == 1 or {nivel for _, nivel in places} == {"ilha", "circulo"}
        if len({row.ato_id for row in found}) > 1 or len({row.orgao for row in found}) > 1:
            assert found[0].completo
        dates = sorted({row.dia for row in found})
        assert all((b - a).days <= 12 * 366 for a, b in pairwise(dates))


# The seats the national record of each text archive gives the lists; in 1999
# the file says that the 25 seats were still to be allotted.
EUROPEIAS_EM_TEXTO = {
    "pe-1987-07-19": (None, 24),
    "pe-1989-06-18": (None, 24),
    "pe-1994-06-12": (None, 25),
    "pe-1999-06-13": (25, None),
}


@pytest.mark.parametrize("ato_id", sorted(EUROPEIAS_EM_TEXTO))
def test_european_acts_read_from_text_have_the_seats_the_files_give(
    ato_id: str, data: Path
) -> None:
    found = checked(ato_id, data)
    folder = data / "processed" / ato_id
    country = [
        r for r in pq.read_table(folder / "resultado.parquet").to_pylist() if r["nivel"] == "pais"
    ]
    assert len(country) == 1
    options = pq.read_table(folder / "resultado_opcao.parquet").to_pylist()
    national = [o["mandatos"] for o in options if o["territorio_id"] == country[0]["territorio_id"]]
    seats = None if all(m is None for m in national) else sum(m or 0 for m in national)
    assert (country[0]["mandatos"], seats) == EUROPEIAS_EM_TEXTO[ato_id]
    # These files print seats for the country alone; the official map, for the whole vote.
    assert all(o["mandatos"] is None for o in options if o["territorio_id"] not in ("PT", "TOTAL"))
    assert country[0]["mensagem"] == "A VOTACAO DOS RESIDENTES NOS PAISES DA CEE NAO ESTA INCLUIDA"
    assert found["soma-votos"].linhas == []


# act: deputies named, rows of the lists whose sigla the count does not have.
DEPUTADOS = {
    "ar-1999-10-10": (230, 0),
    "ar-2002-03-17": (230, 1),  # one list of the workbook of the vote abroad
    "ar-2005-02-20": (230, 1),
    "ar-2009-09-27": (230, 0),
    "ar-2011-06-05": (230, 5),  # BE in one source, B.E. in the other
    "ar-2015-10-04": (230, 0),
    "ar-2019-10-06": (230, 0),
    "pe-1987-07-19": (24, 0),
    "pe-1989-06-18": (24, 0),
    "pe-1994-06-12": (25, 0),
    "pe-1999-06-13": (25, 1),  # PCP/PEV in one source, PCP-PEV in the other
    "pe-2004-06-13": (24, 0),
    "pe-2009-06-07": (22, 0),
    "pe-2014-05-25": (21, 0),
}


@pytest.mark.parametrize("ato_id", sorted(DEPUTADOS))
def test_the_national_maps_name_every_deputy(ato_id: str, data: Path) -> None:
    deputados, sem_lista = DEPUTADOS[ato_id]
    found = checked(ato_id, data)
    # Only what is no name is read: a failed test shows what it compares.
    path = data / "processed" / ato_id / "candidatura.parquet"
    rows = pq.read_table(path, columns=["fonte_id", "eleito"]).to_pylist()
    of_the_cne = [row for row in rows if str(row["fonte_id"]).partition("/")[2].startswith("cne-")]
    assert len(of_the_cne) == deputados
    assert all(row["eleito"] is True for row in of_the_cne)
    assert len({row["fonte_id"] for row in of_the_cne}) == 1

    for check in ("eleitos-mandatos", "eleitos-candidatos", "deputados-mandatos"):
        assert found[check].linhas == []
    assert len(found["candidatos-sem-lista"].linhas) == sem_lista


# act: voters of the official map, and whether it names a candidate elected.
MAPAS_PR = {
    # Until 1991 the map is an image, transcribed (ADR 0031).
    "pr-1976-06-27": (4881125, True),
    "pr-1980-12-07": (5840332, True),
    "pr-1986-01-26": (5742151, False),
    "pr-1986-02-16": (5937100, True),
    "pr-1991-01-13": (5098768, True),
    "pr-1996-01-14": (5762978, True),
    "pr-2001-01-14": (4449800, True),
    "pr-2006-01-22": (5590132, True),
    "pr-2011-01-23": (4492453, True),
    "pr-2016-01-24": (4744597, True),
    "pr-2021-01-24": (4258356, True),
    "pr-2026-01-18": (5768536, False),
    "pr-2026-02-08": (5515977, True),
}


@pytest.mark.parametrize("ato_id", sorted(MAPAS_PR))
def test_the_presidential_maps_give_the_definitive_total_and_the_elected(
    ato_id: str, data: Path
) -> None:
    votantes, eleito = MAPAS_PR[ato_id]
    checked(ato_id, data)
    folder = data / "processed" / ato_id
    (total,) = [
        row
        for row in pq.read_table(folder / "resultado.parquet").to_pylist()
        if row["territorio_id"] == "TOTAL"
    ]
    assert (total["votantes"], total["apuramento"]) == (votantes, "definitivo")
    offices = pq.read_table(folder / "cargo_publicado.parquet").to_pylist()
    assert [(row["orgao"], row["cargo"], row["territorio_id"]) for row in offices] == (
        [("PR", "presidente-da-republica", "TOTAL")] if eleito else []
    )
    # The one elected is the option with most votes, by the name both sources share.
    options = [
        row
        for row in pq.read_table(folder / "resultado_opcao.parquet").to_pylist()
        if row["territorio_id"] == "TOTAL"
    ]
    first = max(options, key=lambda row: row["votos"])
    same = all(row["sigla"] == first["sigla"] for row in offices)
    assert same
    names = {row["sigla_chave"] for row in options}
    country = pq.read_table(folder / "resultado_opcao_fonte.parquet").to_pylist()
    same = names == {row["sigla_chave"] for row in country if row["territorio_id"] == "PT"}
    assert same


# Deputies of the maps that are images, and the lists where the names loaded are not as many as
# the seats of the sheet: (names, seats). All but the last are names in doubt (ADR 0032); the sheet
# gives the PS a seat outside Europe in 1983 that the map does not have.
DEPUTADOS_TRANSCRITOS: dict[str, tuple[int, dict[tuple[str, str], tuple[int, int]]]] = {
    "ar-1976-04-25": (261, {("100000", "PPD"): (3, 4), ("110000", "PPD"): (9, 10)}),
    "ar-1979-12-02": (250, {}),
    "ar-1980-10-05": (250, {}),
    "ar-1983-04-25": (249, {("130000", "PPD/PSD"): (9, 10), ("CN-E22", "PS"): (0, 1)}),
    "ar-1985-10-06": (249, {("110000", "PPD/PSD"): (14, 15)}),
    "ar-1987-07-19": (250, {}),
    "ar-1991-10-06": (230, {}),
    "ar-1995-10-01": (230, {}),
}


@pytest.mark.parametrize("ato_id", sorted(DEPUTADOS_TRANSCRITOS))
def test_the_transcribed_deputies_fill_the_seats_of_the_sheet(ato_id: str, data: Path) -> None:
    deputados, expected = DEPUTADOS_TRANSCRITOS[ato_id]
    checked(ato_id, data)
    folder = data / "processed" / ato_id
    people = pq.read_table(folder / "candidatura.parquet").to_pylist()
    assert len(people) == deputados
    assert {row["fonte_id"] for row in people} == {f"{ato_id}/cne-mapa-transcrito"}
    printed = all("mapa_oficial.pdf#p" in row["fonte_local"] and row["eleito"] for row in people)
    assert printed
    named = Counter((row["territorio_id"], row["sigla_chave"]) for row in people)
    seats = {
        (row["territorio_id"], row["sigla_chave"]): row["mandatos"]
        for row in pq.read_table(folder / "resultado_opcao_fonte.parquet").to_pylist()
        if row["fonte_id"].endswith("/cne-quadro")
        and row["mandatos"]
        and row["territorio_id"] != "TOTAL"
    }
    both = {key: (named[key], seats.get(key, 0)) for key in named.keys() | seats.keys()}
    assert {key: pair for key, pair in both.items() if pair[0] != pair[1]} == expected


def test_the_european_maps_give_the_definitive_total(data: Path) -> None:
    voters = {
        "pe-1999-06-13": 3467085,
        "pe-2004-06-13": 3404782,
        "pe-2009-06-07": 3568943,
        "pe-2014-05-25": 3284453,  # as the declaration corrects it
        "pe-2019-05-26": 3307644,
        "pe-2024-06-09": 3951979,
    }
    for ato_id, expected in voters.items():
        checked(ato_id, data)
        rows = pq.read_table(data / "processed" / ato_id / "resultado.parquet").to_pylist()
        (total,) = [row for row in rows if row["territorio_id"] == "TOTAL"]
        assert (total["votantes"], total["apuramento"]) == (expected, "definitivo")
        # The map and the minutes print the same total, and the minutes divide it.
        sources = pq.read_table(data / "processed" / ato_id / "resultado_fonte.parquet").to_pylist()
        cne = [row for row in sources if "/cne-" in row["fonte_id"]]
        assert {row["votantes"] for row in cne if row["nivel"] == "total"} == {expected}
        parts = [row for row in cne if row["nivel"] in ("distrito", "regiao", "estrangeiro")]
        assert len(parts) == 21
        assert sum(row["votantes"] for row in parts) == expected
        assert all(row in rows for row in parts)
