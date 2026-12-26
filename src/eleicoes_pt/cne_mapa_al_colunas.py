"""Reader of those elected in the official map of local elections printed in columns.

The map of 2009 (Mapa Oficial n.º 1-A/2010) is one file of the Diário da
República. For each district it has three sections: the results, the
percentages and, under ``III — Eleitos``, those elected. Each organ is a block:
a heading with a code, the concelho, the freguesia and the organ, a row with
the sigla of each list, and under each sigla the names of its elected, one
list a column. A block with more lists than fit across the page goes on with
another row of siglas.

The text of a page runs the columns together, so the names are read by where
the file draws them (``pdf_celulas``): a cell belongs to the list whose sigla
starts where it starts. A name too long for its column goes on in the line
below, set in from the start of the column.

Only those elected are read. The codes of the headings are not trusted (the
map prints some of them wrong): each block carries the place of its heading in
the file, the names as printed and the code printed with them, and tying them
to territories is left to the build, as for the map of 2005. The marks that send a name or a heading to
the notes at the end of a district are counted and not kept.

The map prints some blocks in a way that does not say which list a name is of:
a name where a sigla should be, the names of two lists run together where the
first reaches the column of the second, a column that starts elsewhere. Such
a block is reported as not read and none of its names is kept; which blocks
those are is for the corrections of the act to confirm (ADR 0023).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from eleicoes_pt.cne_mapa_al import chave_sigla
from eleicoes_pt.cne_mapa_al_eleitos import forma, verificar_data
from eleicoes_pt.model import BlocoPorLer, Eleito, Lugar, Parsed, ParseError
from eleicoes_pt.pdf_celulas import ILEGIVEL_CHAR, Celula, celulas_das_paginas

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from datetime import date

# Points. Cells of one row are drawn within this of each other down the page.
MESMA_LINHA = 2.5
# A cell starts a column when it starts within this of the sigla of the column.
ALINHADO = 1.5
# The rest of a name too long for its column is set in by this much.
RECUO = (4.0, 12.0)
# A name goes on in the line right below it; a new row of siglas is set further down.
PERTO = 10.5
# A name ends at least this far before the next column: one that does not has run into
# the name of the next list, which the map then prints right after it.
ANTES = 2.0

# What stops a block from being read, as ``BlocoPorLer.motivo`` gives it.
SEM_LINHAS = "sem-linhas"  # nothing under the heading
SIGLAS = "siglas"  # a row of siglas with a cell that is no sigla, or with one twice
FORA_DE_COLUNA = "fora-de-coluna"  # text that starts where no column does
NOMES_JUNTOS = "nomes-juntos"  # a cell that runs into the next column: two names, not parted
NOME = "nome"  # a cell that is neither a name nor the rest of one
LISTA_SEM_NOMES = "lista-sem-nomes"  # a sigla with no name under it
MOTIVOS = (SEM_LINHAS, SIGLAS, FORA_DE_COLUNA, NOMES_JUNTOS, NOME, LISTA_SEM_NOMES)

_JORNAL = "Diário da República"
_SECCAO = re.compile(r"^(I|II|III|IV) — ")
_ELEITOS = re.compile(r"^III — eleitos$", re.IGNORECASE)
_DISTRITO = re.compile(r"^(\d{6}) — (\S.*)$")
_CODIGO = re.compile(r"^\d{6}$")
_COM_CODIGO = re.compile(r"^\d{6}\b")
_ORGAO = re.compile(r"^(CM|AM|AF)(?: ?\((\d)\))?$")
_COLUNAS = ["CÓD", "CONC", "FREG", "ÓRG"]
_FIM = {"Observações:", "ANEXO"}
# The sigla of a list, or those of a coalition with points between them.
_SIGLA = re.compile(r"^[^\s()]{1,12}(?: \. [^\s()]{1,12})*$")
_MARCA = re.compile(r"^(.*\S) ?\(\d\)$")
_SO_MARCA = re.compile(r"^\(\d\)$")
# Two words or more; a hyphen may end the line of a name that goes on in the next.
_NOME = re.compile(r"^[^\W\d_][^\W_]*(?:[ .,'’´`-]+[^\W_]+\.?)+-?$")
_RESTO = re.compile(r"^-?[^\W_]+\.?(?:[ .,'’´`-]+[^\W_]+\.?)*-?$")


class _Falha(Exception):
    """A block cannot be read; the argument is one of ``MOTIVOS``."""


@dataclass(slots=True)
class _Nome:
    texto: str
    where: str
    linha: float


@dataclass(slots=True)
class _Bloco:
    """The names under one heading: an organ of a concelho or of a freguesia."""

    orgao: str
    codigo: str
    where: str
    rotulo: str  # the code and the organ of the heading, as printed
    # The row of siglas being filled: where each column starts, and its sigla.
    colunas: list[tuple[float, str]] = field(default_factory=list[tuple[float, str]])
    listas: dict[str, list[_Nome]] = field(default_factory=dict[str, list[_Nome]])
    # The last name of each column of the row of siglas being filled.
    ultimo: dict[int, _Nome] = field(default_factory=dict[int, _Nome])
    # Words alone on a line that were taken as the rest of the name above.
    soltas: list[str] = field(default_factory=list[str])
    # Siglas that a row of one cell at the top of a page gave, where a word may be the rest of
    # a name of the page before.
    duvidosas: list[str] = field(default_factory=list[str])
    linha: float = 0.0  # the last row taken
    topo: bool = False  # no row of the block was taken yet on the page being read
    falha: str | None = None


@dataclass(slots=True)
class _Estado:
    origem: str
    em_eleitos: bool = False
    distrito: tuple[str, str] | None = None  # code and name, as the title prints them
    bloco: _Bloco | None = None
    blocos: list[_Bloco] = field(default_factory=list[_Bloco])
    lugares: list[Lugar] = field(default_factory=list[Lugar])
    concelhos: dict[tuple[str, str], str] = field(default_factory=dict[tuple[str, str], str])
    orgaos: dict[tuple[str, str], list[str]] = field(
        default_factory=dict[tuple[str, str], list[str]]
    )
    freguesias: set[tuple[str, str]] = field(default_factory=set[tuple[str, str]])
    impressos: Counter[tuple[str, str]] = field(default_factory=Counter[tuple[str, str]])
    marcas: int = 0
    translineados: int = 0  # names cut at a hyphen where their line ends
    estranhos: int = 0  # headings whose code is not that of their organ


def _linhas(cells: Sequence[Celula]) -> Iterator[list[Celula]]:
    """Yield the cells of a page row by row, each row from left to right."""
    row: list[Celula] = []
    for cell in sorted(cells, key=lambda cell: (cell.linha, cell.inicio)):
        if row and cell.linha - row[0].linha > MESMA_LINHA:
            yield sorted(row, key=lambda cell: cell.inicio)
            row = []
        row.append(cell)
    if row:
        yield sorted(row, key=lambda cell: cell.inicio)


def _formas(cells: Sequence[Celula]) -> str:
    """Return the shape of a row, for an error message: no letter of it is quoted."""
    return " | ".join(forma(cell.texto) for cell in cells[:6])


def _fechar(estado: _Estado) -> None:
    """Check the block that ends and keep it."""
    block = estado.bloco
    if block is None:
        return
    if block.falha is None:
        if not block.listas:
            block.falha = SEM_LINHAS
        elif not all(block.listas.values()):
            block.falha = LISTA_SEM_NOMES
        elif any(name.texto.endswith("-") for names in block.listas.values() for name in names):
            block.falha = NOME
    estado.blocos.append(block)
    estado.bloco = None


def _abrir(estado: _Estado, cells: Sequence[Celula], where: str) -> None:
    """Open the block of the heading: an organ of a concelho, or of a freguesia."""
    _fechar(estado)
    texts = [cell.texto for cell in cells]
    organ = _ORGAO.match(texts[-1])
    if estado.distrito is None or organ is None:
        raise ParseError(f"{where}: a heading before its district: {_formas(cells)}")
    orgao = organ.group(1)
    if len(texts) != (4 if orgao == "AF" else 3):
        raise ParseError(f"{where}: a heading of {orgao} with {len(texts)} cells")
    estado.marcas += organ.group(2) is not None
    texts[1:-1] = [_sem_marca(estado, text) for text in texts[1:-1]]
    estado.impressos[(orgao, texts[0])] += 1
    estado.estranhos += texts[0].endswith("00") == (orgao == "AF")
    key = (estado.distrito[0], texts[1])
    label = f"{texts[0]} {orgao}"
    where = f"{where}, {label}"
    codigo = estado.concelhos.setdefault(key, f"{len(estado.concelhos) + 1:03d}")
    printed = estado.orgaos.setdefault(key, [])
    if orgao == "AF":
        if (codigo, texts[2]) in estado.freguesias:
            raise ParseError(f"{where}: {texts[2]!r} heads two blocks of {texts[1]!r}")
        estado.freguesias.add((codigo, texts[2]))
        codigo = f"{codigo}-{len(estado.freguesias):04d}"
        nivel, nome, pai = "freguesia", texts[2], texts[1]
    else:
        if orgao in printed or "AF" in printed:
            raise ParseError(f"{where}: {orgao} twice, or after a freguesia, in {texts[1]!r}")
        nivel, nome, pai = "concelho", texts[1], None
    printed.append(orgao)
    estado.lugares.append(
        Lugar(orgao, nivel, codigo, nome, pai, estado.distrito[1], where, texts[0])
    )
    estado.bloco = _Bloco(orgao, codigo, where, label)


def _siglas(block: _Bloco, cells: Sequence[Celula]) -> None:
    """Take a row of siglas: the columns of the names that follow."""
    known = {chave_sigla(sigla) for sigla in block.listas}
    for cell in cells:
        if not _SIGLA.match(cell.texto) or chave_sigla(cell.texto) in known:
            raise _Falha(SIGLAS)
        known.add(chave_sigla(cell.texto))
    for cell in cells:
        block.listas[cell.texto] = []
    block.colunas = [(cell.inicio, cell.texto) for cell in cells]
    block.ultimo = {}


def _coluna(block: _Bloco, cell: Celula) -> tuple[int, bool] | None:
    """Return the column a cell is drawn in, and whether it is set in from its start."""
    for index, (start, _) in enumerate(block.colunas):
        offset = cell.inicio - start
        if abs(offset) <= ALINHADO:
            return index, False
        if RECUO[0] <= offset <= RECUO[1]:
            return index, True
    return None


def _acima(block: _Bloco, index: int, cell: Celula) -> _Nome | None:
    """Return the name right above a cell in its column, if there is one."""
    last = block.ultimo.get(index)
    if last is None or not 0 < cell.linha - last.linha <= PERTO:
        return None
    return last


def _continua(block: _Bloco, cell: Celula) -> bool:
    """Say whether a cell is the rest of the name above it, sent to the next line."""
    place = _coluna(block, cell)
    if place is None:
        return False
    index, recuado = place
    last = _acima(block, index, cell)
    if last is None:
        return False
    # At the start of the column a name of its own would have two words or more.
    return recuado or " " not in cell.texto


def _sem_marca(estado: _Estado, text: str) -> str:
    marked = _MARCA.match(text)
    if marked is None:
        return text
    estado.marcas += 1
    return marked.group(1)


def _juntar(estado: _Estado, last: _Nome, text: str) -> str:
    """Return a name with the rest of it, which the line below gives."""
    if not _RESTO.match(text):
        raise _Falha(NOME)
    if not last.texto.endswith("-"):
        return f"{last.texto} {text}"
    # A word divided where the line ends: a hyphen of the word itself is printed again
    # at the start of the next line.
    estado.translineados += 1
    return last.texto + text[1:] if text.startswith("-") else last.texto[:-1] + text


def _celula(estado: _Estado, block: _Bloco, cell: Celula, where: str) -> None:
    """Take a cell under a row of siglas: a name, or the rest of the one above."""
    place = _coluna(block, cell)
    if place is None:
        raise _Falha(FORA_DE_COLUNA)
    index, recuado = place
    if index + 1 < len(block.colunas) and cell.fim > block.colunas[index + 1][0] - ANTES:
        raise _Falha(NOMES_JUNTOS)
    last = _acima(block, index, cell)
    if _SO_MARCA.match(cell.texto):
        if last is None:
            raise _Falha(NOME)
        estado.marcas += 1
        return
    text = _sem_marca(estado, cell.texto)
    if last is not None and _continua(block, cell):
        if not recuado:
            block.soltas.append(text)
        last.texto, last.linha = _juntar(estado, last, text), cell.linha
        return
    if recuado or not _NOME.match(text):
        raise _Falha(NOME)
    name = _Nome(text, f"{where}, {block.rotulo}", cell.linha)
    block.listas[block.colunas[index][1]].append(name)
    block.ultimo[index] = name


def _no_bloco(estado: _Estado, block: _Bloco, cells: Sequence[Celula], where: str) -> None:
    """Take a row under a heading: siglas, or names and the rest of names."""
    first, top, below = not block.colunas, block.topo, cells[0].linha - block.linha
    block.linha, block.topo = cells[0].linha, False
    if first or (all(_SIGLA.match(cell.texto) for cell in cells) and (top or below > PERTO)):
        _siglas(block, cells)
        if top and not first and len(cells) == 1:
            block.duvidosas.append(cells[0].texto)
        return
    for cell in cells:
        _celula(estado, block, cell, where)


def _e_cabecalho(texts: Sequence[str]) -> bool:
    return bool(_CODIGO.match(texts[0])) and len(texts) > 1 and bool(_ORGAO.match(texts[-1]))


def _fora(estado: _Estado, cells: Sequence[Celula], where: str) -> None:
    """Take a row outside the elected: only the title of their section matters."""
    texts = [cell.texto for cell in cells]
    if len(texts) == 1 and _ELEITOS.match(texts[0]):
        estado.em_eleitos, estado.distrito = True, None
    elif _e_cabecalho(texts):
        raise ParseError(f"{where}: a heading of elected outside their section")


def _dos_eleitos(estado: _Estado, cells: Sequence[Celula], where: str) -> None:
    """Take a row of the section of those elected."""
    texts = [cell.texto for cell in cells]
    district = _DISTRITO.match(texts[0]) if len(texts) == 1 else None
    if district is not None:
        _fechar(estado)
        estado.distrito = (district.group(1), district.group(2))
    elif _e_cabecalho(texts):
        _abrir(estado, cells, where)
    elif _COM_CODIGO.match(texts[0]):
        # A heading printed some other way would be taken for names of the block above.
        raise ParseError(f"{where}: a code where no heading is: {_formas(cells)}")
    elif estado.bloco is None:
        raise ParseError(f"{where}: a line under no heading: {_formas(cells)}")
    elif estado.bloco.falha is None:
        try:
            _no_bloco(estado, estado.bloco, cells, where)
        except _Falha as fault:
            estado.bloco.falha = str(fault)


def _linha(estado: _Estado, cells: Sequence[Celula], where: str) -> None:
    texts = [cell.texto for cell in cells]
    if any(_JORNAL in text for text in texts) or texts == _COLUNAS:
        return
    if not estado.em_eleitos:
        _fora(estado, cells, where)
        return
    if any(ILEGIVEL_CHAR in text for text in texts):
        raise ParseError(f"{where}: text in a font this reader does not take")
    if texts[0] in _FIM or (_SECCAO.match(texts[0]) and not _ELEITOS.match(texts[0])):
        _fechar(estado)
        estado.em_eleitos = False
        return
    _dos_eleitos(estado, cells, where)


def _verificar(estado: _Estado) -> None:
    """Check what only the whole map says."""
    if not any(block.falha is None for block in estado.blocos):
        raise ParseError(f"{estado.origem}: no elected in the map")
    siglas = Counter(
        chave_sigla(sigla) for block in estado.blocos for sigla in block.listas if not block.falha
    )
    for block in estado.blocos:
        if block.falha is not None:
            continue
        # A word alone on a line that is a sigla elsewhere may head a column, not end a name;
        # and one that heads a column at the top of a page, and no other, may end a name.
        if any(chave_sigla(word) in siglas for word in block.soltas) or any(
            siglas[chave_sigla(sigla)] == 1 for sigla in block.duvidosas
        ):
            block.falha = SIGLAS


def _eleitos(estado: _Estado, ato_id: str) -> list[Eleito]:
    return [
        Eleito(ato_id, block.orgao, block.codigo, sigla, order, name.texto, name.where)
        for block in estado.blocos
        if block.falha is None
        for sigla, names in block.listas.items()
        for order, name in enumerate(names, start=1)
    ]


def _notas(estado: _Estado) -> dict[str, str]:
    repeated = sum(1 for count in estado.impressos.values() if count > 1)
    faults = Counter(block.falha for block in estado.blocos if block.falha is not None)
    without = sum(1 for printed in estado.orgaos.values() if not {"CM", "AM"} <= set(printed))
    return {
        "apuramento": "definitivo",
        "nota eleitos": (
            "O mapa dá os eleitos de cada lista numa coluna, pela ordem em que os imprime, sob "
            "a sigla da lista; os nomes são lidos pela posição na página. Os quadros de "
            "resultados do mapa não são lidos."
        ),
        "nota blocos": (
            f"{sum(faults.values())} blocos do mapa não se deixam separar por listas (um nome "
            "onde devia estar uma sigla, dois nomes seguidos sem separação, uma coluna fora do "
            f"sítio) e não são carregados; {without} concelhos não têm no mapa o bloco da "
            "câmara ou o da assembleia municipal."
        ),
        "nota codigos": (
            f"O mapa imprime {repeated} códigos em dois cabeçalhos do mesmo órgão e "
            f"{estado.estranhos} códigos que não são do órgão do cabeçalho (de freguesia num "
            "órgão municipal, ou de concelho numa assembleia de freguesia); os territórios "
            "ligam-se pelo nome impresso, e o código só serve onde o nome de uma freguesia não "
            "é o da lista do ato e o código é o de uma freguesia do mesmo concelho."
        ),
        "nota marcas": (
            f"O mapa assinala {estado.marcas} nomes ou cabeçalhos com uma chamada para as "
            "observações do fim do distrito; nem a chamada nem as observações são carregadas. "
            f"{estado.translineados} nomes vêm com uma palavra dividida por hífen no fim da "
            "linha, que se junta sem o hífen."
        ),
    }


def parse_celulas(
    paginas: Sequence[Sequence[Celula]], *, ato_id: str, data_ato: date, origem: str
) -> Parsed:
    """Return those elected, block by block, from the cells of each page of the map."""
    opening = [" ".join(cell.texto for cell in page) for page in paginas[:5]]
    verificar_data(opening, data_ato, origem)
    estado = _Estado(origem)
    for number, page in enumerate(paginas, start=1):
        if estado.bloco is not None:
            # A name does not go on from one page to the next.
            estado.bloco.ultimo, estado.bloco.topo = {}, True
        for cells in _linhas(page):
            _linha(estado, cells, f"{origem}: page {number}")
    _fechar(estado)
    _verificar(estado)
    parsed = Parsed(eleitos=_eleitos(estado, ato_id), lugares=estado.lugares)
    parsed.por_ler = [
        BlocoPorLer(block.orgao, block.codigo, block.falha, block.where)
        for block in estado.blocos
        if block.falha is not None
    ]
    parsed.notas.update(_notas(estado))
    return parsed


def parse_mapa(conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Return those elected in the map; ``orgao`` is not used, the map has the three organs."""
    del orgao
    return parse_celulas(
        celulas_das_paginas(conteudo, origem), ato_id=ato_id, data_ato=data_ato, origem=origem
    )
