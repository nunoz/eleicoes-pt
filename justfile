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

# Slow tests: build and validate every act from the full files in data/raw/.
test-data:
    uv run pytest -m slow --no-cov
