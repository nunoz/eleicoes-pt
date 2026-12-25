"""Cut the test fixture of the boundaries out of a raw CAOP archive in ``data/raw/``.

The fixture is a GeoPackage file with the three layers the pipeline reads
(districts or islands, municipalities, parishes) of the western group of the
Azores, the smallest file of an edition, and the tables that describe them.
Rows and shapes are copied as they are; the other layers of the source are
left out. Boundaries carry no personal data.

Usage: ``uv run python scripts/cut_caop_fixture.py data/raw tests/fixtures``
"""

from __future__ import annotations

import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path

from eleicoes_pt.arquivo import membros
from eleicoes_pt.geografia import CAMADAS

ARQUIVO = "dgt/caop/2024/CAOP_RAA_2024-gpkg.zip"
MEMBRO = "ArqAcores_GOcidental_CAOP2024.gpkg"
QUADRO = "raa_oci"
DESCRITORAS = ("gpkg_spatial_ref_sys", "gpkg_contents", "gpkg_geometry_columns")


def cut(raw: Path, target: Path) -> None:
    """Write the fixture into ``target``, replacing the one that is there."""
    archive = (raw / ARQUIVO).read_bytes()
    content = membros(
        archive, ARQUIVO, max_membros=4, max_bytes=400_000_000, max_total=800_000_000
    )[MEMBRO]
    layers = [f"{QUADRO}_{sufixo}" for sufixo, *_ in CAMADAS.values()]
    source = sqlite3.connect(":memory:")
    source.deserialize(content)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    out = sqlite3.connect(target)
    try:
        for name in ("application_id", "user_version"):
            (value,) = source.execute(f"PRAGMA {name}").fetchone()
            out.execute(f"PRAGMA {name} = {int(value)}")
        for table in (*DESCRITORAS, *layers):
            (sql,) = source.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
            ).fetchone()
            out.execute(sql)
            where = (
                ""
                if table == DESCRITORAS[0] or table in layers
                else "WHERE table_name IN (?, ?, ?)"
            )
            # the names of the tables are the constants above, never text of the file
            query = f'SELECT * FROM "{table}" {where}'  # noqa: S608
            rows = source.execute(query, layers if where else ()).fetchall()
            if rows:
                marks = ", ".join("?" * len(rows[0]))
                out.executemany(f'INSERT INTO "{table}" VALUES ({marks})', rows)  # noqa: S608
        out.commit()
        out.execute("VACUUM")
    finally:
        out.close()
        source.close()


def main(argv: Sequence[str]) -> int:
    """Cut the fixture of the boundaries."""
    if len(argv) != 2:
        print(__doc__)
        return 2
    cut(Path(argv[0]), Path(argv[1]) / "caop" / MEMBRO)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
