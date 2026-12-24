"""Open dataset of every Portuguese election since 25 April 1974.

The package holds the pipeline that fetches official sources, parses them into
Parquet tables and validates the result. Domain terms (``concelho``,
``freguesia``, ``lista``) keep their Portuguese names; everything else is en-GB.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("eleicoes-pt")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0.0.0"

__all__ = ["__version__"]
