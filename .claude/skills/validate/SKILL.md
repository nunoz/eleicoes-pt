---
name: validate
description: Re-check the processed tables of one act and refresh its quality report. Use for "/validate <ato> <ano>" (for example "/validate al 2017") or when asked whether an act's data is sound.
---

# Validate an act

Arguments: the family of the act and the year (`al 2017`), or an act identifier (`al-2017-10-01`).

1. **Find the act**: `uv run eleicoes-pt validate --help` lists the identifiers. The tables must
   exist under `data/processed/<ato_id>/`; if they do not, run the `ingest` skill first.
2. **Run** `uv run just validate <ato_id>` with the output redirected to a file under `$TMPDIR`.
   Exit status 1 means at least one check of severity `erro` found rows.
3. **Report the result** from `docs/quality/<ato_id>.md`: the verdict line, then each check with
   cases, most severe first. Quote counts from the report; do not estimate.
4. **For each `erro`**: it is a pipeline fault (duplicate key, row without provenance, unknown
   territory, missing coverage, personal column not allowed). Find the cause and fix the code, with
   a test. Never edit `data/processed/` by hand.
5. **For each `aviso`**: the source disagrees with a rule or with itself. Open two or three cases in
   the raw file (the `fonte_local` column says where) to confirm the parser read them correctly. If
   it did, the case stays listed and nothing is corrected. A real correction needs an entry in
   `data/overrides/` with its origin and reason.
6. To look at the tables yourself, use the `data-validator` agent or DuckDB in memory over the
   Parquet files; never open them read-write.
7. If the report changed, commit it together with `docs/quality/README.md` and any change to
   `docs/coverage.md`.
