"""The manifest of raw source files (``data/manifest.yaml``).

Raw files are never redistributed; the manifest is the public record of where
each one came from. It is rewritten deterministically (entries sorted by path)
so that a refetch of unchanged files produces no diff.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

MANIFEST_VERSION = 1
_HEADER = """\
# Provenance of every raw source file used by the pipeline. The files themselves
# live in data/raw/ and are not redistributed (docs/adr/0005).
#
# One entry per file:
#   path:     location under data/raw/
#   url:      where it was fetched from
#   fetched:  date of the fetch (ISO 8601)
#   bytes:    size
#   sha256:   checksum of the bytes as fetched
#   source:   identifier of the publishing body, as in docs/sources.md
"""


class ManifestError(ValueError):
    """The manifest file is malformed or disagrees with the files on disk."""


@dataclass(frozen=True, slots=True)
class Entry:
    """One raw file and where it came from."""

    path: str
    url: str
    fetched: str
    bytes: int
    sha256: str
    source: str


def sha256_of(path: Path) -> str:
    """Return the hex SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load(path: Path) -> dict[str, Entry]:
    """Read the manifest and return its entries keyed by path."""
    if not path.exists():
        return {}
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(loaded, dict) or loaded.get("version") != MANIFEST_VERSION:
        raise ManifestError(f"{path}: expected a mapping with version {MANIFEST_VERSION}")
    entries: dict[str, Entry] = {}
    for raw in loaded.get("files") or []:
        try:
            entry = Entry(
                path=str(raw["path"]),
                url=str(raw["url"]),
                fetched=str(raw["fetched"]),
                bytes=int(raw["bytes"]),
                sha256=str(raw["sha256"]),
                source=str(raw["source"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ManifestError(f"{path}: malformed entry {raw!r}") from error
        if entry.path in entries:
            raise ManifestError(f"{path}: duplicate entry for {entry.path}")
        entries[entry.path] = entry
    return entries


def save(path: Path, entries: dict[str, Entry]) -> None:
    """Write the manifest, entries sorted by path."""
    body = yaml.safe_dump(
        {
            "version": MANIFEST_VERSION,
            "files": [asdict(entries[key]) for key in sorted(entries)],
        },
        sort_keys=False,
        allow_unicode=True,
        width=1000,
    )
    path.write_text(_HEADER + body, encoding="utf-8")


def verify(entry: Entry, raw_root: Path) -> None:
    """Raise if the file behind ``entry`` is missing or differs from the manifest."""
    target = raw_root / entry.path
    if not target.is_file():
        raise ManifestError(f"{entry.path}: listed in the manifest but missing from {raw_root}")
    size = target.stat().st_size
    if size != entry.bytes:
        raise ManifestError(f"{entry.path}: {size} bytes on disk, manifest says {entry.bytes}")
    actual = sha256_of(target)
    if actual != entry.sha256:
        raise ManifestError(f"{entry.path}: sha256 {actual} differs from the manifest")
