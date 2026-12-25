"""Parser for the official maps of the national referendums (CNE, 1998 and 2007).

Each map is a page or two of the Diário da República, published by the CNE as
a PDF with text. Under the heading "Mapa Oficial n.º N/AA" a sentence gives
the date of the referendum, which is checked, and one row of figures gives the
whole country: electors, and then voters, non-voters, blank votes, null votes,
valid votes, "Sim" and "Não", each with a percentage. The maps give no
territory below the country.

The row is printed with spaces between the thousands and no mark between
electors and voters, so those two are told apart by the third figure: the split
taken is the only one for which electors less voters is the number of
non-voters the map prints. A row with no such split, or with more than one,
fails. Non-voters, valid votes and percentages are checked or passed over, not
kept.

The map of 8 November 1998 has two questions. The row read is that of the
question put to the whole country, whose words are kept in a note; the rows of
the question put region by region are of regions that were never created and
are not read, which a note says.
"""

from __future__ import annotations

import io
import logging
import re
from datetime import date

from pypdf import PdfReader
from pypdf.errors import DependencyError, PyPdfError

from eleicoes_pt.model import Parsed, ParseError, Resultado, ResultadoOpcao, curto
from eleicoes_pt.sgmai_al import MESES

ORGAOS = ("REF",)
MAX_PAGINAS = 4
MAX_TEXTO = 200_000  # characters; the largest map has some 9 000
OPCOES = ("Sim", "Não")
NOME = "Total nacional"
NACIONAL, REGIONAL = "Pergunta de alcance nacional", "Pergunta de alcance regional"
NOTA_REGIONAL = (
    "O mapa dá também os resultados da pergunta de alcance regional, por cada uma das oito "
    "regiões administrativas propostas, que não chegaram a ser criadas; não são lidos."
)

_MAPA = re.compile(r"Mapa Oficial n\.\s?o\s+(\d+(?:-[A-Z])?/\d{2,4})")
_DATA = re.compile(r"referendo\s+nacional\s+de\s+(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})\s*:")
_PERGUNTA = re.compile(rf"{NACIONAL}\s+—\s+«([^»]+)»")
_GRUPO = re.compile(r"\d{1,3}")
_PERCENTAGEM = re.compile(r"\d{1,3},\d{1,2}")
_CONTAGENS = 7  # counts that are followed by a percentage

# The library reports fonts it cannot fully describe; the text is read all the same.
logging.getLogger("pypdf").setLevel(logging.ERROR)


# What the library raises on a file it cannot read, besides its own errors.
_ILEGIVEL = (
    PyPdfError,
    DependencyError,
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    AttributeError,
    NotImplementedError,
    RecursionError,
    OSError,
)


def _texto(conteudo: bytes, origem: str) -> str:
    try:
        reader = PdfReader(io.BytesIO(conteudo))
        if not 0 < len(reader.pages) <= MAX_PAGINAS:
            raise ParseError(f"{origem}: {len(reader.pages)} pages")
        text = "\n".join(page.extract_text() for page in reader.pages)
    except _ILEGIVEL as error:
        if isinstance(error, ParseError):
            raise
        raise ParseError(f"{origem}: not a PDF this reader takes") from error
    if len(text) > MAX_TEXTO:
        raise ParseError(f"{origem}: {len(text)} characters of text, more than a map has")
    return text


def _numero(groups: list[str], where: str) -> int:
    """Return a count from its groups of digits: the first of one to three, the rest of three."""
    whole = bool(groups) and all(len(group) == 3 for group in groups[1:])
    if not whole or (groups[0].startswith("0") and groups != ["0"]):
        raise ParseError(f"{where}: {curto(' '.join(groups))} is not a count")
    return int("".join(groups))


