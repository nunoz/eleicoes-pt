"""Reader of those elected in the official map of local elections published as text.

The map of 2005 (Mapa Oficial n.º 1-A/2006) is one file of the Diário da
República. For each district it prints the results of every concelho, three
tables side by side, and then those elected: under ``CONCELHO:`` the assembleia
municipal, the câmara municipal and each assembleia de freguesia, one name and
the sigla of its list on each line, in the order the seats were allotted.

The names are read from the running text of the pages. The tables of results are
drawn side by side and are read by their place on the page, by
:mod:`eleicoes_pt.cne_mapa_al_tabelas`. The map names its territories and gives them no code, so each
block carries the place of its heading in the file, and the names as printed;
tying them to territories is left to the build.

The denominations of coalitions and of groups of citizens that close a block go
with the results of the same organ. The mark ``(IND)`` after a name that stands
as an independent on a party's list is not kept (ADR 0006).
"""

from __future__ import annotations

import io
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

from pypdf import PdfReader

from eleicoes_pt.cne_mapa_al import chave_sigla
from eleicoes_pt.cne_mapa_al_tabelas import SALTO, juntar, ler_tabelas
from eleicoes_pt.cne_mapa_regional import ILEGIVEL
from eleicoes_pt.model import Eleito, Lugar, Parsed, ParseError, forma
from eleicoes_pt.pdf_celulas import celulas_das_paginas
from eleicoes_pt.sgmai_largo import MESES

if TYPE_CHECKING:
    from collections.abc import Sequence

MAX_PAGINAS = 1000
MAX_TEXTO = 8_000_000  # characters; the map of 2005 has some 1 600 000

# The library reports fonts it cannot fully describe; the text is read all the same.
logging.getLogger("pypdf").setLevel(logging.ERROR)

_TITULO = re.compile(
    r"autarquias\s+locais\s+de\s+(\d{1,2})\s+de\s+([^\W\d_]+)\s+de\s+(\d{4})", re.IGNORECASE
)
_CABECALHO = re.compile(r"di[áa]rio da rep[úu]blica|^\d+-\(\d+\)$", re.IGNORECASE)
# The colophon of the journal, after the map.
_FIM = re.compile(r"^Depósito legal\b")
_DISTRITO = re.compile(r"^DISTRITO: ?(\S.*)$")
_CONCELHO = re.compile(r"^CONCELHO: ?(\S.*)$")
_FREGUESIA = re.compile(r"^Assembleia de Freguesia ?: ?(\S.*)$")
_RESULTADOS = "ASSEMBLEIA MUNICIPAL CÂMARA MUNICIPAL"
_ORGAOS = {"ASSEMBLEIA MUNICIPAL": "AM", "CÂMARA MUNICIPAL": "CM"}
_PLENARIO = "PLENÁRIO DE CIDADÃOS"
_SIGLA = r"(?:[IVXL]+|[A-Z]{1,6}(?:[./-][A-Z]{1,6})*\.?)"
_E_SIGLA = re.compile(rf"^{_SIGLA}$")
_LEGENDA = re.compile(rf"^({_SIGLA}) [-–—] (.+)$")
# A sigla printed against the name that precedes it.
_COLADA = re.compile(r"^(.*[a-zà-ÿ)])([A-Z]{2,6}(?:[./-][A-Z]{1,6})*)$")
_INDEPENDENTE = "(IND)"
MAX_DENOMINACAO = 120  # characters of a legend, which is of a line or two
# Where a line may be cut inside a sigla.
_CORTES = ("/", "-", ".")


def _e_sigla(token: str) -> bool:
    """Say whether a word is the sigla of a list, which the map may print in mixed case."""
    if _E_SIGLA.match(token):
        return True
    mixed = any(cut in token for cut in _CORTES) and token[:2].isupper()
    return mixed and _E_SIGLA.match(token.upper()) is not None


def _separar(line: str) -> tuple[str, str] | None:
    """Split a line into a name and the sigla that ends it, or return None."""
    words = line.split()
    glued = _COLADA.match(words[-1])
    if glued is not None and not _e_sigla(words[-1]):
        words[-1:] = [glued.group(1), glued.group(2)]
    if len(words) < 3 or not _e_sigla(words[-1]):
        return None
    names = [word for word in words[:-1] if word != _INDEPENDENTE]
    if len(names) < 2 or any(char.isdigit() for word in names for char in word):
        return None
    return " ".join(names), words[-1]


