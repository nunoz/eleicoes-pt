"""Check the processed tables of one act and write its quality report.

Each check is a query over the Parquet tables (DuckDB, in memory, read-only)
that returns the rows breaking a rule. There are three severities:

* ``erro``: the pipeline is wrong or incomplete (duplicate keys, rows without
  provenance, unknown territories, missing coverage). Any row fails the act.
* ``aviso``: the sources disagree with a rule or with themselves (votes that do
  not add up, seats that differ from d'Hondt). The figures are published as the
  source prints them and every case is listed; nothing is corrected.
* ``info``: facts worth showing (provisional against definitive, how territory
  codes were resolved).

The report is a document of the project, so its text is in Portuguese.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from eleicoes_pt.atos import ATOS, ORGAOS, Ato
from eleicoes_pt.build import SCHEMAS
from eleicoes_pt.dhondt import EmpateError, dhondt
from eleicoes_pt.territorio import NIVEIS_ESTRANGEIRO, NIVEL_CIRCULO

# What a candidacy row may hold (docs/adr/0006-dados-pessoais.md).
CAMPOS_CANDIDATURA = {
    "candidatura_id",
    "ato_id",
    "orgao",
    "territorio_id",
    "sigla_chave",
    "sigla",
    "ordem",
    "nome",
    "nome_apresentado",
    "efetivo",
    "eleito",
    "fonte_id",
    "fonte_local",
}
# And an office a source prints (docs/adr/0027).
CAMPOS_CARGO = {
    "ato_id",
    "orgao",
    "territorio_id",
    "cargo",
    "nome",
    "nome_apresentado",
    "sigla_chave",
    "sigla",
    "denominacao",
    "fonte_id",
    "fonte_local",
}

_FACTOS = (
    "resultado_fonte",
    "resultado_opcao_fonte",
    "resultado",
    "resultado_opcao",
    "candidatura",
    "territorio_alias",
    "cargo_publicado",
)


def _niveis(attribute: str) -> str:
    """Return the SQL condition "this organ, at one of its levels" for every organ."""
    parts = []
    for orgao in ORGAOS.values():
        levels = ", ".join(f"'{nivel}'" for nivel in getattr(orgao, attribute))
        parts.append(f"(orgao = '{orgao.sigla}' AND nivel IN ({levels}))")
    return f"({' OR '.join(parts)})"


# The levels at which seats are allotted, and those whose territories are counted.
_DA_FONTE = ", ".join(f"'{nivel}'" for nivel in (*NIVEIS_ESTRANGEIRO, NIVEL_CIRCULO))
# A sigla without its signs, and that of the PSD as it signed before and after 1976: enough
# to say whether two sources mean one list, never to change what either prints.
_LISTA = "replace(regexp_replace(upper({}), '[^A-Z0-9]', '', 'g'), 'PPDPSD', 'PSD')"
_ELEGE = _niveis("elege")
_COBRE = _niveis("cobre")


class ValidationError(RuntimeError):
    """The processed tables of an act cannot be read."""


@dataclass(frozen=True, slots=True)
class Verificacao:
    """The outcome of one check: the rows that break the rule."""

    id: str
    gravidade: str  # erro, aviso or info
    descricao: str
    colunas: tuple[str, ...]
    linhas: list[tuple[object, ...]]


def _uniao(colunas: str, tabelas: Sequence[str] = _FACTOS) -> str:
    return " UNION ALL ".join(f"SELECT '{t}' AS tabela, {colunas} FROM {t}" for t in tabelas)


# (id, severity, description, SQL). The SQL is fixed text assembled from the
# constants of this module: no value from the data or from the command line is
# ever interpolated into it (hence S608 is switched off for this file).
SQL: tuple[tuple[str, str, str, str], ...] = (
    (
        "chaves-unicas",
        "erro",
        "Chaves repetidas numa tabela",
        """
        SELECT 'resultado_fonte' AS tabela, concat_ws(' ', orgao, territorio_id, fonte_id) AS chave,
               count(*) AS linhas FROM resultado_fonte GROUP BY ALL HAVING count(*) > 1
        UNION ALL
        SELECT 'resultado_opcao_fonte', concat_ws(' ', orgao, territorio_id, fonte_id, sigla),
               count(*) FROM resultado_opcao_fonte GROUP BY ALL HAVING count(*) > 1
        UNION ALL
        SELECT 'resultado', concat_ws(' ', orgao, territorio_id), count(*)
        FROM resultado GROUP BY ALL HAVING count(*) > 1
        UNION ALL
        SELECT 'resultado_opcao', concat_ws(' ', orgao, territorio_id, sigla), count(*)
        FROM resultado_opcao GROUP BY ALL HAVING count(*) > 1
        UNION ALL
        SELECT 'candidatura', candidatura_id, count(*) FROM candidatura GROUP BY ALL HAVING count(*) > 1
        UNION ALL
        SELECT 'territorio', territorio_id, count(*) FROM territorio GROUP BY ALL HAVING count(*) > 1
        UNION ALL
        SELECT 'fonte', fonte_id, count(*) FROM fonte GROUP BY ALL HAVING count(*) > 1
        UNION ALL
        SELECT 'cargo_publicado', concat_ws(' ', orgao, territorio_id, cargo, fonte_id), count(*)
        FROM cargo_publicado GROUP BY ALL HAVING count(*) > 1
        UNION ALL
        SELECT 'fonte_ficheiro', concat_ws(' ', fonte_id, ficheiro), count(*)
        FROM fonte_ficheiro GROUP BY ALL HAVING count(*) > 1
        ORDER BY ALL
        """,
    ),
    (
        "proveniencia",
        "erro",
        "Linhas sem fonte, sem localização na fonte ou com fonte desconhecida",
        f"""
        SELECT t.tabela, t.fonte_id, t.fonte_local
        FROM ({_uniao("fonte_id, fonte_local")}) t LEFT JOIN fonte f USING (fonte_id)
        WHERE t.fonte_id IS NULL OR f.fonte_id IS NULL
           OR t.fonte_local IS NULL OR trim(t.fonte_local) = ''
        ORDER BY ALL
        """,
    ),
    (
        "territorio-conhecido",
        "erro",
        "Linhas ligadas a um território que não está na lista de referência",
        f"""
        SELECT DISTINCT t.tabela, t.territorio_id
        FROM ({_uniao("territorio_id")}) t LEFT JOIN territorio x USING (territorio_id)
        WHERE x.territorio_id IS NULL
        ORDER BY ALL
        """,
    ),
    (
        "cobertura",
        "erro",
        "Órgãos em falta: territórios com resultado diferentes dos esperados para o ato",
        f"""
        WITH n AS (
            SELECT orgao, nivel, count(DISTINCT territorio_id) AS encontrados
            FROM resultado WHERE {_COBRE} GROUP BY ALL
        )
        SELECT e.orgao, e.nivel, coalesce(n.encontrados, 0) AS encontrados, e.esperados
        FROM esperado e LEFT JOIN n USING (orgao, nivel)
        WHERE coalesce(n.encontrados, 0) <> e.esperados
        ORDER BY ALL
        """,
    ),
    (
        "sem-definitivo",
        "aviso",
        "Órgãos sem linha na fonte definitiva, nos níveis que ela cobre (fica o provisório)",
        """
        SELECT r.orgao, r.territorio_id, t.nome, r.mensagem
        FROM resultado r JOIN territorio t USING (territorio_id)
        WHERE r.apuramento <> 'definitivo'
          AND (r.orgao, r.nivel) IN (
              SELECT orgao, nivel FROM resultado_fonte WHERE apuramento = 'definitivo'
          )
          -- a continent inside a constituency is a part of it, not a constituency
          AND NOT EXISTS (
              SELECT 1 FROM territorio p
              WHERE p.territorio_id = t.pai_id AND p.nivel = t.nivel
          )
        ORDER BY ALL
        """,
    ),
    (
        "fonte-substituida",
        "info",
        "Linhas de uma fonte substituída por outra que não as tem: ficam só em resultado_fonte",
        """
        SELECT f.fonte_id, f.orgao, f.nivel, f.territorio_id, t.nome
        FROM resultado_fonte f JOIN territorio t USING (territorio_id)
        ANTI JOIN resultado r USING (orgao, territorio_id)
        ORDER BY ALL
        """,
    ),
    (
        "so-provisorio",
        "info",
        "O ato só tem apuramento provisório: não há resultados de uma fonte definitiva",
        """
        SELECT count(*) AS fontes_provisorias FROM fonte
        WHERE apuramento = 'provisorio'
        HAVING NOT EXISTS (
            SELECT 1 FROM fonte f JOIN resultado_fonte r USING (fonte_id)
            WHERE f.apuramento = 'definitivo'
        )
        """,
    ),
    (
        "fonte-por-ler",
        "aviso",
        "Ficheiros do ato catalogados e ainda não lidos: os seus resultados não estão carregados",
        """
        SELECT f.fonte_id, f.titulo, f.ficheiro FROM fonte f
        WHERE f.entidade <> 'INE'
          AND NOT EXISTS (SELECT 1 FROM resultado_fonte r WHERE r.fonte_id = f.fonte_id)
          AND NOT EXISTS (SELECT 1 FROM candidatura c WHERE c.fonte_id = f.fonte_id)
          AND NOT EXISTS (SELECT 1 FROM cargo_publicado p WHERE p.fonte_id = f.fonte_id)
        ORDER BY ALL
        """,
    ),
    (
        "soma-mandatos",
        "aviso",
        "Total de mandatos de um território diferente da soma dos mandatos das listas",
        """
        SELECT r.fonte_id, r.orgao, r.territorio_id, r.mandatos, o.mandatos AS soma, r.mensagem,
               r.fonte_local
        FROM resultado_fonte r
        JOIN (SELECT fonte_id, orgao, territorio_id, sum(mandatos) AS mandatos,
                     count(*) AS n, count(mandatos) AS com_mandatos
              FROM resultado_opcao_fonte GROUP BY ALL) o USING (fonte_id, orgao, territorio_id)
        WHERE o.n = o.com_mandatos AND r.mandatos <> o.mandatos
        ORDER BY ALL
        """,
    ),
    (
        "votantes-inscritos",
        "aviso",
        "Mais votantes do que inscritos",
        """
        SELECT fonte_id, orgao, territorio_id, inscritos, votantes, mensagem, fonte_local
        FROM resultado_fonte WHERE votantes > inscritos ORDER BY ALL
        """,
    ),
    (
        "soma-votos",
        "aviso",
        "Brancos + nulos + votos nas listas diferente do número de votantes",
        """
        SELECT r.fonte_id, r.orgao, r.territorio_id, r.votantes,
               r.brancos + r.nulos + o.votos AS soma, r.mensagem, r.fonte_local
        FROM resultado_fonte r
        JOIN (SELECT fonte_id, orgao, territorio_id, sum(votos) AS votos
              FROM resultado_opcao_fonte GROUP BY ALL) o USING (fonte_id, orgao, territorio_id)
        WHERE r.brancos + r.nulos + o.votos <> r.votantes
        ORDER BY ALL
        """,
    ),
    (
        "soma-filhos",
        "aviso",
        "Total de um território diferente da soma dos territórios que o compõem (mesma fonte)",
        """
        WITH filhos AS (
            -- Districts and regions make up the country together; any other level
            -- must add up to its parent on its own.
            SELECT r.fonte_id, r.orgao, t.pai_id AS territorio_id,
                   CASE WHEN r.nivel IN ('distrito', 'regiao') THEN 'distrito' ELSE r.nivel
                   END AS grupo,
                   sum(r.inscritos) AS inscritos, sum(r.votantes) AS votantes,
                   sum(r.brancos) AS brancos, sum(r.nulos) AS nulos,
                   count(*) AS n, count(r.votantes) AS com_valores
            FROM resultado_fonte r JOIN territorio t USING (territorio_id)
            GROUP BY ALL
        )
        SELECT p.fonte_id, p.orgao, p.territorio_id, f.grupo AS nivel_somado,
               p.inscritos, f.inscritos AS soma_inscritos, p.votantes, f.votantes AS soma_votantes,
               p.brancos, f.brancos AS soma_brancos, p.nulos, f.nulos AS soma_nulos
        FROM resultado_fonte p JOIN filhos f USING (fonte_id, orgao, territorio_id)
        WHERE f.n = f.com_valores
          AND (p.inscritos, p.votantes, p.brancos, p.nulos)
              IS DISTINCT FROM (f.inscritos, f.votantes, f.brancos, f.nulos)
        ORDER BY ALL
        """,
    ),
    (
        "eleitos-mandatos",
        "aviso",
        "Número de eleitos nomeados diferente dos mandatos da lista (mesma fonte)",
        """
        WITH e AS (
            SELECT fonte_id, orgao, territorio_id, sigla_chave, any_value(sigla) AS sigla,
                   count(*) AS eleitos
            FROM candidatura
            WHERE eleito AND sigla_chave IS NOT NULL
              AND fonte_id IN (SELECT DISTINCT fonte_id FROM resultado_opcao_fonte)
            GROUP BY ALL
        ), n AS (
            -- The levels at which the source names people: the seats of the others are
            -- sums of these, or are divided further than the names are. A source that
            -- prints its lists without saying who was elected names no one.
            SELECT DISTINCT c.fonte_id, c.orgao, t.nivel
            FROM candidatura c JOIN territorio t USING (territorio_id)
            WHERE c.eleito IS NOT NULL
        ), m AS (
            SELECT o.fonte_id, o.orgao, o.territorio_id, o.sigla_chave, o.sigla, o.mandatos
            FROM resultado_opcao_fonte o JOIN territorio t USING (territorio_id)
            JOIN n ON n.fonte_id = o.fonte_id AND n.orgao = o.orgao AND n.nivel = t.nivel
        )
        SELECT fonte_id, orgao, territorio_id, coalesce(m.sigla, e.sigla) AS sigla,
               coalesce(m.mandatos, 0) AS mandatos, coalesce(e.eleitos, 0) AS eleitos
        FROM m FULL JOIN e USING (fonte_id, orgao, territorio_id, sigla_chave)
        WHERE coalesce(m.mandatos, 0) <> coalesce(e.eleitos, 0)
        ORDER BY ALL
        """,
    ),
    (
        "eleitos-candidatos",
        "aviso",
        "Eleitos nomeados numa lista de candidatos em número diferente dos mandatos da lista",
        """
        WITH c AS (
            SELECT fonte_id, orgao, territorio_id, sigla_chave, any_value(sigla) AS sigla,
                   count(*) FILTER (WHERE eleito) AS eleitos
            FROM candidatura
            WHERE fonte_id NOT IN (SELECT DISTINCT fonte_id FROM resultado_opcao_fonte)
            GROUP BY ALL
        ), dito AS (
            -- Territories where the source says of every name whether it was elected.
            SELECT fonte_id, orgao, territorio_id FROM candidatura
            GROUP BY ALL HAVING bool_and(eleito IS NOT NULL)
        )
        SELECT c.fonte_id, c.orgao, c.territorio_id, c.sigla, o.fonte_id AS fonte_dos_mandatos,
               o.mandatos, c.eleitos
        FROM c JOIN dito USING (fonte_id, orgao, territorio_id)
        JOIN resultado_opcao o USING (orgao, territorio_id, sigla_chave)
        WHERE o.mandatos IS NOT NULL AND o.mandatos <> c.eleitos
        ORDER BY ALL
        """,
    ),
    (
        "deputados-mandatos",
        "aviso",
        (
            "Deputados nomeados para o total nacional em número diferente dos mandatos que outra "
            "fonte dá à lista no total do país (só nos atos sem resultados para o total nacional)"
        ),
        f"""
        WITH e AS (
            SELECT fonte_id, orgao, {_LISTA.format("sigla")} AS lista, any_value(sigla) AS sigla,
                   count(*) AS eleitos
            FROM candidatura c
            WHERE eleito AND territorio_id = 'TOTAL' AND NOT EXISTS (
                SELECT 1 FROM resultado_fonte r
                WHERE r.orgao = c.orgao AND r.territorio_id = 'TOTAL')
            GROUP BY fonte_id, orgao, lista
        ), m AS (
            SELECT o.orgao, {_LISTA.format("o.sigla")} AS lista, o.sigla, o.mandatos
            FROM resultado_opcao o JOIN territorio t USING (territorio_id)
            WHERE t.nivel = 'pais' AND o.mandatos > 0 AND o.orgao IN (SELECT orgao FROM e)
        )
        SELECT orgao, coalesce(m.sigla, e.sigla) AS sigla, coalesce(m.mandatos, 0) AS mandatos,
               coalesce(e.eleitos, 0) AS eleitos
        FROM m FULL JOIN e USING (orgao, lista)
        -- A source that publishes no seats has nothing to compare.
        WHERE EXISTS (SELECT 1 FROM m) AND coalesce(m.mandatos, 0) <> coalesce(e.eleitos, 0)
        ORDER BY ALL
        """,
    ),
    (
        "candidatos-sem-lista",
        "aviso",
        "Listas com candidatos nomeados e sem resultados no mesmo território",
        """
        SELECT c.fonte_id, c.orgao, c.territorio_id, c.sigla, count(*) AS nomes
        FROM candidatura c
        -- A source of results that names only those elected is checked by its seats; one
        -- that prints whole lists says of each name whether it is effective.
        WHERE (c.fonte_id NOT IN (SELECT DISTINCT fonte_id FROM resultado_opcao_fonte)
               OR c.efetivo IS NOT NULL)
          AND NOT EXISTS (
              SELECT 1 FROM resultado_opcao_fonte o
              WHERE o.orgao = c.orgao AND o.territorio_id = c.territorio_id
                AND o.sigla_chave = c.sigla_chave)
          -- The deputies elected by the whole vote, when only that of the country is known:
          -- `deputados-mandatos` compares the two.
          AND (c.territorio_id <> 'TOTAL' OR EXISTS (
              SELECT 1 FROM resultado_fonte r
              WHERE r.orgao = c.orgao AND r.territorio_id = c.territorio_id))
        GROUP BY ALL ORDER BY ALL
        """,
    ),
    (
        "listas-sem-candidatos",
        "info",
        "Listas com resultados e sem candidatos nomeados, nos territórios com listas de candidatos",
        """
        WITH t AS (
            -- A source that names only those elected prints no list of candidates.
            SELECT fonte_id, orgao, territorio_id FROM candidatura
            WHERE fonte_id NOT IN (SELECT DISTINCT fonte_id FROM resultado_opcao_fonte)
            GROUP BY ALL HAVING bool_or(efetivo IS NOT NULL)
        )
        SELECT t.fonte_id, o.orgao, o.territorio_id, o.sigla, o.votos
        FROM t JOIN resultado_opcao o USING (orgao, territorio_id)
        WHERE NOT EXISTS (
            SELECT 1 FROM candidatura c
            WHERE c.fonte_id = t.fonte_id AND c.orgao = o.orgao
              AND c.territorio_id = o.territorio_id AND c.sigla_chave = o.sigla_chave)
        ORDER BY ALL
        """,
    ),
    (
        "eleitos-sem-lista",
        "info",
        "Eleitos em plenário de cidadãos eleitores (sem lista)",
        """
        SELECT fonte_id, orgao, territorio_id, count(*) AS eleitos
        FROM candidatura WHERE sigla_chave IS NULL GROUP BY ALL ORDER BY ALL
        """,
    ),
    (
        "cargo-derivado",
        "erro",
        (
            "Cargos derivados que não partem do primeiro eleito da lista mais votada da mesma "
            "fonte, de outro órgão, ou repetidos"
        ),
        """
        SELECT d.fonte_id, d.orgao, d.territorio_id, d.candidatura_id, 'sem primeiro eleito' AS falha
        FROM cargo_derivado d LEFT JOIN candidatura c USING (candidatura_id)
        WHERE c.candidatura_id IS NULL OR c.eleito IS NOT TRUE OR c.ordem <> 1
           OR c.fonte_id <> d.fonte_id OR c.orgao <> d.orgao OR c.territorio_id <> d.territorio_id
           OR c.sigla_chave IS DISTINCT FROM d.sigla_chave
        UNION ALL
        SELECT d.fonte_id, d.orgao, d.territorio_id, d.candidatura_id, 'não é a lista mais votada'
        FROM cargo_derivado d
        WHERE NOT EXISTS (
                  SELECT 1 FROM resultado_opcao_fonte o
                  WHERE o.fonte_id = d.fonte_id AND o.orgao = d.orgao
                    AND o.territorio_id = d.territorio_id
                    AND o.sigla_chave = d.sigla_chave AND o.votos = d.votos AND o.votos > 0)
           OR EXISTS (
                  SELECT 1 FROM resultado_opcao_fonte o
                  WHERE o.fonte_id = d.fonte_id AND o.orgao = d.orgao
                    AND o.territorio_id = d.territorio_id
                    AND o.sigla_chave IS DISTINCT FROM d.sigla_chave
                    AND (o.votos IS NULL OR o.votos >= d.votos))
        UNION ALL
        SELECT d.fonte_id, d.orgao, d.territorio_id, d.candidatura_id, 'cargo de outro órgão'
        FROM cargo_derivado d
        WHERE (d.orgao, d.cargo) NOT IN (('CM', 'presidente-da-camara'), ('AF', 'presidente-da-junta'))
        UNION ALL
        SELECT any_value(fonte_id), orgao, territorio_id, NULL, 'repetido'
        FROM cargo_derivado GROUP BY orgao, territorio_id HAVING count(*) > 1
        ORDER BY ALL
        """,
    ),
    (
        "presidente-por-derivar",
        "info",
        (
            "Territórios em que uma fonte dá os eleitos das listas e não se deriva o presidente "
            "(0 listas: a fonte não dá os votos; 1: não nomeia o primeiro eleito da lista mais "
            "votada, ou deixa uma lista sem votos; 2 ou mais: empate). Numa fonte com nomes "
            "retirados a pedido, os territórios com uma lista são só contados, sem os nomear"
        ),
        """
        WITH lugares AS (
            SELECT DISTINCT fonte_id, orgao, territorio_id FROM candidatura
            WHERE eleito AND orgao IN ('CM', 'AF') AND sigla_chave IS NOT NULL
              AND fonte_id IN (SELECT DISTINCT fonte_id FROM resultado_opcao_fonte)
        ), v AS (
            SELECT o.fonte_id, o.orgao, o.territorio_id, o.sigla,
                   rank() OVER (
                       PARTITION BY o.fonte_id, o.orgao, o.territorio_id ORDER BY o.votos DESC
                   ) AS lugar
            FROM resultado_opcao_fonte o JOIN lugares USING (fonte_id, orgao, territorio_id)
            WHERE o.votos IS NOT NULL
        )
        , casos AS (
            SELECT l.fonte_id, l.orgao, l.territorio_id,
                   string_agg(v.sigla, ' = ' ORDER BY v.sigla) AS mais_votadas,
                   count(v.sigla) AS listas
            FROM lugares l LEFT JOIN v
                 ON v.fonte_id = l.fonte_id AND v.orgao = l.orgao
                AND v.territorio_id = l.territorio_id AND v.lugar = 1
            WHERE NOT EXISTS (
                SELECT 1 FROM cargo_derivado d
                WHERE d.fonte_id = l.fonte_id AND d.orgao = l.orgao
                  AND d.territorio_id = l.territorio_id)
            GROUP BY ALL
        ), marcados AS (
            -- a place and a list would point at who asked to be left out
            SELECT *, listas = 1 AND fonte_id IN (
                       SELECT fonte_id FROM fonte_nota WHERE marcador = 'supressao') AS reservado
            FROM casos
        )
        SELECT fonte_id, orgao, territorio_id, mais_votadas, listas, 1 AS territorios
        FROM marcados WHERE NOT reservado
        UNION ALL
        SELECT fonte_id, orgao, NULL, NULL, 1, count(*)
        FROM marcados WHERE reservado GROUP BY fonte_id, orgao
        ORDER BY ALL
        """,
    ),
    (
        "presidente-derivado-outra-fonte",
        "aviso",
        (
            "Presidente derivado diferente do primeiro nome eleito que outra fonte do ato dá no "
            "mesmo território (lista escrita de outra forma, ou nome com menos de duas palavras "
            "de quatro ou mais letras em comum)"
        ),
        """
        SELECT d.orgao, d.territorio_id, d.fonte_id, d.sigla AS lista_derivada,
               s.fonte_id AS outra_fonte, s.sigla AS lista_da_outra_fonte,
               CASE WHEN s.sigla_chave IS DISTINCT FROM d.sigla_chave THEN 'lista' ELSE 'nome' END
                   AS diferenca
        FROM cargo_derivado d
        JOIN candidatura c USING (candidatura_id)
        JOIN candidatura s
             ON s.orgao = d.orgao AND s.territorio_id = d.territorio_id
            AND s.fonte_id <> d.fonte_id AND s.eleito AND s.efetivo AND s.ordem = 1
        WHERE s.sigla_chave IS DISTINCT FROM d.sigla_chave
           OR len(list_intersect(
                  list_filter(string_split(strip_accents(lower(c.nome)), ' '), lambda x: length(x) > 3),
                  list_filter(string_split(strip_accents(lower(s.nome)), ' '), lambda x: length(x) > 3)
              )) < 2
        ORDER BY ALL
        """,
    ),
    (
        "nome-apresentado",
        "erro",
        "Nomes apresentados que diferem do publicado em mais do que maiúsculas e minúsculas",
        """
        SELECT 'candidatura' AS tabela, candidatura_id AS linha FROM candidatura
        WHERE lower(nome) IS DISTINCT FROM lower(nome_apresentado)
        UNION ALL
        SELECT 'cargo_publicado', concat_ws(' ', fonte_id, orgao, territorio_id)
        FROM cargo_publicado WHERE lower(nome) IS DISTINCT FROM lower(nome_apresentado)
        ORDER BY ALL
        """,
    ),
    (
        "cargo-publicado",
        "erro",
        "Cargos publicados de outro órgão, ou de um território que não o elege",
        """
        SELECT p.fonte_id, p.orgao, p.territorio_id, p.cargo
        FROM cargo_publicado p LEFT JOIN territorio t USING (territorio_id)
        WHERE (p.orgao, p.cargo, coalesce(t.nivel, '')) NOT IN (
            ('CM', 'presidente-da-camara', 'concelho'),
            ('PR', 'presidente-da-republica', 'total'))
        ORDER BY ALL
        """,
    ),
    (
        "presidente-por-publicar",
        "info",
        (
            "Concelhos sem presidente na relação que a fonte publica. Numa fonte com nomes "
            "retirados a pedido são só contados, sem os nomear"
        ),
        """
        WITH f AS (
            SELECT fonte_id, fonte_id IN (
                       SELECT fonte_id FROM fonte_nota WHERE marcador = 'supressao') AS reservado
            FROM (SELECT DISTINCT fonte_id FROM cargo_publicado WHERE orgao = 'CM')
        ), falta AS (
            SELECT f.fonte_id, f.reservado, t.territorio_id, t.nome
            FROM f CROSS JOIN territorio t
            WHERE t.nivel = 'concelho' AND NOT EXISTS (
                SELECT 1 FROM cargo_publicado p
                WHERE p.fonte_id = f.fonte_id AND p.territorio_id = t.territorio_id)
        )
        SELECT fonte_id, territorio_id, nome, 1 AS concelhos FROM falta WHERE NOT reservado
        UNION ALL
        SELECT fonte_id, NULL, NULL, count(*) FROM falta WHERE reservado GROUP BY fonte_id
        ORDER BY ALL
        """,
    ),
    (
        "presidente-publicado-repetido",
        "aviso",
        "Concelhos a que a mesma fonte dá um presidente com o mesmo nome, sem o mostrar",
        """
        SELECT fonte_id, count(*) AS concelhos,
               string_agg(territorio_id, ' ' ORDER BY territorio_id) AS territorios
        FROM cargo_publicado
        GROUP BY fonte_id, nome HAVING count(*) > 1
        ORDER BY ALL
        """,
    ),
    (
        "presidente-publicado-lista",
        "aviso",
        (
            "Presidente publicado por uma lista que não é a mais votada para a câmara municipal, "
            "pela sigla que cada fonte escreve («Independente» vale por qualquer grupo de cidadãos)"
        ),
        f"""
        WITH v AS (
            SELECT territorio_id, sigla, fonte_id,
                   rank() OVER (PARTITION BY territorio_id ORDER BY votos DESC) AS lugar
            FROM resultado_opcao WHERE orgao = 'CM' AND votos IS NOT NULL
        )
        SELECT p.territorio_id, t.nome, p.sigla AS lista_publicada,
               string_agg(v.sigla, ' = ' ORDER BY v.sigla) AS mais_votada,
               any_value(v.fonte_id) AS fonte_dos_votos
        FROM cargo_publicado p
        JOIN territorio t USING (territorio_id)
        JOIN v ON v.territorio_id = p.territorio_id AND v.lugar = 1
        GROUP BY p.fonte_id, p.territorio_id, t.nome, p.sigla
        HAVING NOT bool_or({_LISTA.format("v.sigla")} = {_LISTA.format("p.sigla")}
                           OR (p.sigla = 'Independente' AND regexp_full_match(v.sigla, '[IVXL]+')))
        ORDER BY ALL
        """,
    ),
    (
        "presidente-publicado-derivado",
        "aviso",
        (
            "Presidente publicado diferente do que o projeto deriva do mapa oficial (nome com "
            "menos de duas palavras de quatro ou mais letras em comum)"
        ),
        """
        SELECT p.territorio_id, t.nome, p.sigla AS lista_publicada, d.sigla AS lista_derivada
        FROM cargo_publicado p
        JOIN cargo_derivado d USING (orgao, territorio_id)
        JOIN candidatura c USING (candidatura_id)
        JOIN territorio t USING (territorio_id)
        WHERE len(list_intersect(
                  list_filter(string_split(strip_accents(lower(p.nome)), ' '), lambda x: length(x) > 3),
                  list_filter(string_split(strip_accents(lower(c.nome)), ' '), lambda x: length(x) > 3)
              )) < 2
        ORDER BY ALL
        """,
    ),
    (
        "provisorio-definitivo",
        "info",
        "Participação diferente entre o apuramento provisório e o definitivo",
        """
        SELECT d.orgao, d.territorio_id,
               p.inscritos AS inscritos_prov, d.inscritos AS inscritos_def,
               p.votantes AS votantes_prov, d.votantes AS votantes_def,
               p.brancos AS brancos_prov, d.brancos AS brancos_def,
               p.nulos AS nulos_prov, d.nulos AS nulos_def
        FROM resultado_fonte d JOIN resultado_fonte p USING (orgao, territorio_id)
        WHERE d.apuramento = 'definitivo' AND p.apuramento = 'provisorio'
          AND (d.inscritos, d.votantes, d.brancos, d.nulos)
              IS DISTINCT FROM (p.inscritos, p.votantes, p.brancos, p.nulos)
        ORDER BY ALL
        """,
    ),
    (
        "provisorio-definitivo-listas",
        "info",
        "Votos ou mandatos de uma lista diferentes entre o provisório e o definitivo",
        """
        WITH pares AS (
            SELECT d.orgao, d.territorio_id, d.fonte_id AS fonte_def, p.fonte_id AS fonte_prov
            FROM resultado_fonte d JOIN resultado_fonte p USING (orgao, territorio_id)
            WHERE d.apuramento = 'definitivo' AND p.apuramento = 'provisorio'
        ), d AS (
            SELECT o.* FROM resultado_opcao_fonte o
            JOIN pares x ON (o.orgao, o.territorio_id, o.fonte_id) = (x.orgao, x.territorio_id, x.fonte_def)
        ), p AS (
            SELECT o.* FROM resultado_opcao_fonte o
            JOIN pares x ON (o.orgao, o.territorio_id, o.fonte_id) = (x.orgao, x.territorio_id, x.fonte_prov)
        )
        SELECT orgao, territorio_id,
               -- the option of a presidential election is a name, which no report repeats
               CASE WHEN orgao = 'PR' THEN '(candidato)' ELSE coalesce(d.sigla, p.sigla) END
                   AS sigla,
               p.votos AS votos_prov, d.votos AS votos_def,
               p.mandatos AS mandatos_prov, d.mandatos AS mandatos_def
        FROM d FULL JOIN p USING (orgao, territorio_id, sigla_chave)
        WHERE d.votos IS DISTINCT FROM p.votos OR d.mandatos IS DISTINCT FROM p.mandatos
        ORDER BY ALL
        """,
    ),
    (
        "territorio-por-nome",
        "info",
        "Linhas ligadas ao território pelo nome: o código impresso não existe ou é de outro",
        """
        SELECT a.fonte_id, a.orgao, a.codigo_fonte, a.nome_fonte, a.territorio_id, t.nome
        FROM territorio_alias a JOIN territorio t USING (territorio_id)
        WHERE a.metodo = 'nome' ORDER BY ALL
        """,
    ),
    (
        "territorio-nome-diferente",
        "info",
        "Linhas com nome diferente do nome de referência (código aceite)",
        """
        SELECT a.fonte_id, a.orgao, a.territorio_id, a.nome_fonte, t.nome
        FROM territorio_alias a JOIN territorio t USING (territorio_id)
        WHERE NOT a.nome_confere AND a.metodo NOT IN ('so-nome', 'correcao') ORDER BY ALL
        """,
    ),
    (
        "territorio-so-nome",
        "info",
        (
            "Cabeçalhos de uma fonte que só dá nomes, ligados por um nome que não é o da lista: "
            "a parte que a lista põe entre parênteses, ou uma correção manual"
        ),
        """
        SELECT a.fonte_id, a.orgao, a.metodo, a.nome_fonte, a.territorio_id, t.nome
        FROM territorio_alias a JOIN territorio t USING (territorio_id)
        WHERE NOT a.nome_confere AND a.metodo IN ('so-nome', 'correcao') ORDER BY ALL
        """,
    ),
    (
        "territorio-fora-da-referencia",
        "aviso",
        "Territórios que a fonte dá e a lista de referência não tem nessa data",
        f"""
        SELECT a.fonte_id, a.orgao, a.codigo_fonte, a.nome_fonte, a.territorio_id, a.metodo,
               t.sistema, t.pai_id
        FROM territorio_alias a JOIN territorio t USING (territorio_id)
        WHERE a.metodo IN ('fonte', 'outra-data') AND t.nivel NOT IN ({_DA_FONTE})
        ORDER BY ALL
        """,
    ),
    (
        "territorio-da-fonte",
        "info",
        "Territórios que só a fonte define: estrangeiro e círculos que não são um território",
        f"""
        SELECT a.fonte_id, t.nivel, count(DISTINCT a.territorio_id) AS territorios
        FROM territorio_alias a JOIN territorio t USING (territorio_id)
        WHERE t.nivel IN ({_DA_FONTE}) GROUP BY ALL ORDER BY ALL
        """,
    ),
    (
        "soma-total",
        "aviso",
        "Total global diferente da soma do território nacional com o estrangeiro (mesma fonte)",
        """
        WITH partes AS (
            SELECT fonte_id, orgao, sum(inscritos) AS inscritos, sum(votantes) AS votantes,
                   sum(brancos) AS brancos, sum(nulos) AS nulos, count(*) AS n
            FROM resultado_fonte WHERE nivel IN ('pais', 'estrangeiro') GROUP BY ALL
        )
        SELECT t.fonte_id, t.orgao, t.inscritos, p.inscritos AS soma_inscritos,
               t.votantes, p.votantes AS soma_votantes, t.brancos, p.brancos AS soma_brancos,
               t.nulos, p.nulos AS soma_nulos
        FROM resultado_fonte t JOIN partes p USING (fonte_id, orgao)
        WHERE t.nivel = 'total' AND p.n = 2
          AND (t.inscritos, t.votantes, t.brancos, t.nulos)
              IS DISTINCT FROM (p.inscritos, p.votantes, p.brancos, p.nulos)
        ORDER BY ALL
        """,
    ),
    (
        "soma-circulos",
        "aviso",
        "Total de uma fonte diferente da soma dos seus círculos eleitorais",
        f"""
        WITH partes AS (
            SELECT fonte_id, orgao, sum(inscritos) AS inscritos, sum(votantes) AS votantes,
                   sum(brancos) AS brancos, sum(nulos) AS nulos,
                   count(*) FILTER (WHERE nivel = 'continente') AS fora,
                   count(*) FILTER (WHERE nivel <> 'continente') AS dentro
            FROM resultado_fonte WHERE {_ELEGE} GROUP BY ALL
        )
        SELECT t.fonte_id, t.orgao, t.inscritos, p.inscritos AS soma_inscritos,
               t.votantes, p.votantes AS soma_votantes, t.brancos, p.brancos AS soma_brancos,
               t.nulos, p.nulos AS soma_nulos
        FROM resultado_fonte t JOIN partes p USING (fonte_id, orgao)
        WHERE t.nivel = 'total' AND p.fora > 0 AND p.dentro > 0
          AND (t.inscritos, t.votantes, t.brancos, t.nulos)
              IS DISTINCT FROM (p.inscritos, p.votantes, p.brancos, p.nulos)
        ORDER BY ALL
        """,
    ),
    (
        "soma-circulos-listas",
        "aviso",
        "Votos ou mandatos de uma lista no total diferentes da soma dos círculos eleitorais",
        f"""
        WITH partes AS (
            SELECT o.fonte_id, o.orgao, o.sigla_chave, sum(o.votos) AS votos,
                   sum(o.mandatos) AS mandatos,
                   count(*) FILTER (WHERE r.nivel = 'continente') AS fora,
                   count(*) FILTER (WHERE r.nivel <> 'continente') AS dentro
            FROM resultado_opcao_fonte o
            JOIN resultado_fonte r USING (fonte_id, orgao, territorio_id)
            WHERE {_ELEGE.replace("nivel", "r.nivel").replace("orgao =", "r.orgao =")}
            GROUP BY ALL
        ),
        -- a source that has only the constituencies abroad cannot be added up to its total
        fontes AS (
            SELECT fonte_id, orgao FROM partes GROUP BY ALL
            HAVING sum(fora) > 0 AND sum(dentro) > 0
        )
        SELECT t.fonte_id, t.orgao, o.sigla, o.votos, p.votos AS soma_votos,
               o.mandatos, p.mandatos AS soma_mandatos
        FROM resultado_fonte t
        JOIN fontes USING (fonte_id, orgao)
        JOIN resultado_opcao_fonte o USING (fonte_id, orgao, territorio_id)
        LEFT JOIN partes p USING (fonte_id, orgao, sigla_chave)
        WHERE t.nivel = 'total'
          -- A list that stood nowhere may still have a line of zeros in the total.
          AND (o.votos IS DISTINCT FROM coalesce(p.votos, 0)
               OR (o.mandatos IS NOT NULL AND o.mandatos <> coalesce(p.mandatos, 0)))
        ORDER BY ALL
        """,
    ),
    (
        "territorio-codigo-antigo",
        "info",
        "Territórios das ilhas com o código dos distritos de 1970, traduzido pela lista do INE",
        """
        SELECT a.fonte_id, count(*) AS linhas, count(DISTINCT a.territorio_id) AS territorios,
               min(a.codigo_fonte) AS primeiro, max(a.codigo_fonte) AS ultimo
        FROM territorio_alias a WHERE a.metodo = 'codigo-1970' GROUP BY ALL ORDER BY ALL
        """,
    ),
    (
        "siglas-equivalentes",
        "info",
        "Listas que a fonte separa e cujas siglas só diferem na grafia",
        """
        SELECT fonte_id, orgao, territorio_id, list(sigla ORDER BY sigla) AS siglas,
               list(votos ORDER BY sigla) AS votos
        FROM resultado_opcao_fonte GROUP BY fonte_id, orgao, territorio_id, sigla_chave
        HAVING count(*) > 1 ORDER BY ALL
        """,
    ),
    (
        "lista-sem-sigla",
        "info",
        "Votos que a fonte atribui a uma lista sem lhe dar nome",
        """
        SELECT fonte_id, orgao, territorio_id, votos, mandatos, fonte_local
        FROM resultado_opcao_fonte WHERE sigla = '' ORDER BY ALL
        """,
    ),
)


def abrir(ato_id: str, data: Path) -> duckdb.DuckDBPyConnection:
    """Return an in-memory connection with one view per processed table of the act."""
    directory = data / "processed" / ato_id
    connection = duckdb.connect()
    for name in SCHEMAS:
        path = directory / f"{name}.parquet"
        if not path.is_file():
            raise ValidationError(f"{path}: missing; run `eleicoes-pt build {ato_id}` first")
        connection.register(name, pq.read_table(path))
    return connection


def _elege_do_ato(ato: Ato) -> str:
    """Return the SQL condition "an organ of the act, at a level where the act allots seats"."""
    parts = []
    for orgao in ato.orgaos:
        levels = ", ".join(f"'{nivel}'" for nivel in ato.elege_em(orgao))
        parts.append(f"(r.orgao = '{orgao}' AND r.nivel IN ({levels or 'NULL'}))")
    return f"({' OR '.join(parts)})"


def _dhondt(connection: duckdb.DuckDBPyConnection, ato: Ato) -> list[Verificacao]:
    """Compare the published seats with d'Hondt, source by source."""
    every = connection.execute(
        f"""
        SELECT r.fonte_id, r.orgao, r.territorio_id, r.mandatos, r.mensagem,
               list(o.sigla ORDER BY o.sigla_chave), list(o.votos ORDER BY o.sigla_chave),
               list(o.mandatos ORDER BY o.sigla_chave)
        FROM resultado_fonte r
        JOIN resultado_opcao_fonte o USING (fonte_id, orgao, territorio_id)
        WHERE {_elege_do_ato(ato)}
        GROUP BY ALL ORDER BY ALL
        """
    ).fetchall()
    # A total over several constituencies has seats, and no single allotment to compare.
    several = [(*row[:4], row[4]) for row in every if row[2] in ato.varios_circulos]
    rows = [row for row in every if row[2] not in ato.varios_circulos]
    plain: list[tuple[object, ...]] = []
    noted: list[tuple[object, ...]] = []
    ties: list[tuple[object, ...]] = []
    for fonte_id, orgao, territorio_id, mandatos, mensagem, siglas, votos, publicados in rows:
        if any(v is None for v in votos) or any(m is None for m in publicados):
            continue  # the source gives no seats per list at this level
        # Seats to allocate: the total the source prints, else the sum over its lists.
        mandatos = sum(publicados) if mandatos is None else mandatos
        if mandatos == 0:
            continue
        try:
            computed = dhondt(dict(zip(siglas, votos, strict=True)), mandatos)
        except EmpateError as error:
            ties.append((fonte_id, orgao, territorio_id, str(error)))
            continue
        differences = "; ".join(
            f"{sigla}: {publicado} publicados, {computed[sigla]} pelo método"
            for sigla, publicado in zip(siglas, publicados, strict=True)
            if publicado != computed[sigla]
        )
        if differences:
            target = noted if mensagem else plain
            target.append((fonte_id, orgao, territorio_id, differences, mensagem))
    columns = ("fonte_id", "orgao", "territorio_id", "diferenca", "mensagem")
    return [
        Verificacao(
            "dhondt",
            "aviso",
            "Mandatos publicados diferentes do método de Hondt, sem nota na fonte",
            columns,
            plain,
        ),
        Verificacao(
            "dhondt-com-nota",
            "info",
            "Mandatos publicados diferentes do método de Hondt, em linhas que a fonte anota",
            columns,
            noted,
        ),
        Verificacao(
            "dhondt-empate",
            "info",
            "Empate entre listas com os mesmos votos: o método não decide o último mandato",
            ("fonte_id", "orgao", "territorio_id", "empate"),
            ties,
        ),
        Verificacao(
            "dhondt-varios-circulos",
            "info",
            "Totais que a fonte dá para vários círculos eleitorais: o método aplica-se a cada "
            "círculo, não ao total",
            ("fonte_id", "orgao", "territorio_id", "mandatos", "mensagem"),
            several,
        ),
    ]


