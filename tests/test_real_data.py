"""Slow tests: every act built and validated from the full files in ``data/raw/``.

They are skipped where the raw files are absent (CI, a fresh clone) and never
write into the repository: the build goes to a temporary data directory that
only links to the raw files.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from eleicoes_pt.atos import ATOS, ORGAOS
from eleicoes_pt.build import build
from eleicoes_pt.validate import Verificacao, passou, validate

DATA = Path(__file__).parent.parent / "data"

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not (DATA / "raw" / "sgmai").is_dir(), reason="no local raw data"),
]

# What the sources themselves get wrong, per act: rows where the votes do not add
# up to the voters, totals that differ from the sum of their parts, seats that
# differ from d'Hondt without a note, and rows of territories no INE list has at
# the reference date. Any other figure means a source file or the pipeline changed.
ESPERADO = {
    "al-1976-12-12": (6, 0, 4, 15),
    "al-1979-12-16": (0, 0, 1, 0),
    "al-1982-12-12": (0, 0, 2, 6),
    "al-1985-12-15": (0, 0, 6, 3),
    "al-1989-12-17": (0, 0, 3, 0),
    "al-1993-12-12": (0, 0, 4, 78),
    "al-1997-12-14": (0, 1, 1, 72),
    "al-2001-12-16": (0, 13, 2, 0),
    "al-2005-10-09": (1, 0, 2, 0),
    "al-2009-10-11": (0, 0, 0, 0),
    "al-2013-09-29": (0, 0, 0, 0),
    "al-2017-10-01": (0, 0, 0, 0),
    "al-2021-09-26": (0, 0, 7, 0),
    "al-2025-10-12": (0, 0, 0, 0),
    "ac-1975-04-25": (0, 0, 0, 1),
    "ar-1976-04-25": (0, 0, 0, 1),
    "ar-1979-12-02": (0, 0, 0, 0),
    "ar-1980-10-05": (0, 0, 0, 0),
    "ar-1983-04-25": (0, 0, 0, 2),
    "ar-1985-10-06": (0, 2, 0, 1),
    "ar-1987-07-19": (0, 0, 0, 1),
    "ar-1991-10-06": (0, 2, 0, 0),
    "ar-1995-10-01": (0, 10, 0, 26),
    "ar-1999-10-10": (0, 0, 0, 3),
}
CHECKS = ("soma-votos", "soma-filhos", "dhondt", "territorio-fora-da-referencia")


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("data")
    (root / "raw").symlink_to(DATA / "raw", target_is_directory=True)
    shutil.copy(DATA / "manifest.yaml", root / "manifest.yaml")
    return root


def checked(ato_id: str, data: Path) -> dict[str, Verificacao]:
    build(ato_id, data)
    results = validate(ato_id, data)
    assert passou(results)
    return {r.id: r for r in results}


def test_every_act_has_expectations() -> None:
    assert sorted(ESPERADO) == sorted(ATOS)


@pytest.mark.parametrize("ato_id", sorted(ESPERADO))
def test_act_meets_the_gate(ato_id: str, data: Path) -> None:
    found = checked(ato_id, data)
    ato = ATOS[ato_id]
    assert tuple(len(found[check].linhas) for check in CHECKS) == ESPERADO[ato_id]
    assert found["votantes-inscritos"].linhas == []

    chosen = pq.read_table(data / "processed" / ato_id / "resultado.parquet").to_pylist()
    for orgao in ato.orgaos:
        for nivel in ORGAOS[orgao].cobre:
            rows = sum(1 for r in chosen if (r["orgao"], r["nivel"]) == (orgao, nivel))
            assert rows == ato.esperado(nivel)
    # Every source row is tied to a territory, and every territory of the table is used.
    territories = pq.read_table(data / "processed" / ato_id / "territorio.parquet").to_pylist()
    assert sum(1 for t in territories if t["nivel"] == "concelho") == ato.concelhos
    assert sum(1 for t in territories if t["nivel"] == "freguesia") == ato.freguesias


def test_parliament_acts_note_what_the_workbooks_leave_out(data: Path) -> None:
    found = checked("ar-1995-10-01", data)
    assert [r[0] for r in found["fonte-por-ler"].linhas] == ["ar-1995-10-01/sgmai-estrangeiro"]
    # The national row prints the seats of the whole assembly; its lists, those won at home.
    assert [r[2:5] for r in checked("ar-1979-12-02", data)["soma-mandatos"].linhas] == [
        ("PT", 250, 246)
    ]
    # Until 1979 the Azores were three constituencies, printed as one region.
    assert len(checked("ac-1975-04-25", data)["dhondt-varios-circulos"].linhas) == 1


@pytest.mark.parametrize(("ato_id", "noted"), [("al-2017-10-01", 2), ("al-2021-09-26", 4)])
def test_pilot_acts_have_the_definitive_count(ato_id: str, noted: int, data: Path) -> None:
    found = checked(ato_id, data)
    chosen = pq.read_table(data / "processed" / ato_id / "resultado.parquet").to_pylist()
    for orgao in ("CM", "AM"):
        rows = [r for r in chosen if (r["orgao"], r["nivel"]) == (orgao, "concelho")]
        assert {r["apuramento"] for r in rows} == {"definitivo"}
    parishes = [r for r in chosen if (r["orgao"], r["nivel"]) == ("AF", "freguesia")]
    assert sum(1 for r in parishes if r["apuramento"] == "definitivo") == 3091
    assert len(found["dhondt-com-nota"].linhas) == noted
    assert [r[:3] for r in found["sem-definitivo"].linhas] == [("AF", "490101", "Corvo")]
    assert found["so-provisorio"].linhas == []