@dataclass(slots=True)
class _Bloco:
    """The names under one heading: an organ of a concelho or of a freguesia."""

    orgao: str
    codigo: str
    where: str
    # Name, sigla and where the line is.
    nomes: list[tuple[str, str, str]] = field(default_factory=list[tuple[str, str, str]])
    plenario: bool = False
    legendas: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])
    continuada: bool = False  # the last legend already goes on in a second line
    pendente: str = ""  # a line cut before its sigla


@dataclass(slots=True)
class _Estado:
    origem: str
    ato_id: str
    distrito: str | None = None
    concelho: str | None = None
    em_eleitos: bool = False
    esperado: str | None = None  # the heading that must follow a concelho
    bloco: _Bloco | None = None
    blocos: list[_Bloco] = field(default_factory=list[_Bloco])
    lugares: list[Lugar] = field(default_factory=list[Lugar])
    concelhos: dict[tuple[str, str], str] = field(default_factory=dict[tuple[str, str], str])
    de_resultados: set[tuple[str, str]] = field(default_factory=set[tuple[str, str]])
    freguesias: set[tuple[str, str]] = field(default_factory=set[tuple[str, str]])
    orgaos: Counter[tuple[str, str]] = field(default_factory=Counter[tuple[str, str]])
    n_freguesias: int = 0
    legendas: int = 0
    independentes: int = 0


def _fechar(estado: _Estado) -> None:
    """Check the block that ends and keep it."""
    block = estado.bloco
    if block is None:
        return
    if block.pendente:
        raise ParseError(f"{block.where}: a line cut short ends the block")
    if block.plenario == bool(block.nomes):
        raise ParseError(f"{block.where}: a block must have names or be a plenary, not both")
    estado.blocos.append(block)
    estado.bloco = None


def _abrir(estado: _Estado, orgao: str, nome: str | None, where: str) -> None:
    """Open the block of an organ of the concelho, or of the freguesia named."""
    _fechar(estado)
    # Blocks are read only under a concelho, which is under a district.
    key = (estado.distrito or "", estado.concelho or "")
    codigo = estado.concelhos[key]
    if nome is None:
        expected = ("AM", "CM")[estado.orgaos[key]] if estado.orgaos[key] < 2 else None
        if orgao != expected:
            raise ParseError(f"{where}: {orgao} where {expected} was expected")
        estado.orgaos[key] += 1
        nivel, printed, pai = "concelho", key[1], None
    else:
        if estado.orgaos[key] != 2:
            raise ParseError(f"{where}: a freguesia before the organs of its concelho")
        if (codigo, nome) in estado.freguesias:
            raise ParseError(f"{where}: {nome!r} heads two blocks of {estado.concelho!r}")
        estado.freguesias.add((codigo, nome))
        estado.n_freguesias += 1
        codigo = f"{codigo}-{estado.n_freguesias:04d}"
        nivel, printed, pai = "freguesia", nome, key[1]
    estado.lugares.append(Lugar(orgao, nivel, codigo, printed, pai, key[0], where))
    estado.bloco = _Bloco(orgao, codigo, where)


def _concelho(estado: _Estado, nome: str, seguinte: str, where: str) -> None:
    """Enter a concelho: its tables of results, or its elected, as the next line says."""
    _fechar(estado)
    if estado.distrito is None:
        raise ParseError(f"{where}: a concelho before its district")
    key = (estado.distrito, nome)
    estado.concelho = nome
    if seguinte in _ORGAOS:
        if key in estado.concelhos:
            raise ParseError(f"{where}: the elected of {nome!r} are printed twice")
        estado.concelhos[key] = f"{len(estado.concelhos) + 1:03d}"
        estado.em_eleitos = True
    elif seguinte.startswith(_RESULTADOS):
        if key in estado.de_resultados:
            raise ParseError(f"{where}: the results of {nome!r} are printed twice")
        estado.de_resultados.add(key)
        estado.em_eleitos = False
    else:
        raise ParseError(f"{where}: unexpected line after a concelho: {forma(seguinte)}")


