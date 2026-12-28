"""Reader of the tables of results in the official map of local elections of 2005.

The map prints one small table for each organ of each territory, three of them side
by side: its name between two runs of ``x``, the seats of the organ, those on the
rolls, the voters, the blank and the null votes, and for each list its sigla, votes,
percentage of the voters and seats. A freguesia whose citizens meet in a plenary has
only the number on its rolls.

Every line of a page is taken apart into what the tables print, and each piece goes to
the table it starts under. Where a long line of one table pushes the next to the right,
the piece goes to the only table whose voters give the percentage printed with it. The
percentages check the reading and are not kept.

The map fills each sigla up to eight characters with ``X``. The groups of citizens are
listed as Roman numerals, so ``IXXXXXXX`` may be I or IX: the elected of the same organ
say which, and where the list elected nobody both are kept as the sigla.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from eleicoes_pt.cne_mapa_al_quadros import linhas
from eleicoes_pt.model import Parsed, ParseError, Resultado, ResultadoOpcao, forma
from eleicoes_pt.sgmai_largo import normalizar

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from eleicoes_pt.model import Lugar
    from eleicoes_pt.pdf_celulas import Celula

# How far apart two cells of a line are, in thousandths of the size of the font.
SALTO = 1000.0
# Where the three tables of a page start, in points.
COLUNAS = (50.3, 214.8, 379.3)
ALINHADO = 3.0  # how far from there a piece of a table may start
CENTRADO = 60.0  # and a heading, which is centred over its table
MARGEM = 0.011  # half of the last figure of a percentage, and a little more
LARGURA = 8  # of a sigla, with what fills it

Chave = tuple[str, str, str, str]  # (district, organ, concelho, freguesia)

_DISTRITO = re.compile(r"^DISTRITO: ?(\S.*)$")
_CONCELHO = re.compile(r"^CONCELHO: ?(\S.*)$")
_JORNAL = re.compile(r"di[áa]rio da rep[úu]blica", re.IGNORECASE)
_ORGAOS = {
    "ASSEMBLEIA MUNICIPAL": "AM",
    "CÂMARA MUNICIPAL": "CM",
    "ASSEMBLEIA DE FREGUESIA": "AF",
}
_AFLUENCIA = ("INSCRITOS", "VOTANTES", "BRANCOS", "NULOS")
_MUNICIPAIS = "ASSEMBLEIA MUNICIPAL CÂMARA MUNICIPAL"
_MANDATOS = "NÚMERO DE MANDATOS:"
# What a table may be made of, in the order it is looked for.
_PECAS = (
    (
        "afluencia",
        re.compile(rf"({'|'.join(_AFLUENCIA)}) (\d{{1,7}})(?: (\d{{1,3}},\d\d))?(?= |$)"),
    ),
    ("lista", re.compile(r"([A-Z][A-Z./-]*) (\d{1,6}) (\d{1,3},\d\d) (\d{1,2})(?!\d)")),
    ("orgao", re.compile("|".join(_ORGAOS))),
    ("total", re.compile(rf"{_MANDATOS} (\d{{1,3}})(?= |$)")),
    ("titulos", re.compile(r"Número % Md(?= |$)")),
    ("plenario", re.compile(r"x+PLENÁRIO DE CIDADÃOSx+")),
    ("inscritos", re.compile(r"x+\(Inscritos: ?(\d{1,4})\)x+")),
    # A name ends where two of what fills its line begin, or one that ends the line.
    ("nome", re.compile(r"x*([^x ](?:[^x]|x(?!x|$| )|x(?= [^x ]))*)(?:x{2,}|x(?= |$)|$)")),
    ("nada", re.compile(r"x+(?= |$)")),
)
# The notes under a table: how the map starts each, its mark here and what it says. The map
# cuts them at the width of the table, and its second line adds what is said here.
_NOTAS = {
    "• Nº votantes superior à soma dos votos": (
        "nota votantes a mais",
        (
            "O mapa assinala: número de votantes superior à soma dos votos validamente expressos, "
            "brancos e nulos."
        ),
    ),
    "• Nº votantes inferior à soma dos votos": (
        "nota votantes a menos",
        (
            "O mapa assinala: número de votantes inferior à soma dos votos validamente expressos, "
            "brancos e nulos."
        ),
    ),
    "• Sequência incorrecta na atrib.de manda": (
        "nota sequência",
        (
            "O mapa assinala: sequência incorreta na atribuição de mandatos, sem influência no "
            "resultado final."
        ),
    ),
    "• Nº. de mandatos superior ao legalmente": (
        "nota mandatos a mais",
        (
            "O mapa assinala: número de mandatos superior ao da lei (artigo 12.º, n.º 2, da Lei "
            "Orgânica n.º 1/2001, de 14 de agosto)."
        ),
    ),
    "• Nº. de mandatos inferior ao legalmente": (
        "nota mandatos a menos",
        (
            "O mapa assinala: número de mandatos inferior ao da lei (artigo 12.º, n.º 2, da Lei "
            "Orgânica n.º 1/2001, de 14 de agosto)."
        ),
    ),
    "• Incorrecta aplicação método de Hondt": (
        "nota Hondt",
        (
            "O mapa assinala: aplicação incorreta do método de Hondt, com influência no resultado "
            "final."
        ),
    ),
    "• Nºde Inscritos diferente entre AM e CM": (
        "nota inscritos",
        (
            "O mapa assinala: número de inscritos diferente entre a assembleia municipal e a câmara "
            "municipal."
        ),
    ),
}
# The second lines of those notes, and what sends the reader to another page.
_SEM_NOTA = (
    "validamente expressos, brancos e nulos",
    "sem influência no resultado final.",
    "com influência no resultado final.",
    "(art.12º nº2 LO 1/2001, 14/08)",
    "• Ver em ELEITOS legenda com denominação",
    "das coligações e dos grupos de cidadãos.",
    "• Plenário de cidadãos.",
    "Nº de inscritos conforme DR, II Série,",
    "2º Suplemento de 27/06/2005",
    "Conforme DR, II Série,2º Supl de 27/06/2",
)
NOTA_PLENARIO = "nota plenário"
_PLENARIO = (
    "Plenário de cidadãos eleitores, sem eleição da assembleia. O número de inscritos é o que o "
    "mapa dá, do Diário da República, II Série, 2.º suplemento de 27 de junho de 2005."
)
NOTA_NUMERO = "nota numeração"
_NUMERO = (
    "O mapa numera os grupos de cidadãos em romano e enche a sigla com a letra X até oito "
    "letras: não diz qual dos números é o de uma lista desta linha que não elegeu ninguém, e "
    "ficam os dois."
)
_ROMANO = re.compile(r"X{0,3}(?:IX|IV|V?I{0,3})")


@dataclass(slots=True)
class _Lista:
    sigla: str  # as printed, filled
    votos: int
    mandatos: int


@dataclass(slots=True)
class Tabela:
    """One organ in one territory, as the map prints its table."""

    orgao: str
    distrito: str
    concelho: str
    where: str
    freguesia: str = ""
    mandatos: int | None = None
    afluencia: dict[str, int] = field(default_factory=dict[str, int])
    listas: list[_Lista] = field(default_factory=list[_Lista])
    marcas: list[str] = field(default_factory=list[str])
    plenario: bool = False

    def percentagem(self, votos: int, texto: str) -> bool:
        """Say whether ``texto`` is the percentage of the voters that ``votos`` are."""
        voters = self.afluencia.get("VOTANTES")
        given = float(texto.replace(",", "."))
        return bool(voters) and abs(100 * votos / (voters or 1) - given) <= MARGEM

    def chave(self) -> Chave:
        """Return what ties the table to the heading of its elected."""
        return _chave(self.distrito, self.orgao, self.concelho, self.freguesia)


@dataclass(slots=True)
class _Peca:
    tipo: str
    valores: tuple[str, ...]
    inicio: float | None  # None: drawn against what precedes it


def _nome(text: str) -> str:
    # The map spaces out some names, and one that ends in x runs into what fills its line.
    return normalizar(text).replace(" ", "").rstrip("X")


def _chave(distrito: str, orgao: str, concelho: str, freguesia: str) -> Chave:
    # The results head the Açores as one district, the elected as three groups of islands.
    return _nome(distrito.split(" - ")[0]), orgao, _nome(concelho), _nome(freguesia)


def _pecas(row: Sequence[Celula], where: str) -> Iterator[_Peca]:
    """Take a line of the tables apart, from left to right."""
    text, starts = "", dict[int, float]()
    for cell in row:
        text += " " if text else ""
        starts[len(text)] = cell.inicio
        text += cell.texto
    at = 0
    while at < len(text):
        if text[at] == " ":
            at += 1
            continue
        note = next((n for n in (*_NOTAS, *_SEM_NOTA) if text.startswith(n, at)), None)
        if note is not None:
            yield _Peca("nota", (note,), starts.get(at))
            at += len(note)
            continue
        for kind, pattern in _PECAS:
            match = pattern.match(text, at)
            if match is not None:
                yield _Peca(kind, match.groups() or (match.group(),), starts.get(at))
                at = match.end()
                break
        else:
            raise ParseError(f"{where}: neither a table nor a note: {forma(text[at:])}")


def _coluna(start: float | None, tolerance: float) -> int | None:
    if start is None:
        return None
    found = [i for i, x in enumerate(COLUNAS) if -ALINHADO <= start - x <= tolerance]
    return found[0] if len(found) == 1 else None


def _abrir(pieces: Sequence[_Peca], distrito: str, concelho: str, where: str) -> dict[int, Tabela]:
    """Start the tables that a line of headings opens, by the column of each."""
    active: dict[int, Tabela] = {}
    for piece in pieces:
        column = _coluna(piece.inicio, CENTRADO)
        if piece.tipo != "orgao" or column is None or column in active:
            raise ParseError(f"{where}: a line of headings that is of something else")
        active[column] = Tabela(_ORGAOS[piece.valores[0]], distrito, concelho, where)
    return active


def _tabela(active: Mapping[int, Tabela], piece: _Peca, where: str) -> Tabela:
    """Return the table a piece is of: the one it starts under, or its votes say."""
    column = _coluna(piece.inicio, ALINHADO)
    if column is not None and column in active:
        return active[column]
    if piece.tipo == "lista":
        sigla, votes, share, _ = piece.valores
        found = [
            table
            for table in active.values()
            if table.percentagem(int(votes), share)
            and all(lista.sigla != sigla for lista in table.listas)
        ]
        if len(found) == 1:
            return found[0]
    raise ParseError(f"{where}: a piece of a table that is under none: {piece.tipo}")


def _dar(table: Tabela, piece: _Peca, where: str) -> None:
    """Give a table what one piece says of it."""
    if piece.tipo == "afluencia":
        name, value, share = piece.valores
        if name in table.afluencia:
            raise ParseError(f"{where}: {name} for the second time in a table")
        table.afluencia[name] = int(value)
        if name in ("BRANCOS", "NULOS") and not table.percentagem(int(value), share or "0"):
            raise ParseError(f"{where}: {name} that are not the percentage printed with them")
    elif piece.tipo == "lista":
        sigla, votes, share, seats = piece.valores
        if not table.percentagem(int(votes), share):
            raise ParseError(f"{where}: votes that are not the percentage printed with them")
        table.listas.append(_Lista(sigla, int(votes), int(seats)))
    elif piece.tipo == "total":
        if table.mandatos is not None:
            raise ParseError(f"{where}: a table with two numbers of seats")
        table.mandatos = int(piece.valores[0])
    elif piece.tipo == "plenario":
        table.plenario = True
        table.marcas.append(NOTA_PLENARIO)
    else:  # inscritos
        table.afluencia["INSCRITOS"] = int(piece.valores[0])


def _nomes(active: Mapping[int, Tabela], names: Sequence[str], where: str) -> None:
    """Name the freguesias of a row of tables: they are printed together and in order."""
    unnamed = [active[i] for i in sorted(active) if active[i].orgao == "AF"]
    unnamed = [table for table in unnamed if not table.freguesia]
    if len(unnamed) != len(names):
        raise ParseError(f"{where}: {len(names)} names for {len(unnamed)} tables")
    for table, name in zip(unnamed, names, strict=True):
        table.freguesia = name.strip()


def _linha(active: Mapping[int, Tabela], pieces: Sequence[_Peca], where: str) -> None:
    """Give the tables of a row what one line of the page prints of them."""
    names = [piece.valores[0] for piece in pieces if piece.tipo == "nome"]
    if names:
        _nomes(active, names, where)
    for piece in pieces:
        if piece.tipo in ("nome", "titulos", "nada"):
            continue
        if piece.tipo == "nota":
            if piece.valores[0] in _NOTAS:
                mark = _NOTAS[piece.valores[0]][0]
                _tabela(active, piece, where).marcas.append(mark)
            continue
        _dar(_tabela(active, piece, where), piece, where)


def _completa(table: Tabela) -> None:
    """Fail on a table with less, or more, than its kind prints."""
    parts = (bool(table.listas), table.mandatos is not None, set(table.afluencia))
    whole = (False, False, {"INSCRITOS"}) if table.plenario else (True, True, set(_AFLUENCIA))
    if parts != whole or (table.orgao == "AF") != bool(table.freguesia):
        raise ParseError(f"{table.where}: a table of {table.orgao} that is not whole")


def ler_tabelas(paginas: Sequence[Sequence[Celula]], origem: str) -> list[Tabela]:
    """Return every table of results of the map, in the order it prints them."""
    rows = [
        (number, row)
        for number, cells in enumerate(paginas, start=1)
        for row in linhas(cells)
        if not any(_JORNAL.search(cell.texto) for cell in row)
    ]
    texts = [" ".join(cell.texto for cell in row) for _, row in rows]
    tables: list[Tabela] = []
    active: dict[int, Tabela] = {}
    distrito, concelho, de_resultados = "", "", False
    for index, (number, row) in enumerate(rows):
        where, text = f"{origem}: page {number}", texts[index]
        district, municipality = _DISTRITO.match(text), _CONCELHO.match(text)
        if district is not None:
            distrito, de_resultados = district.group(1), False
        elif municipality is not None:
            concelho, active = municipality.group(1), {}
            # The elected are under the same title, some of them in two columns.
            after = [*texts[index + 1 : index + 3], "", ""]
            de_resultados = after[0].startswith(_MUNICIPAIS) and after[1].startswith(_MANDATOS)
        elif de_resultados:
            pieces = list(_pecas(row, where))
            if any(piece.tipo == "orgao" for piece in pieces):
                active = _abrir(pieces, distrito, concelho, where)
                tables.extend(active[column] for column in sorted(active))
            else:
                _linha(active, pieces, where)
    for table in tables:
        _completa(table)
    if {table.orgao for table in tables} != {"CM", "AM", "AF"}:
        raise ParseError(f"{origem}: no results of the three organs in the map")
    return tables


def _numeros(printed: str) -> list[str]:
    """Return the Roman numerals that ``printed`` may be, once filled with X."""
    bare = printed.rstrip("X")
    return [
        number
        for number in (bare + "X" * count for count in range(4))
        if number and len(number) <= len(printed) and _ROMANO.fullmatch(number)
    ]


def siglas(table: Tabela, elected: Mapping[str, int]) -> list[str]:
    """Return the sigla of each list of a table, without what fills it."""
    found: list[list[str]] = []
    for lista in table.listas:
        filled = len(lista.sigla) == LARGURA
        numbers = _numeros(lista.sigla) if filled and not set(lista.sigla) - set("IVX") else []
        found.append(numbers or [lista.sigla.rstrip("X") if filled else lista.sigla])
    certain = {options[0] for options in found if len(options) == 1}
    result: list[str] = []
    for lista, options in zip(table.listas, found, strict=True):
        if len(options) == 1:
            result.append(options[0])
            continue
        if lista.mandatos:
            left = [number for number in options if elected.get(number) == lista.mandatos]
            left = left or [number for number in options if number in elected]
            if len(left) != 1:
                raise ParseError(f"{table.where}: seats of a list whose number nothing tells")
        else:
            left = [n for n in options if n not in elected and n not in certain]
        result.append(" ou ".join(left))
    if "" in result or len(set(result)) != len(result):
        raise ParseError(f"{table.where}: two lists of a table under one sigla")
    return result


def juntar(
    parsed: Parsed,
    tables: Sequence[Tabela],
    legendas: Mapping[tuple[str, str], Mapping[str, str]],
    ato_id: str,
) -> None:
    """Add the results of the tables to the elected of the same map.

    ``legendas`` gives, for the organ and the code of a heading of elected, the
    denomination of each coalition and of each group of citizens under it.
    """
    places: dict[Chave, Lugar] = {}
    for place in parsed.lugares:
        names = (place.pai, place.nome) if place.pai else (place.nome, "")
        places[_chave(place.acima, place.orgao, *names)] = place
    if len(places) != len(parsed.lugares):
        raise ParseError("two headings of elected with one name")
    elected: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for person in parsed.eleitos:
        elected[person.orgao, person.codigo][person.sigla or ""] += 1
    marks: Counter[str] = Counter()
    for table in tables:
        place = places.pop(table.chave(), None)
        if place is None:
            raise ParseError(f"{table.where}: a table without a heading of elected, or a second")
        key = (place.orgao, place.codigo)
        printed = siglas(table, elected[key])
        if any(" ou " in sigla for sigla in printed):
            table.marcas.append(NOTA_NUMERO)
        marks.update(table.marcas)
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=table.orgao,
                codigo=place.codigo,
                nivel=place.nivel,
                nome=place.nome,
                nome_pai=place.pai,
                inscritos=table.afluencia.get("INSCRITOS"),
                votantes=table.afluencia.get("VOTANTES"),
                brancos=table.afluencia.get("BRANCOS"),
                nulos=table.afluencia.get("NULOS"),
                mandatos=table.mandatos,
                mensagem="; ".join(dict.fromkeys(table.marcas)) or None,
                fonte_local=table.where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id=ato_id,
                orgao=table.orgao,
                codigo=place.codigo,
                nivel=place.nivel,
                sigla=sigla,
                denominacao=legendas.get(key, {}).get(sigla),
                votos=lista.votos,
                mandatos=lista.mandatos,
                fonte_local=table.where,
            )
            for lista, sigla in zip(table.listas, printed, strict=True)
        )
    if places:
        first = next(iter(places.values()))
        raise ParseError(f"{first.fonte_local}: {len(places)} headings of elected without results")
    texts = {**dict(_NOTAS.values()), NOTA_PLENARIO: _PLENARIO, NOTA_NUMERO: _NUMERO}
    parsed.notas.update({mark: texts[mark] for mark in sorted(marks)})
    parsed.notas["nota resultados"] = (
        f"{len(tables)} quadros de resultados, lidos pela posição na página e ligados ao território "
        "pelo nome do bloco de eleitos. As percentagens impressas só conferem a leitura e não são "
        "carregadas: são as dos votos em todas as linhas. A denominação de uma coligação ou de um "
        "grupo de cidadãos é a que o mapa dá por baixo dos eleitos do mesmo órgão; onde a lista "
        "não elegeu ninguém, o mapa não a diz."
    )
