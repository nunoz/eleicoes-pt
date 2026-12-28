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
SGMAI_AR = f"{SGMAI}/EleicoesReferendos/AssembleiaRepublica/Documents"
SGMAI_PR = f"{SGMAI}/EleicoesReferendos/PresidenciaRepublica/Documents"
SGMAI_PE = f"{SGMAI}/EleicoesReferendos/ParlamentoEuropeu/Documents"
SGMAI_REG = f"{SGMAI}/EleicoesReferendos/Regionais/Documents"
CNE = "https://www.cne.pt/sites/default/files/dl"
INE = "https://smi.ine.pt/Versao/Download"
MAI = "https://www.eleicoes.mai.gov.pt"
DGT = "https://www.dgterritorio.gov.pt/sites/default/files/ficheiros-cartografia"
DGT_GEO = "https://geo2.dgterritorio.gov.pt/caop"
GEOGRAFIA = "geografia"  # the group of the boundary files the maps are drawn from

ORGAOS_LOCAIS = ("CM", "AM", "AF")


@dataclass(frozen=True, slots=True)
class SourceFile:
    """One raw file: its role for an act, where it lives and where it goes."""

    group: str  # an act identifier such as "al-2017-10-01", or "territorio"
    role: str  # what the file is for; files that share a role are parts of one source
    url: str
    path: str  # relative to data/raw/
    source: str  # publishing body, as in docs/sources.md
    max_bytes: int = 150_000_000
    parte: str = ""  # what a part of a source made of several files holds
    # A source published as a tree of small pages is fetched from its first page
    # and kept as one archive (ADR 0012); this caps the pages of the tree.
    paginas: int = 0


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


def _sgmai(ato: str, url: str, role: str = "sgmai") -> SourceFile:
    """One SGMAI file of a national, European or regional act, kept under its own name."""
    tipo, year = ato[: ato.index("-")], ato[ato.index("-") + 1 :][:4]
    suffix = url[url.rindex(".") :]
    name = role if role == "sgmai" else role.removeprefix("sgmai-")
    return SourceFile(ato, role, url, f"sgmai/{tipo}/{year}/{ato}_{name}{suffix}", "SGMAI")


# The CNE table of results by constituency of each election to the Assembleia da
# República, under ``CNE``. The addresses follow no single pattern.
_QUADROS_AR = (
    ("ar-1976-04-25", "eleicoes/1976_ar/docs_geral/1976_ar_quadro_resultados.zip"),
    ("ar-1979-12-02", "eleicoes/1979_ar/docs_geral/1979_ar_quadro_resultados.zip"),
    ("ar-1980-10-05", "eleicoes/1980_ar/docs_geral/1980_ar_quadro_resultados.zip"),
    ("ar-1983-04-25", "eleicoes/1983_ar/docs_geral/1983_ar_quadro_resultados.zip"),
    ("ar-1985-10-06", "eleicoes/1985_ar/docs_geral/1985_ar_quadro_resultados.zip"),
    ("ar-1987-07-19", "eleicoes/1987_ar/docs_geral/1987_ar_quadro_resultados.zip"),
    ("ar-1991-10-06", "eleicoes/1991_ar/docs_geral/1991_ar_quadro_resultados.zip"),
    ("ar-1995-10-01", "eleicoes/1995_ar/docs_geral/1995_ar_quadro_resultados.zip"),
    ("ar-1999-10-10", "eleicoes/1999_ar/docs_geral/1999_ar_quadro_resultados.zip"),
    ("ar-2002-03-17", "eleicoes/2002_ar/docs_geral/2002_ar_quadro_resultados.zip"),
    ("ar-2005-02-20", "eleicoes/2005_ar/docs_geral/2005_ar_quadro_resultados.zip"),
    ("ar-2009-09-27", "eleicoes/2009_ar/docs_geral/2009_ar_quadro_resultados.zip"),
    ("ar-2011-06-05", "eleicoes/2011_ar/docs_geral/2011_ar_quadro_resultados.zip"),
    ("ar-2015-10-04", "2015ar-quadro_resultados.zip"),
    ("ar-2019-10-06", "ar2019-quadro-resultados.zip"),
    ("ar-2022-01-30", "2022ar_quadro_resultados.zip"),
    ("ar-2024-03-10", "eleicoes/2024_ar/docs_geral/2024_ar_quadro_resultados.zip"),
    ("ar-2025-05-18", "eleicoes/2025_ar/docs_geral/2025_ar_mapa_resultados.zip"),
)