def _dados_pessoais(connection: duckdb.DuckDBPyConnection) -> Verificacao:
    extra: list[str] = []
    for table, allowed in (
        ("candidatura", CAMPOS_CANDIDATURA),
        ("cargo_publicado", CAMPOS_CARGO),
    ):
        columns = {row[0] for row in connection.execute(f"DESCRIBE {table}").fetchall()}
        extra += sorted(columns - allowed)
    return Verificacao(
        "dados-pessoais",
        "erro",
        "Colunas com dados pessoais fora das permitidas pelos ADR 0006 e 0027",
        ("coluna",),
        [(column,) for column in extra],
    )


def validate(ato_id: str, data: Path) -> list[Verificacao]:
    """Run every check on the processed tables of one act."""
    ato = ATOS.get(ato_id)
    if ato is None:
        raise ValidationError(f"unknown act {ato_id!r}")
    connection = abrir(ato_id, data)
    try:
        results: list[Verificacao] = []
        expected = [
            {"orgao": orgao, "nivel": nivel, "esperados": ato.esperado(nivel)}
            for orgao in ato.orgaos
            for nivel in ORGAOS[orgao].cobre
        ]
        connection.register("esperado", pa.Table.from_pylist(expected))
        for check_id, gravidade, descricao, sql in SQL:
            cursor = connection.execute(sql)
            columns = tuple(column[0] for column in cursor.description or ())
            results.append(Verificacao(check_id, gravidade, descricao, columns, cursor.fetchall()))
        results.extend(_dhondt(connection, ato))
        results.append(_dados_pessoais(connection))
        return results
    finally:
        connection.close()


