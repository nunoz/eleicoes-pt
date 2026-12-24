"""Tests for scripts/check_licences.py, the dependency licence policy check."""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_licences", ROOT / "scripts" / "check_licences.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


licences = _load()


@pytest.mark.parametrize(
    "expression",
    [
        "MIT",
        "MIT License",
        "BSD-3-Clause",
        "Apache-2.0",
        "Apache-2.0 OR GPL-3.0-only",
        "MIT AND BSD-2-Clause",
        "(MIT OR Apache-2.0) AND BSD-3-Clause",
        "MPL-2.0",
        "PSF-2.0",
        "BSD-3-Clause, Apache-2.0, dependency licenses",
        "CC0 1.0 Universal (CC0 1.0) Public Domain Dedication",
    ],
)
def test_permissive_expressions_are_allowed(expression: str) -> None:
    assert licences.allowed(expression)


@pytest.mark.parametrize(
    "expression",
    [
        "GPL-3.0-only",
        "AGPL-3.0-or-later",
        "MIT AND GPL-2.0-only",
        "UNKNOWN",
        "Proprietary",
        "",
    ],
)
def test_other_expressions_are_refused(expression: str) -> None:
    assert not licences.allowed(expression)


def test_the_first_known_source_wins() -> None:
    row = {
        "Name": "pkg",
        "Version": "1",
        "License-Expression": "UNKNOWN",
        "License-Classifier": "MIT License",
        "License-Metadata": "a long licence text",
    }
    assert licences.licence(row) == "MIT License"
    assert licences.licence({"License": "ISC"}) == "ISC"
    assert licences.licence({"License-Expression": ""}) == "UNKNOWN"


def test_pnpm_output_is_converted() -> None:
    rows = licences.from_pnpm({"MIT": [{"name": "astro", "versions": ["1.0.0", "1.1.0"]}]})
    assert rows == [{"Name": "astro", "Version": "1.0.0,1.1.0", "License": "MIT"}]


def test_main_passes_and_fails(monkeypatch, capsys) -> None:
    good = [{"Name": "a", "Version": "1", "License": "MIT"}]
    bad = [*good, {"Name": "b", "Version": "2", "License": "GPL-3.0-only"}]

    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(good)))
    assert licences.main([]) == 0
    assert "1 packages checked" in capsys.readouterr().out

    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(bad)))
    assert licences.main([]) == 1
    assert "b 2: GPL-3.0-only" in capsys.readouterr().err


def test_main_reads_pnpm_format(monkeypatch) -> None:
    payload = {"GPL-3.0": [{"name": "x", "versions": ["1"]}]}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert licences.main(["--pnpm"]) == 1