# Assembleia Constituinte and Assembleia da República: one workbook per act, and a
# second one for the voters abroad from 1995 to 2005.
_AR = (
    ("ac-1975-04-25", "AC1975.xls", None),
    ("ar-1976-04-25", "AR1976.xls", None),
    ("ar-1979-12-02", "AR1979.xls", None),
    ("ar-1980-10-05", "AR1980.xls", None),
    ("ar-1983-04-25", "AR1983.xls", None),
    ("ar-1985-10-06", "AR1985.xls", None),
    ("ar-1987-07-19", "AR1987.xls", None),
    ("ar-1991-10-06", "AR1991.xls", None),
    ("ar-1995-10-01", "AR1995.xls", "AR1995_VOT_RESID_ESTRANG.xls"),
    ("ar-1999-10-10", "AR1999.xls", "AR1999_VOT_RESID_ESTRANG.xls"),
    ("ar-2002-03-17", "AR2002.xls", "AR2002_VOT_RESID_ESTRANG.xls"),
    ("ar-2005-02-20", "AR2005_Nacional.xls", "AR2005_VOT_RESID_ESTRANG.xls"),
    ("ar-2009-09-27", "AR2009_Globais.xls", None),
    ("ar-2011-06-05", "AR_2011_Globais.xls", None),
    ("ar-2015-10-04", "AR_2015_Globais.xls", None),
    ("ar-2019-10-06", "AR_2019_Globais.xlsx", None),
    ("ar-2022-01-30", "AR2022/AR_2022_Globais.xlsx", None),
    ("ar-2024-03-10", "AR2024/AR_2024_Globais.xlsx", None),
    ("ar-2025-05-18", "AR2025/AR_2025_Globais.xlsx", None),
)

# Presidential elections; a second round is an act of its own.
_PR = (
    ("pr-1976-06-27", f"{SGMAI_PR}/PR_1976%20.xlsx"),
    ("pr-1980-12-07", f"{SGMAI_PR}/PR_1980.xlsx"),
    ("pr-1986-01-26", f"{SGMAI_PR}/PR_1986_1.xlsx"),
    ("pr-1986-02-16", f"{SGMAI_PR}/PR_1986_2.xlsx"),
    ("pr-1991-01-13", f"{SGMAI_PR}/PR_1991.xlsx"),
    ("pr-1996-01-14", f"{SGMAI_PR}/PR_1996.xlsx"),
    ("pr-2001-01-14", f"{SGMAI_PR}/PR_2001.xlsx"),
    ("pr-2006-01-22", f"{SGMAI_PR}/PR_2006.xlsx"),
    ("pr-2011-01-23", f"{SGMAI_PR}/PR_2011_Globais.xls"),
    ("pr-2016-01-24", f"{SGMAI_PR}/PR_2016_Globais.xls"),
    ("pr-2021-01-24", f"{SGMAI_PR}/PR_2021_Globais.xlsx"),
    ("pr-2026-01-18", f"{SGMAI_RESULTADOS}/PR-2026/PR_2026_Globais.xlsx"),
    (
        "pr-2026-02-08",
        f"{SGMAI_PR}/2%C2%BASufragio-PR2026/PR_2026_Globais_2%C2%BASufr%C3%A1gio.xlsx",
    ),
)