def passou(results: Sequence[Verificacao]) -> bool:
    """Return whether no check of severity ``erro`` found anything."""
    return not any(r.linhas for r in results if r.gravidade == "erro")


# ------------------------------------------------------------------- report


def _celula(value: object) -> str:
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


def _tabela(colunas: Sequence[str], linhas: Sequence[Sequence[object]]) -> list[str]:
    return [
        "| " + " | ".join(colunas) + " |",
        "|" + "---|" * len(colunas),
        *("| " + " | ".join(_celula(v) for v in linha) + " |" for linha in linhas),
    ]


def _sem_nomes(texto: str, candidatos: Iterable[tuple[str | None]]) -> str:
    """Return a remark without the names of the candidates, which no report repeats."""
    for (nome,) in candidatos:
        if nome:
            texto = texto.replace(nome, "(candidato)")
    return texto


def relatorio(ato: Ato, data: Path, results: Sequence[Verificacao], exemplos: int = 15) -> str:
    """Return the quality report of one act, in Markdown."""
    connection = abrir(ato.ato_id, data)
    try:
        fontes = connection.execute(
            "SELECT fonte_id, entidade, titulo, apuramento, consultado, atualizado, url "
            "FROM fonte ORDER BY fonte_id"
        ).fetchall()
        notas = connection.execute(
            "SELECT fonte_id, marcador, texto FROM fonte_nota ORDER BY ALL"
        ).fetchall()
        # A remark of the map of a presidential election may name the candidates.
        candidatos = connection.execute(
            "SELECT DISTINCT unnest([sigla, denominacao]) AS nome FROM resultado_opcao_fonte "
            "WHERE orgao = 'PR' ORDER BY length(nome) DESC, nome"
        ).fetchall()
        notas = [(fonte, mark, _sem_nomes(text, candidatos)) for fonte, mark, text in notas]
        contagens = [
            (name, connection.execute(f"SELECT count(*) FROM {name}").fetchall()[0][0])
            for name in SCHEMAS
        ]
        cobertura = connection.execute(
            f"""
            SELECT r.orgao, r.nivel, r.apuramento, count(*) AS territorios,
                   sum(r.inscritos) AS inscritos, sum(r.votantes) AS votantes,
                   sum(o.mandatos) AS mandatos
            FROM resultado r
            LEFT JOIN (SELECT orgao, territorio_id, sum(mandatos) AS mandatos
                       FROM resultado_opcao GROUP BY ALL) o USING (orgao, territorio_id)
            WHERE {_COBRE.replace("orgao =", "r.orgao =").replace("nivel IN", "r.nivel IN")}
               OR {_elege_do_ato(ato)}
            GROUP BY ALL ORDER BY ALL
            """
        ).fetchall()
    finally:
        connection.close()
    erros = sum(len(r.linhas) for r in results if r.gravidade == "erro")
    avisos = sum(len(r.linhas) for r in results if r.gravidade == "aviso")
    lines = [
        f"# Qualidade dos dados — {ato.designacao}",
        "",
        f"Ato `{ato.ato_id}`. Relatório gerado por `eleicoes-pt validate {ato.ato_id}` sobre as",
        "tabelas processadas; não é editado à mão.",
        "",
        (
            f"**Resultado: {'aprovado' if erros == 0 else 'reprovado'}** — {erros} erros, "
            f"{avisos} avisos."
        ),
        "",
        "- **Erro**: falha do pipeline (chaves, proveniência, território, cobertura). Reprova o ato.",
        "- **Aviso**: a fonte não cumpre uma regra ou contradiz-se. Os valores são publicados tal",
        "  como a fonte os dá e cada caso fica listado; nada é corrigido.",
        "- **Info**: factos úteis para quem usa os dados.",
        "",
        "## Fontes",
        "",
        *_tabela(
            ("fonte", "entidade", "título", "apuramento", "consultado", "atualizado", "endereço"),
            fontes,
        ),
        "",
        "## Cobertura",
        "",
        (
            "Linhas escolhidas por órgão, nos níveis contados e naquele a que o órgão é eleito, e "
            "fonte de onde vêm."
        ),
        "",
        *_tabela(
            (
                "órgão",
                "nível",
                "apuramento",
                "territórios",
                "inscritos",
                "votantes",
                "mandatos das listas",
            ),
            cobertura,
        ),
        "",
        "Linhas por tabela: " + ", ".join(f"`{name}` {count}" for name, count in contagens) + ".",
        "",
        "## Verificações",
        "",
        *_tabela(
            ("verificação", "gravidade", "casos", "regra"),
            [(f"`{r.id}`", r.gravidade, len(r.linhas), r.descricao) for r in results],
        ),
        "",
    ]
    for result in results:
        if not result.linhas:
            continue
        shown = result.linhas[:exemplos]
        lines += [f"### `{result.id}` — {result.descricao}", ""]
        if len(result.linhas) > len(shown):
            lines += [f"{len(result.linhas)} casos; os primeiros {len(shown)}:", ""]
        lines += [*_tabela(result.colunas, shown), ""]
    if notas:
        lines += [
            "## Notas das fontes",
            "",
            "Notas que a própria fonte publica e notas do projeto sobre o que a fonte dá.",
            "",
            *_tabela(("fonte", "marcador", "texto"), notas),
            "",
        ]
    return "\n".join(lines)


