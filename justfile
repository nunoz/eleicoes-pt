# Single entry point for every check and pipeline step. `just check` is what
# the pre-push hook and the CI job run; cheapest checks first, first failure stops.

set shell := ["bash", "-euo", "pipefail", "-c"]

# List the available recipes.
default:
    @just --list

# Install the locked environment and the git hooks.
setup:
    uv sync --locked
    uv run pre-commit install --hook-type pre-commit --hook-type pre-push

# Everything that must pass before a push.
check: lint format-check types guard secrets test licences

# Static analysis.
lint:
    uv run ruff check .

# Formatting, without changing files.
format-check:
    uv run ruff format --check .

# Apply formatting and safe lint fixes.
format:
    uv run ruff format .
    uv run ruff check --fix .

# Type checking.
types:
    uv run basedpyright

# No raw data, large files or personal paths among the tracked files.
guard:
    git ls-files -z | xargs -0 uv run python scripts/repo_guard.py

# Secrets in the git history and in the working tree.
secrets:
    gitleaks git --no-banner --redact .
    gitleaks dir --no-banner --redact .

# Tests that need no local data set.
test:
    uv run pytest -m "not slow" --cov --cov-report=term

# Dependency licences against docs/adr/0003-licencas.md.
licences:
    uv run pip-licenses --from=all --format=json | uv run python scripts/check_licences.py

# Known vulnerabilities in the locked dependencies (needs the network and osv-scanner; not part of `check`).
audit:
    osv-scanner scan source -L uv.lock

# Dependencies with a newer release than the lock (manual, batched upgrades).
deps-check:
    uv tree --outdated --depth 1

# Fetch, build and validate one act (needs the network for files not yet in data/raw/).
ingest ato:
    uv run eleicoes-pt fetch territorio
    uv run eleicoes-pt fetch {{ato}}
    uv run eleicoes-pt build {{ato}}
    uv run eleicoes-pt validate {{ato}} --report docs/quality/{{ato}}.md

# Check the processed tables of one act and rewrite its quality report.
validate ato:
    uv run eleicoes-pt validate {{ato}} --report docs/quality/{{ato}}.md

# Link the candidacies of every built act into people (data/processed/_pessoas).
link:
    uv run eleicoes-pt link

# Build the table that ties the territories of one INE list to the next (data/processed/_territorio).
territorios:
    uv run eleicoes-pt fetch territorio
    uv run eleicoes-pt territorios --report docs/quality/correspondencia.md

# Derive which party, coalition or group each published sigla stands for (data/processed/_partidos).
siglas:
    uv run eleicoes-pt siglas --report docs/quality/siglas.md

# Fetch the official boundaries (CAOP) and build the shapes of the maps (data/processed/_geografia).
geo:
    uv run eleicoes-pt fetch geografia
    uv run eleicoes-pt geo --report docs/quality/mapas.md

# Slow tests: build and validate every act from the full files in data/raw/.
test-data:
    uv run pytest -m slow --no-cov

# Write the static site into site/dist from the processed tables. Never publishes it.
site *args:
    uv run eleicoes-pt site {{args}}

# Serve the built site on http://127.0.0.1:4173 for a local look.
serve:
    uv run python -m http.server 4173 --bind 127.0.0.1 --directory site/dist

# Write the archives of a version of the data set into dist/dados (results only unless asked).
export versao *args:
    uv run eleicoes-pt export --versao {{versao}} {{args}}

# Publish site/dist as the gh-pages branch. Needs the owner's go-ahead: PUBLICAR=sim just publish.
publish:
    @test "${PUBLICAR:-}" = "sim" || { echo "refused: publishing needs the owner's go-ahead (PUBLICAR=sim just publish)" >&2; exit 1; }
    @test -f data/overrides/supressao.yaml || { echo "refused: data/overrides/supressao.yaml is missing; a published site needs it, even if empty" >&2; exit 1; }
    @test -f site/dist/.eleicoes-pt-site || { echo "refused: build the site first (just site)" >&2; exit 1; }
    tmp="$(mktemp -d)" && trap 'rm -rf "$tmp"' EXIT && cp -R site/dist/. "$tmp" && touch "$tmp/.nojekyll" \
        && git -C "$tmp" init -q -b gh-pages && git -C "$tmp" add -A \
        && git -C "$tmp" -c user.name="eleicoes-pt" -c user.email="noreply@users.noreply.github.com" commit -q -m "site: $(git rev-parse --short HEAD)" \
        && git -C "$tmp" push --force "$(git remote get-url origin)" gh-pages