# European Parliament: archives of fixed-width text until 1999, workbooks after.
_PE = (
    ("pe-1987-07-19", "PE87.zip"),
    ("pe-1989-06-18", "PE89.zip"),
    ("pe-1994-06-12", "PE94.zip"),
    ("pe-1999-06-13", "PE99.zip"),
    ("pe-2004-06-13", "PE2004_RPais.xls"),
    ("pe-2009-06-07", "PE2009_Globais.xls"),
    ("pe-2014-05-25", "PE2014_Globais.xls"),
    ("pe-2019-05-26", "PE2019_Globais.xlsx"),
    ("pe-2024-06-09", "PE-2024/PE2024_Globais.xlsx"),
)

# Regional assemblies: Madeira since 2007 and the Azores in 2024.
_REGIONAIS = (
    ("alram-2007-05-06", "RAM2007_ALegRegMadeira2007.xls"),
    ("alram-2011-10-09", "ALRAM2011/Resultados%20_ALRAM2011.xls"),
    ("alram-2015-03-29", "Resultados%20_ALRAM2015.xls"),
    ("alram-2019-09-22", "Resultados%20_ALRAM2019.xlsx"),
    ("alram-2023-09-24", "ALRAM2023/Resultados%20_ALRAM2023.xlsx"),
    ("alram-2024-05-26", "ALRAM2024/Resultados%20_ALRAM2024.xlsx"),
    ("alram-2025-03-23", "ALRAM2025/Resultados%20_ALRAM2025.xlsx"),
    ("alraa-2024-02-04", "ALRAA2024/Resultados_ALRAA2024.xlsx"),
)

CATALOGUE: tuple[SourceFile, ...] = (
    # Territory: INE administrative division codes.
    SourceFile(
        "territorio", "ine-2025", f"{INE}/10678", "ine/divisao_administrativa_2025.xlsx", "INE"
    ),
    SourceFile("territorio", "ine-1960-2021", f"{INE}/10586", "ine/codigos_1960_2021.xlsx", "INE"),
    SourceFile("territorio", "ine-2013", f"{INE}/9160", "ine/correspondencia_2013.xlsx", "INE"),
    # The two correspondence tables of the 2025 revision: unions that ended, parishes restored.
    SourceFile(
        "territorio", "ine-2025-a", f"{INE}/10677", "ine/correspondencia_2025_a.xlsx", "INE"
    ),
    SourceFile(
        "territorio", "ine-2025-b", f"{INE}/10698", "ine/correspondencia_2025_b.xlsx", "INE"
    ),
    # Boundaries: the official administrative map (CAOP), one archive per part of the country.
    # The 2024 edition has the parishes of 2013 to 2025; the 2025 one those in force since.
    *(
        SourceFile(
            GEOGRAFIA,
            f"caop-{versao}",
            f"{base}/CAOP_{parte}_{versao}-gpkg.zip",
            f"dgt/caop/{versao}/CAOP_{parte}_{versao}-gpkg.zip",
            "DGT",
        )
        for versao, base in (("2024", DGT), ("2025", DGT_GEO))
        for parte in ("Continente", "RAA", "RAM")
    ),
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
    SourceFile(
        "al-2013-09-29",
        "cne-mapa",
        f"{CNE}/al2013_mapaoficial_retif.zip",
        "cne/al/2013/mapa_oficial.zip",
        "CNE",
    ),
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
    SourceFile(
        "al-2025-10-12",
        "cne-mapa",
        f"{CNE}/eleicoes/2025_al/docs_geral/2025al-mapa-oficial_retificado.zip",
        "cne/al/2025/mapa_oficial.zip",
        "CNE",
    ),
    # Assembleia Constituinte and Assembleia da República.
    *(_sgmai(ato, f"{SGMAI_AR}/{name}") for ato, name, _ in _AR),
    *(
        _sgmai(ato, f"{SGMAI_AR}/{abroad}", "sgmai-estrangeiro")
        for ato, _, abroad in _AR
        if abroad is not None
    ),
    # The vote of the Europe constituency was repeated in March 2022.
    _sgmai(
        "ar-2022-01-30", f"{SGMAI_AR}/AR2022/AR_2022_Globais_REPEU.xlsx", "sgmai-repeticao-europa"
    ),
    *(
        SourceFile(
            ato,
            "cne-quadro",
            f"{CNE}/{name}",
            f"cne/ar/{ato[3:7]}/quadro_resultados.zip",
            "CNE",
            max_bytes=2_000_000,
        )
        for ato, name in _QUADROS_AR
    ),
    # Presidência da República, Parlamento Europeu, assembleias regionais.
    *(_sgmai(ato, url) for ato, url in _PR),
    *(_sgmai(ato, f"{SGMAI_PE}/{name}") for ato, name in _PE),
    *(_sgmai(ato, f"{SGMAI_REG}/{name}") for ato, name in _REGIONAIS),
)