def _legenda(estado: _Estado, block: _Bloco, line: str, where: str) -> bool:
    """Read a line of the legend that closes a block; say whether it is one."""
    legend = _LEGENDA.match(line)
    if (legend is None or block.pendente) and not block.legendas:
        return False
    text = line if legend is None else legend.group(2)
    if legend is not None:
        block.legendas.append((legend.group(1), text))
        block.continuada = False
        estado.legendas += 1
    elif _separar(line) is not None:
        # What follows a legend is the rest of it, never a name.
        raise ParseError(f"{where}: a name after the legend of its block")
    else:
        sigla, start = block.legendas[-1]
        text = f"{start} {line}"
        block.legendas[-1] = sigla, text
    if len(text) > MAX_DENOMINACAO or (legend is None and block.continuada):
        raise ParseError(f"{where}: a legend longer than one is: {forma(line)}")
    block.continuada = legend is None
    return True


def _nome(estado: _Estado, line: str, where: str) -> None:
    """Read a line of a block: a name and its sigla, whole or cut in two."""
    block = estado.bloco
    if block is None:
        raise ParseError(f"{where}: a line under no heading: {forma(line)}")
    if _legenda(estado, block, line, where):
        return
    if block.plenario:
        raise ParseError(f"{where}: a line under a plenary: {forma(line)}")
    if block.pendente:
        glue = "" if block.pendente.endswith(_CORTES) and " " not in line else " "
        line, block.pendente = f"{block.pendente}{glue}{line}", ""
    parts = _separar(line)
    if parts is None:
        if " " not in line or line.count(" ") > 20:
            raise ParseError(f"{where}: neither a name nor a heading: {forma(line)}")
        block.pendente = line
        return
    if any(char in parts[0] for char in "()[]"):
        # The mark of an independent in another form, or anything else that is not a name.
        raise ParseError(f"{where}: brackets left in a name: {forma(line)}")
    estado.independentes += _INDEPENDENTE in line.split()
    block.nomes.append((*parts, where))


def _linha(estado: _Estado, line: str, seguinte: str, where: str) -> None:
    district = _DISTRITO.match(line)
    if district is not None:
        _fechar(estado)
        estado.distrito, estado.concelho, estado.em_eleitos = district.group(1), None, False
        return
    concelho = _CONCELHO.match(line)
    if concelho is not None:
        _concelho(estado, concelho.group(1), seguinte, where)
        return
    if not estado.em_eleitos:
        return  # tables of results, which this reader leaves alone
    if line in _ORGAOS:
        _abrir(estado, _ORGAOS[line], None, where)
        return
    parish = _FREGUESIA.match(line)
    if parish is not None:
        _abrir(estado, "AF", parish.group(1), where)
        return
    if line == _PLENARIO:
        if estado.bloco is None or estado.bloco.orgao != "AF" or estado.bloco.nomes:
            raise ParseError(f"{where}: a plenary where no assembleia de freguesia begins")
        estado.bloco.plenario = True
        return
    _nome(estado, line, where)


def verificar_data(paginas: Sequence[str], data_ato: date, origem: str) -> None:
    """Check that the map is of the act: its title names the day of the election."""
    found: set[date] = set()
    for match in _TITULO.finditer(" ".join(" ".join(paginas[:5]).split())):
        month = MESES.get(match.group(2).lower())
        if month is None:
            raise ParseError(f"{origem}: unknown month in the title of the map")
        found.add(date(int(match.group(3)), month, int(match.group(1))))
    if found != {data_ato}:
        days = sorted(day.isoformat() for day in found)
        raise ParseError(f"{origem}: the map is of {days}, not of {data_ato.isoformat()}")


def _linhas(paginas: Sequence[str]) -> list[tuple[int, str]]:
    """Return the lines of the map with their page, without the headers of the journal."""
    found: list[tuple[int, str]] = []
    for number, text in enumerate(paginas, start=1):
        for raw in text.splitlines():
            line = " ".join(raw.split())
            if _FIM.match(line):
                return found
            if line and not _CABECALHO.search(line):
                found.append((number, line))
    return found


Legendas = dict[tuple[str, str], dict[str, str]]  # by organ and code of the heading


