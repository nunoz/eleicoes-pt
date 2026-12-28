"""Command-line entry point.

    eleicoes-pt groups                    list the groups in the catalogue
    eleicoes-pt fetch <group>             download the catalogued raw files of a group
    eleicoes-pt build <act>               build the processed tables of an act
    eleicoes-pt validate <act> [--report] check the tables and write the quality report
    eleicoes-pt link                      link the candidacies of every built act into people
    eleicoes-pt siglas [--report]         derive what each published sigla stands for
    eleicoes-pt geo                       build the boundaries of the maps from the CAOP files
    eleicoes-pt site [--out]              write the static site from the processed tables
    eleicoes-pt export [--versao]         write the archives of a version of the data set

Paths default to the repository layout (``data/raw``, ``data/manifest.yaml``)
relative to the current directory.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from eleicoes_pt import (
    __version__,
    catalogue,
    correspondencia,
    geografia,
    manifest,
    sgmai_referendo,
    siglas,
    sitio,
)
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import BuildError, build
from eleicoes_pt.correspondencia import CorrespondenciaError
from eleicoes_pt.exportar import ExportError, exportar
from eleicoes_pt.fetch import Fetcher, FetchError, Seguir
from eleicoes_pt.geografia import GeografiaError
from eleicoes_pt.manifest import ManifestError
from eleicoes_pt.model import ParseError
from eleicoes_pt.pessoas import PessoasError, construir, resumo
from eleicoes_pt.siglas import SiglasError
from eleicoes_pt.territorio import TerritorioError
from eleicoes_pt.validate import ValidationError, indice, passou, relatorio, validate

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
    build_command = commands.add_parser("build", help="build the processed tables of an act")
    build_command.add_argument("act", choices=sorted(ATOS))
    check = commands.add_parser("validate", help="check the processed tables of an act")
    check.add_argument("act", choices=sorted(ATOS))
    check.add_argument("--report", type=Path, help="write the quality report (Markdown) here")
    commands.add_parser("link", help="link the candidacies of every built act into people")
    places = commands.add_parser(
        "territorios", help="build the table that ties the territories of one list to the next"
    )
    places.add_argument("--report", type=Path, help="write the quality report (Markdown) here")
    lists = commands.add_parser(
        "siglas", help="derive which party, coalition or group each published sigla stands for"
    )
    lists.add_argument("--report", type=Path, help="write the quality report (Markdown) here")
    geo = commands.add_parser(
        "geo", help="build the boundaries of the maps from the fetched CAOP files"
    )
    geo.add_argument("--report", type=Path, help="write which acts the maps can draw (Markdown)")
    export = commands.add_parser("export", help="write the archives of a version of the data set")
    export.add_argument("--versao", default=__version__, help="version, such as 0.1.0")
    export.add_argument("--out", type=Path, default=Path("dist/dados"), help="output directory")
    export.add_argument(
        "--com-pessoas",
        action="store_true",
        help="also write the archive with the names of candidates (needs the suppression list)",
    )
    export.add_argument(
        "--parcial", action="store_true", help="accept that some known acts are not built"
    )
    site = commands.add_parser("site", help="write the static site from the processed tables")
    site.add_argument("--docs", type=Path, default=Path("docs"), help="documents directory")
    site.add_argument("--out", type=Path, default=Path("site/dist"), help="output directory")
    site.add_argument(
        "--sem-pessoas", action="store_true", help="leave the lists of candidates out"
    )
    return parser


# How the pages of a source published as a tree of pages lead to one another.
SEGUIR: dict[str, Seguir] = {catalogue.REFERENDO: sgmai_referendo.ligacoes}


def _fetch_one(
    fetcher: Fetcher, item: catalogue.SourceFile, known: manifest.Entry | None
) -> manifest.Entry:
    if item.paginas:
        return fetcher.crawl(
            item.url,
            item.path,
            item.source,
            SEGUIR[item.role],
            max_pages=item.paginas,
            known=known,
            max_bytes=item.max_bytes,
        )
    return fetcher.fetch(item.url, item.path, item.source, known=known, max_bytes=item.max_bytes)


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
            entry = _fetch_one(fetcher, item, known)
        except (FetchError, ParseError) as error:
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


def run_build(act: str, data: Path) -> int:
    """Build the processed tables of ``act``; a source that does not fit fails the build."""
    try:
        counts = build(act, data)
    except (BuildError, ManifestError, ParseError, TerritorioError) as error:
        log.error("build failed: %s", error)
        return 1
    for name, rows in counts.items():
        log.info("%-22s %7d rows", name, rows)
    return 0


def run_validate(act: str, data: Path, report: Path | None) -> int:
    """Check ``act``; exit status 1 when a check of severity ``erro`` finds anything."""
    try:
        results = validate(act, data)
        text = relatorio(ATOS[act], data, results) if report else None
    except ValidationError as error:
        log.error("validation failed: %s", error)
        return 1
    for result in results:
        log.info("%-5s %-30s %6d", result.gravidade, result.id, len(result.linhas))
    if report and text is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(text, encoding="utf-8")
        (report.parent / "README.md").write_text(indice(report.parent), encoding="utf-8")
        log.info("report written to %s", report)
    return 0 if passou(results) else 1


def run_link(data: Path) -> int:
    """Link the names on the lists of every built act; counts only, never a name."""
    try:
        construir(data)
        counts = resumo(data)
    except PessoasError as error:
        log.error("linking failed: %s", error)
        return 1
    for name, rows in counts.items():
        log.info("%-32s %8d", name, rows)
    return 0


def run_territorios(data: Path, report: Path | None = None) -> int:
    """Build the correspondence between the territories of the lists of the INE."""
    try:
        links = correspondencia.construir(data)
        if report is not None:
            report.parent.mkdir(parents=True, exist_ok=True)
            text = correspondencia.relatorio(links, correspondencia.ler_documentos(data))
            report.write_text(text, encoding="utf-8")
    except (CorrespondenciaError, ManifestError, ParseError) as error:
        log.error("correspondence failed: %s", error)
        return 1
    log.info("%-32s %8d", correspondencia.TABELA, len(links))
    return 0


def run_siglas(data: Path, report: Path | None = None) -> int:
    """Derive the identity of the lists of every built act."""
    try:
        tables = siglas.construir(data)
    except SiglasError as error:
        log.error("siglas failed: %s", error)
        return 1
    if report is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(siglas.relatorio(tables), encoding="utf-8")
    for name, rows in tables.items():
        log.info("%-32s %8d", name, len(rows))
    return 0


def run_geo(data: Path, report: Path | None = None) -> int:
    """Build the boundaries the maps of the site are drawn from."""
    try:
        counts = geografia.construir_tudo(data)
        limites = geografia.ler_limites(data)
        stale = geografia.equivalencias_sem_uso(data, limites) if limites is not None else []
        if stale:
            raise GeografiaError(
                f"limites.yaml: no built act gives {', '.join(stale)} the name the entry says"
            )
        if report is not None and limites is not None:
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(geografia.relatorio(data, limites), encoding="utf-8")
    except (GeografiaError, ManifestError, ParseError) as error:
        log.error("boundaries failed: %s", error)
        return 1
    for edicao, territories in counts.items():
        log.info("CAOP %s %8d territories", edicao, territories)
    return 0


def run_export(
    data: Path, out: Path, versao: str, *, com_pessoas: bool = False, completo: bool = True
) -> int:
    """Write the archives of a version of the data set; sizes only, never a name."""
    try:
        sizes = exportar(data, out, versao, com_pessoas=com_pessoas, completo=completo)
    except ExportError as error:
        log.error("version not written: %s", error)
        return 1
    for name, size in sizes.items():
        log.info("%-48s %12d bytes", name, size)
    return 0


def run_site(data: Path, docs: Path, out: Path, *, com_pessoas: bool = True) -> int:
    """Write the static site from the processed tables; counts only, never a name."""
    try:
        counts = sitio.construir(data, docs, out, com_pessoas=com_pessoas)
    except sitio.SitioError as error:
        log.error("site not written, the previous output is left as it was: %s", error)
        return 1
    for name, count in counts.items():
        log.info("%-12s %8d", name, count)
    log.info("site written to %s", out)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit status."""
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.command == "groups":
        print("\n".join(catalogue.groups()))
        return 0
    if args.command == "fetch":
        return run_fetch(args.group, args.data)
    if args.command == "build":
        return run_build(args.act, args.data)
    if args.command == "validate":
        return run_validate(args.act, args.data, args.report)
    if args.command == "link":
        return run_link(args.data)
    across_acts = {"territorios": run_territorios, "siglas": run_siglas, "geo": run_geo}
    if args.command in across_acts:
        return across_acts[args.command](args.data, args.report)
    if args.command == "export":
        return run_export(
            args.data,
            args.out,
            args.versao,
            com_pessoas=args.com_pessoas,
            completo=not args.parcial,
        )
    if args.command == "site":
        return run_site(args.data, args.docs, args.out, com_pessoas=not args.sem_pessoas)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
