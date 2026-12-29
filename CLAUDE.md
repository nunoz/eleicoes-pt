# eleicoes-pt

Open dataset and static site of every Portuguese election since 25 April 1974. Public repository.

## Language

- Code, comments, docstrings, log and error messages, tests, commits and pull requests: **en-GB**.
- `docs/`, `README.md`, issue templates and the site: **pt-PT**.
- Domain terms stay in Portuguese, without accents in identifiers: `concelho`, `freguesia`, `lista`,
  `mandato`, `ato`, `orgao`, `territorio`.

## Commands

| Command | Purpose |
|---|---|
| `uv sync` | install the locked environment |
| `uv run just check` | lint, format check, types, repo guard, secrets, tests, licences |
| `uv run just format` | apply formatting and safe fixes |
| `uv run just test` | fast tests only |
| `uv run just ingest <ato_id>` | fetch, build and validate one act (`al-2021-09-26`) |
| `uv run just validate <ato_id>` | re-check the processed tables and rewrite `docs/quality/<ato_id>.md` |
| `uv run just link` | link the candidacies of every built act into people (`data/processed/_pessoas`) |
| `uv run just territorios` | build the table that ties the territories of one INE list to the next (`data/processed/_territorio`) and `docs/quality/correspondencia.md` |
| `uv run just siglas` | derive which party, coalition or group each published sigla stands for (`data/processed/_partidos`) and `docs/quality/siglas.md`; run it again after a build |
| `uv run just geo` | fetch the CAOP boundaries (284 MB) and build the map shapes (`data/processed/_geografia`) and `docs/quality/mapas.md` |
| `uv run just test-data` | slow tests on the full local data set (not run in CI) |
| `uv run just site` | write the static site into `site/dist` (add `--sem-pessoas` to leave candidate lists out) |
| `uv run just serve` | serve `site/dist` on `127.0.0.1:4173` |
| `uv run just export <versao>` | write the release archives into `dist/dados` (results only unless `--com-pessoas`) |

Never pipe a check into another command (`| tail`, `| tee`): the exit status is lost. Redirect to a
file under `$TMPDIR` and read it.

## Rules that are easy to break

1. **Never invent data.** A value the source does not publish is a gap in `docs/coverage.md`. Never
   recompute a published value (for example electors from a percentage), never guess a code.
2. **Official sources first** (ADR 0004). A community source needs a missing official one, a stated
   licence, `oficial = false` and a pinned commit. Media are for cross-checking only.
3. **Every fact row carries `fonte_id` and `fonte_local`.** Values from two sources are never merged
   into one row; provisional and definitive results are kept side by side.
4. **Raw files stay in `data/raw/`**, outside git, each with an entry in `data/manifest.yaml` (URL,
   date, size, sha256). Processed data is not committed either; it ships as a GitHub Release.
5. **Manual corrections go in `data/overrides/*.yaml`** with source and reason, never into
   processed data. A correction sets a row or a block aside, says which row or territory a
   block belongs to, which list a column is of or which freguesia a table is of where the map
   trades them (ADR 0026), or confirms a block the reader could not read (ADR 0023); it never
   supplies a value, and one the source no longer needs fails the build. Only a transcription supplies
   values: what an official image prints, in `data/transcricoes/`, tied to the file by its checksum,
   for the documents an ADR names (ADR 0031, ADR 0032). A name in doubt stays out, with the
   reason and without the name.
6. **Territory codes are text**, may contain letters, and change over time. Never filter with
   `isdigit()`, never cast to an integer, never assume a code means the same place in another year.
   A map draws an act only where codes **and** names are those of the CAOP edition (ADR 0017).
   Two acts are tied only through `territorio_correspondencia` (ADR 0019), and the results of
   different territories are never added up or split. A source that only names its territories is
   tied by exact name within the district and the concelho, or by a correction (ADR 0022); a code
   printed beside a name that is not the list's counts only within that concelho (ADR 0023).
