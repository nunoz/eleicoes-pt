"""Reader of the lists of candidates on the results sites of the SGMAI.

The sites serve the lists as JSON, in two layouts. The older one, used for
every act but the local elections of 2025, answers one request per territory
(or one for the whole act) in pages: each page names territories, each
territory its lists, each list its effective and its alternate names in
order. The newer one nests districts, concelhos and lists, and gives each
name a position, a type and a state.

What the reader takes from them:

* the names as printed, with runs of blanks collapsed, and their order;
* who was elected, where the site says so. Sites from 2021 on answer a second
  request with the names elected: where such files are given, every name of a
  territory is elected or not, provided the site names as many as the seats
  it gives the lists there (in the answer with the lists or, where that one
  has no seats at all, in the answer with the elected); otherwise the
  territory is left unsaid and a note says why. Without such files, the only thing a site says is which list has
  the president of the organ: where that list gives a single name, that
  person is elected, and nothing is said about anyone else. A seat count is
  never turned into names;
* that a whole list withdrew, where the site says so in the place of its only
  name: that text is a note of the source, and the list has no names;
* the date of the act, from the settings file of the site where it has one. A
  site may give a date a few days off that of the act (that of 2024 for the
  European Parliament gives the Friday before): up to a week is accepted and
  recorded in a note; anything else is another act.

Photographs, links and the seats of each list are not read: the seats are
in the results of the same body, read from its workbooks.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from eleicoes_pt.model import Candidato, Parsed, ParseError

LISTA, ELEITOS, CONFIGURACAO = "lista", "eleitos", "configuracao"
EFETIVO, SUPLENTE = "efetivo", "suplente"
NOTA_SEM_DATA = (
    "Os ficheiros de candidatos deste sítio não trazem a data do ato; a correspondência com o "
    "ato assenta no endereço do sítio."
)
NOTA_SEM_ELEITOS = (
    "O sítio não publica os nomes dos eleitos: só o número de mandatos de cada lista. "
    "Nenhum candidato é dado como eleito ou não eleito."
)
NOTA_PRESIDENTES = (
    "O sítio publica só o cabeça de lista de cada candidatura à câmara municipal e indica a "
    "lista que ficou com a presidência. Só esse candidato é dado como eleito; dos restantes "
    "nada é dito."
)

TOLERANCIA = timedelta(days=7)
_DESISTENCIA = re.compile(r"desist[êe]ncia\b", re.IGNORECASE)
_CHAVE = re.compile(r"^(GLOBAL|FOREIGN|LOCAL)-(\d{6})$")
_TIPOS = {"EFETIVO": EFETIVO, "SUPLENTE": SUPLENTE}
_ESTADOS = {"PRESIDENT": True, "NA": None}
Json = dict[str, object]


@dataclass(frozen=True, slots=True)
class Ficheiro:
    """One file of the source: where it is kept, what it holds and its bytes.

    Files of the same part that share ``pedido`` are the pages of one request.
    """

    origem: str
    parte: str
    pedido: str
    conteudo: bytes


@dataclass(frozen=True, slots=True)
class _Lista:
    """One list in one territory, as one page prints it."""

    codigo: str
    nivel: str
    territorio: str
    pai: str | None
    sigla: str
    nomes: dict[str, list[str]]  # type -> names, in order
    presidentes: int
    mandatos: int
    where: str
    desistencia: str | None = None  # what the site prints in the place of the names


def _objeto(value: object, where: str) -> Json:
    if not isinstance(value, dict):
        raise ParseError(f"{where}: expected an object, found {type(value).__name__}")
    return value


def _lista_de(value: object, where: str) -> list[object]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ParseError(f"{where}: expected a list, found {type(value).__name__}")
    return value


def _texto(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        # The kind of value, never the value: a name may be inside it.
        found = "an empty text" if isinstance(value, str) else type(value).__name__
        raise ParseError(f"{where}: expected a text, found {found}")
    return " ".join(value.split())


def _numero(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        found = value if isinstance(value, int) else type(value).__name__
        raise ParseError(f"{where}: {found} is not a count")
    return value


def _ler(ficheiro: Ficheiro) -> Json:
    try:
        loaded = json.loads(ficheiro.conteudo.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ParseError(f"{ficheiro.origem}: not a JSON document: {error}") from error
    except (ValueError, RecursionError) as error:
        # A number too long to read, or brackets nested too deep.
        raise ParseError(f"{ficheiro.origem}: not a JSON document this reader takes") from error
    return _objeto(loaded, ficheiro.origem)


def nivel_da_chave(chave: object, where: str) -> tuple[str, str]:
    """Return the level and the code a territory key of the sites stands for."""
    match = _CHAVE.match(chave) if isinstance(chave, str) else None
    if match is None:
        raise ParseError(f"{where}: {chave!r} is not a territory key")
    kind, code = match.groups()
    head, tail = code[:2], code[2:]
    if kind == "GLOBAL":
        nivel = "total"
    elif kind == "FOREIGN":
        nivel = "continente"
    elif tail == "0000" and head in ("30", "40"):
        nivel = "regiao"
    elif tail == "0000" and "01" <= head <= "18":
        nivel = "distrito"
    elif tail == "0000" and "41" <= head <= "49":
        nivel = "ilha"
    elif tail == "0000" and head == "51":
        nivel = "circulo"
    elif tail.endswith("00") and tail != "0000":
        nivel = "concelho"
    else:
        raise ParseError(f"{where}: no level is known for the key {chave!r}")
    return nivel, code


def _paginas(seen: dict[str, list[tuple[int, int, str]]]) -> None:
    """Check that every request came whole: pages one to the last, each once."""
    for key, pages in seen.items():
        totals = {total for _, total, _ in pages}
        numbers = sorted(page for page, _, _ in pages)
        # The count of pages comes from the file: compare it, never build a range from it.
        whole = numbers == list(range(1, len(numbers) + 1))
        if not whole or totals != {len(numbers)}:
            where = pages[0][2]
            raise ParseError(
                f"{where}: the request {key!r} has the pages {numbers} of {sorted(totals)}; "
                "expected each page once"
            )


def _nomes(value: object, where: str) -> list[str]:
    return [_texto(name, f"{where}[{i}]") for i, name in enumerate(_lista_de(value, where))]


def _sem_desistencia(nomes: dict[str, list[str]], where: str) -> str | None:
    """Take the notice that a list withdrew out of its names, and return it."""
    if not any(_DESISTENCIA.match(name) for names in nomes.values() for name in names):
        return None
    if len(nomes[EFETIVO]) != 1 or nomes[SUPLENTE]:
        raise ParseError(f"{where}: a notice of withdrawal among the names of a list")
    return nomes[EFETIVO].pop()


def _pagina_antiga(doc: Json, origem: str) -> tuple[int, int, list[_Lista]]:
    """Read one page of the older layout."""
    page = _numero(doc.get("page"), f"{origem}#page")
    total = _numero(doc.get("numberOfPages"), f"{origem}#numberOfPages")
    found: list[_Lista] = []
    for entry in _lista_de(doc.get("electionCandidates"), f"{origem}#electionCandidates"):
        territory = _objeto(entry, origem)
        key = territory.get("territoryKey")
        nivel, codigo = nivel_da_chave(key, origem)
        name = _texto(territory.get("territoryName"), f"{origem}#{key}")
        parent = territory.get("parentTerritoryName")
        for item in _lista_de(territory.get("candidates"), f"{origem}#{key}"):
            lista = _objeto(item, f"{origem}#{key}")
            sigla = _texto(lista.get("party"), f"{origem}#{key}")
            where = f"{origem}#{key}/{sigla}"
            nomes = {
                EFETIVO: _nomes(lista.get("effectiveCandidates"), where),
                SUPLENTE: _nomes(lista.get("alternateCandidates"), where),
            }
            desistencia = _sem_desistencia(nomes, where)
            found.append(
                _Lista(
                    codigo,
                    nivel,
                    name,
                    None if parent is None else _texto(parent, where),
                    sigla,
                    nomes,
                    _numero(lista.get("presidents"), where),
                    _numero(lista.get("mandates"), where),
                    where,
                    desistencia,
                )
            )
    return page, total, found


def _antigas(ficheiros: Sequence[Ficheiro], parte: str) -> dict[tuple[str, str], _Lista]:
    """Read every page of one kind in the older layout, keyed by territory and list."""
    seen: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    found: dict[tuple[str, str], _Lista] = {}
    for ficheiro in ficheiros:
        if ficheiro.parte != parte:
            continue
        page, total, listas = _pagina_antiga(_ler(ficheiro), ficheiro.origem)
        if page or total or listas:  # a request without names answers with page 0 of 0
            seen[ficheiro.pedido].append((page, total, ficheiro.origem))
        for lista in listas:
            if found.setdefault((lista.codigo, lista.sigla), lista) is not lista:
                raise ParseError(f"{lista.where}: the list comes twice")
    _paginas(seen)
    return found


def _por_dizer(lista: _Lista) -> dict[str, list[bool | None]]:
    """Return marks that say nothing about any name of the list."""
    return {tipo: [None] * len(names) for tipo, names in lista.nomes.items()}


def _eleitos_de(lista: _Lista, eleita: _Lista | None) -> dict[str, list[bool | None]]:
    """Say, name by name, who of a list the site names as elected."""
    marks: dict[str, list[bool | None]] = {
        tipo: [False] * len(names) for tipo, names in lista.nomes.items()
    }
    if eleita is None:
        return marks
    for tipo, elected in eleita.nomes.items():
        names = lista.nomes[tipo]
        if names[: len(elected)] == elected:
            marks[tipo][: len(elected)] = [True] * len(elected)
            continue
        for position, name in enumerate(elected, start=1):
            if names.count(name) != 1 or elected.count(name) != 1:
                # The position, never the name: errors end up in logs.
                raise ParseError(
                    f"{eleita.where}: cannot tell which {tipo} name of the list "
                    f"the elected name {position} is"
                )
            marks[tipo][names.index(name)] = True
    return marks


def _linhas(
    lista: _Lista, marks: dict[str, list[bool | None]], ato_id: str, orgao: str
) -> list[Candidato]:
    return [
        Candidato(
            ato_id,
            orgao,
            lista.codigo,
            lista.nivel,
            lista.territorio,
            lista.pai,
            lista.sigla,
            tipo,
            ordem,
            name,
            marks[tipo][ordem - 1],
            f"{lista.where}/{tipo[0].upper()}{ordem}",
        )
        for tipo, names in lista.nomes.items()
        for ordem, name in enumerate(names, start=1)
    ]


def _com_eleitos(
    listas: dict[tuple[str, str], _Lista],
    eleitas: dict[tuple[str, str], _Lista],
    ato_id: str,
    orgao: str,
) -> Parsed:
    """Mark those elected in the territories where the site names every one of them."""
    parsed = Parsed()
    unknown = sorted(set(eleitas) - set(listas))
    if unknown:
        raise ParseError(f"{eleitas[unknown[0]].where}: elected on a list that has no names")
    seats: Counter[str] = Counter()
    named: Counter[str] = Counter()
    own: Counter[str] = Counter()
    for (codigo, _), lista in listas.items():
        seats[codigo] += lista.mandatos
    for (codigo, _), eleita in eleitas.items():
        named[codigo] += sum(len(names) for names in eleita.nomes.values())
        own[codigo] += eleita.mandatos
    for key, lista in listas.items():
        codigo = lista.codigo
        expected = seats[codigo] or own[codigo]
        marks = _eleitos_de(lista, eleitas.get(key))
        if not named[codigo] or named[codigo] != expected:
            marks = _por_dizer(lista)
            parsed.notas[f"nota eleitos {codigo}"] = (
                f"Em {lista.territorio} o sítio dá {expected} mandatos às listas e nomeia "
                f"{named[codigo]} eleitos; nenhum candidato deste círculo é dado como eleito "
                "ou não eleito."
            )
        parsed.candidatos.extend(_linhas(lista, marks, ato_id, orgao))
    return parsed


def _sem_eleitos(listas: dict[tuple[str, str], _Lista], ato_id: str, orgao: str) -> Parsed:
    """Mark only the single name of a list that has the president of the organ."""
    parsed = Parsed()
    presidents = False
    for lista in listas.values():
        marks = _por_dizer(lista)
        if lista.presidentes:
            if len(lista.nomes[EFETIVO]) != 1 or lista.nomes[SUPLENTE]:
                raise ParseError(f"{lista.where}: cannot tell which name is the president")
            marks[EFETIVO] = [True]
            presidents = True
        parsed.candidatos.extend(_linhas(lista, marks, ato_id, orgao))
    parsed.notas["nota eleitos"] = NOTA_PRESIDENTES if presidents else NOTA_SEM_ELEITOS
    return parsed


def _pagina_nova(doc: Json, origem: str, ato_id: str, orgao: str) -> tuple[int, int, Parsed]:
    """Read one page of the newer layout: districts, concelhos, lists, names."""
    data = _objeto(doc.get("data"), f"{origem}#data")
    page = _numero(data.get("page"), f"{origem}#page")
    total = _numero(data.get("numberOfPages"), f"{origem}#numberOfPages")
    parsed = Parsed()
    for outer in _lista_de(data.get("territories"), f"{origem}#territories"):
        district = _objeto(outer, origem)
        parent = _texto(district.get("description"), f"{origem}#territories")
        for inner in _lista_de(district.get("territories"), f"{origem}#{parent}"):
            concelho = _objeto(inner, f"{origem}#{parent}")
            name = _texto(concelho.get("description"), f"{origem}#{parent}")
            codigo = str(_numero(concelho.get("id"), f"{origem}#{parent}/{name}"))
            for entry in _lista_de(concelho.get("votingOptions"), f"{origem}#{codigo}"):
                option = _objeto(entry, f"{origem}#{codigo}")
                described = _objeto(option.get("votingOption"), f"{origem}#{codigo}")
                sigla = _texto(described.get("name"), f"{origem}#{codigo}")
                where = f"{origem}#{codigo}/{sigla}"
                for item in _lista_de(option.get("candidates"), where):
                    person = _objeto(item, where)
                    tipo = _TIPOS.get(str(person.get("type")).upper())
                    state = str(person.get("state")).upper()
                    if tipo is None or state not in _ESTADOS:
                        raise ParseError(f"{where}: a name has an unexpected type or state")
                    ordem = _numero(person.get("position"), where)
                    if ordem < 1:
                        raise ParseError(f"{where}: {ordem} is not a position")
                    parsed.candidatos.append(
                        Candidato(
                            ato_id,
                            orgao,
                            codigo,
                            "concelho",
                            name,
                            parent,
                            sigla,
                            tipo,
                            ordem,
                            _texto(person.get("name"), where),
                            _ESTADOS[state],
                            f"{where}/{tipo[0].upper()}{ordem}",
                        )
                    )
    return page, total, parsed


def _novas(ficheiros: Sequence[Ficheiro], ato_id: str, orgao: str) -> Parsed:
    parsed = Parsed()
    seen: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    for ficheiro in ficheiros:
        page, total, found = _pagina_nova(_ler(ficheiro), ficheiro.origem, ato_id, orgao)
        seen[ficheiro.pedido].append((page, total, ficheiro.origem))
        parsed.extend(found)
    _paginas(seen)
    parsed.notas["nota eleitos"] = NOTA_PRESIDENTES
    return parsed


def conferir_data(ficheiros: Sequence[Ficheiro], data_ato: date) -> str | None:
    """Check the date in the settings of the site; return a note where one is due."""
    settings = [f for f in ficheiros if f.parte == CONFIGURACAO]
    if not settings:
        return NOTA_SEM_DATA
    if len(settings) > 1:
        raise ParseError(f"{settings[1].origem}: a second settings file")
    where = f"{settings[0].origem}#configurations"
    found = _objeto(_ler(settings[0]).get("configurations"), where).get("electionDate")
    try:
        stated = date.fromisoformat(found) if isinstance(found, str) else None
    except ValueError:
        stated = None
    if stated is None or abs((stated - data_ato).days) > TOLERANCIA.days:
        raise ParseError(f"{where}: the site is of {found!r}, not of {data_ato.isoformat()}")
    if stated != data_ato:
        return (
            f"A configuração do sítio dá a data {stated.isoformat()}; o ato é de "
            f"{data_ato.isoformat()}."
        )
    return None


def _sem_repetidos(candidatos: Sequence[Candidato]) -> None:
    keys = Counter((c.codigo, c.sigla, c.tipo, c.ordem) for c in candidatos)
    repeated = [key for key, n in keys.items() if n > 1]
    if repeated:
        raise ParseError(f"positions that come twice: {repeated[:5]}")


def parse(ficheiros: Sequence[Ficheiro], *, ato_id: str, data_ato: date, orgao: str) -> Parsed:
    """Return the names on the lists of one act, from every file of its site."""
    unknown = [f.origem for f in ficheiros if f.parte not in (LISTA, ELEITOS, CONFIGURACAO)]
    if unknown:
        raise ParseError(f"{unknown[0]}: not a known part of the source")
    lists = [f for f in ficheiros if f.parte == LISTA]
    if not lists:
        raise ParseError(f"{ato_id}: no file with the lists")
    nota_data = conferir_data(ficheiros, data_ato)
    if "data" in _ler(lists[0]):
        if any(f.parte == ELEITOS for f in ficheiros):
            raise ParseError(f"{lists[0].origem}: this layout has no separate list of elected")
        parsed = _novas(lists, ato_id, orgao)
    else:
        listas = _antigas(ficheiros, LISTA)
        if any(f.parte == ELEITOS for f in ficheiros):
            parsed = _com_eleitos(listas, _antigas(ficheiros, ELEITOS), ato_id, orgao)
        else:
            parsed = _sem_eleitos(listas, ato_id, orgao)
        parsed.notas.update(
            {
                f"nota lista {lista.sigla} {lista.codigo}": lista.desistencia
                for lista in listas.values()
                if lista.desistencia is not None
            }
        )
    if not parsed.candidatos:
        raise ParseError(f"{ato_id}: the lists have no names")
    _sem_repetidos(parsed.candidatos)
    if nota_data is not None:
        parsed.notas["nota data"] = nota_data
    return parsed