def _linha(line: str, where: str) -> tuple[int, int, int, int, int, int]:
    """Return electors, voters, blank and null votes, and the votes of the two answers."""
    counts: list[list[str]] = [[]]
    for token in line.split():
        if _PERCENTAGEM.fullmatch(token):
            counts.append([])
        elif _GRUPO.fullmatch(token):
            counts[-1].append(token)
        else:
            raise ParseError(f"{where}: unexpected text {curto(token)} in the row of figures")
    if len(counts) != _CONTAGENS + 1 or counts[-1]:
        raise ParseError(f"{where}: {len(counts) - 1} percentages in the row of figures")
    head, rest = counts[0], [_numero(groups, where) for groups in counts[1:_CONTAGENS]]
    abstencao, brancos, nulos, _, sim, nao = rest
    splits: list[tuple[int, int]] = []
    for cut in range(1, len(head)):
        first, second = head[:cut], head[cut:]
        if any(len(g) != 3 for g in (*first[1:], *second[1:])) or second[0].startswith("0"):
            continue
        inscritos, votantes = int("".join(first)), int("".join(second))
        if inscritos - votantes == abstencao:
            splits.append((inscritos, votantes))
    if len(splits) != 1:
        raise ParseError(
            f"{where}: {len(splits)} ways to tell electors from voters by the non-voters printed"
        )
    inscritos, votantes = splits[0]
    return inscritos, votantes, brancos, nulos, sim, nao


def _figuras(text: str) -> list[tuple[int, str]]:
    """Return the lines that start with a digit and hold a percentage, with their position."""
    found: list[tuple[int, str]] = []
    position = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        tokens = stripped.split()
        figures = all(_GRUPO.fullmatch(t) or _PERCENTAGEM.fullmatch(t) for t in tokens)
        if len(tokens) > 1 and figures and "," in stripped:
            found.append((position, stripped))
        position += len(line)
    return found


def parse_mapa(conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Parse one official map; ``origem`` is its path under ``data/raw``."""
    if orgao not in ORGAOS:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    text = _texto(conteudo, origem)
    maps = list(_MAPA.finditer(text))
    if len(maps) != 1:
        raise ParseError(f"{origem}: {len(maps)} official maps in the file")
    body = text[maps[0].start() :]
    dated = _DATA.search(body)
    if dated is None or dated.group(2).lower() not in MESES:
        raise ParseError(f"{origem}: the map does not say which referendum it is of")
    try:
        found = date(int(dated.group(3)), MESES[dated.group(2).lower()], int(dated.group(1)))
    except ValueError as error:
        raise ParseError(f"{origem}: the map names a day that does not exist") from error
    if found != data_ato:
        raise ParseError(f"{origem}: the map is of {found.isoformat()}, not {data_ato.isoformat()}")
    notas = {"apuramento": "definitivo", "nota mapa": f"Mapa Oficial n.º {maps[0].group(1)}"}
    rows = _figuras(body)
    regional = body.find(REGIONAL)
    if regional >= 0:
        question = _PERGUNTA.search(body)
        if question is None or question.start() > regional:
            raise ParseError(f"{origem}: the question put to the whole country is missing")
        notas["nota pergunta"] = " ".join(question.group(1).split())
        notas["nota regional"] = NOTA_REGIONAL
        national = [line for position, line in rows if position < regional]
        if len(national) != 1 or len(rows) < 2:
            raise ParseError(f"{origem}: {len(national)} rows for the question put to the country")
        line = national[0]
    elif len(rows) == 1:
        line = rows[0][1]
    else:
        raise ParseError(f"{origem}: {len(rows)} rows of figures in the map")
    inscritos, votantes, brancos, nulos, sim, nao = _linha(line, origem)
    parsed = Parsed(notas=notas)
    parsed.resultados.append(
        Resultado(
            ato_id=ato_id,
            orgao=orgao,
            codigo="",
            nivel="pais",
            nome=NOME,
            nome_pai=None,
            inscritos=inscritos,
            votantes=votantes,
            brancos=brancos,
            nulos=nulos,
            mandatos=None,
            mensagem=None,
            fonte_local=origem,
        )
    )
    parsed.opcoes.extend(
        ResultadoOpcao(
            ato_id=ato_id,
            orgao=orgao,
            codigo="",
            nivel="pais",
            sigla=opcao,
            denominacao=None,
            votos=votos,
            mandatos=None,
            fonte_local=origem,
        )
        for opcao, votos in zip(OPCOES, (sim, nao), strict=True)
    )
    return parsed