# The results site of the referendum of 2007: one page for the country and one
# for each district, region, concelho and freguesia, reached from its menus.
REFERENDO = "sgmai-referendo"
CATALOGUE = (
    *CATALOGUE,
    SourceFile(
        group="ref-2007-02-11",
        role=REFERENDO,
        url=f"{MAI}/referendoIVG2007/C0.html",
        path="sgmai/ref/2007/comparativos.zip",
        source="SGMAI",
        max_bytes=120_000_000,
        paginas=6000,
    ),
)

# The official map of local elections as one file of the journal, with the results
# and those elected.
MAPA_ELEITOS = "cne-mapa-eleitos"
# Those of these maps that print their tables and the elected of each list in
# columns, read by where the file draws each figure and name (ADR 0023, ADR 0026).
MAPAS_EM_COLUNAS = frozenset({"cne/al/2009/mapa_oficial.pdf"})
# The declaration that published what one of these maps left out, and the district of
# the concelhos it is about, which it does not print (ADR 0028).
RETIFICACAO_DO_MAPA = "cne-mapa-retificacao"
DISTRITO_DA_RETIFICACAO = {"cne/al/2009/mapa_retificacao.pdf": "110000 — Lisboa"}
# The official map of a national election as one file of the journal, the declaration that
# corrects it, and the file that only names the deputies to the Parlamento Europeu (ADR 0029).
MAPA_NACIONAL = "cne-mapa-nacional"
RETIFICACAO_NACIONAL = "cne-mapa-nacional-retificacao"
RELACAO_NACIONAL = "cne-relacao-deputados"
_MAPAS_NACIONAIS = (
    ("ar-1999-10-10", MAPA_NACIONAL, "resultados_ar_1999.pdf"),
    ("ar-2002-03-17", MAPA_NACIONAL, "resultados_ar_2002.pdf"),
    ("ar-2005-02-20", MAPA_NACIONAL, "resultados_ar_2005.pdf"),
    ("ar-2009-09-27", MAPA_NACIONAL, "resultados_ar_2009.pdf"),
    ("ar-2009-09-27", RETIFICACAO_NACIONAL, "resultados_ar_2009_rectificacao_dr.pdf"),
    ("ar-2011-06-05", MAPA_NACIONAL, "resultados_ar2011.pdf"),
    ("ar-2011-06-05", RETIFICACAO_NACIONAL, "resultados_ar2011_rectificacao.pdf"),
    ("ar-2015-10-04", MAPA_NACIONAL, "ar2015_mapa_oficial_resultados.pdf"),
    ("ar-2019-10-06", MAPA_NACIONAL, "2019ar_mapa_oficial_resultados.pdf"),
    ("pe-1987-07-19", RELACAO_NACIONAL, "ce_pe1987.pdf"),
    ("pe-1989-06-18", RELACAO_NACIONAL, "ce_pe1989.pdf"),
    ("pe-1994-06-12", RELACAO_NACIONAL, "ce_pe1994.pdf"),
    ("pe-1999-06-13", MAPA_NACIONAL, "resultados_pe_1999.pdf"),
    ("pe-1999-06-13", RELACAO_NACIONAL, "ce_pe1999.pdf"),
    ("pe-2004-06-13", MAPA_NACIONAL, "resultados_pe_2004.pdf"),
    ("pe-2009-06-07", MAPA_NACIONAL, "resultados_pe_2009_.pdf"),
    ("pe-2014-05-25", MAPA_NACIONAL, "pe_2014_mapa_resultados_dr_0.pdf"),
    ("pe-2014-05-25", RETIFICACAO_NACIONAL, "pe_2014_mapa_resultados_retificacao.pdf"),
    ("pe-2019-05-26", MAPA_NACIONAL, "2019_pe_mapa_resultados.pdf"),
    (
        "pe-2024-06-09",
        MAPA_NACIONAL,
        "eleicoes/2024_pe/docs_geral/2024_pe_mapa_oficial_resultados_dr.pdf",
    ),
    ("pr-1996-01-14", MAPA_NACIONAL, "resultados_pr_1996.pdf"),
    ("pr-2001-01-14", MAPA_NACIONAL, "resultados_pr_2001.pdf"),
    ("pr-2006-01-22", MAPA_NACIONAL, "resultados_pr_2006.pdf"),
    # A later meeting corrected every figure of the count: the CNE published the whole map again.
    ("pr-2011-01-23", MAPA_NACIONAL, "resultados_pr_2011_rectificado.pdf"),
    ("pr-2016-01-24", MAPA_NACIONAL, "pr_2016_mapa_oficial_resultados_3_2016.pdf"),
    ("pr-2021-01-24", MAPA_NACIONAL, "2021_pr_mapa_oficial_resultados.pdf"),
    (
        "pr-2026-01-18",
        MAPA_NACIONAL,
        "eleicoes/2026_pr/docs_geral/2026_pr_1-sufragio_mapa_oficial_dr.pdf",
    ),
    (
        "pr-2026-02-08",
        MAPA_NACIONAL,
        "eleicoes/2026_pr/docs_geral/2026_pr_2-sufragio_mapa_oficial_dr.pdf",
    ),
)
# The results of the European elections by constituency, from the minutes of the general count.
QUADRO_EUROPEU = "cne-quadro-europeu"
_MAPAS_NACIONAIS = (
    *_MAPAS_NACIONAIS,
    ("pe-1999-06-13", QUADRO_EUROPEU, "1999_pe_resultados_distrito.pdf"),
    ("pe-2004-06-13", QUADRO_EUROPEU, "2004_pe_resultados_distrito.pdf"),
    ("pe-2009-06-07", QUADRO_EUROPEU, "2009_pe_resultados_distrito.pdf"),
    ("pe-2014-05-25", QUADRO_EUROPEU, "2014_pe_resultados_distrito.pdf"),
    ("pe-2019-05-26", QUADRO_EUROPEU, "2019_pe_resultados_distrito.pdf"),
    (
        "pe-2024-06-09",
        QUADRO_EUROPEU,
        "eleicoes/2024_pe/docs_geral/2024_pe_resultados_distrito.pdf",
    ),
)
_NOMES_NACIONAIS = {
    QUADRO_EUROPEU: "quadro_resultados.pdf",
    MAPA_NACIONAL: "mapa_oficial.pdf",
    RETIFICACAO_NACIONAL: "mapa_retificacao.pdf",
    RELACAO_NACIONAL: "relacao_deputados.pdf",
}
# The maps of the presidential elections until 1991 are images without text. Their one row of
# national totals was typed from the page, into data/transcricoes (ADR 0031).
MAPA_TRANSCRITO = "cne-mapa-transcrito"
_MAPAS_NACIONAIS = (
    *_MAPAS_NACIONAIS,
    ("pr-1976-06-27", MAPA_TRANSCRITO, "resultados_pr_1976.pdf"),
    ("pr-1980-12-07", MAPA_TRANSCRITO, "resultados_pr_1980.pdf"),
    ("pr-1986-01-26", MAPA_TRANSCRITO, "resultados_pr_1986_primeiravolta.pdf"),
    ("pr-1986-02-16", MAPA_TRANSCRITO, "resultados_pr_1986_segundavolta.pdf"),
    ("pr-1991-01-13", MAPA_TRANSCRITO, "resultados_pr_1991.pdf"),
    # Those of the parliamentary elections until 1995 too: their deputies were typed from the
    # page, with what two declarations corrected in 1976 and 1996 (ADR 0032).
    ("ar-1976-04-25", MAPA_TRANSCRITO, "resultados_ar_1976.pdf"),
    ("ar-1976-04-25", RETIFICACAO_NACIONAL, "resultados_ar_1976_rectificacao.pdf"),
    ("ar-1979-12-02", MAPA_TRANSCRITO, "resultados_ar_1979.pdf"),
    ("ar-1980-10-05", MAPA_TRANSCRITO, "resultados_ar_1980.pdf"),
    ("ar-1983-04-25", MAPA_TRANSCRITO, "resultados_ar_1983.pdf"),
    ("ar-1985-10-06", MAPA_TRANSCRITO, "resultados_ar_1985.pdf"),
    ("ar-1987-07-19", MAPA_TRANSCRITO, "resultados_ar_1987.pdf"),
    ("ar-1991-10-06", MAPA_TRANSCRITO, "resultados_ar_1991.pdf"),
    ("ar-1995-10-01", MAPA_TRANSCRITO, "resultados_ar_1995.pdf"),
    ("ar-1995-10-01", RETIFICACAO_NACIONAL, "resultados_ar_1995_rectificacao2.pdf"),
)
_NOMES_NACIONAIS[MAPA_TRANSCRITO] = "mapa_oficial.pdf"
CATALOGUE = (
    *CATALOGUE,
    *(
        SourceFile(
            ato,
            role,
            f"{CNE}/{name}",
            f"cne/{ato[:2]}/{ato[3:]}/{_NOMES_NACIONAIS[role]}",
            "CNE",
            max_bytes=2_500_000,
        )
        for ato, role, name in _MAPAS_NACIONAIS
    ),
    SourceFile(
        "al-2005-10-09",
        MAPA_ELEITOS,
        f"{CNE}/resultados_al_2005.pdf",
        "cne/al/2005/mapa_oficial.pdf",
        "CNE",
        max_bytes=6_000_000,
    ),
    SourceFile(
        "al-2009-10-11",
        MAPA_ELEITOS,
        f"{CNE}/resultados_al_2009.pdf",
        "cne/al/2009/mapa_oficial.pdf",
        "CNE",
        max_bytes=8_000_000,
    ),
    SourceFile(
        "al-2009-10-11",
        RETIFICACAO_DO_MAPA,
        f"{CNE}/resultados_al_2009_rectificacao_dr.pdf",
        "cne/al/2009/mapa_retificacao.pdf",
        "CNE",
        max_bytes=1_000_000,
    ),
)

