"""Command-line entry point.

Pipeline commands (fetch, build, validate, export) are added phase by phase;
the scaffold only reports the version so the entry point is wired and tested.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from eleicoes_pt import __version__


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser for the ``eleicoes-pt`` command."""
    parser = argparse.ArgumentParser(
        prog="eleicoes-pt",
        description="Pipeline for the open dataset of Portuguese elections since 1974.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit status."""
    build_parser().parse_args(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
