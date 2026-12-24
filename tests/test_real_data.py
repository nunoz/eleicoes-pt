"""Slow tests: the pilot acts built and validated from the full files in ``data/raw/``.

They are skipped where the raw files are absent (CI, a fresh clone) and never
write into the repository: the build goes to a temporary data directory that
only links to the raw files.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from eleicoes_pt.build import build
from eleicoes_pt.validate import passou, validate

DATA = Path(__file__).parent.parent / "data"

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not (DATA / "raw" / "sgmai").is_dir(), reason="no local raw data"),
]

# (source rows differing from d'Hondt without a note, with a note): the 2017 map
# has two annotated cases; the 2021 map seven plain and four annotated ones.
DHONDT = {"al-2017-10-01": (0, 2), "al-2021-09-26": (7, 4)}


@pytest.mark.parametrize("ato_id", sorted(DHONDT))
def test_pilot_act_meets_the_gate(ato_id: str, tmp_path: Path) -> None:
    (tmp_path / "raw").symlink_to(DATA / "raw", target_is_directory=True)
    shutil.copy(DATA / "manifest.yaml", tmp_path / "manifest.yaml")

    counts = build(ato_id, tmp_path)
    results = validate(ato_id, tmp_path)
    found = {r.id: r for r in results}

    assert passou(results)
    assert counts["territorio"] == 3 + 29 + 308 + 3092
    assert counts["resultado_fonte"] == counts["territorio_alias"]

    chosen = pq.read_table(tmp_path / "processed" / ato_id / "resultado.parquet").to_pylist()
    for orgao, nivel, expected in (("CM", "concelho", 308), ("AM", "concelho", 308)):
        rows = [r for r in chosen if (r["orgao"], r["nivel"]) == (orgao, nivel)]
        assert len(rows) == expected
        assert {r["apuramento"] for r in rows} == {"definitivo"}
    parishes = [r for r in chosen if (r["orgao"], r["nivel"]) == ("AF", "freguesia")]
    assert len(parishes) == 3092
    assert sum(1 for r in parishes if r["apuramento"] == "definitivo") == 3091

    # Votes add up in every row of every source, and totals equal the sum of their parts.
    assert found["soma-votos"].linhas == []
    assert found["votantes-inscritos"].linhas == []
    assert found["soma-filhos"].linhas == []
    plain, noted = DHONDT[ato_id]
    assert (len(found["dhondt"].linhas), len(found["dhondt-com-nota"].linhas)) == (plain, noted)
    assert [r[:3] for r in found["sem-definitivo"].linhas] == [("AF", "490101", "Corvo")]
