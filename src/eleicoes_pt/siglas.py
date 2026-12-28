"""What each published sigla stands for: a party, a coalition or a citizens' group (ADR 0033).

The sigla of a list is kept as each source prints it (ADR 0007), so one party
has several ("B.E.", "BE") and one sigla may name several lists ("MI" is a
different group in each concelho). This module derives, in tables of its own
and never in the rows of a source, the identity behind each sigla:

* a party is the entry of the register (``partidos.yaml``) that lists the
  spelling, compared exactly, case included;
* a coalition is the set of its parties, whatever their order and the
  separator; one known by a name of its own has its parties in the register;
* a group of citizens is identified only within one act and one concelho. It
  is never tied to another act or place by its sigla.

What the source says a list is prevails over the register: "MAS" is a party,
and in one concelho a group. What neither explains stays without a type.
"""

from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from functools import cache
from importlib import resources
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from eleicoes_pt.atos import ATOS
from eleicoes_pt.cne_mapa_al import chave_sigla, normalizar

PASTA = "_partidos"
PARTIDO, COLIGACAO, GRUPO = "partido", "coligacao", "grupo"
LEGENDA = "legenda"  # the source gives it a denomination: it is one or the other
FONTE, REGISTO, ROTULO = "fonte", "registo", "rotulo"  # what the type rests on
LOCAIS = "AL"
# Acts whose options are candidates or answers, not lists.
SEM_LISTAS = frozenset({"PR", "REF"})

_STR = pa.string()
SCHEMAS: dict[str, pa.Schema] = {
    "partido": pa.schema(
        [
            ("partido_id", _STR),
            ("nome", _STR),
            ("registo", pa.date32()),
            ("sucede_a", _STR),
            ("fonte", _STR),
        ]
    ),
    "coligacao_partido": pa.schema([("identidade_id", _STR), ("partido_id", _STR)]),
    "lista_identidade": pa.schema(
        [
            ("ato_id", _STR),
            ("concelho_id", _STR),
            ("sigla", _STR),
            ("tipo", _STR),
            ("base", _STR),
            ("identidade_id", _STR),
            ("sigla_normalizada", _STR),
        ]
    ),
}

_SEPARADOR = re.compile(r"\s*[.+/,-]\s*|\s+")


class SiglasError(RuntimeError):
    """The register is not well formed, or an act has a sigla it does not explain."""


@dataclass(frozen=True, slots=True)
class Partido:
    """One party of the register; ``sigla`` is also its identifier."""

    sigla: str
    nome: str | None
    registo: date | None  # when it was registered, where the source of the entry says it
    sucede_a: str | None
    fonte: str
    formas: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Coligacao:
    """A coalition with a name of its own; ``partidos`` is empty where no source gives them."""

    sigla: str
    partidos: tuple[str, ...]
    desde: date
    ate: date
    formas: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Identidade:
    """What a sigla stands for. Without ``id``, the type is known but not which list it is."""

    tipo: str
    id: str | None
    sigla: str | None
    partidos: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Publicada:
    """One sigla as an act has it in one concelho, or above any (``concelho_id`` None)."""

    ato_id: str
    concelho_id: str | None
    sigla: str
    tipos: frozenset[str | None]  # what the sources say it is; None where one says nothing
    denominacoes: frozenset[str]


