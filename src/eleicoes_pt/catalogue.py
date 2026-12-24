"""Catalogue of raw source files: what to fetch for each act, and from where.

The catalogue is the single place where a source URL is written down. Paths are
relative to ``data/raw/``. Addresses were confirmed during the discovery phase
(see ``docs/sources.md``); a file is only trusted after its content has been
checked by the parser that reads it.
"""

from __future__ import annotations

from dataclasses import dataclass

SGMAI = "https://www.sg.mai.gov.pt/pt/AdministracaoEleitoral"
SGMAI_AL = f"{SGMAI}/EleicoesReferendos/AutarquiasLocais/Documents"
CNE = "https://www.cne.pt/sites/default/files/dl"
INE = "https://smi.ine.pt/Versao/Download"

ORGAOS_LOCAIS = ("CM", "AM", "AF")


@dataclass(frozen=True, slots=True)
class SourceFile:
    """One raw file: its role for an act, where it lives and where it goes."""

    group: str  # an act identifier such as "al-2017-10-01", or "territorio"
    role: str  # what the file is for, unique within the group
    url: str
    path: str  # relative to data/raw/
    source: str  # publishing body, as in docs/sources.md
    max_bytes: int = 150_000_000


def _sgmai_local(ato: str, year: int, url_pattern: str) -> list[SourceFile]:
    return [
        SourceFile(
            group=ato,
            role=f"sgmai-{orgao.lower()}",
            url=url_pattern.format(orgao=orgao),
            path=f"sgmai/al/{year}/resultados_{orgao}_{year}.xlsx",
            source="SGMAI",
        )
        for orgao in ORGAOS_LOCAIS
    ]


CATALOGUE: tuple[SourceFile, ...] = (
    # Territory: INE administrative division codes.
    SourceFile(
        "territorio", "ine-2025", f"{INE}/10678", "ine/divisao_administrativa_2025.xlsx", "INE"
    ),
    SourceFile("territorio", "ine-1960-2021", f"{INE}/10586", "ine/codigos_1960_2021.xlsx", "INE"),
    SourceFile("territorio", "ine-2013", f"{INE}/9160", "ine/correspondencia_2013.xlsx", "INE"),
    # Autárquicas 2017.
    *_sgmai_local("al-2017-10-01", 2017, SGMAI_AL + "/resultados_eleicoes_{orgao}_2017.xlsx"),
    SourceFile(
        "al-2017-10-01",
        "cne-mapa",
        f"{CNE}/al2017_mapaoficial_retif02_01out2018.zip",
        "cne/al/2017/mapa_oficial.zip",
        "CNE",
    ),
    # Autárquicas 2021.
    *_sgmai_local(
        "al-2021-09-26",
        2021,
        SGMAI_AL + "/Autarquicas-2021/resultados_eleicoes_{orgao}_2021.xlsx",
    ),
    SourceFile(
        "al-2021-09-26",
        "cne-mapa",
        f"{CNE}/2021al_mapa_oficial.zip",
        "cne/al/2021/mapa_oficial.zip",
        "CNE",
    ),
)


def files_for(group: str) -> list[SourceFile]:
    """Return the catalogued files of one group, in catalogue order."""
    return [item for item in CATALOGUE if item.group == group]


def groups() -> list[str]:
    """Return every group in the catalogue, in first-seen order."""
    return list(dict.fromkeys(item.group for item in CATALOGUE))
