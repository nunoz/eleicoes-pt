---
name: ingest
description: Fetch, build and validate one electoral act end to end. Use for "/ingest <ato> <ano>" (for example "/ingest al 2021") or when asked to load or reload an act into the dataset.
---

# Ingest an act

Arguments: the family of the act and the year (`al 2021`), or an act identifier (`al-2021-09-26`).

1. **Find the act.** `uv run eleicoes-pt build --help` lists the known identifiers. A year with more
   than one act of the family (two referendums, two rounds) needs the full identifier: ask which.
   An act that is not listed has no parser yet: stop and follow the `new-data-source` skill instead.
2. **Run it.** `uv run just ingest <ato_id>` fetches the catalogued files that are not yet in
   `data/raw/` (checksums go to `data/manifest.yaml`), builds `data/processed/<ato_id>/` and writes
   `docs/quality/<ato_id>.md`. Redirect the output to a file under `$TMPDIR` and read it; never
   pipe it.
3. **A failed fetch** fails the ingest. Do not retry in a loop and do not work around the host
   allowlist, robots.txt or the rate limit. Report the URL and the error.
4. **A failed build** means a source does not fit what the parser expects, or a row cannot be tied
   to a territory. Read the message, open the row it names, and fix the parser with a new fixture
   and test. Never edit the raw file, never guess a code, never skip the row (ADR 0007).
5. **Read the report.** `erro` rows fail the act and must be fixed in the pipeline. `aviso` rows are
   inconsistencies of the source itself: check a few against the raw file to make sure they are not
   a parser mistake, then leave them listed.
6. **Update the docs**: the act's row in `docs/coverage.md` (state, counts, new gaps) and the index
   in `docs/quality/README.md`. A gap is written down, never filled.
7. `uv run just check`, then commit the manifest, the report and the docs. Raw and processed files
   are never committed.