def _legendas(blocos: Sequence[_Bloco]) -> Legendas:
    """Return the denominations each block gives; none for a sigla it gives two for."""
    found: Legendas = {}
    for block in blocos:
        count = Counter(sigla for sigla, _ in block.legendas)
        found[block.orgao, block.codigo] = {
            sigla: text for sigla, text in block.legendas if count[sigla] == 1
        }
    return found


def parse_paginas(
    paginas: Sequence[str], *, ato_id: str, data_ato: date, origem: str
) -> tuple[Parsed, Legendas]:
    """Return those elected, block by block, from the text of each page of the map.

    With them go the denominations of the lists that a block gives under its names.
    """
    verificar_data(paginas, data_ato, origem)
    estado = _Estado(origem, ato_id)
    lines = _linhas(paginas)
    for index, (page, line) in enumerate(lines):
        following = lines[index + 1][1] if index + 1 < len(lines) else ""
        _linha(estado, line, following, f"{origem}: page {page}")
    _fechar(estado)
    if not estado.concelhos:
        raise ParseError(f"{origem}: no elected in the map")
    # The results head the Açores as one district, the elected as three groups of islands.
    of_elected = {(distrito.split(" - ")[0], concelho) for distrito, concelho in estado.concelhos}
    if len(of_elected) != len(estado.concelhos) or of_elected != estado.de_resultados:
        odd = sorted(of_elected ^ estado.de_resultados)
        raise ParseError(f"{origem}: concelhos with results or elected, not both: {odd[:5]}")
    unfinished = sorted(key for key in estado.concelhos if estado.orgaos[key] != 2)
    if unfinished:
        raise ParseError(f"{origem}: concelhos without both municipal organs: {unfinished[:5]}")
    parsed = Parsed(lugares=estado.lugares)
    plenaries = 0
    for block in estado.blocos:
        plenaries += block.plenario
        order: Counter[str] = Counter()
        for name, sigla, where in block.nomes:
            order[chave_sigla(sigla)] += 1
            parsed.eleitos.append(
                Eleito(
                    ato_id,
                    block.orgao,
                    block.codigo,
                    sigla,
                    order[chave_sigla(sigla)],
                    name,
                    where,
                )
            )
    parsed.notas["apuramento"] = "definitivo"
    parsed.notas["nota eleitos"] = (
        "O mapa dá os eleitos pela ordem de atribuição dos mandatos, com a sigla da lista; a "
        "ordem de cada eleito é a que tem entre os da sua lista."
    )
    parsed.notas["nota plenarios"] = (
        f"{plenaries} freguesias com plenário de cidadãos, sem eleitos."
    )
    parsed.notas["nota marcas"] = (
        f"O mapa assinala {estado.independentes} eleitos como independentes em listas de "
        f"partidos e dá {estado.legendas} denominações de coligações e de grupos de cidadãos. A "
        "marca não é carregada."
    )
    return parsed, _legendas(estado.blocos)


def texto_das_paginas(conteudo: bytes, origem: str) -> list[str]:
    """Return the text of every page of the file, as it runs."""
    found: list[str] = []
    size = 0
    try:
        reader = PdfReader(io.BytesIO(conteudo))
        if not 0 < len(reader.pages) <= MAX_PAGINAS:
            raise ParseError(f"{origem}: {len(reader.pages)} pages")
        for page in reader.pages:
            text = page.extract_text() or ""
            size += len(text)
            if size > MAX_TEXTO:
                raise ParseError(f"{origem}: {size} characters of text, more than a map has")
            found.append(text)
    except ILEGIVEL as error:
        if isinstance(error, ParseError):
            raise
        raise ParseError(f"{origem}: not a PDF this reader takes") from error
    return found


def parse_mapa(conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Return the results and those elected in the map.

    ``orgao`` is not used: the map has the three organs.
    """
    del orgao
    parsed, legendas = parse_paginas(
        texto_das_paginas(conteudo, origem), ato_id=ato_id, data_ato=data_ato, origem=origem
    )
    tables = ler_tabelas(celulas_das_paginas(conteudo, origem, SALTO), origem)
    juntar(parsed, tables, legendas, ato_id)
    return parsed
