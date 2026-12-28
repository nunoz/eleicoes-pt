"""Parser for the CNE table of results of a European election by constituency.

For the elections since 1999 the Comissão Nacional de Eleições publishes one
page with the figures of the minutes of the general count: a row for each
district, each autonomous region and the vote abroad, and the total. It is the
definitive count, and the only official one of the vote abroad until 2004.

The page is a table without lines, read as text. What the reader relies on:

* The lists are the columns after the turnout, in the order of the header. A
  sigla the header cuts in two ("PCP- PEV", "PPD/PSD. CDS-PP") is joined; the
  number of siglas must then be the number of figures of every row.
* A name cut over two lines is joined until the figures start.
* Every row must add up (blank, null and votes of the lists are the voters;
  voters and abstention are the electors), and every column must add up to the
  total printed. A row that does not is an error, not a warning: nothing else
  would show that a figure went to the wrong column.

The page has no seats. Abstention, valid votes and the subtotal without the
vote abroad are checked and not loaded (ADR 0029).
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date

from eleicoes_pt.cne_eleitos_regionais import linhas_do_texto
from eleicoes_pt.cne_mapa_al_eleitos import texto_das_paginas
from eleicoes_pt.model import Parsed, ParseError, Resultado, ResultadoOpcao, forma

MAX_LINHAS_DO_NOME = 3
MAX_LISTAS = 40
DISTRITOS = 18

# The figures before the lists, in the ways the headers write them.
_FIGURAS = (
    ("Eleitores inscritos", "inscritos"),
    ("Abstenções", "abstencao"),
    ("Absten- ções", "abstencao"),
    ("Votantes", "votantes"),
    ("Votos brancos", "brancos"),
    ("Votos nulos", "nulos"),
    ("Votos validamente expressos", "validos"),
)
_OBRIGATORIAS = frozenset({"inscritos", "votantes", "brancos", "nulos"})
_CABECALHO = re.compile(r"^Distrito(?:/RA)?\s(?=Eleitores)")
_ORIGEM = "Dados constantes da ata de apuramento geral"
_LINHA = re.compile(r"(?P<nome>[^\d]*?(?:PE ?\d{4})?)\s?(?P<numeros>\d{1,8}(?: \d{1,8})+)")
_SIGLA = re.compile(r"[A-Z][A-Z./-]*")
_INICIAIS = re.compile(r"(?:[A-Z]\.)+")  # "B.E." ends with a stop of its own
_TOTAL = re.compile(r"Total PE ?(\d{4})", re.IGNORECASE)
_SUBTOTAL = "Nacional"
_REGIOES = {"RA Madeira", "RA Açores"}

NOTA = (
    "Resultados por distrito, região autónoma e estrangeiro, da ata do apuramento geral. O "
    "ficheiro não tem os mandatos."
)


@dataclass(frozen=True, slots=True)
class _Circulo:
    nome: str
    figuras: dict[str, int]
    votos: tuple[int, ...]
    where: str

    def valores(self) -> tuple[int, ...]:
        return (*self.figuras.values(), *self.votos)


def _siglas(text: str, where: str) -> list[str]:
    """Return the lists of a header, with those cut at a sign joined again."""
    found: list[str] = []
    for word in text.split():
        if not _SIGLA.fullmatch(word):
            raise ParseError(f"{where}: not a sigla: {forma(word)}")
        cut = bool(found) and (
            found[-1].endswith(("-", "/"))
            or (found[-1].endswith(".") and not _INICIAIS.fullmatch(found[-1]))
        )
        if cut:
            found[-1] += word
        else:
            found.append(word)
    if not found or len(found) > MAX_LISTAS or len(set(found)) != len(found):
        raise ParseError(f"{where}: {len(found)} lists in the header, or one repeated")
    return found


def _colunas(header: str, where: str) -> tuple[list[str], list[str]]:
    """Return the figures of the turnout and the lists, in the order of the header."""
    rest = _CABECALHO.sub("", header)
    figures: list[str] = []
    while True:
        match = next(((t, k) for t, k in _FIGURAS if rest.startswith(f"{t} ")), None)
        if match is None:
            break
        rest = rest.removeprefix(match[0]).strip()
        figures.append(match[1])
    if len(set(figures)) != len(figures) or not set(figures) >= _OBRIGATORIAS:
        raise ParseError(f"{where}: unexpected figures of the turnout in the header")
    return figures, _siglas(rest, where)


def _linhas(
    rows: Sequence[tuple[str, str]], figures: Sequence[str], lists: int
) -> Iterator[_Circulo]:
    """Yield the rows of the table, each with its whole name."""
    before: list[str] = []
    for line, where in rows:
        match = _LINHA.fullmatch(line)
        if match is None:
            before.append(line)
            if len(before) > MAX_LINHAS_DO_NOME or re.search(r"\d", line):
                raise ParseError(f"{where}: not a row of the table: {forma(line)}")
            continue
        numbers = [int(text) for text in match["numeros"].split()]
        if len(numbers) != len(figures) + lists:
            raise ParseError(f"{where}: {len(numbers)} figures for {len(figures) + lists} columns")
        name = " ".join([*before, match["nome"].strip()]).strip()
        before = []
        turnout = dict(zip(figures, numbers, strict=False))
        yield _Circulo(name, turnout, tuple(numbers[len(figures) :]), where)
    if before:
        raise ParseError(f"{rows[-1][1]}: a name without figures")


def _conferir_linha(row: _Circulo) -> None:
    f = row.figuras
    valid = sum(row.votos)
    if f["brancos"] + f["nulos"] + valid != f["votantes"]:
        raise ParseError(f"{row.where}: the votes do not add up to the voters")
    if f.get("validos", valid) != valid:
        raise ParseError(f"{row.where}: the votes do not add up to the valid votes")
    if f["votantes"] + f.get("abstencao", f["inscritos"] - f["votantes"]) != f["inscritos"]:
        raise ParseError(f"{row.where}: voters and abstention are not the electors")


def _conferir_colunas(parts: Sequence[_Circulo], total: _Circulo) -> None:
    added = tuple(sum(column) for column in zip(*(p.valores() for p in parts), strict=True))
    if added != total.valores():
        wrong = sum(a != b for a, b in zip(added, total.valores(), strict=True))
        raise ParseError(f"{total.where}: {wrong} columns do not add up to this row")


def _separar(rows: Sequence[_Circulo], ano: int, origem: str) -> list[tuple[str, _Circulo]]:
    """Return each row with its level, after checking the rows and the columns."""
    levels: dict[str, list[_Circulo]] = {
        level: [] for level in ("distrito", "regiao", "pais", "estrangeiro", "total")
    }
    for row in rows:
        _conferir_linha(row)
        total = _TOTAL.fullmatch(row.nome)
        if total is not None and int(total[1]) != ano:
            raise ParseError(f"{row.where}: the total of another election")
        level = (
            "total"
            if total is not None
            else "regiao"
            if row.nome in _REGIOES
            else {"Estrangeiro": "estrangeiro", _SUBTOTAL: "pais"}.get(row.nome, "distrito")
        )
        levels[level].append(row)
    counts = {level: len(found) for level, found in levels.items()}
    country = counts.pop("pais")
    if country > 1 or counts != {
        "distrito": DISTRITOS,
        "regiao": len(_REGIOES),
        "estrangeiro": 1,
        "total": 1,
    }:
        raise ParseError(f"{origem}: not the constituencies of a European election: {counts}")
    inside = [*levels["distrito"], *levels["regiao"]]
    _conferir_colunas([*inside, *levels["estrangeiro"]], levels["total"][0])
    for subtotal in levels["pais"]:
        _conferir_colunas(inside, subtotal)
    return [(level, row) for level, found in levels.items() for row in found]


def parse_quadro(
    conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Return the results by constituency of a European election."""
    if orgao != "PE":
        raise ParseError(f"{origem}: a table of results of {orgao}")
    textos = texto_das_paginas(conteudo, origem)
    lines = list(linhas_do_texto(textos, origem))
    start = [n for n, (line, _) in enumerate(lines) if _CABECALHO.match(line)]
    if len(start) != 1 or not any(line.startswith(_ORIGEM) for line, _ in lines[: start[0]]):
        raise ParseError(f"{origem}: not the table of the minutes of the general count")
    header, where = lines[start[0]]
    figures, siglas = _colunas(header, where)
    parsed = Parsed(notas={"apuramento": "definitivo", "nota resultados": NOTA})
    circulos = list(_linhas(lines[start[0] + 1 :], figures, len(siglas)))
    for level, row in _separar(circulos, data_ato.year, origem):
        # The country and the total have names of their own in every source.
        code = "TOTAL" if level == "total" else row.nome
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=code,
                nivel=level,
                nome="Total" if level == "total" else row.nome,
                nome_pai=None,
                inscritos=row.figuras["inscritos"],
                votantes=row.figuras["votantes"],
                brancos=row.figuras["brancos"],
                nulos=row.figuras["nulos"],
                mandatos=None,
                mensagem=None,
                fonte_local=row.where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id=ato_id,
                orgao=orgao,
                codigo=code,
                nivel=level,
                sigla=sigla,
                denominacao=None,
                votos=votes,
                mandatos=None,
                fonte_local=row.where,
            )
            for sigla, votes in zip(siglas, row.votos, strict=True)
        )
    return parsed
