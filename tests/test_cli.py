"""Tests for the command-line entry point."""

from __future__ import annotations

import pytest

from eleicoes_pt import __version__
from eleicoes_pt.cli import build_parser, main


def test_main_without_arguments_succeeds() -> None:
    assert main([]) == 0


def test_version_flag_prints_the_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_unknown_arguments_are_rejected() -> None:
    with pytest.raises(SystemExit) as stop:
        build_parser().parse_args(["--no-such-flag"])
    assert stop.value.code == 2