class Registo:
    """The register of parties and named coalitions, ready to look spellings up."""

    def __init__(
        self, partidos: Sequence[Partido], coligacoes: Sequence[Coligacao], rotulos: Iterable[str]
    ) -> None:
        self.partidos = {partido.sigla: partido for partido in partidos}
        self.coligacoes = tuple(coligacoes)
        self.rotulos = frozenset(rotulos)
        self.ordem = {partido.sigla: index for index, partido in enumerate(partidos)}
        self._formas: dict[str, Partido] = {}
        if len(self.partidos) != len(partidos):
            raise SiglasError("the register has a party twice")
        for partido in partidos:
            for forma in partido.formas:
                if forma in self._formas:
                    raise SiglasError(f"the register gives {forma!r} to two parties")
                self._formas[forma] = partido
        unknown = {p.sucede_a for p in partidos if p.sucede_a} | {
            sigla for coligacao in coligacoes for sigla in coligacao.partidos
        }
        if unknown - set(self.partidos):
            raise SiglasError(f"the register names {sorted(unknown - set(self.partidos))}, unknown")
        self._por_tamanho = sorted(self._formas, key=lambda forma: (-len(forma), forma))

    def _em_vigor(self, partido: Partido, dia: date) -> bool:
        return partido.registo is None or partido.registo <= dia

    def _partes(self, texto: str) -> list[Partido] | None:
        """Split a sigla into the parties it names, or None if anything is left over."""
        for forma in self._por_tamanho:
            if not texto.startswith(forma):
                continue
            resto = texto[len(forma) :]
            if resto in ("", "."):  # some coalitions are printed with a final dot
                return [self._formas[forma]]
            match = _SEPARADOR.match(resto)
            if match is None:
                continue
            seguintes = self._partes(resto[match.end() :])
            if seguintes is not None:
                return [self._formas[forma], *seguintes]
        return None

    def _coligacao(self, partidos: Iterable[str], dia: date) -> Identidade:
        """Return the coalition of a set of parties, in the order of the register.

        It takes the name of its own that the same parties had on that date.
        """
        ordered = tuple(sorted(set(partidos), key=self.ordem.__getitem__))
        nome = next(
            (
                c.sigla
                for c in self.coligacoes
                if set(c.partidos) == set(ordered) and c.desde <= dia <= c.ate
            ),
            None,
        )
        junto = "+".join(ordered)
        return Identidade(
            COLIGACAO, f"{COLIGACAO}:{junto}", nome or " + ".join(ordered), partidos=ordered
        )

    def identificar(self, sigla: str, dia: date) -> Identidade | None:
        """Return the party or the coalition a sigla names on a date, or None."""
        texto = " ".join(sigla.split())
        for coligacao in self.coligacoes:
            if texto in coligacao.formas and coligacao.desde <= dia <= coligacao.ate:
                if coligacao.partidos:
                    return self._coligacao(coligacao.partidos, dia)
                nome = f"{COLIGACAO}:{coligacao.sigla}-{coligacao.desde.year}"
                return Identidade(COLIGACAO, nome, coligacao.sigla)
        partes = self._partes(texto)
        if partes is None or not all(self._em_vigor(partido, dia) for partido in partes):
            return None
        if len(partes) == 1:
            partido = partes[0]
            return Identidade(
                PARTIDO, f"{PARTIDO}:{partido.sigla}", partido.sigla, (partido.sigla,)
            )
        # Initials with dots may happen to be the siglas of parties ("L.A.").
        if all(len(partido.sigla) == 1 for partido in partes):
            return None
        return self._coligacao((partido.sigla for partido in partes), dia)


def _dia(value: object, where: str) -> date | None:
    if value is None or type(value) is date:
        return value
    raise SiglasError(f"{where}: expected a date such as 1975-02-01")


def _texto(entry: Mapping[str, object], campo: str, where: str) -> str:
    value = entry.get(campo)
    if not isinstance(value, str) or not value:
        raise SiglasError(f"{where}: needs {campo}")
    return value


def _lista(entry: Mapping[str, object], campo: str, where: str) -> tuple[str, ...]:
    value = entry.get(campo, [])
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise SiglasError(f"{where}: {campo} must be a list of texts")
    return tuple(value)


def _entradas(
    loaded: Mapping[str, object], campo: str, aceites: set[str]
) -> list[tuple[str, Mapping[str, object]]]:
    entries = loaded.get(campo)
    if not isinstance(entries, list):
        raise SiglasError(f"partidos.yaml: expected the list {campo}")
    found: list[tuple[str, Mapping[str, object]]] = []
    for index, entry in enumerate(entries):
        where = f"partidos.yaml: {campo}[{index}]"
        if not isinstance(entry, dict) or set(entry) - aceites:
            raise SiglasError(f"{where}: expected only {sorted(aceites)}")
        found.append((where, entry))
    return found