_TITULO = "# Qualidade dos dados — "
_RESULTADO = re.compile(r"\*\*Resultado: (\w+)\*\* — (\d+) erros, (\d+) avisos")


def indice(directory: Path) -> str:
    """Return the index of the quality reports found in ``directory``, in Markdown."""
    lines = [
        "# Qualidade dos dados",
        "",
        "Um relatório por ato carregado, gerado por `eleicoes-pt validate <ato> --report` sobre as",
        "tabelas processadas. Nem os relatórios nem este índice são editados à mão: para os",
        "atualizar corre-se `just validate <ato>`.",
        "",
        "| Ato | Resultado | Erros | Avisos | Relatório |",
        "|---|---|---|---|---|",
    ]
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        found = _RESULTADO.search(text)
        if not text.startswith(_TITULO) or found is None:
            continue
        title = text.splitlines()[0].removeprefix(_TITULO)
        lines.append(
            f"| {title} | {found.group(1)} | {found.group(2)} | {found.group(3)} "
            f"| [{path.stem}]({path.name}) |"
        )
    lines += [
        "",
        "Como ler:",
        "",
        "- **Erro** é uma falha do pipeline e reprova o ato: chaves repetidas, linhas sem",
        "  proveniência, território desconhecido, cobertura incompleta, colunas pessoais não",
        "  permitidas.",
        "- **Aviso** é uma incoerência da própria fonte, ou um território que a fonte dá e a lista",
        "  de referência não tem. Os valores são publicados tal como a fonte os dá e cada caso fica",
        "  listado; nada é corrigido.",
        "- **Info** são factos úteis: diferenças entre o apuramento provisório e o definitivo,",
        "  linhas ligadas ao território pelo nome, exceções anotadas pela fonte.",
        "",
        "As regras estão nos ADR [0007](../adr/0007-territorio-e-validacao.md) e",
        "[0008](../adr/0008-territorio-ao-longo-do-tempo.md). Os relatórios não contêm nomes de",
        "pessoas.",
        "",
    ]
    return "\n".join(lines)