# Who was elected president of each câmara municipal, in the lists the CNE keeps of
# the elections until 2005: a name and a sigla by concelho, without votes (ADR 0027).
PRESIDENTES = "cne-presidentes"
CATALOGUE = (
    *CATALOGUE,
    *(
        SourceFile(
            ato,
            PRESIDENTES,
            f"{CNE}/ce_al{ato[3:7]}.pdf",
            f"cne/al/{ato[3:7]}/presidentes.pdf",
            "CNE",
            max_bytes=2_000_000,
        )
        for ato in _LOCAIS_ANTIGAS
        if ato < "al-2009"
    ),
)

# The official maps of the referendums, one page of the Diário da República each.
MAPA_REFERENDO = "cne-mapa-referendo"
_MAPAS_REFERENDO = (
    ("ref-1998-06-28", "resultados_rn_2_98.pdf"),
    ("ref-1998-11-08", "resultados_rn_4_98.pdf"),
    ("ref-2007-02-11", "resultados_rn_1_2007.pdf"),
)
CATALOGUE = (
    *CATALOGUE,
    *(
        SourceFile(
            ato,
            MAPA_REFERENDO,
            f"{CNE}/{name}",
            f"cne/ref/{ato[4:8]}/{name}",
            "CNE",
            max_bytes=2_000_000,
        )
        for ato, name in _MAPAS_REFERENDO
    ),
)