def ler_registo(texto: str) -> Registo:
    """Return the register written in a YAML text; anything unexpected is an error."""
    try:
        loaded = yaml.safe_load(texto)
    except yaml.YAMLError as error:
        raise SiglasError("partidos.yaml: not valid YAML") from error
    if not isinstance(loaded, dict) or set(loaded) != {
        "fontes",
        "partidos",
        "coligacoes",
        "rotulos",
    }:
        raise SiglasError("partidos.yaml: expected fontes, partidos, coligacoes and rotulos")
    fontes = loaded["fontes"]
    if not isinstance(fontes, dict):
        raise SiglasError("partidos.yaml: expected fontes by name")
    partidos: list[Partido] = []
    coligacoes: list[Coligacao] = []
    for where, entry in _entradas(
        loaded, "partidos", {"sigla", "nome", "registo", "sucede_a", "fonte", "formas"}
    ):
        sigla, fonte = _texto(entry, "sigla", where), _texto(entry, "fonte", where)
        if fonte not in fontes:
            raise SiglasError(f"{where}: {fonte!r} is not one of the fontes")
        partidos.append(
            Partido(
                sigla=sigla,
                nome=_texto(entry, "nome", where) if entry.get("nome") is not None else None,
                registo=_dia(entry.get("registo"), where),
                sucede_a=_texto(entry, "sucede_a", where) if "sucede_a" in entry else None,
                fonte=fonte,
                formas=(sigla, *_lista(entry, "formas", where)),
            )
        )
    for where, entry in _entradas(
        loaded, "coligacoes", {"sigla", "partidos", "desde", "ate", "fonte", "formas", "nota"}
    ):
        sigla = _texto(entry, "sigla", where)
        if _texto(entry, "fonte", where) not in fontes:
            raise SiglasError(f"{where}: its fonte is not one of the fontes")
        desde = _dia(entry.get("desde"), where)
        if desde is None:
            raise SiglasError(f"{where}: needs desde")
        coligacoes.append(
            Coligacao(
                sigla=sigla,
                partidos=_lista(entry, "partidos", where),
                desde=desde,
                ate=_dia(entry.get("ate"), where) or date.max,
                formas=(sigla, *_lista(entry, "formas", where)),
            )
        )
    return Registo(partidos, coligacoes, _lista(loaded, "rotulos", "partidos.yaml"))


@cache
def registo() -> Registo:
    """Return the register that ships with the package."""
    return ler_registo(
        resources.files("eleicoes_pt").joinpath("partidos.yaml").read_text(encoding="utf-8")
    )


# --- The lists of the acts --------------------------------------------------------------


def _do_grupo(row: Publicada, *, rotulo: bool) -> Identidade:
    """Return the identity of a group: its act, its concelho and its key, or none.

    Above the concelho the row of a source adds groups up. Where the sources
    give one sigla of a concelho several names, they may be several groups. A
    label numbers the groups, and each source counts them its own way.
    """
    alone = len({normalizar(name) for name in row.denominacoes}) <= 1
    if row.concelho_id is None or not alone or rotulo:
        return Identidade(GRUPO, None, None)
    key = f"{GRUPO}:{row.ato_id}:{row.concelho_id}:{chave_sigla(row.sigla) or row.sigla}"
    return Identidade(GRUPO, key, row.sigla)


def _com_tipo(row: Publicada, reg: Registo) -> Publicada:
    """Return the row with the type that a denomination in the maps of 2005 and 2009 tells.

    Those maps name coalitions and citizens' groups alone. A sigla that is not made
    of the parties of a coalition is then a group.
    """
    if LEGENDA not in row.tipos:
        return row
    known = reg.identificar(row.sigla, ATOS[row.ato_id].data)
    tipo = COLIGACAO if known is not None and known.tipo == COLIGACAO else GRUPO
    return replace(row, tipos=(row.tipos - {LEGENDA}) | {tipo})


def _conhecida(row: Publicada, known: Identidade) -> tuple[Identidade, str]:
    return known, FONTE if known.tipo in row.tipos else REGISTO


def classificar(row: Publicada, reg: Registo) -> tuple[Identidade | None, str | None]:
    """Return what a sigla stands for in an act and what that rests on.

    In a concelho the type the source gives prevails. In the whole act a sigla
    the register knows is that party or coalition, with the concelhos where it
    is a group as exceptions of their own.
    """
    known = reg.identificar(row.sigla, ATOS[row.ato_id].data)
    # Groups alone have it in the act: it is not the party of another time that shares it.
    so_grupos = row.tipos == {GRUPO}
    if GRUPO in row.tipos and (row.concelho_id is not None or known is None or so_grupos):
        if row.concelho_id is not None and len(row.tipos) > 1:
            return None, None  # a group for one organ, another thing for the next
        return _do_grupo(row, rotulo=row.sigla in reg.rotulos), FONTE
    if known is not None:
        return _conhecida(row, known)
    if COLIGACAO in row.tipos:
        return Identidade(COLIGACAO, None, None), FONTE
    if ATOS[row.ato_id].tipo == LOCAIS and row.sigla in reg.rotulos:
        return Identidade(GRUPO, None, None), ROTULO
    return None, None