7. **Personal data** (ADR 0006, ADR 0011): only name, act, organ, territory, list, position,
   effective or alternate, elected. Never link two candidacies by name alone, and never write a
   name to a log, an error message or a quality report: counts and candidacy identifiers only.
   The one derived field is the office of president of câmara or of junta (ADR 0021): it lives in
   `cargo_derivado`, never in a row of a source, and comes from one source that gives both the
   votes and the elected. Never deduce that someone was elected. The president of câmara a source
   prints (ADR 0027) lives in `cargo_publicado`, is tied to no person, and never mixes with either.
   `nome` is what the source prints; `nome_apresentado` (ADR 0034) differs from it in case only.
8. **A published sigla is never rewritten** (ADR 0033). What it stands for is derived in
   `_partidos`, from `src/eleicoes_pt/partidos.yaml`, where each entry names its source. A citizens'
   group has an identity only within one act and concelho: never tie two by their sigla.
9. **Downloads are untrusted input**: verify the checksum, cap the size, extract archives safely,
   parse XML with `defusedxml`, no `pickle`, no `eval`. HTTP goes through the project's client
   (allowlisted hosts, honest User-Agent, robots.txt and per-host rate limit respected).
10. **No personal path, secret or large file** in the repository. `scripts/repo_guard.py` and
   gitleaks enforce it; do not work around them.
11. **A network failure fails the fetch.** It never turns into a missing territory.

## Workflow

- One branch and one pull request per phase or batch; no commit on `main`.
- Conventional Commits, small commits, no attribution lines.
- `uv run just check` green before every push; **one push per pull request** to keep CI runs few.
- CI is a single job on pull requests. Data validation and the site build run locally and their
  reports are committed under `docs/quality/`.
- A decision that changes an ADR gets a new ADR; update `docs/coverage.md` whenever a cell changes
  state.
- Publishing the site needs the owner's explicit go-ahead: never run `just publish`, and never
  attach the candidacies archive to a Release, without it. On 2026-12-25 the owner ordered the site
  published with the candidate lists and the candidacies archive attached (ADR 0020); a removal
  request in `data/overrides/supressao.yaml` is applied before any later publication.

## Layout

| Path | Content |
|---|---|
| `src/eleicoes_pt/` | pipeline package; `sitio/` writes the static site (ADR 0013, ADR 0015, ADR 0024) and `sitio/assets/` holds its style sheet and script modules (no dependencies, no build step); `geografia.py` the map boundaries (ADR 0017); `correspondencia.py` the territories across lists (ADR 0019); `cargos.py` the offices derived (ADR 0021); `siglas.py` and `partidos.yaml` what each sigla stands for (ADR 0033); `exportar.py` the release archives |
| `scripts/` | repository checks (`repo_guard.py`, `check_licences.py`) |
| `tests/`, `tests/fixtures/` | tests and small source samples (under 1 MB each); `tests/js/` tests the site's script logic, run by pytest through `node --test` when node is installed |
| `data/manifest.yaml`, `data/overrides/`, `data/transcricoes/` | the only tracked files under `data/` |
| `docs/adr/` | decisions; `docs/sources.md`, `docs/coverage.md`, `docs/roadmap.md` |
| `docs/quality/` | one generated report per loaded act, and `mapas.md` for the maps; never edited by hand |
| `.claude/` | hooks, agents and skills for Claude Code |

## Parsers

Pure functions: bytes or text in, rows out; I/O lives in the fetch layer. Each parser has a fixture
and a test, checks the act date found inside the file, and fails loudly on an unexpected layout
rather than skipping rows. Duplicate keys fail the build; nothing is de-duplicated silently. A parser reports what its source
says: it does not reconcile tables, fix siglas or compute totals the source does not print
(ADR 0007). Test fixtures are cut with `scripts/cut_fixtures.py` and carry placeholder names.
