"""Reader of the lists of presidents of câmara the CNE publishes for 1976 to 2005 (ADR 0027).

Each file is one table: under the heading of a district or of an autonomous region,
the concelho, the name of who was elected president of the câmara municipal and the
sigla of the list. The file gives an office and nothing else: neither votes, nor the
place of the name on the list. It names its concelhos and gives them no code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from eleicoes_pt.cne_mapa_al_quadros import linhas
from eleicoes_pt.model import Lugar, Parsed, ParseError, Presidente, forma
from eleicoes_pt.pdf_celulas import ILEGIVEL_CHAR, celulas_das_paginas

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import date

    from eleicoes_pt.pdf_celulas import Celula

# How far apart two cells of a line are, in thousandths of the size of the font.
SALTO = 330.0
# Where the columns of the name and of the sigla start at the least, in points.
NOME, SIGLA = 150.0, 400.0
MAX_LINHAS = 1_000  # far more than the 308 concelhos and their headings
MAX_TEXTO = 100  # of a cell

_TITULO = re.compile(r"^elei[çc][ãa]o aut[áa]rquica de (\d{4})$", re.IGNORECASE)
_SUBTITULO = "Relação dos Eleitos para Presidente da Câmara Municipal"
_ACIMA = re.compile(r"^(?:Distrito d[aeo]|Região Autónoma d[ao]s?) (\S.*)$")
_PAGINA = re.compile(r"^\d{1,2}$")
_NOTA = re.compile(r"^\* ?([IVX]+) [-–] (\S.*)$")
# What some lists write after a name: elected as an independent on the list of a party.
_IND = " (IND)"
_COM_NOTA = re.compile(r"^([IVX]+) \*$")
# The former districts the Açores are divided by, under the heading of the region.
_GRUPOS = frozenset({"Angra do Heroísmo", "Horta", "Ponta Delgada"})
_E_SIGLA = re.compile(r"^(?:[A-Z][A-Z./–\- ]{0,30}|Independente|[IVX]+ \*)$")


def _colunas(row: Sequence[Celula], where: str) -> tuple[str, str, str]:
    """Return the concelho, the name and the sigla of a line, each empty where it has none."""
    texts: tuple[list[str], list[str], list[str]] = ([], [], [])
    for cell in row:
        texts[(cell.inicio >= NOME) + (cell.inicio >= SIGLA)].append(cell.texto)
    concelho, nome, sigla = (" ".join(cells) for cells in texts)
    if any(len(part) > MAX_TEXTO or ILEGIVEL_CHAR in part for part in (concelho, nome, sigla)):
        raise ParseError(f"{where}: a line that cannot be read")
    return concelho, nome, sigla


def _verificar(concelho: str, nome: str, sigla: str, where: str) -> None:
    if not concelho:
        raise ParseError(f"{where}: a line without a concelho")
    if not _E_SIGLA.match(sigla):
        raise ParseError(f"{where}: not a sigla: {forma(sigla)}")
    if len(nome.split()) < 2 or any(char.isdigit() for char in nome):
        raise ParseError(f"{where}: not a name: {forma(nome)}")


def _e_cabecalho(text: str, ano: int, acima: str, where: str) -> bool:
    """Say whether a line by itself is one of those that give nothing."""
    title = _TITULO.match(text)
    if title is not None and int(title.group(1)) != ano:
        raise ParseError(f"{where}: the list is of {title.group(1)}, not of {ano}")
    return (
        title is not None
        or text == _SUBTITULO
        or _PAGINA.match(text) is not None
        or (acima == "Açores" and text in _GRUPOS)
    )


def _denominacoes(
    parsed: Parsed, paginas: dict[str, int], notas: dict[tuple[int, str], str], origem: str
) -> None:
    """Give each group of citizens the name that the note at the foot of its page gives it."""
    used: set[tuple[int, str]] = set()
    for index, person in enumerate(parsed.presidentes):
        marked = _COM_NOTA.match(person.sigla)
        if marked is None:
            continue
        key = (paginas[person.codigo], marked.group(1))
        if key not in notas or key in used:
            raise ParseError(
                f"{person.fonte_local}: a sigla that sends to no note, or to a shared one"
            )
        used.add(key)
        parsed.presidentes[index] = replace(
            person, sigla=marked.group(1), denominacao=notas[key].strip("“”")
        )
    if used != set(notas):
        raise ParseError(f"{origem}: a note at the foot of a page that no sigla sends to")


@dataclass(slots=True)
class _Estado:
    """What the reader has seen so far."""

    ato_id: str
    parsed: Parsed = field(default_factory=Parsed)
    acima: str = ""  # the heading of the district or region
    cortado: str = ""  # a concelho whose name goes on in the next line
    paginas: dict[str, int] = field(default_factory=dict)  # of each president, by code
    notas: dict[tuple[int, str], str] = field(default_factory=dict)  # by page and number
    grupos: set[str] = field(default_factory=set)  # former districts already headed
    independentes: int = 0


def _linha(estado: _Estado, row: Sequence[Celula], page: int, where: str) -> None:
    """Read a line of the table: a president, or the first half of the name of a concelho."""
    concelho, nome, sigla = _colunas(row, where)
    if not estado.acima or (not nome and (estado.cortado or sigla)):
        shape = forma(" ".join(cell.texto for cell in row))
        raise ParseError(f"{where}: unexpected line: {shape}")
    concelho, estado.cortado = f"{estado.cortado} {concelho}".strip(), ""
    if not nome:
        estado.cortado = concelho
        return
    estado.independentes += nome.endswith(_IND)
    nome = nome.removesuffix(_IND)
    _verificar(concelho, nome, sigla, where)
    code = f"{len(estado.parsed.lugares) + 1:03d}"
    estado.paginas[code] = page
    estado.parsed.lugares.append(Lugar("CM", "concelho", code, concelho, None, estado.acima, where))
    estado.parsed.presidentes.append(Presidente(estado.ato_id, code, sigla, None, nome, where))


def _outra_linha(estado: _Estado, whole: str, page: int, ano: int, where: str) -> bool:
    """Read a line that is not of the table: a heading or a note; say whether it is one."""
    heading, note = _ACIMA.match(whole), _NOTA.match(whole)
    if heading is None and note is None and not _e_cabecalho(whole, ano, estado.acima, where):
        return False
    if whole in _GRUPOS:
        if whole in estado.grupos:  # the concelho of that name, with its other cells lost
            raise ParseError(f"{where}: a former district for the second time")
        estado.grupos.add(whole)
    if estado.cortado:
        raise ParseError(f"{where}: a concelho without a president")
    if heading is not None:
        estado.acima = heading.group(1)
    elif note is not None:
        if (page, note.group(1)) in estado.notas or len(whole) > MAX_TEXTO:
            raise ParseError(f"{where}: a note printed twice, or longer than a note is")
        estado.notas[page, note.group(1)] = note.group(2)
    return True


def parse_paginas(
    paginas: Sequence[Sequence[Celula]], *, ato_id: str, data_ato: date, origem: str
) -> Parsed:
    """Return who the file gives as president of each câmara, and the concelhos it names."""
    rows = [(n, row) for n, cells in enumerate(paginas, start=1) for row in linhas(cells)]
    if len(rows) > MAX_LINHAS:
        raise ParseError(f"{origem}: {len(rows)} lines, more than a list has")
    if not rows or not _TITULO.match(" ".join(cell.texto for cell in rows[0][1])):
        raise ParseError(f"{origem}: the list does not start with its title")
    estado = _Estado(ato_id)
    for page, row in rows:
        where, whole = f"{origem}: page {page}", " ".join(cell.texto for cell in row)
        if not _outra_linha(estado, whole, page, data_ato.year, where):
            _linha(estado, row, page, where)
    parsed = estado.parsed
    if estado.cortado or not parsed.presidentes:
        raise ParseError(f"{origem}: a list cut short")
    _denominacoes(parsed, estado.paginas, estado.notas, origem)
    parsed.notas["nota presidentes"] = (
        f"Relação da CNE com o presidente eleito em {len(parsed.presidentes)} câmaras municipais, "
        "com o nome e a sigla tal como estão impressos. Não dá votos nem a posição na lista, e "
        "não diz quem exerceu o cargo depois."
    )
    if estado.independentes:
        parsed.notas["nota independentes"] = (
            f"A relação escreve «(IND)» a seguir a {estado.independentes} nomes, sem o explicar; a marca "
            "não faz parte do nome e não é carregada."
        )
    return parsed


def parse_lista(conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str) -> Parsed:
    """Return the presidents of the file; ``orgao`` is not used, there is only one office."""
    del orgao
    paginas = celulas_das_paginas(conteudo, origem, SALTO)
    return parse_paginas(paginas, ato_id=ato_id, data_ato=data_ato, origem=origem)
