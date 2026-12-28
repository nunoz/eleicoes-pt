"""The CNE's official maps of national elections: results, deputies and president elected.

Three kinds of file, all published in the Diário da República:

* **Assembleia da República** (1999 to 2019): the deputies elected, by
  constituency and list, each list with the number of them. The results of
  these acts come from the spreadsheets of the CNE (``cne_quadro_ar``) and are
  not read here.
* **Parlamento Europeu**: a table with the electors, the voters and the votes,
  percentage and seats of each list, and the deputies elected by list. Some
  acts have the names in a file of their own (``parse_relacao``).
* **Presidente da República**: the same table by candidate and the line
  ``Candidato eleito:``. Until 2016 it is one row across the page, read by
  where the file draws each figure and name.

All totals are national, the vote abroad included. Every percentage printed is
checked against the votes it is of, and every number of deputies against the
names; a file that does not add up fails.

A declaration may correct the map: "onde se lê «X» deve ler-se «Y»". It is a
second file of the same source, and each correction must find exactly what it
says is wrong (ADR 0029).

No message quotes a name: a line that is not understood is described by its
place and its shape.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise

from eleicoes_pt.cne_eleitos_regionais import (
    MAX_LINHA,
    ListaDeEleitos,
    Relacao,
    linhas_do_texto,
    notas_dos_eleitos,
    validar_nome,
)
from eleicoes_pt.cne_mapa_al_eleitos import texto_das_paginas
from eleicoes_pt.cne_mapa_al_quadros import linhas
from eleicoes_pt.model import (
    Eleito,
    Lugar,
    Parsed,
    ParseError,
    Presidente,
    Resultado,
    ResultadoOpcao,
    forma,
)
from eleicoes_pt.pdf_celulas import Celula, celulas_das_paginas
from eleicoes_pt.sgmai_al import MESES

CODIGO_TOTAL = "TOTAL"
DEPUTADOS = 230
CIRCULOS = 22
# The members of the Parlamento Europeu elected in Portugal, act by act (Lei n.º 14/87 and
# the decisions that changed the number): the maps do not all print the total.
DEPUTADOS_PE = {
    1987: 24,
    1989: 24,
    1994: 25,
    1999: 25,
    2004: 24,
    2009: 22,
    2014: 21,
    2019: 21,
    2024: 21,
}
# Acts whose deputies another source of the act already names.
PE_SO_RESULTADOS = frozenset({1999, 2019, 2024})
PE_NOMES_ANTES = frozenset({2004})  # the deputies come before the table of results
SALTO = 330.0
MAX_LISTAS = 30
MAX_LINHAS_DE_UMA_PECA = 4
MAX_NOTA = 4000
TOLERANCIA = 0.0101  # of a percentage printed with two places, which some maps cut short

_DATA = re.compile(r"realizad[ao]s?em(\d{1,2})(?:\.?[ºo])?de([a-zç]+)de(\d{4})", re.IGNORECASE)
_NUMERO = re.compile(r"\d{1,3}(?:[ .]\d{3})+|\d{1,7}")
_PERCENTAGEM = re.compile(r"\d{1,3}(?:,\d{1,2})?")
_GUIA = re.compile(r"(?:\s\.){2,}|\s?\.{3,}")
_TRACOS = frozenset("–—-")
_LINHA = re.compile(
    r"(?P<nome>\D.*?)\s(?P<votos>\d{1,3}(?:[ .]\d{3})+|\d{1,7})"
    r"(?P<cauda>(?:\s(?:\d{1,3},\d{2}|\d{1,2}|[–—-]))*)"
)
_JORNAL = re.compile(
    r"di[aá]rio\s*da\s*rep[uú]blica|^www\.dre|^\d+/\d+$|^N\.\s?[oº]\s?\d+(?:$|.*\bPág)|"
    r"^\d{2}-\d{2}-\d{4}$|^(?:SUPLEMENTO\s)?1\.ª série$|^Mapa Oficial n\.",
    re.IGNORECASE,
)
_AFLUENCIA = {
    "eleitoresinscritos": "inscritos",
    "inscritos": "inscritos",
    "votantes": "votantes",
    "votosembranco": "brancos",
    "votosbrancos": "brancos",
    "brancos": "brancos",
    "votosnulos": "nulos",
    "nulos": "nulos",
    "votosvalidamenteexpressos": "validos",
    "votosval.exp.(vve)": "validos",
}
_TITULOS_DO_QUADRO = re.compile(
    r"^(?:Total\s(?:Percentagem|%)|Resultados?\sTotal|Partidos e coligações|Abstenção\b)",
    re.IGNORECASE,
)
_FIM_DO_QUADRO = re.compile(r"^(?:%\s?[—–-]|\(\*\)|Relação dos|Total\s?\d)", re.IGNORECASE)
# What the journal prints under its last page, where the table of 2004 goes on in a second column.
_FICHA_DO_JORNAL = re.compile(r"^Toda\s?a\s?correspondência\s?sobre\s?assinaturas", re.IGNORECASE)
_CABECA_DA_COLUNA = re.compile(r"^Total\sPercentagem\sMandatos$")
_INICIO_DO_QUADRO = re.compile(r"^(?:Eleitores\s)?inscritos\b.*\d{3}", re.IGNORECASE)
_COMISSAO = re.compile(r"^Comissão\s?Nacional\s?de\s?Eleições,", re.IGNORECASE)
_ELEITO = re.compile(r"^Candidato eleito:\s?(\S.*?)\.?$")
_CONCORRENTES = re.compile(r"^São concorrentes ao segundo sufrágio")
_LETRAS = r"[A-ZÀ-Ý][A-Z./-]*(?: [A-Z.]+)*"
_COM_SIGLA = re.compile(rf"(?P<nome>\S.*?)\s?\((?P<sigla>{_LETRAS})\)")
_SIGLA_NO_FIM = re.compile(rf"(?P<nome>\S.*)\s[—–-]\s(?P<sigla>{_LETRAS})")
# The heading of a list of deputies of the Parlamento Europeu, in the ways the files write it.
_LISTA_COM_TRACO = re.compile(
    rf"(?P<sigla>{_LETRAS})\s[–—]\s[A-ZÀ-Ý][^()]*?(?:\s?\((?P<n>\d{{1,2}})\)\s?:)?"
)
_LISTA_COM_SIGLA = re.compile(rf"[A-ZÀ-Ý].*\((?P<sigla>{_LETRAS})\)\s?:?")
_SIGLA_CORTADA = re.compile(r"\([A-Z./-]{1,30}-$")
_CIRCULO = re.compile(r"^(\d{1,2})\s*[—–-]\s*C[ií]rculo\b", re.IGNORECASE)
_REGIAO = re.compile(r"^Região Autónoma d(?:a|os) ")
_CORRECAO_DE_NOME = re.compile(
    r"eleitos pel[oa] (?P<sigla>\S+) ?[—–-] ?[^,«»]{1,80}, no círculo d[eoa]s? (?P<circulo>[^,«»]{1,40}), "
    r"onde se lê «(?P<antes>[^«»]{1,120})» deve ler-se «(?P<depois>[^«»]{1,120})»"
)
_CORRECAO_DE_VOTANTES = re.compile(
    r"No total de votantes, onde se lê «(?P<antes>[\d ]{1,12})» deve ler-se «(?P<depois>[\d ]{1,12})»"
)

# The map of 2024 names the lists and gives no sigla in its table: those of the sheets of the
# same act, each for the name under which the map prints the list (ADR 0029).
SIGLAS_2024 = {
    "LIVRE": "L",
    "Bloco de Esquerda": "B.E.",
    "Movimento Alternativa Socialista": "MAS",
    "Iniciativa Liberal": "IL",
    "PESSOAS-ANIMAIS-NATUREZA": "PAN",
    "Partido da Terra": "MPT",
    "Reagir Incluir Reciclar": "R.I.R.",
    "ALTERNATIVA DEMOCRÁTICA NACIONAL": "ADN",
    "CHEGA": "CH",
    "AD — ALIANÇA DEMOCRÁTICA": "PPD/PSD.CDS-PP.PPM",
    "Volt Portugal": "VP",
    "Ergue-te": "E",
    "Partido Socialista": "PS",
    "CDU — Coligação Democrática Unitária": "PCP-PEV",
    "NOVA DIREITA": "ND",
    "Partido Trabalhista Português": "PTP",
    "Nós, Cidadãos!": "NC",
}

NOTA_SEGUNDO_SUFRAGIO = (
    "Nenhum candidato teve mais de metade dos votos: o mapa nomeia os dois concorrentes ao "
    "segundo sufrágio, que é outro ato."
)
NOTA_TOTAL = (
    "O mapa oficial só dá o total nacional, sem o dividir por território. As percentagens "
    "impressas servem para conferir a leitura e não são carregadas."
)


@dataclass(slots=True)
class _Linha:
    nome: str
    votos: int
    percentagens: list[float]
    mandatos: int | None
    where: str


@dataclass(slots=True)
class _Quadro:
    afluencia: dict[str, _Linha] = field(default_factory=dict[str, _Linha])
    listas: list[_Linha] = field(default_factory=list[_Linha])


def _numero(text: str) -> int:
    return int(re.sub(r"[ .]", "", text))


def _percentagem(text: str) -> float:
    return float(text.replace(",", "."))


def verificar_data(textos: Sequence[str], dia: date, origem: str) -> None:
    """Check that the file says it is of the election of that day."""
    joined = "".join("".join(textos).split())
    found = {
        (int(year), MESES.get(month.lower()), int(day))
        for day, month, year in _DATA.findall(joined)
    }
    if (dia.year, dia.month, dia.day) not in found:
        raise ParseError(f"{origem}: the map does not say it is of {dia.isoformat()}")


def _juntar(before: str, line: str) -> str:
    """Join two lines of one entry: a word cut by a hyphen, or a sigla cut at a sign."""
    if before.endswith("-") and line.startswith("-"):
        return before + line[1:]
    if before.endswith("-") and line[:1].islower():
        return before[:-1] + line
    if before.endswith(("/", "-")):
        return before + line
    return f"{before} {line}".strip()


def _entrada(text: str, where: str) -> _Linha | None:
    """Return the entry a text is, or None where its figures are still to come."""
    match = _LINHA.fullmatch(text)
    if match is None:
        return None
    tail = [part for part in match["cauda"].split() if part not in _TRACOS]
    seats = int(tail.pop()) if tail and "," not in tail[-1] else None
    if any("," not in part for part in tail):
        raise ParseError(f"{where}: figures out of their place: {forma(text)}")
    return _Linha(
        match["nome"].strip(),
        _numero(match["votos"]),
        [_percentagem(p) for p in tail],
        seats,
        where,
    )


def _linhas_do_quadro(rows: Sequence[tuple[str, str]]) -> Iterator[tuple[int, str, str]]:
    """Yield the lines from the first of the table on, without what the journal prints around them."""
    started = outside = False
    for index, (line, where) in enumerate(rows):
        started = started or _INICIO_DO_QUADRO.match(line) is not None
        if started and _FICHA_DO_JORNAL.match(line):
            outside = True
        elif _CABECA_DA_COLUNA.match(line):
            outside = False
        if started and not (outside or _JORNAL.search(line) or _TITULOS_DO_QUADRO.match(line)):
            yield index, line, where


def _ler_quadro(rows: Sequence[tuple[str, str]], origem: str) -> tuple[_Quadro, int]:
    """Read the table printed as a list, and say after which line it ends."""
    quadro = _Quadro()
    pending, taken = "", 0
    started = any(_INICIO_DO_QUADRO.match(line) for line, _ in rows)
    for index, line, where in _linhas_do_quadro(rows):
        text = " ".join(_GUIA.sub(" ", line).split())
        if (
            _FIM_DO_QUADRO.match(text)
            or text.endswith("):")
            or (quadro.listas and _COMISSAO.match(text))
        ):
            if pending:
                raise ParseError(f"{where}: an entry of the table without its votes")
            _conferir_quadro(quadro, origem)
            return quadro, index
        pending, taken = _juntar(pending, text), taken + 1
        if taken > MAX_LINHAS_DE_UMA_PECA:
            raise ParseError(f"{where}: an entry of the table that does not end: {forma(line)}")
        row = _entrada(pending, where)
        if row is None:
            continue
        pending, taken = "", 0
        name = _AFLUENCIA.get("".join(row.nome.lower().split()).rstrip("."))
        if name is None:
            quadro.listas.append(row)
        elif name in quadro.afluencia:
            raise ParseError(f"{where}: a figure for the second time")
        else:
            quadro.afluencia[name] = row
        if len(quadro.listas) > MAX_LISTAS:
            raise ParseError(f"{where}: more lists than a national election has")
    raise ParseError(f"{origem}: a table that does not end" if started else f"{origem}: no table")


def _conferir_quadro(quadro: _Quadro, origem: str) -> None:
    """Check the figures against one another: every percentage is of one same total."""
    if not {"inscritos", "votantes", "brancos", "nulos"} <= set(quadro.afluencia):
        raise ParseError(f"{origem}: a table without its electors, voters, blank or null votes")
    if len(quadro.listas) < 2 or len({x.nome for x in quadro.listas}) != len(quadro.listas):
        raise ParseError(f"{origem}: a table without its lists, or with one twice")
    votantes = quadro.afluencia["votantes"].votos
    electors = quadro.afluencia["inscritos"].votos
    cast = sum(x.votos for x in quadro.listas)
    if not (electors and votantes and cast):
        raise ParseError(f"{origem}: a table without electors, voters or votes")
    valid = quadro.afluencia.get("validos")
    if valid is not None and valid.votos != cast:
        raise ParseError(f"{origem}: {cast} votes in lists, not the {valid.votos} printed")
    # The maps give the share of the voters until 2014 and of the valid votes since.
    if not any(
        all(
            len(x.percentagens) == 1
            and abs(100 * x.votos / total - x.percentagens[0]) <= TOLERANCIA
            for x in quadro.listas
        )
        for total in (votantes, cast)
    ):
        raise ParseError(f"{origem}: percentages that are not those of the votes printed")
    turnout = quadro.afluencia["votantes"].percentagens
    if len(turnout) != 1 or abs(100 * votantes / electors - turnout[0]) > TOLERANCIA:
        raise ParseError(f"{origem}: a turnout that is not that of the voters printed")


def _lugar_total(orgao: str, origem: str) -> Lugar:
    return Lugar(orgao, "total", CODIGO_TOTAL, "Total", None, "", origem)


def _resultado(
    quadro: _Quadro, ato_id: str, orgao: str, mandatos: int | None, mensagem: str | None
) -> Resultado:
    turnout = {name: row.votos for name, row in quadro.afluencia.items()}
    return Resultado(
        ato_id=ato_id,
        orgao=orgao,
        codigo=CODIGO_TOTAL,
        nivel="total",
        nome="Total",
        nome_pai=None,
        inscritos=turnout["inscritos"],
        votantes=turnout["votantes"],
        brancos=turnout["brancos"],
        nulos=turnout["nulos"],
        mandatos=mandatos,
        mensagem=mensagem,
        fonte_local=quadro.afluencia["inscritos"].where,
    )


def _opcao(
    row: _Linha, ato_id: str, orgao: str, sigla: str, denominacao: str | None
) -> ResultadoOpcao:
    return ResultadoOpcao(
        ato_id=ato_id,
        orgao=orgao,
        codigo=CODIGO_TOTAL,
        nivel="total",
        sigla=sigla,
        denominacao=denominacao,
        votos=row.votos,
        mandatos=row.mandatos,
        fonte_local=row.where,
    )


# Assembleia da República


def _ler_deputados(textos: Sequence[str], origem: str) -> list[ListaDeEleitos]:
    """Read the deputies: the list ends with the last deputy of the last constituency."""
    relacao = Relacao(max_eleitos=DEPUTADOS, max_circulos=CIRCULOS)
    for line, where in linhas_do_texto(textos, origem):
        opening = _CIRCULO.match(line)
        if opening is not None:
            if int(opening[1]) != len(relacao.circulos) + 1:
                raise ParseError(f"{where}: a constituency out of its order")
        elif not relacao.circulos or line.startswith("(*)") or _JORNAL.search(line):
            continue
        elif len(relacao.circulos) == CIRCULOS and relacao.circulo_completo():
            break
        relacao.linha(line, where)
    relacao.conferir(origem)
    elected = sum(len(lista.nomes) for lista in relacao.listas)
    if (len(relacao.circulos), elected) != (CIRCULOS, DEPUTADOS):
        raise ParseError(f"{origem}: {elected} deputies in {len(relacao.circulos)} constituencies")
    if None in relacao.circulos.values():
        raise ParseError(f"{origem}: a constituency that does not say how many it elects")
    return relacao.listas


def _nivel(number: int) -> str:
    """Return the level of a constituency by its place in the list of the electoral law."""
    return "distrito" if number <= 18 else "regiao" if number <= 20 else "continente"


def _deputados(listas: Sequence[ListaDeEleitos], ato_id: str, origem: str) -> Parsed:
    parsed = Parsed()
    codes: dict[str, str] = {}
    for lista in listas:
        name = _REGIAO.sub("", lista.circulo or "")
        if name not in codes:
            number = len(codes) + 1
            codes[name] = f"{number:02d}"
            parsed.lugares.append(
                Lugar("AR", _nivel(number), codes[name], name, None, "", lista.where)
            )
        parsed.eleitos.extend(
            Eleito(
                ato_id=ato_id,
                orgao="AR",
                codigo=codes[name],
                sigla=lista.sigla,
                ordem=number,
                nome=person,
                fonte_local=lista.where,
                nivel=_nivel(int(codes[name])),
            )
            for number, person in enumerate(lista.nomes, start=1)
        )
    if len(codes) != CIRCULOS:
        raise ParseError(f"{origem}: constituencies that no list has elected in")
    return parsed


# Parlamento Europeu


def _abrir_lista(line: str, where: str) -> ListaDeEleitos | None:
    """Return the list a line heads, with -1 where it does not say how many it elected."""
    match = _LISTA_COM_TRACO.fullmatch(line)
    if match is not None:
        return ListaDeEleitos(None, match["sigla"], int(match["n"] or -1), where)
    match = _LISTA_COM_SIGLA.fullmatch(line)
    return None if match is None else ListaDeEleitos(None, match["sigla"], -1, where)


def ler_deputados_europeus(
    rows: Sequence[tuple[str, str]], total: int, origem: str
) -> list[ListaDeEleitos]:
    """Read the names under each list until the number the country elects is reached."""
    listas: list[ListaDeEleitos] = []
    pending = ""
    for line, where in rows:
        if _JORNAL.search(line):
            continue
        if sum(len(lista.nomes) for lista in listas) == total:
            break
        text = _juntar(pending, line)
        pending = ""
        opened = _abrir_lista(text, where)
        if opened is not None:
            if any(lista.sigla == opened.sigla for lista in listas):
                raise ParseError(f"{where}: a list for the second time")
            if len(listas) == MAX_LISTAS:
                raise ParseError(f"{where}: more lists than a national election has")
            listas.append(opened)
        elif text.startswith("Pela lista") or _SIGLA_CORTADA.search(text):
            pending = text  # its sigla is, or ends, in the next line
        elif listas:
            listas[-1].nomes.append(validar_nome(text, where))
    _conferir_deputados(listas, total, origem)
    return listas


def _conferir_deputados(listas: Sequence[ListaDeEleitos], total: int, origem: str) -> None:
    found = sum(len(lista.nomes) for lista in listas)
    if found != total:
        raise ParseError(f"{origem}: {found} deputies, not {total}")
    for lista in listas:
        if lista.esperados not in (-1, len(lista.nomes)) or not lista.nomes:
            raise ParseError(
                f"{lista.where}: {len(lista.nomes)} names for the {lista.esperados} a list elected"
            )


def _eleitos_europeus(listas: Sequence[ListaDeEleitos], ato_id: str) -> list[Eleito]:
    return [
        Eleito(ato_id, "PE", CODIGO_TOTAL, lista.sigla, number, name, lista.where, "total")
        for lista in listas
        for number, name in enumerate(lista.nomes, start=1)
    ]


def _lista_europeia(row: _Linha, ano: int) -> tuple[str, str | None]:
    """Return the sigla and the name of a list of the table."""
    if ano == 2024:
        sigla = SIGLAS_2024.get(row.nome)
        if sigla is None:
            raise ParseError(f"{row.where}: a list the reader has no sigla for")
        return sigla, row.nome
    # The first point of the line of points that leads to the votes may touch the sigla.
    printed = row.nome if row.nome.count(".") > 1 else row.nome.removesuffix(".")
    match = (_SIGLA_NO_FIM if ano in (2014, 2019) else _COM_SIGLA).fullmatch(printed)
    if match is None:
        raise ParseError(f"{row.where}: a list without its sigla: {forma(row.nome)}")
    return match["sigla"], match["nome"]


def _parlamento_europeu(rows: list[tuple[str, str]], ato_id: str, ano: int, origem: str) -> Parsed:
    quadro, end = _ler_quadro(rows, origem)
    total = DEPUTADOS_PE[ano]
    # A list that elected no one has a dash, or nothing, in the column of the seats.
    for row in quadro.listas:
        row.mandatos = row.mandatos or 0
    if sum(row.mandatos or 0 for row in quadro.listas) != total:
        raise ParseError(f"{origem}: seats that do not add up to {total}")
    parsed = Parsed()
    parsed.resultados.append(_resultado(quadro, ato_id, "PE", None, None))
    seats: Counter[str] = Counter()
    for row in quadro.listas:
        sigla, name = _lista_europeia(row, ano)
        parsed.opcoes.append(_opcao(row, ato_id, "PE", sigla, name))
        seats[sigla] += row.mandatos or 0
    if ano in PE_NOMES_ANTES:
        start = next(n for n, (line, _) in enumerate(rows) if _INICIO_DO_QUADRO.match(line))
        names = rows[:start]
    else:
        names = [] if ano in PE_SO_RESULTADOS else rows[end:]
    if any(_abrir_lista(line, "") for line, _ in names):
        listas = ler_deputados_europeus(names, total, origem)
        if Counter({x.sigla: len(x.nomes) for x in listas}) != +seats:
            raise ParseError(f"{origem}: deputies that are not the seats of their lists")
        parsed.eleitos = _eleitos_europeus(listas, ato_id)
        parsed.notas |= notas_dos_eleitos(listas)
    return parsed


# Presidente da República


def _numeros(row: Sequence[Celula]) -> list[Celula]:
    """Return the cells of a row that count from 1, one after the other."""
    found: list[Celula] = []
    for cell in row:
        if cell.texto == str(len(found) + 1):
            found.append(cell)
        elif found:
            break
    return found


def _quadro_em_linha(page: Sequence[Celula], where: str) -> _Quadro:
    """Read the row across the page: the names stand over the votes of each candidate."""
    rows = list(linhas(page))
    heads = [(index, cells) for index, row in enumerate(rows) if len(cells := _numeros(row)) > 1]
    if len(heads) != 1 or len(heads[0][1]) > MAX_LISTAS:
        raise ParseError(f"{where}: no single row that numbers the candidates")
    centres = [(c.inicio + c.fim) / 2 for c in heads[0][1]]
    half = min(b - a for a, b in pairwise(centres)) / 2
    names = [""] * len(centres)
    for row in rows[heads[0][0] + 1 :]:
        texts = [c.texto for c in row]
        if any("%" in text for text in texts):
            continue
        if len(row) > len(centres) and all(
            _NUMERO.fullmatch(t) or _PERCENTAGEM.fullmatch(t) for t in texts
        ):
            return _quadro_dos_numeros(texts, names, where)
        for cell in row:
            middle = (cell.inicio + cell.fim) / 2
            near = [n for n, centre in enumerate(centres) if abs(middle - centre) < half]
            if near:
                names[near[0]] = f"{names[near[0]]} {cell.texto}".strip()
    raise ParseError(f"{where}: no row of votes under the candidates")


def _quadro_dos_numeros(texts: Sequence[str], names: Sequence[str], where: str) -> _Quadro:
    """Return the table of the row of figures: turnout, each candidate, the valid votes."""
    if len(texts) != 7 + 2 * len(names) or not all(names):
        raise ParseError(f"{where}: {len(texts)} figures for {len(names)} candidates")

    def entry(name: str, votes: str, share: str | None = None) -> _Linha:
        if not _NUMERO.fullmatch(votes) or (share and not _PERCENTAGEM.fullmatch(share)):
            raise ParseError(f"{where}: a figure out of its place: {forma(votes)}")
        return _Linha(name, _numero(votes), [_percentagem(share)] if share else [], None, where)

    quadro = _Quadro()
    quadro.afluencia = {
        "inscritos": entry("inscritos", texts[0]),
        "votantes": entry("votantes", texts[1], texts[2]),
        "brancos": entry("brancos", texts[3]),
        "nulos": entry("nulos", texts[4]),
        "validos": entry("validos", texts[-2]),
    }
    quadro.listas = [
        entry(name, votes, share)
        for name, votes, share in zip(names, texts[5:-2:2], texts[6:-2:2], strict=True)
    ]
    _conferir_quadro(quadro, where)
    return quadro


def _notas_impressas(rows: Sequence[tuple[str, str]], origem: str) -> dict[str, str]:
    """Return the remarks the map prints about its own figures."""
    notes: dict[str, str] = {}
    key = ""
    for line, _ in rows:
        if _JORNAL.search(line):
            continue
        if line.startswith(("Nota:", "Importa assinalar")):
            key = "nota mapa"
        elif _CONCORRENTES.match(line):
            # What follows are names, which a remark does not repeat.
            notes["nota segundo sufrágio"] = NOTA_SEGUNDO_SUFRAGIO
            key = ""
        elif _COMISSAO.match(line) or re.match(r"^(?:N\.\s?[ºo]|%)\s?\W", line):
            key = ""
        if key:
            notes[key] = _juntar(notes.get(key, ""), line)
            if len(notes[key]) > MAX_NOTA:
                raise ParseError(f"{origem}: a remark that does not end")
    return notes


def _presidente(rows: list[tuple[str, str]], quadro: _Quadro, ato_id: str, origem: str) -> Parsed:
    parsed = Parsed()
    parsed.notas |= _notas_impressas(rows, origem)
    message = "nota mapa" if "nota mapa" in parsed.notas else None
    parsed.resultados.append(_resultado(quadro, ato_id, "PR", None, message))
    for row in quadro.listas:
        row.nome = validar_nome(row.nome, row.where)
        parsed.opcoes.append(_opcao(row, ato_id, "PR", row.nome, row.nome))
    elected = [(m[1], where) for line, where in rows if (m := _ELEITO.match(line)) is not None]
    if len(elected) > 1:
        raise ParseError(f"{origem}: more than one candidate elected")
    second = "nota segundo sufrágio" in parsed.notas
    if bool(elected) == second:
        raise ParseError(f"{origem}: neither a candidate elected nor a second round, or both")
    if second and 2 * max(x.votos for x in quadro.listas) > sum(x.votos for x in quadro.listas):
        raise ParseError(f"{origem}: a second round with a candidate who has most of the votes")
    for name, where in elected:
        votes = {row.nome: row.votos for row in quadro.listas}
        if name not in votes or 2 * votes[name] <= sum(votes.values()):
            raise ParseError(f"{where}: the candidate elected has not most of the votes")
        parsed.presidentes.append(
            Presidente(ato_id, CODIGO_TOTAL, name, None, name, where, orgao="PR")
        )
    return parsed


def _linhas_das_celulas(page: Sequence[Celula], where: str) -> Iterator[tuple[str, str]]:
    for row in linhas(page):
        line = " ".join(cell.texto for cell in row)
        if len(line) > MAX_LINHA:
            raise ParseError(f"{where}: a line of {len(line)} characters")
        yield line, where


# Declarations


@dataclass(frozen=True, slots=True)
class Retificacao:
    """The declaration that corrects a map: its path and its bytes."""

    origem: str
    conteudo: bytes


def _retificar(parsed: Parsed, declaracao: Retificacao, dia: date) -> None:
    """Apply each correction where it says it is, and fail where it finds nothing to correct."""
    pages = texto_das_paginas(declaracao.conteudo, declaracao.origem)
    applied = 0
    for number, text in enumerate(pages, start=1):
        joined = re.sub(r"\s+", " ", text)
        # A word cut where its line ends, and the space the journal puts before a hyphen.
        joined = re.sub(r"(?<=\w)- (?=[a-zß-ÿ])", "", joined)
        joined = re.sub(r"(?<=\w) ?- ?-?(?=\w)", "-", joined)
        where = f"{declaracao.origem}#p{number}"
        for match in _CORRECAO_DE_NOME.finditer(joined):
            _corrigir_nome(parsed, match, where)
            applied += 1
        for match in _CORRECAO_DE_VOTANTES.finditer(joined):
            _corrigir_votantes(parsed, match, where)
            applied += 1
    if applied != 1:
        raise ParseError(f"{declaracao.origem}: {applied} corrections where there is one")
    verificar_data(
        [re.sub(r"(?i)parlamento europeu em", "realizada em", t) for t in pages],
        dia,
        declaracao.origem,
    )
    parsed.notas["nota retificação"] = (
        f"Uma declaração de retificação publicada no Diário da República ({declaracao.origem}) "
        "corrige um valor do mapa. Está carregado o valor corrigido, e a linha indica os dois "
        "ficheiros."
    )


def _corrigir_nome(parsed: Parsed, match: re.Match[str], where: str) -> None:
    codes = {x.codigo for x in parsed.lugares if x.nome == match["circulo"]}
    found = [
        index
        for index, person in enumerate(parsed.eleitos)
        if person.codigo in codes
        and person.sigla == match["sigla"]
        and person.nome == match["antes"]
    ]
    if len(found) != 1:
        raise ParseError(f"{where}: a correction for {len(found)} deputies of the map")
    person = parsed.eleitos[found[0]]
    parsed.eleitos[found[0]] = Eleito(
        person.ato_id,
        person.orgao,
        person.codigo,
        person.sigla,
        person.ordem,
        validar_nome(match["depois"], where),
        f"{person.fonte_local}; {where}",
        person.nivel,
    )


def _corrigir_votantes(parsed: Parsed, match: re.Match[str], where: str) -> None:
    (row,) = parsed.resultados
    if row.votantes != _numero(match["antes"]):
        raise ParseError(f"{where}: a correction of a number of voters the map does not have")
    parsed.resultados[0] = Resultado(
        **{name: getattr(row, name) for name in row.__slots__}
        | {"votantes": _numero(match["depois"]), "fonte_local": f"{row.fonte_local}; {where}"}
    )


# The two readers


def parse_mapa(
    conteudo: bytes,
    *,
    ato_id: str,
    data_ato: date,
    orgao: str,
    origem: str,
    retificacao: Retificacao | None = None,
) -> Parsed:
    """Return what the official map of a national election gives."""
    if orgao == "PR" and data_ato.year <= 2016:
        pages = celulas_das_paginas(conteudo, origem, SALTO, ascii_por_omissao=True)
        found = [
            (number, page)
            for number, page in enumerate(pages, start=1)
            if any(_ELEITO.match(line) for line, _ in _linhas_das_celulas(page, ""))
        ]
        if len(found) != 1:
            raise ParseError(f"{origem}: {len(found)} pages with a candidate elected")
        ((number, page),) = found
        rows = list(_linhas_das_celulas(page, f"{origem}#p{number}"))
        verificar_data([line for line, _ in rows], data_ato, origem)
        quadro = _quadro_em_linha(page, f"{origem}#p{number}")
        parsed = _presidente(rows, quadro, ato_id, origem)
    else:
        textos = texto_das_paginas(conteudo, origem)
        verificar_data(textos, data_ato, origem)
        rows = list(linhas_do_texto(textos, origem))
        if orgao == "AR":
            listas = _ler_deputados(textos, origem)
            parsed = _deputados(listas, ato_id, origem)
            parsed.notas |= notas_dos_eleitos(listas)
        elif orgao == "PE":
            parsed = _parlamento_europeu(rows, ato_id, data_ato.year, origem)
        elif orgao == "PR":
            quadro, _ = _ler_quadro(rows, origem)
            parsed = _presidente(rows, quadro, ato_id, origem)
        else:
            raise ParseError(f"{origem}: no map of {orgao} is read here")
    if parsed.resultados:
        parsed.notas |= {"apuramento": "definitivo", "nota total": NOTA_TOTAL}
    if retificacao is not None:
        _retificar(parsed, retificacao, data_ato)
    return parsed


def parse_relacao(
    conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Return the deputies to the Parlamento Europeu from the file that only names them."""
    if orgao != "PE":
        raise ParseError(f"{origem}: a list of deputies of {orgao}")
    textos = texto_das_paginas(conteudo, origem)
    verificar_data(textos, data_ato, origem)
    listas = ler_deputados_europeus(
        list(linhas_do_texto(textos, origem)), DEPUTADOS_PE[data_ato.year], origem
    )
    return Parsed(
        eleitos=_eleitos_europeus(listas, ato_id),
        lugares=[_lugar_total("PE", f"{origem}#p1")],
        notas=dict(notas_dos_eleitos(listas)),
    )
