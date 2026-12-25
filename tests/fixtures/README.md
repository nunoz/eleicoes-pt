# Test fixtures

Small cuts of the real source files, written by `scripts/cut_fixtures.py` from `data/raw/`:
the header rows of each table and a few territories chosen because they exercise an awkward
corner of the layout. Figures, codes, list names and footnotes are exactly as published.

The names of elected people are **not** the real ones. They are replaced by placeholders
(`PESSOA FICTICIA 0001`), so that no personal data enters the git history, where it could never
be rectified or erased.

| File | Source |
|---|---|
| `sgmai_al_<year>_<organ>.json` | SGMAI workbook of provisional results, one per organ |
| `cne_mapa_al_<year>.json` | CNE official map: maps I, II, III and the annex |
| `ine_correspondencias.json` | INE: the correspondence of the 2013 reorganisation and the two of the 2025 revision, cut to the município of Águeda and to the old freguesias of which only a part went on. No personal data |
| `caop/ArqAcores_GOcidental_CAOP2024.gpkg` | DGT, CAOP 2024, western group of the Azores: the three layers the pipeline reads (2 islands, 3 municipalities, 12 parishes) and the tables that describe them, rows and shapes as published; cut by `scripts/cut_caop_fixture.py`. No personal data |
