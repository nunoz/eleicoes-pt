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
SGMAI_RESULTADOS = f"{SGMAI}/Resultadoseleitorais/Documents"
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


# Local elections whose three workbooks share one address pattern (1976 to 2009).
_LOCAIS_ANTIGAS = (
    "al-1976-12-12",
    "al-1979-12-16",
    "al-1982-12-12",
    "al-1985-12-15",
    "al-1989-12-17",
    "al-1993-12-12",
    "al-1997-12-14",
    "al-2001-12-16",
    "al-2005-10-09",
    "al-2009-10-11",
)

CATALOGUE: tuple[SourceFile, ...] = (
    # Territory: INE administrative division codes.
    SourceFile(
        "territorio", "ine-2025", f"{INE}/10678", "ine/divisao_administrativa_2025.xlsx", "INE"
    ),
    SourceFile("territorio", "ine-1960-2021", f"{INE}/10586", "ine/codigos_1960_2021.xlsx", "INE"),
    SourceFile("territorio", "ine-2013", f"{INE}/9160", "ine/correspondencia_2013.xlsx", "INE"),
    # Autárquicas 1976 to 2009: provisional results only, one folder for the ten acts.
    *(
        item
        for ato in _LOCAIS_ANTIGAS
        for item in _sgmai_local(
            ato,
            int(ato[3:7]),
            SGMAI_AL + "/AL-1976%20a%202009/resultados_eleicoes_{orgao}_" + ato[3:7] + ".xlsx",
        )
    ),
    # Autárquicas 2013.
    *_sgmai_local("al-2013-09-29", 2013, SGMAI_AL + "/Resultados_eleicoes_{orgao}_2013.xlsx"),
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
    # Autárquicas 2025.
    *_sgmai_local(
        "al-2025-10-12",
        2025,
        SGMAI_RESULTADOS + "/AL2025/resultados_eleicoes_AUT25_{orgao}.xlsx",
    ),
)


def files_for(group: str) -> list[SourceFile]:
    """Return the catalogued files of one group, in catalogue order."""
    return [item for item in CATALOGUE if item.group == group]


def groups() -> list[str]:
    """Return every group in the catalogue, in first-seen order."""
    return list(dict.fromkeys(item.group for item in CATALOGUE))