# A sigla in one concelho, where the lists of the local acts stand, and in the
# whole act. The type and the names come with it: a spelling the source of the
# type does not use takes them from the one that differs in case or spaces.
_CONSULTA = """
    SELECT o.sigla, o.sigla_chave, o.tipo_lista,
           CASE WHEN o.orgao NOT IN ('CM', 'AM', 'AF') THEN NULL
                WHEN t.nivel = 'concelho' THEN t.territorio_id
                WHEN t.nivel = 'freguesia' THEN t.pai_id END AS concelho_id,
           list(DISTINCT o.denominacao) FILTER (o.denominacao IS NOT NULL) AS nomes,
           o.fonte_id LIKE '%/cne-mapa' AS do_mapa,
           regexp_matches(o.fonte_id, '/cne-mapa-(eleitos|retificacao)$') AS com_legenda
    FROM read_parquet($opcoes) o JOIN read_parquet($territorios) t USING (territorio_id)
    WHERE o.sigla <> ''
    GROUP BY ALL
"""


def ler_ato(processed: Path, ato_id: str) -> list[Publicada]:
    """Return the siglas of a built act, per concelho in a local act and for the whole act."""
    folder = processed / ato_id
    opcoes, territorios = folder / "resultado_opcao_fonte.parquet", folder / "territorio.parquet"
    if "tipo_lista" not in pq.read_schema(opcoes).names:
        raise SiglasError(f"{ato_id}: built before the type of a list was kept; build it again")
    with duckdb.connect() as connection:
        rows = connection.execute(
            _CONSULTA, {"opcoes": str(opcoes), "territorios": str(territorios)}
        ).fetchall()
    siglas: set[tuple[str | None, str]] = set()
    chaves: dict[str, str] = {}
    tipos: dict[tuple[str | None, str], set[str | None]] = defaultdict(set)
    nomes: dict[tuple[str | None, str], set[str]] = defaultdict(set)
    for sigla, chave, tipo, concelho, names, do_mapa, com_legenda in rows:
        chaves[sigla] = chave
        for place in {None, concelho}:
            siglas.add((place, sigla))
            nomes[place, chave].update(names or ())
            if do_mapa:  # the one source with types: a list it leaves without one is named in it
                tipos[place, chave].add(tipo)
            elif com_legenda and names:
                tipos[place, chave].add(LEGENDA)
    return [
        Publicada(
            ato_id,
            place,
            sigla,
            frozenset(tipos[place, chaves[sigla]]),
            frozenset(nomes[place, chaves[sigla]]),
        )
        for place, sigla in sorted(siglas, key=lambda key: (key[0] or "", key[1]))
    ]


Linha = dict[str, object]


def derivar(publicadas: Sequence[Publicada], reg: Registo) -> dict[str, list[Linha]]:
    """Return the rows of the three tables.

    ``lista_identidade`` has a row per act and sigla, and one per concelho where
    it is a citizens' group there or stands for something else than in the act.
    """
    listas: list[Linha] = []
    partes: dict[str, tuple[str, ...]] = {}
    do_ato: dict[tuple[str, str], tuple[Identidade | None, str | None]] = {}
    typed = [_com_tipo(row, reg) for row in publicadas]
    for row in sorted(typed, key=lambda row: row.concelho_id is not None):
        found = classificar(row, reg)
        if row.concelho_id is None:
            do_ato[row.ato_id, row.sigla] = found
        elif found[0] == do_ato[row.ato_id, row.sigla][0] and GRUPO not in row.tipos:
            continue
        identidade, base = found
        if identidade is None and ATOS[row.ato_id].tipo != LOCAIS:
            raise SiglasError(f"{row.ato_id}: {row.sigla!r} is not in the register")
        if identidade is not None and identidade.tipo == COLIGACAO and identidade.id:
            partes[identidade.id] = identidade.partidos
        listas.append(
            {
                "ato_id": row.ato_id,
                "concelho_id": row.concelho_id,
                "sigla": row.sigla,
                "tipo": identidade.tipo if identidade else None,
                "base": base,
                "identidade_id": identidade.id if identidade else None,
                "sigla_normalizada": identidade.sigla if identidade else None,
            }
        )
    listas.sort(key=lambda x: (x["ato_id"], x["sigla"], x["concelho_id"] or ""))
    return {
        "partido": [
            {
                "partido_id": f"{PARTIDO}:{p.sigla}",
                "nome": p.nome,
                "registo": p.registo,
                "sucede_a": f"{PARTIDO}:{p.sucede_a}" if p.sucede_a else None,
                "fonte": p.fonte,
            }
            for p in reg.partidos.values()
        ],
        "coligacao_partido": [
            {"identidade_id": key, "partido_id": f"{PARTIDO}:{sigla}"}
            for key in sorted(partes)
            for sigla in partes[key]
        ],
        "lista_identidade": listas,
    }