# The official maps of the regional elections the SGMAI has no workbook of, as
# the CNE keeps them: pages of the Diário da República. The maps of 1976 and of
# 1992 hold both regions in one file. Those until 1992 are images without text:
# they are listed and not read, and the results of those acts come from the
# book the CNE published on the six regional elections of 1976 to 1996.
MAPA_REGIONAL = "cne-mapa-regional"
MAPA_REGIONAL_IMAGEM = "cne-mapa-regional-imagem"
LIVRO_REGIONAL = "cne-livro-regional"
_PRIMEIRO_MAPA_COM_TEXTO = "1996"
_MAPAS_REGIONAIS = (
    ("alraa-1976-06-27", "resultados_alras_1976.pdf"),
    ("alraa-1980-10-05", "resultados_alraa_1980.pdf"),
    ("alraa-1984-10-14", "resultados_alraa_1984.pdf"),
    ("alraa-1988-10-09", "resultados_alraa_1988.pdf"),
    ("alraa-1992-10-11", "resultados_alras_1992.pdf"),
    ("alraa-1996-10-13", "resultados_alraa_1996.pdf"),
    ("alraa-2000-10-15", "resultados_alraa_2000.pdf"),
    ("alraa-2004-10-17", "resultados_alraa_2004.pdf"),
    ("alraa-2008-10-19", "resultados_alraacores_2008.pdf"),
    ("alraa-2012-10-14", "resultados_alraa_2012_mapa.pdf"),
    ("alraa-2016-10-16", "alraa_2016_mapa_oficial_resultados_6_2016.pdf"),
    ("alraa-2020-10-25", "2020_alraa_mapa_oficial_resultados.pdf"),
    ("alram-1976-06-27", "resultados_alras_1976.pdf"),
    ("alram-1980-10-05", "resultados_alram_1980.pdf"),
    ("alram-1984-10-14", "resultados_alram_1984.pdf"),
    ("alram-1988-10-09", "resultados_alram_1988.pdf"),
    ("alram-1992-10-11", "resultados_alras_1992.pdf"),
    ("alram-1996-10-13", "resultados_alram_1996.pdf"),
    ("alram-2000-10-15", "resultados_alram_2000.pdf"),
    ("alram-2004-10-17", "resultados_alram_2004.pdf"),
)
CATALOGUE = (
    *CATALOGUE,
    *(
        SourceFile(
            ato,
            MAPA_REGIONAL if ato[6:10] >= _PRIMEIRO_MAPA_COM_TEXTO else MAPA_REGIONAL_IMAGEM,
            f"{CNE}/{name}",
            f"cne/alr/{name}",
            "CNE",
            max_bytes=2_000_000,
        )
        for ato, name in _MAPAS_REGIONAIS
    ),
    *(
        SourceFile(
            ato,
            LIVRO_REGIONAL,
            f"{CNE}/res_alr.pdf",
            "cne/alr/res_alr.pdf",
            "CNE",
            max_bytes=2_000_000,
        )
        for ato, _ in _MAPAS_REGIONAIS
        if ato[6:10] < _PRIMEIRO_MAPA_COM_TEXTO
    ),
)

