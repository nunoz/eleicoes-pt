"""Refuse files that must never reach this public repository.

Called by pre-commit with the staged file names, and by ``just check`` with
every tracked file:

    git ls-files -z | xargs -0 uv run python scripts/repo_guard.py

A file is refused when it

* lives under ``data/`` and is not one of the tracked exceptions (the manifest,
  the README, the hand-written overrides and transcriptions): raw and processed data stay local;
* is larger than 1 MB;
* contains an absolute path inside somebody's home directory, which would leak
  a personal path;
* looks like a personal-data suppression list, which is sensitive by nature.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path, PurePosixPath

MAX_BYTES = 1_000_000

# Paths under data/ that are meant to be tracked.
DATA_ALLOWED = re.compile(
    r"^data/(README\.md|manifest\.yaml|overrides/[^/]+\.(yaml|md)|overrides/\.gitkeep"
    r"|transcricoes/(?:ar|pr)-\d{4}-\d{2}-\d{2}\.yaml)$"
)
SUPPRESSION = re.compile(r"(^|/)supress[^/]*\.(ya?ml|json|csv|txt)$", re.IGNORECASE)

# A home directory followed by a user name. The class before the name keeps
# documentation placeholders such as "/Users/<name>/" from matching.
PERSONAL_PATH = re.compile(rb"/(?:Users|home)/[A-Za-z0-9._-]+/")

# Files whose bytes are not scanned: binary formats, and the lock file, which
# only holds package names and hashes.
SKIP_CONTENT = re.compile(r"\.(png|jpe?g|gif|webp|ico|pdf|woff2?|parquet|zip|gz|zst)$|^uv\.lock$")


def problems_for(name: str, root: Path) -> list[str]:
    """Return the reasons ``name`` (relative to ``root``) must not be committed."""
    posix = PurePosixPath(name).as_posix()
    found: list[str] = []
    if posix.startswith("data/") and not DATA_ALLOWED.match(posix):
        found.append(
            "data files stay local; only the manifest, overrides and transcriptions are tracked"
        )
    if SUPPRESSION.search(posix):
        found.append("a suppression list holds personal data and is never committed")
    path = root / name
    if not path.is_file():
        return found  # deleted in this commit, or a submodule entry
    size = path.stat().st_size
    if size > MAX_BYTES:
        found.append(f"{size:,} bytes is over the {MAX_BYTES:,} byte limit")
    if not SKIP_CONTENT.search(posix):
        match = PERSONAL_PATH.search(path.read_bytes())
        if match:
            found.append(f"contains a personal path ({match.group().decode(errors='replace')}…)")
    return found


def check(names: Iterable[str], root: Path) -> list[str]:
    """Return one ``file: reason`` line for every problem found."""
    return [f"{name}: {reason}" for name in names for reason in problems_for(name, root)]


def main(argv: Sequence[str] | None = None) -> int:
    """Check the files named on the command line; exit 1 if any is refused."""
    names = list(sys.argv[1:] if argv is None else argv)
    failures = check(names, Path.cwd())
    if failures:
        print("Refused by scripts/repo_guard.py:\n  " + "\n  ".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
