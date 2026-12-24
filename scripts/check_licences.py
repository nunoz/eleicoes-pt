"""Fail when a dependency's licence is outside the project's policy.

The policy is docs/adr/0003-licencas.md: permissive licences only, because the
code and the built site are distributed publicly.

    uv run pip-licenses --from=all --format=json | uv run python scripts/check_licences.py
    (cd site && pnpm licenses list --prod --json) | python scripts/check_licences.py --pnpm

``--from=all`` reports each metadata source separately and the check takes the
first one that is known: the SPDX expression, then the trove classifier, then
the free-text field (which many packages fill with the whole licence text).
Every term of every package must be allowed; an ``A OR B`` expression passes
when either side does.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Sequence
from typing import Any

# Normalised licence families the policy allows.
ALLOWED = frozenset(
    {
        "MIT",
        "BSD",
        "Apache",
        "ISC",
        "PSF",
        "MPL",
        "LGPL",
        "Zlib",
        "CC0",
        "Unlicense",
        "OFL",
        "BlueOak",
    }
)

# Packages allowed despite their licence, each with its reason. A new entry
# needs a new decision record.
EXCEPTIONS: dict[str, str] = {}

FAMILIES: tuple[tuple[str, str], ...] = (
    (r"^(MIT|MIT License|MIT-0|MIT-CMU)$", "MIT"),
    (r"^(BSD|BSD License|0BSD|BSD-[23]-Clause|[23]-Clause BSD License)$", "BSD"),
    (r"^(Apache|Apache-2\.0|Apache Software License|Apache License 2\.0)$", "Apache"),
    (r"^(MPL-2\.0|Mozilla Public License 2\.0.*)$", "MPL"),
    (r"^(PSF-2\.0|Python Software Foundation License)$", "PSF"),
    (r"^(LGPL.*|GNU Lesser General Public License.*)$", "LGPL"),
    (r"^ISC( License)?$", "ISC"),
    (r"^Zlib$", "Zlib"),
    (r"^(CC0-1\.0|CC0 1\.0 Universal.*)$", "CC0"),
    (r"^(The )?Unlicense$", "Unlicense"),
    (r"^(OFL-1\.1|SIL Open Font License.*)$", "OFL"),
    (r"^BlueOak-1\.0\.0$", "BlueOak"),
    # pypdfium2 states "BSD-3-Clause, Apache-2.0, dependency licenses": the last
    # term stands for PDFium's own licences, which are BSD and Apache.
    (r"^dependency licenses$", "BSD"),
)

SOURCES = ("License-Expression", "License-Classifier", "License-Metadata")


def family(term: str) -> str | None:
    """Return the licence family a single term belongs to, or None if unknown."""
    term = term.strip()
    if term.startswith("(") and term.endswith(")"):
        term = term[1:-1].strip()
    for pattern, name in FAMILIES:
        if re.match(pattern, term):
            return name
    return None


def allowed(expression: str) -> bool:
    """Every AND, ``;`` or ``,`` part must pass; an OR part passes on any side."""
    for raw_part in re.split(r"\s+AND\s+|;\s*|,\s*", expression):
        part = raw_part.strip()
        if part.startswith("(") and part.endswith(")"):
            part = part[1:-1]
        sides = re.split(r"\s+OR\s+", part)
        if not any(family(side) in ALLOWED for side in sides):
            return False
    return True


def licence(row: dict[str, Any]) -> str:
    """Return a row's licence: a single ``License`` as is, else the first known source."""
    if "License" in row:
        return str(row["License"])
    known = [str(row[s]) for s in SOURCES if row.get(s) not in (None, "", "UNKNOWN")]
    return known[0] if known else "UNKNOWN"


def from_pnpm(data: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Convert ``pnpm licenses list --json`` output into pip-licenses style rows."""
    return [
        {"Name": p["name"], "Version": ",".join(p.get("versions") or []), "License": name}
        for name, packages in data.items()
        for p in packages
    ]


def refused(packages: Sequence[dict[str, Any]]) -> list[str]:
    """Return one line per package whose licence the policy does not allow."""
    return [
        f"{p['Name']} {p['Version']}: {licence(p)}"
        for p in packages
        if p["Name"].lower() not in EXCEPTIONS and not allowed(licence(p))
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Read the package list from standard input and report the outcome."""
    args = list(sys.argv[1:] if argv is None else argv)
    packages = json.load(sys.stdin)
    if args == ["--pnpm"]:
        packages = from_pnpm(packages)
    problems = refused(packages)
    if problems:
        print(
            "Licences outside docs/adr/0003-licencas.md:\n  " + "\n  ".join(problems),
            file=sys.stderr,
        )
        return 1
    print(f"{len(packages)} packages checked; exceptions: {', '.join(EXCEPTIONS) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