CANDIDATOS = "sgmai-candidatos"
_CIRCULOS = (*(f"LOCAL-{d:02d}0000" for d in range(1, 19)), "LOCAL-300000", "LOCAL-400000")
_AR_CIRCULOS = (*_CIRCULOS, "FOREIGN-800000", "FOREIGN-900000")


@dataclass(frozen=True, slots=True)
class _Sitio:
    """The candidate files of one results site of the SGMAI.

    The sites came in three generations with different addresses: "C" (2015
    to 2019), "D" (2021 on) and "E" (the local elections of 2025). A site is
    asked once per territory key, or once in all where it has no keys, and
    answers in pages. ``eleitos`` is the number of pages of the list of those
    elected; the sites of generation C answer that request with the full
    lists, so it is not fetched from them.
    """

    ato: str
    sitio: str
    geracao: str
    eleicao: str = ""
    chaves: tuple[str | None, ...] = (None,)
    paginas: int = 1
    eleitos: int = 0

    def _url(self, chave: str | None, pagina: int, eleitos: bool) -> str:
        base = f"{MAI}/{self.sitio}"
        key = f"-{chave}" if chave else ""
        if self.geracao == "C":
            flag = "TRUE" if eleitos else "FALSE"
            name = f"PARTIES-CANDIDATES-{self.eleicao}{key}-PAGE-{pagina}-ELECTED-{flag}.json"
            return f"{base}/static-data/candidates/{name}"
        if self.geracao == "D":
            flag = "true" if eleitos else "false"
            name = f"parties-candidates-{self.eleicao}{key}-{pagina}-{flag}.json"
            return f"{base}/assets/static/candidates/{name}"
        return (
            f"{base}/assets/static/candidate/candidates-electionId=1-territoryId=null"
            f"-votingOptionName=null-candidatesElected=false-page={pagina}.json"
        )

    def _file(self, url: str, name: str, parte: str) -> SourceFile:
        path = f"sgmai/candidatos/{self.sitio}/{name}.json"
        return SourceFile(self.ato, CANDIDATOS, url, path, "SGMAI", 2_000_000, parte)

    def files(self) -> list[SourceFile]:
        """Return every file of the site: its settings, the lists and those elected."""
        found: list[SourceFile] = []
        if self.geracao == "D":
            url = f"{MAI}/{self.sitio}/assets/static/configurations.json"
            found.append(self._file(url, "configuracao", "configuracao"))
        for chave in self.chaves:
            stem = (chave or "todos").lower()
            for parte, pages in (("lista", self.paginas), ("eleitos", self.eleitos)):
                found.extend(
                    self._file(
                        self._url(chave, page, parte == "eleitos"), f"{stem}-{parte}-{page}", parte
                    )
                    for page in range(1, pages + 1)
                )
        return found