def construir(data: Path) -> dict[str, list[Linha]]:
    """Build the tables from every built act and write them; return their rows."""
    processed = data / "processed"
    atos = [
        ato_id
        for ato_id, ato in sorted(ATOS.items())
        if ato.tipo not in SEM_LISTAS and (processed / ato_id / "ato.parquet").is_file()
    ]
    if not atos:
        raise SiglasError("no act with lists is built")
    tables = derivar([row for ato_id in atos for row in ler_ato(processed, ato_id)], registo())
    out = processed / PASTA
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        partial = out / f"{name}.parquet.part"
        pq.write_table(
            pa.Table.from_pylist(rows, schema=SCHEMAS[name]), partial, compression="zstd"
        )
        os.replace(partial, out / f"{name}.parquet")
    return tables


# --- Report -------------------------------------------------------------------------------


def _tabela(cabecalho: Sequence[str], linhas: Iterable[Sequence[object]]) -> list[str]:
    return [
        f"| {' | '.join(cabecalho)} |",
        f"|{'---|' * len(cabecalho)}",
        *(f"| {' | '.join(str(cell) for cell in linha)} |" for linha in linhas),
    ]


def relatorio(tables: Mapping[str, Sequence[Linha]]) -> str:
    """Return the quality report of the tables, in Markdown.

    The siglas of citizens' groups are counted and not printed: some are the
    name of a person.
    """
    listas = tables["lista_identidade"]
    do_ato = [row for row in listas if row["concelho_id"] is None]
    no_concelho = [row for row in listas if row["concelho_id"] is not None]
    por_ato = Counter((str(row["ato_id"]), row["tipo"]) for row in do_ato)
    grafias: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in do_ato:
        if row["identidade_id"]:
            grafias[str(row["tipo"]), str(row["identidade_id"])].add(str(row["sigla"]))
    com_varias = [
        (tipo, key.partition(":")[2], ", ".join(f"`{s}`" for s in sorted(siglas)))
        for (tipo, key), siglas in sorted(grafias.items())
        if len(siglas) > 1
    ]
    por_ler = sorted(
        {
            (str(row["ato_id"]), str(row["sigla"]))
            for row in do_ato
            if row["tipo"] == COLIGACAO and not row["identidade_id"]
        }
    )
    grupos = [row for row in no_concelho if row["tipo"] == GRUPO]
    sem_id = [str(row["sigla"]) for row in grupos if not row["identidade_id"]]
    rotulados = sum(1 for sigla in sem_id if sigla in registo().rotulos)
    por_classificar = sum(1 for row in no_concelho if row["tipo"] is None)
    lines = [
        "# Siglas normalizadas",
        "",
        "Gerado por `uv run just siglas`. Não editar à mão.",
        "",
        "A sigla publicada fica como está em cada fonte; estas tabelas dizem a que corresponde",
        "([ADR 0033](../adr/0033-siglas-normalizadas.md)).",
        "",
        "## Siglas distintas por ato e tipo",
        "",
        *_tabela(
            ("Ato", "Partido", "Coligação", "Grupo de cidadãos", "Por classificar"),
            [
                (ato, *(por_ato[ato, tipo] for tipo in (PARTIDO, COLIGACAO, GRUPO, None)))
                for ato in sorted({key[0] for key in por_ato})
            ],
        ),
        "",
        "## Grupos de cidadãos",
        "",
        "Um grupo só tem identidade dentro de um ato e de um concelho.",
        "",
        f"- Com identidade: {len(grupos) - len(sem_id)}.",
        "- Sem identidade, porque a mesma sigla tem mais do que uma denominação no concelho: "
        + f"{len(sem_id) - rotulados}.",
        "- Sem identidade, porque a sigla é um numeral ou outro rótulo, que cada fonte atribui à sua "
        + f"maneira: {rotulados}.",
        "- Por classificar num concelho, embora a sigla seja de um grupo noutro (a fonte do tipo "
        + f"não a tem ali, ou dá-a a um grupo e a outra lista): {por_classificar}.",
        "",
        "## Coligações cujos partidos a sigla não deixa ler",
        "",
        *([f"- {ato}: `{sigla}`" for ato, sigla in por_ler] or ["Nenhuma."]),
        "",
        "## Partidos e coligações com mais do que uma grafia",
        "",
        *_tabela(("Tipo", "Identidade", "Siglas publicadas"), com_varias),
    ]
    return "\n".join(lines) + "\n"
