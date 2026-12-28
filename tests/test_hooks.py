"""Tests for .claude/hooks/project_hooks.py."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".claude" / "hooks" / "project_hooks.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("project_hooks", HOOKS)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hooks = _load()


@pytest.fixture(autouse=True)
def _no_outer_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forget the repository git names to its hooks.

    A push from a linked worktree runs the tests with ``GIT_DIR`` set, and git
    would write to the real repository instead of the throwaway one.
    """
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A throwaway repository on ``main`` with one commit and an ignore rule."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "test@example.invalid")
    _git(root, "config", "user.name", "Test")
    (root / ".gitignore").write_text("/data/*\n")
    (root / "README.md").write_text("x\n")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "chore: initial commit")
    return root


# ------------------------------------------------------------ edit-guard


def test_edit_on_main_is_blocked(repo: Path) -> None:
    reason = hooks.edit_block_reason(str(repo / "README.md"), repo)
    assert reason is not None and "main" in reason


def test_new_file_in_new_directory_on_main_is_blocked(repo: Path) -> None:
    assert hooks.edit_block_reason(str(repo / "src" / "pkg" / "new.py"), repo) is not None


def test_edit_on_a_branch_is_allowed(repo: Path) -> None:
    _git(repo, "switch", "-q", "-c", "feat/x")
    assert hooks.edit_block_reason(str(repo / "README.md"), repo) is None


def test_ignored_file_on_main_is_allowed(repo: Path) -> None:
    (repo / "data").mkdir()
    assert hooks.edit_block_reason(str(repo / "data" / "raw.json"), repo) is None


def test_file_outside_a_repository_is_allowed(tmp_path: Path) -> None:
    assert hooks.edit_block_reason(str(tmp_path / "note.txt"), tmp_path) is None


def test_relative_path_is_resolved_against_cwd(repo: Path) -> None:
    assert hooks.edit_block_reason("README.md", repo) is not None


@pytest.mark.parametrize(
    "relative",
    ["uv.lock", "data/processed/resultado.parquet", "site/public/data/atos.json"],
)
def test_generated_files_are_blocked_on_any_branch(repo: Path, relative: str) -> None:
    _git(repo, "switch", "-q", "-c", "feat/x")
    reason = hooks.edit_block_reason(str(repo / relative), repo)
    assert reason is not None and relative in reason


def test_empty_path_is_allowed(repo: Path) -> None:
    assert hooks.edit_block_reason("", repo) is None


# ------------------------------------------------------------ bash-guard


@pytest.mark.parametrize(
    "command",
    [
        "git commit --no-verify -m 'x'",
        "git -C repo push --no-verify",
        "git add -f data/raw/file.json",
        "git add --force data/raw",
        "git add -Af .",
        "gh pr merge 3 --squash --admin",
        "git push origin main",
        "git push origin HEAD:main",
        "git push -u origin feat/x:main",
        "git push --force origin feat/x",
        "git push -f",
        "just check | tail -5",
        "uv run pytest -q | head",
        "just test 2>&1 | tee log.txt",
        "duckdb data/processed/eleicoes.duckdb 'select 1'",
        "python -c \"import duckdb; duckdb.connect('data/processed/eleicoes.duckdb')\"",
    ],
)
def test_dangerous_commands_are_blocked(command: str) -> None:
    assert hooks.bash_block_reason(command, "feat/x") is not None


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m 'feat: add parser'",
        "git add src/eleicoes_pt/cli.py tests/test_cli.py",
        "git push -u origin feat/x",
        "git push --force-with-lease origin feat/x",
        "gh pr merge 3 --squash --delete-branch",
        'just check > "$TMPDIR/check.log" 2>&1; echo exit=$?',
        "uv run pytest -q || echo failed",
        "duckdb -readonly data/processed/eleicoes.duckdb 'select 1'",
        "python -c \"duckdb.connect('data/processed/eleicoes.duckdb', read_only=True)\"",
        "git log --oneline | head -5",
        "rg -n main docs | head",
        "git commit -m 'docs: explain why --no-verify is blocked'",
        "git commit -m 'docs: never git push origin main by hand'",
    ],
)
def test_ordinary_commands_are_allowed(command: str) -> None:
    assert hooks.bash_block_reason(command, "feat/x") is None


def test_bare_push_is_blocked_only_on_main() -> None:
    assert hooks.bash_block_reason("git push", "main") is not None
    assert hooks.bash_block_reason("git push", "feat/x") is None


def test_heredoc_bodies_are_not_commands() -> None:
    command = "git commit -F - <<'EOF'\ndocs: mention git push origin main and --no-verify\nEOF\n"
    assert hooks.bash_block_reason(command, "feat/x") is None


# ------------------------------------------------------------- post-edit


def test_post_edit_ignores_other_file_types(repo: Path) -> None:
    assert hooks.post_edit(str(repo / "README.md"), repo) is None


def test_post_edit_without_a_project_environment_does_nothing(repo: Path) -> None:
    (repo / "module.py").write_text("x = 1\n")
    assert hooks.post_edit(str(repo / "module.py"), repo) is None


def test_post_edit_ignores_a_missing_file(repo: Path) -> None:
    assert hooks.post_edit(str(repo / "gone.py"), repo) is None


# ------------------------------------------------------------------ main


def _run(mode: str, event: dict[str, object], monkeypatch: pytest.MonkeyPatch) -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(event)))
    return hooks.main(["project_hooks.py", mode])


def test_main_blocks_with_status_two(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    event = {"cwd": str(repo), "tool_input": {"file_path": str(repo / "README.md")}}
    assert _run("edit-guard", event, monkeypatch) == hooks.BLOCK
    assert "Blocked" in capsys.readouterr().err


def test_main_allows_with_status_zero(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    event = {"cwd": str(repo), "tool_input": {"command": "git status"}}
    assert _run("bash-guard", event, monkeypatch) == 0


def test_main_reads_the_branch_for_a_bare_push(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    event = {"cwd": str(repo), "tool_input": {"command": "git push"}}
    assert _run("bash-guard", event, monkeypatch) == hooks.BLOCK


def test_main_fails_open_on_bad_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert hooks.main(["project_hooks.py", "bash-guard"]) == 0
    assert hooks.main(["project_hooks.py", "unknown-mode"]) == 1
    assert hooks.main(["project_hooks.py"]) == 1


def test_settings_wire_every_mode() -> None:
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
    commands = [
        hook["command"]
        for entries in settings["hooks"].values()
        for entry in entries
        for hook in entry["hooks"]
    ]
    for mode in ("edit-guard", "bash-guard", "post-edit"):
        assert any(command.endswith(mode) for command in commands)