# The sites that publish names. Those of the local elections give only the head
# of each list for the Câmara Municipal, asked district by district.
_SITIOS = (
    _Sitio("ar-2015-10-04", "legislativas2015", "C", "AR", _AR_CIRCULOS),
    _Sitio("ar-2019-10-06", "legislativas2019", "C", "AR", _AR_CIRCULOS),
    _Sitio("ar-2022-01-30", "legislativas2022", "D", "AR", _AR_CIRCULOS, eleitos=1),
    _Sitio("ar-2024-03-10", "legislativas2024", "D", "AR", _AR_CIRCULOS, eleitos=1),
    _Sitio("ar-2025-05-18", "legislativas2025", "D", "AR", _AR_CIRCULOS, eleitos=1),
    _Sitio("pe-2019-05-26", "europeias2019", "C", "EUR", paginas=17, eleitos=1),
    _Sitio("pe-2024-06-09", "europeias2024", "D", "PE", paginas=6, eleitos=1),
    _Sitio("alram-2019-09-22", "regionais2019", "C", "RM", ("LOCAL-300000",)),
    _Sitio("alram-2023-09-24", "regionais2023", "D", "RM", ("LOCAL-300000",), eleitos=1),
    _Sitio("alram-2024-05-26", "regionais-madeira2024", "D", "RM", ("LOCAL-300000",), eleitos=1),
    _Sitio("alram-2025-03-23", "regionais2025", "D", "RM", ("LOCAL-300000",), eleitos=1),
    _Sitio("alraa-2024-02-04", "regionais2024", "D", "RA", ("LOCAL-400000",), eleitos=1),
    _Sitio("al-2017-10-01", "autarquicas2017", "C", "CM", _CIRCULOS),
    _Sitio("al-2021-09-26", "autarquicas2021", "D", "CM", _CIRCULOS),
    _Sitio("al-2025-10-12", "autarquicas2025", "E", paginas=2),
)
CATALOGUE = (*CATALOGUE, *(item for sitio in _SITIOS for item in sitio.files()))


def files_for(group: str) -> list[SourceFile]:
    """Return the catalogued files of one group, in catalogue order."""
    return [item for item in CATALOGUE if item.group == group]


def groups() -> list[str]:
    """Return every group in the catalogue, in first-seen order."""
    return list(dict.fromkeys(item.group for item in CATALOGUE))
