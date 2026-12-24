"""Command-line entry point.

    eleicoes-pt fetch <group>     download the catalogued raw files of a group
    eleicoes-pt groups            list the groups in the catalogue

Paths default to the repository layout (``data/raw``, ``data/manifest.yaml``)
relative to the current directory.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from eleicoes_pt import __version__, catalogue, manifest
from eleicoes_pt.fetch import Fetcher, FetchError

log = logging.getLogger("eleicoes_pt")


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser for the ``eleicoes-pt`` command."""
    parser = argparse.ArgumentParser(
        prog="eleicoes-pt",
        description="Pipeline for the open dataset of Portuguese elections since 1974.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--data", type=Path, default=Path("data"), help="data directory")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("groups", help="list the groups in the catalogue")
    fetch = commands.add_parser("fetch", help="download the raw files of a group")
    fetch.add_argument("group", help="a group from `eleicoes-pt groups`")
    return parser


def run_fetch(group: str, data: Path, fetcher: Fetcher | None = None) -> int:
    """Fetch every catalogued file of ``group`` and update the manifest."""
    wanted = catalogue.files_for(group)
    if not wanted:
        log.error("unknown group %r; known groups: %s", group, ", ".join(catalogue.groups()))
        return 2
    manifest_path = data / "manifest.yaml"
    entries = manifest.load(manifest_path)
    fetcher = fetcher or Fetcher.create(data / "raw")
    status = 0
    for item in wanted:
        known = entries.get(item.path)
        try:
            entry = fetcher.fetch(
                item.url, item.path, item.source, known=known, max_bytes=item.max_bytes
            )
        except FetchError as error:
            log.error("fetch failed: %s", error)
            status = 1
            continue
        if entry is known:
            log.info("unchanged %s", item.path)
        else:
            log.info("fetched   %s (%d bytes)", item.path, entry.bytes)
            entries[item.path] = entry
            manifest.save(manifest_path, entries)  # after each file: a failure keeps progress
    return status


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit status."""
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.command == "groups":
        print("\n".join(catalogue.groups()))
        return 0
    if args.command == "fetch":
        return run_fetch(args.group, args.data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
