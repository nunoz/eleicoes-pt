"""Tests for scripts/repo_guard.py, the commit guard of the public repository."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("repo_guard", ROOT / "scripts" / "repo_guard.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()

# Built at run time so this file does not itself contain a personal path.
HOME_PATH = "/" + "Users" + "/someone/project/file.csv"


def _write(root: Path, name: str, content: bytes = b"ok\n") -> str:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return name


@pytest.mark.parametrize(
    "name",
    [
        "data/README.md",
        "data/manifest.yaml",
        "data/overrides/autarquicas-2017.yaml",
        "data/overrides/.gitkeep",
        "data/transcricoes/pr-1976-06-27.yaml",
        "data/transcricoes/ar-1976-04-25.yaml",
        "src/eleicoes_pt/cli.py",
        "docs/coverage.md",
    ],
)
def test_tracked_files_are_accepted(tmp_path: Path, name: str) -> None:
    assert guard.problems_for(_write(tmp_path, name), tmp_path) == []


@pytest.mark.parametrize(
    "name",
    [
        "data/raw/sgmai/AR1976.xls",
        "data/processed/resultado.parquet",
        "data/overrides/nested/file.yaml",
        "data/notes.txt",
        "data/transcricoes/notas.yaml",
        "data/transcricoes/pr-1976-06-27.csv",
        "data/transcricoes/al-1976-12-12.yaml",
    ],
)
def test_data_files_are_refused(tmp_path: Path, name: str) -> None:
    problems = guard.problems_for(_write(tmp_path, name), tmp_path)
    assert any("data files stay local" in p for p in problems)


def test_a_suppression_list_is_refused_anywhere(tmp_path: Path) -> None:
    for name in (
        "data/overrides/supressao.yaml",
        "private/supressao-2027.yml",
        "data/overrides/Supressão.yaml",
        "data/overrides/supressoes.json",
    ):
        problems = guard.problems_for(_write(tmp_path, name), tmp_path)
        assert any("suppression list" in p for p in problems)


def test_a_large_file_is_refused(tmp_path: Path) -> None:
    name = _write(tmp_path, "docs/big.md", b"x" * (guard.MAX_BYTES + 1))
    assert any("byte limit" in p for p in guard.problems_for(name, tmp_path))


def test_a_file_at_the_limit_is_accepted(tmp_path: Path) -> None:
    name = _write(tmp_path, "docs/limit.md", b"x" * guard.MAX_BYTES)
    assert guard.problems_for(name, tmp_path) == []


def test_a_personal_path_is_refused(tmp_path: Path) -> None:
    name = _write(tmp_path, "docs/notes.md", f"cached at {HOME_PATH}\n".encode())
    assert any("personal path" in p for p in guard.problems_for(name, tmp_path))


def test_a_placeholder_path_is_accepted(tmp_path: Path) -> None:
    placeholder = "/" + "Users" + "/<name>/project"
    name = _write(tmp_path, "docs/notes.md", f"for example {placeholder}\n".encode())
    assert guard.problems_for(name, tmp_path) == []


def test_binary_files_and_the_lock_are_not_scanned(tmp_path: Path) -> None:
    for name in ("docs/figure.png", "uv.lock"):
        assert guard.problems_for(_write(tmp_path, name, HOME_PATH.encode()), tmp_path) == []


def test_a_deleted_file_is_only_checked_by_name(tmp_path: Path) -> None:
    assert guard.problems_for("docs/gone.md", tmp_path) == []
    assert guard.problems_for("data/raw/gone.csv", tmp_path) != []


def test_main_reports_and_fails(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    good = _write(tmp_path, "docs/ok.md")
    bad = _write(tmp_path, "data/raw/x.json")
    assert guard.main([good]) == 0
    assert guard.main([good, bad]) == 1
    assert "data/raw/x.json" in capsys.readouterr().err


def test_the_repository_itself_passes() -> None:
    """Every file tracked by git passes the guard."""
    import subprocess

    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode()
    names = [n for n in listed.split("\0") if n]
    assert guard.check(names, ROOT) == []
