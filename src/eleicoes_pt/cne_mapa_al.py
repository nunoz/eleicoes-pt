"""Parser for the CNE official map of local elections (Mapa Oficial), as spreadsheets.

The CNE publishes the map of each act as an archive with four tables:

* **map I**: registered, voters, blank, null and the votes of each list, one row
  per organ and territory (CM and AM per concelho, AF per freguesia);
* **map II**: percentage and seats (``%`` and ``M``) of each list;
* **map III**: the names of the elected, in blocks: a row with the territory and
  the organ, a row of list labels, then names in the column of their list; lists
  beyond the fourth continue under a second row of labels, and the maps of 2017
  and 2021 print a legend of their own below the last block;
* **annex**: the full names of the coalitions and citizens' groups of each row.

These are the definitive results. Four things about the files shape the parser:

* The printed codes are not reliable: some rows carry a wrong code in one table
  and the right one in another. The tables are therefore joined on the **names**
  of concelho and freguesia, which are consistent, and the code printed in map I
  is passed on untouched for a later, checked resolution.
* Names may end in a footnote marker such as ``(1)``, and a turnout cell may hold
  ``(P)`` (plenary of electors, no ballot). The marker is kept on the row and the
  legend printed below map I goes into the notes.
* Coalitions and citizens' groups share placeholder columns ``[A]``, ``[B]``...;
  each row lists the siglas of the placeholders it fills, in column order. The
  annex is the fallback when that list does not fit.
* The tables disagree with each other in places (a sigla in another case, a seat
  missing from map II). The parser reports what each table says; it does not
  reconcile them. Lists are matched across tables on a normalised sigla.
"""

from __future__ import annotations

import re
import unicodedata
import zipfile
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from python_calamine import CalamineWorkbook

from eleicoes_pt.model import (
    ORGAOS_LOCAIS,
    Eleito,
    Parsed,
    ParseError,
    Resultado,
    ResultadoOpcao,
    codigo_de,
    inteiro,
    texto,
)

Row = Sequence[object]
Chave = tuple[str, str, str]  # (orgao, concelho, freguesia), names normalised
Letras = dict[str, tuple[str, str | None]]  # placeholder letter -> (sigla, name)
Decoded = dict[int, tuple[str, str | None]]  # column -> (sigla, name)
Valores = dict[str, tuple[str, int, str | None]]  # column -> (sigla, value, name)

_PLACEHOLDER = re.compile(r"\[([A-Z])\]")
_ANNEX_SIGLA = re.compile(r"\[([A-Z])\]\s*SIGLA")
_ANNEX_JUNTO = re.compile(r"\[([A-Z])\]\s*SIGLA - DENOMINAÇÃO")
_ANNEX_CELL = re.compile(r"\[(.+?) - (.+)\]", re.DOTALL)
_NOTA = re.compile(r"\s*(\((?:\d+|[A-Za-z])\))\s*$")
# The legend of 2013 opens its notes with "1)", later maps with "(1)".
_LEGENDA = re.compile(r"\s*\(?(\d+|[A-Za-z])\)\s*(.*)")
# A note of the legend of map III. It needs both brackets and a text after them:
# a name may end in "(1)", but no name starts with it.
_NOTA_III = re.compile(r"\s*\((?:\d+|[A-Za-z])\)\s*\S")
_BRACKETED = re.compile(r"\[([^\]]+)\]")

# Limits for reading the archive: the maps are a few megabytes each.
MAX_MEMBER_BYTES = 60_000_000
MAX_MEMBERS = 40


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()


def normalizar(name: str) -> str:
    """Return a place name without accents, case or punctuation differences."""
    return " ".join(re.sub(r"[^A-Z0-9()]+", " ", _plain(name)).split())


def chave_sigla(sigla: str) -> str:
    """Return the key that matches a list across tables: case and spacing ignored."""
    return re.sub(r"[^A-Z0-9./-]+", "", _plain(sigla))


def separar_nota(value: object) -> tuple[str, str | None]:
    """Split a trailing footnote marker such as ``(1)`` from a name."""
    text = texto(value)
    match = _NOTA.search(text)
    if match is None:
        return text, None
    return text[: match.start()].strip(), match.group(1).upper()


@dataclass(frozen=True, slots=True)
class Linha:
    """One data row of a map: where it is, what it is about, and its cells."""

    where: str
    orgao: str
    chave: Chave
    concelho: str
    freguesia: str
    nota: str | None
    cells: Row

    def cell(self, index: int) -> object:
        """Return a cell, or an empty string beyond the end of the row."""
        return self.cells[index] if index < len(self.cells) else ""


@dataclass(frozen=True, slots=True)
class Colunas:
    """Where the lists are in a map: named columns and placeholder columns."""

    nomeadas: dict[int, str]
    coligacoes: dict[int, str]  # column -> letter, placeholders of coalitions
    gce: dict[int, str]  # column -> letter, placeholders of citizens' groups
    c_siglas_coligacoes: int
    c_siglas_gce: int

    def todas(self) -> list[int]:
        """Return every list column, in order."""
        return sorted({**self.nomeadas, **self.coligacoes, **self.gce})

    def tipos(self) -> dict[str, str]:
        """Return what the map says a list is, by placeholder column.

        A named column says nothing: it may be a party or a standing coalition.
        """
        return {
            **{f"[{letter}]": "coligacao" for letter in self.coligacoes.values()},
            **{f"[{letter}]": "grupo" for letter in self.gce.values()},
        }


def _find_header(rows: Sequence[Row], origem: str) -> int:
    for index, row in enumerate(rows):
        if row and texto(row[0]).upper() == "CÓD":
            return index
    raise ParseError(f"{origem}: no header row starting with 'CÓD'")


def _column_of(rows: Sequence[Row], label: str, origem: str) -> int:
    """Return the column where ``label`` appears in any of the given rows."""
    for row in rows:
        for index, cell in enumerate(row):
            if texto(cell).upper() == label:
                return index
    raise ParseError(f"{origem}: no column {label!r}")


def _chave(orgao: str, row: Row, where: str) -> tuple[Chave, str, str, str | None]:
    concelho, nota_c = separar_nota(row[1] if len(row) > 1 else "")
    freguesia, nota_f = separar_nota(row[2] if len(row) > 2 else "")
    if orgao == "AF" and not freguesia:
        raise ParseError(f"{where}: AF row without a freguesia name")
    if orgao != "AF" and freguesia:
        raise ParseError(f"{where}: {orgao} row with a freguesia name {freguesia!r}")
    chave = (orgao, normalizar(concelho), normalizar(freguesia))
    return chave, concelho, freguesia, nota_f or nota_c


def _linhas(rows: Sequence[Row], first: int, c_org: int, origem: str) -> Iterator[Linha]:
    """Yield the rows that carry an organ; district headings and blanks do not."""
    seen: set[Chave] = set()
    for number, row in enumerate(rows[first:], start=first + 1):
        orgao = texto(row[c_org]) if len(row) > c_org else ""
        if orgao not in ORGAOS_LOCAIS:
            continue
        where = f"{origem}!{number}"
        chave, concelho, freguesia, nota = _chave(orgao, row, where)
        if chave in seen:
            raise ParseError(f"{where}: {chave} appears twice")
        seen.add(chave)
        yield Linha(where, orgao, chave, concelho, freguesia, nota, row)


def parse_anexo(rows: Sequence[Row], origem: str) -> dict[Chave, Letras]:
    """Return, per row, the coalitions and groups it names, by annex letter."""
    start = _find_header(rows, origem)
    header = rows[start]
    c_org = _column_of([header], "ÓRG", origem)
    labels = [texto(cell).upper() for cell in header]
    # In 2013 the sigla and the name of a list share one cell.
    junto = any(_ANNEX_JUNTO.fullmatch(label) for label in labels)
    pattern = _ANNEX_JUNTO if junto else _ANNEX_SIGLA
    letters = {
        match.group(1): index
        for index, label in enumerate(labels)
        if (match := pattern.fullmatch(label))
    }
    if not letters:
        raise ParseError(f"{origem}: no '[A]SIGLA' columns in the annex header")
    decoded: dict[Chave, Letras] = {}
    for linha in _linhas(rows, start + 1, c_org, origem):
        entry: Letras = {}
        for letter, index in letters.items():
            sigla = texto(linha.cell(index))
            if not sigla:
                continue
            if junto:
                entry[letter] = _sigla_e_nome(sigla, linha.where)
            else:
                entry[letter] = (sigla, texto(linha.cell(index + 1)) or None)
        decoded[linha.chave] = entry
    return decoded


def _sigla_e_nome(cell: str, where: str) -> tuple[str, str | None]:
    """Split a '[SIGLA - DENOMINAÇÃO]' cell of the annex of 2013."""
    match = _ANNEX_CELL.fullmatch(cell)
    if match is None:
        raise ParseError(f"{where}: {cell!r} is not '[SIGLA - DENOMINAÇÃO]'")
    return match.group(1).strip(), match.group(2).strip() or None


def _colunas(rows: Sequence[Row], start: int, first: int, origem: str) -> Colunas:
    head = rows[start - 1 : start + 1]
    end = _column_of(head, "SIGLAS COLIGAÇÕES", origem)
    c_gce = _column_of(head, "GCE", origem)
    nomeadas: dict[int, str] = {}
    coligacoes: dict[int, str] = {}
    gce: dict[int, str] = {}
    header = rows[start]
    for index in range(first, min(end, len(header))):
        label = texto(header[index])
        if not label:
            continue
        match = _PLACEHOLDER.fullmatch(label)
        if match is None:
            nomeadas[index] = label
        elif index < c_gce:
            coligacoes[index] = match.group(1)
        else:
            gce[index] = match.group(1)
    return Colunas(nomeadas, coligacoes, gce, end, _column_of(head, "SIGLAS GCE", origem))


def _decodificar(linha: Linha, colunas: Colunas, do_anexo: Letras, largura: int) -> Decoded:
    """Return what each placeholder column of a row stands for.

    The row lists the siglas of the placeholder columns it fills, in column
    order, separately for coalitions and for citizens' groups. When that list
    does not have one sigla per filled column, the annex is used instead, by
    letter. ``largura`` is how many cells a list takes (1 in map I, 2 in map II).
    """
    nomes = {chave_sigla(sigla): nome for sigla, nome in do_anexo.values()}
    decoded: Decoded = {}
    for placeholders, c_siglas in (
        (colunas.coligacoes, colunas.c_siglas_coligacoes),
        (colunas.gce, colunas.c_siglas_gce),
    ):
        used = [
            (index, letter)
            for index, letter in sorted(placeholders.items())
            if any(texto(linha.cell(i)) for i in range(index, index + largura))
        ]
        siglas = [s.strip() for s in _BRACKETED.findall(texto(linha.cell(c_siglas)))]
        if len(siglas) == len(used):
            for (index, _), sigla in zip(used, siglas, strict=True):
                decoded[index] = (sigla, nomes.get(chave_sigla(sigla)))
        else:
            decoded.update(
                {index: do_anexo[letter] for index, letter in used if letter in do_anexo}
            )
    return decoded


def _valores(linha: Linha, colunas: Colunas, do_anexo: Letras, largura: int) -> Valores:
    """Return the figure of each list in a row, keyed by its column.

    The key is the header label of a named column, or the placeholder (``[A]``)
    otherwise. ``largura`` is 1 for map I (votes) and 2 for map II (seats, in
    the second cell). A placeholder nothing explains keeps the placeholder as
    its sigla in map II, and is an error in map I unless it holds a zero.
    """
    decoded = _decodificar(linha, colunas, do_anexo, largura)
    placeholders = {**colunas.coligacoes, **colunas.gce}
    found: Valores = {}
    for index in colunas.todas():
        value = inteiro(linha.cell(index + largura - 1), linha.where)
        if value is None:
            continue
        if index in colunas.nomeadas:
            column, sigla, name = colunas.nomeadas[index], colunas.nomeadas[index], None
        else:
            column = f"[{placeholders[index]}]"
            if index in decoded:
                sigla, name = decoded[index]
            elif largura != 1:
                sigla, name = column, None
            elif value == 0:
                continue  # a zero under a placeholder no list stands behind
            else:
                raise ParseError(
                    f"{linha.where}: votes in column {column}, which no sigla explains"
                )
        found[column] = (sigla, value, name)
    if largura == 1:
        siglas = [chave_sigla(sigla) for sigla, _, _ in found.values()]
        if len(set(siglas)) != len(siglas):
            raise ParseError(f"{linha.where}: a list appears twice in {sorted(siglas)}")
    return found


def _juntar(votos: Valores, seats: Valores, where: str) -> dict[str, int]:
    """Attach the seats of map II to the lists of map I; return seats per map I column.

    The two maps do not always print the same sigla for a list, nor keep it in
    the same placeholder column. A list is matched by sigla (or by its full
    name) first, and what is left over by column. Seats that still match no
    list are an error; a zero is dropped.
    """
    labels = {chave_sigla(name): column for column, (_, _, name) in votos.items() if name}
    labels.update({chave_sigla(sigla): column for column, (sigla, _, _) in votos.items()})
    joined: dict[str, int] = {}
    pending: dict[str, int] = {}
    for column, (sigla, value, _) in seats.items():
        target = labels.get(chave_sigla(sigla))
        if target is not None and target not in joined:
            joined[target] = value
        else:
            pending[column] = value
    for column, value in pending.items():
        if column in votos and column not in joined:
            joined[column] = value
        elif value:
            raise ParseError(f"{where}: map II gives {value} seats in {column}, no list in map I")
    return joined


def _legenda(rows: Sequence[Row], after: int) -> dict[str, str]:
    """Return the footnotes printed below the data, keyed by their marker."""
    notes: dict[str, str] = {}
    marker = ""
    lines = (
        line.strip() for row in rows[after:] for cell in row for line in str(cell).splitlines()
    )
    for line in lines:
        match = _LEGENDA.match(line)
        if match:
            marker = f"({str(match.group(1)).upper()})"
            notes[marker] = str(match.group(2)).strip()
        elif marker and line:
            notes[marker] = f"{notes[marker]} {line}"
    return notes


def _turnout(linha: Linha, columns: dict[str, int]) -> tuple[dict[str, int | None], str | None]:
    """Return the turnout figures of a row and its footnote marker, if any."""
    figures: dict[str, int | None] = {}
    nota = linha.nota
    for campo, coluna in columns.items():
        marker = _NOTA.fullmatch(texto(linha.cell(coluna)))
        if marker:  # e.g. "(P)": a plenary of electors, no ballot was held
            nota = nota or marker.group(1).upper()
            figures[campo] = None
        else:
            figures[campo] = inteiro(linha.cell(coluna), linha.where)
    return figures, nota


def _ler_mandatos(
    mapa_ii: Sequence[Row], anexo: dict[Chave, Letras], origem: str
) -> tuple[dict[Chave, Valores], dict[Chave, tuple[str, str]]]:
    """Read map II: the seats of each list, per row and column, and each row's code and name."""
    start = _find_header(mapa_ii, origem)
    c_org = _column_of(mapa_ii[start - 1 : start + 1], "ÓRG", origem)
    colunas = _colunas(mapa_ii, start, c_org + 1, origem)
    units = mapa_ii[start + 1]
    for index in colunas.todas():
        if (texto(units[index]), texto(units[index + 1])) != ("%", "M"):
            raise ParseError(f"{origem}: column {index} is not a '%'/'M' pair")
    seats: dict[Chave, Valores] = {}
    codigos: dict[Chave, tuple[str, str]] = {}
    for linha in _linhas(mapa_ii, start + 2, c_org, origem):
        seats[linha.chave] = _valores(linha, colunas, anexo.get(linha.chave, {}), 2)
        codigo = codigo_de(linha.cell(0), linha.where)
        codigos[linha.chave] = (codigo, linha.freguesia or linha.concelho)
    return seats, codigos


def _pares(
    linhas: Sequence[Linha], codigos_ii: dict[Chave, tuple[str, str]], origem_ii: str
) -> tuple[dict[Chave, Chave], dict[str, str]]:
    """Pair each row of map I with its row of map II; return the pairs and notes.

    The tables are joined by organ and names. A row of map I whose name map II
    does not have is paired with the one row of map II, of the same organ,
    concelho and code, that no row of map I names: the 2013 map calls one
    freguesia by two names. Anything else unpaired is an error.
    """
    chaves = {linha.chave for linha in linhas}
    orphans: dict[tuple[str, str, str], list[Chave]] = {}
    for chave, (codigo, _) in codigos_ii.items():
        if chave not in chaves:
            orphans.setdefault((chave[0], chave[1], codigo), []).append(chave)
    pares: dict[Chave, Chave] = {}
    notas: dict[str, str] = {}
    for linha in linhas:
        if linha.chave in codigos_ii:
            pares[linha.chave] = linha.chave
            continue
        codigo = codigo_de(linha.cell(0), linha.where)
        found = orphans.pop((linha.orgao, linha.chave[1], codigo), [])
        if len(found) != 1:
            raise ParseError(f"{linha.where}: {linha.chave} is in map I but not in map II")
        pares[linha.chave] = found[0]
        notas[f"nota nome {linha.orgao} {codigo}"] = (
            f"O mapa II chama «{codigos_ii[found[0]][1]}» ao território a que o mapa I chama "
            f"«{linha.freguesia or linha.concelho}»; as duas linhas têm o mesmo código."
        )
    if orphans:
        missing = sorted(chave for group in orphans.values() for chave in group)
        raise ParseError(f"{origem_ii}: in map II but not in map I: {missing[:5]}")
    return pares, notas


def _votos_e_mandatos(
    linha: Linha,
    colunas: Colunas,
    do_anexo: Letras,
    seats: Valores,
    motivo: str | None,
) -> tuple[Valores, dict[str, int]]:
    """Return the votes and seats of a row, or nothing for a row set aside.

    A row a correction sets aside (``motivo``) must still be unreadable as
    printed: a correction the source no longer needs is an error.
    """
    if motivo is None:
        votos = _valores(linha, colunas, do_anexo, 1)
        return votos, _juntar(votos, seats, linha.where)
    try:
        votos = _valores(linha, colunas, do_anexo, 1)
        _juntar(votos, seats, linha.where)
    except ParseError:
        return {}, {}
    raise ParseError(f"{linha.where}: {linha.chave} reads as printed; its correction is stale")


def parse_mapa(
    mapa_i: Sequence[Row],
    mapa_ii: Sequence[Row],
    mapa_iii: Sequence[Row],
    anexo_rows: Sequence[Row],
    *,
    ato_id: str,
    origens: tuple[str, str, str, str],
    sem_votos: Mapping[Chave, str] | None = None,
    blocos: Mapping[Chave, Chave] | None = None,
    motivos: Mapping[Chave, str] | None = None,
) -> Parsed:
    """Parse the four tables of one official map into rows.

    The last three arguments come from versioned corrections. ``sem_votos``
    names the rows of map I whose votes per list are not loaded, with the
    reason: they cannot be read as printed; their turnout and their elected are
    kept. ``blocos`` gives the row of map I that a block of map III belongs to
    when its heading names none, and ``motivos`` the reason for each.
    """
    o_i, o_ii, o_iii, o_anexo = origens
    por_ler = dict(sem_votos or {})
    anexo = parse_anexo(anexo_rows, o_anexo)
    mandatos, codigos_ii = _ler_mandatos(mapa_ii, anexo, o_ii)
    parsed = Parsed(notas={"apuramento": "definitivo"})

    # Map I: turnout and votes. Its rows are the base of the output.
    start = _find_header(mapa_i, o_i)
    head = mapa_i[start - 1 : start + 1]
    c_org = _column_of(head, "ÓRG", o_i)
    turnout_columns = {
        "inscritos": _column_of(head, "INSC", o_i),
        "votantes": _column_of(head, "VOT", o_i),
        "brancos": _column_of(head, "BR", o_i),
        "nulos": _column_of(head, "NUL", o_i),
    }
    colunas = _colunas(mapa_i, start, turnout_columns["nulos"] + 1, o_i)
    tipos = colunas.tipos()
    listas: dict[Chave, dict[str, str]] = {}  # per row: label key -> sigla as in map I
    codigos: dict[Chave, str] = {}
    livres: set[Chave] = set()  # rows set aside: their list labels are not known
    last_row = start
    linhas = list(_linhas(mapa_i, start + 1, c_org, o_i))
    if not linhas:
        raise ParseError(f"{o_i}: no data rows")
    pares, notas = _pares(linhas, codigos_ii, o_ii)
    parsed.notas.update(notas)
    for linha in linhas:
        last_row = int(linha.where.rsplit("!", 1)[1])
        motivo = por_ler.pop(linha.chave, None)
        votos, seats = _votos_e_mandatos(
            linha, colunas, anexo.get(linha.chave, {}), mandatos[pares[linha.chave]], motivo
        )
        codigo = codigo_de(linha.cell(0), linha.where)
        codigos[linha.chave] = codigo
        # Labels map III may use for each list: its sigla and its full name.
        aliases = {chave_sigla(name): sigla for sigla, _, name in votos.values() if name}
        aliases.update({chave_sigla(sigla): sigla for sigla, _, _ in votos.values()})
        listas[linha.chave] = aliases
        nivel = "freguesia" if linha.orgao == "AF" else "concelho"
        figures, nota = _turnout(linha, turnout_columns)
        mensagem = f"nota {nota}" if nota else None
        if motivo is not None:
            livres.add(linha.chave)
            marcador = f"nota correção {linha.orgao} {codigo}"
            parsed.notas[marcador] = f"Votos por lista não carregados. {motivo}"
            mensagem = f"{mensagem}; {marcador}" if mensagem else marcador
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=linha.orgao,
                codigo=codigo,
                nivel=nivel,
                nome=linha.freguesia if linha.orgao == "AF" else linha.concelho,
                nome_pai=linha.concelho if linha.orgao == "AF" else None,
                inscritos=figures["inscritos"],
                votantes=figures["votantes"],
                brancos=figures["brancos"],
                nulos=figures["nulos"],
                mandatos=None,  # the map prints seats per list only, never a total
                mensagem=mensagem,
                fonte_local=linha.where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id=ato_id,
                orgao=linha.orgao,
                codigo=codigo,
                nivel=nivel,
                sigla=sigla,
                denominacao=name,
                votos=value,
                mandatos=seats.get(column),
                fonte_local=linha.where,
                tipo_lista=tipos.get(column),
            )
            for column, (sigla, value, name) in votos.items()
        )
    if por_ler:
        raise ParseError(f"{o_i}: corrections for rows the map does not have: {sorted(por_ler)}")
    for marker, note in _legenda(mapa_i, last_row).items():
        parsed.notas[f"nota {marker}"] = note

    do_mapa_i = LinhasI(listas, livres, codigos)
    for printed, chave in (blocos or {}).items():
        marcador = f"nota correção eleitos {chave[0]} {codigos.get(chave, '')}".rstrip()
        parsed.notas[marcador] = (
            "Os eleitos deste território vêm no mapa III sob outro nome. "
            f"{(motivos or {}).get(printed, '')}"
        ).rstrip()
    # Map III numbers its notes apart from those of map I.
    fim = _inicio_da_legenda(mapa_iii, o_iii)
    for marker, note in _legenda(mapa_iii, fim).items():
        parsed.notas[f"nota mapa III {marker}"] = note
    parsed.eleitos.extend(_parse_eleitos(mapa_iii[:fim], do_mapa_i, blocos or {}, ato_id, o_iii))
    return parsed


@dataclass(frozen=True, slots=True)
class LinhaIII:
    """One line of a block of map III: where it is, its cells, whether it is list labels."""

    where: str
    cells: dict[int, str]
    rotulos: bool = False


def _inicio_da_legenda(rows: Sequence[Row], origem: str) -> int:
    """Return how many rows of map III come before its legend, all of them if it has none.

    The legend is the last thing in the table. Anything else in or below it
    is an unexpected layout, never a note and never a name.
    """
    start = _find_header(rows, origem) + 1
    notas = [
        [_NOTA_III.match(str(cell)) is not None for cell in row if texto(cell)]
        for row in rows[start:]
    ]
    first = next((i for i, cells in enumerate(notas) if any(cells)), None)
    if first is None:
        return len(rows)
    for number, cells in enumerate(notas[first:], start=start + first + 1):
        if not all(cells):
            # the cell may be a person's name: it is never quoted
            raise ParseError(f"{origem}!{number}: a cell that is not a note, in the legend")
    return start + first


def _blocos(
    rows: Sequence[Row], origem: str, conhecidas: Collection[Chave]
) -> Iterator[tuple[Chave, list[LinhaIII]]]:
    """Yield each block of map III: its key and its non-empty lines.

    ``conhecidas`` are the keys of the rows of map I.
    """
    start = _find_header(rows, origem)
    c_org = _column_of([rows[start]], "ÓRG", origem)
    chave: Chave | None = None
    body: list[tuple[str, Row]] = []
    for number, row in enumerate(rows[start + 1 :], start=start + 2):
        where = f"{origem}!{number}"
        cells = {i: texto(c) for i, c in enumerate(row) if texto(c)}
        if not cells:
            continue
        if _sem_codigo(cells, c_org, conhecidas):
            # One heading of the 2013 map lacks its code cell: names and organ sit one
            # column to the left. Blocks are keyed by names, so it is read as a heading.
            row = ["", *row]
            cells = {index + 1: cell for index, cell in cells.items()}
        if cells.get(c_org) in ORGAOS_LOCAIS and not isinstance(row[1], (int, float)):
            if chave is not None:
                yield chave, _linhas_do_bloco(body)
            chave, body = _chave(cells[c_org], row, where)[0], []
        elif chave is None:
            raise ParseError(f"{where}: text before the first block: {list(cells.values())!r}")
        else:
            body.append((where, row))
    if chave is not None:
        yield chave, _linhas_do_bloco(body)


def _sem_codigo(cells: dict[int, str], c_org: int, conhecidas: Collection[Chave]) -> bool:
    """Tell whether a row of map III is a block heading printed without its code.

    Only a row that names a row of map I counts: a line of list labels may end
    in a list called ``AF``.
    """
    if c_org < 2 or cells.get(c_org - 1) not in ORGAOS_LOCAIS or 0 not in cells:
        return False
    if not set(cells) <= set(range(c_org)):
        return False
    concelho = normalizar(separar_nota(cells[0])[0])
    freguesia = normalizar(separar_nota(cells.get(1, "") if c_org > 2 else "")[0])
    return (cells[c_org - 1], concelho, freguesia) in conhecidas


def _empilhadas(row: Row) -> dict[int, list[str]]:
    """Return the lines of each filled cell of a row."""
    return {
        index: [line.strip() for line in str(cell).splitlines() if line.strip()]
        for index, cell in enumerate(row)
        if texto(cell)
    }


def _linhas_do_bloco(body: Sequence[tuple[str, Row]]) -> list[LinhaIII]:
    """Return the lines of one block of map III.

    The 2013 map prints each list in one cell: its label, then its elected, on
    separate lines, so every cell of the first row has several lines. Such a
    block is unfolded, and the first line of each of its rows is list labels.
    Later maps print one row per line; a line break inside one of their cells
    is only a line break.
    """
    if not body:
        return []
    first = _empilhadas(body[0][1])
    if not all(len(lines) > 1 for lines in first.values()):
        return [
            LinhaIII(where, {i: texto(c) for i, c in enumerate(row) if texto(c)})
            for where, row in body
        ]
    linhas: list[LinhaIII] = []
    for where, row in body:
        columns = _empilhadas(row)
        for depth in range(max(len(lines) for lines in columns.values())):
            cells = {i: lines[depth] for i, lines in columns.items() if depth < len(lines)}
            linhas.append(LinhaIII(where, cells, rotulos=depth == 0))
    return linhas


def _eleitos_do_bloco(
    body: Sequence[LinhaIII], known: dict[str, str], *, livre: bool = False
) -> Iterator[tuple[str, str | None, int, str]]:
    """Yield (where, sigla, position, name) for the names of one block.

    Where no list stood (a plenary of electors) the names come without labels
    and have no sigla. Otherwise the first line is always list labels. A later
    line is a second line of labels only if the layout says so or if every cell
    is a list of that territory not yet used; anything else is names. A label
    that matches no list of map I is kept as printed, so the mismatch stays
    visible downstream. ``livre`` marks a row whose lists were not loaded: its
    labels are all kept as printed.
    """
    if not known and not livre:  # no list stood: a plenary, the names come without labels
        names = [(line.where, name) for line in body for name in line.cells.values()]
        yield from ((where, None, ordem, name) for ordem, (where, name) in enumerate(names, 1))
        return
    columns: dict[int, str] = {}
    counts: dict[str, int] = {}
    siglas = set(known.values())
    for line in body:
        labels = {i: known.get(chave_sigla(v.lstrip("+ ")), v) for i, v in line.cells.items()}
        distinct = len(set(labels.values())) == len(labels)
        fresh = distinct and all(v in siglas and v not in counts for v in labels.values())
        if not columns or fresh or line.rotulos:
            if not distinct or set(labels.values()) & set(counts):
                found = list(line.cells.values())
                raise ParseError(f"{line.where}: repeated list label in {found!r}")
            columns = labels
            counts.update(dict.fromkeys(labels.values(), 0))
            continue
        for index, name in line.cells.items():
            sigla = columns.get(index)
            if sigla is None:
                # the cell is a person's name: it is never quoted
                raise ParseError(f"{line.where}: a name in column {index} under no list label")
            if " " not in name:
                raise ParseError(
                    f"{line.where}: the cell in column {index} is neither a known list "
                    "nor a full name"
                )
            counts[sigla] += 1
            yield line.where, sigla, counts[sigla], name


@dataclass(frozen=True, slots=True)
class LinhasI:
    """What map I says of its rows, as map III needs it."""

    listas: dict[Chave, dict[str, str]]  # per row: label key -> sigla as in map I
    livres: set[Chave]  # rows set aside: their list labels are not known
    codigos: dict[Chave, str]


def _parse_eleitos(
    rows: Sequence[Row],
    do_mapa_i: LinhasI,
    renomeados: Mapping[Chave, Chave],
    ato_id: str,
    origem: str,
) -> list[Eleito]:
    """Read map III: the elected of each organ and territory, in list order.

    ``renomeados`` gives, for a block whose heading names no row of map I, the
    row a versioned correction says it is. A correction for a block that is
    not there, or whose heading does name a row, is an error.
    """
    eleitos: list[Eleito] = []
    seen: set[Chave] = set()
    pending = dict(renomeados)
    for printed, body in _blocos(rows, origem, do_mapa_i.listas):
        chave = printed
        if printed in pending:
            if printed in do_mapa_i.listas:
                raise ParseError(f"{origem}: block {printed} is in map I; its correction is stale")
            chave = pending.pop(printed)
        if chave in seen or chave not in do_mapa_i.listas:
            raise ParseError(f"{origem}: block {printed} is repeated or is not in map I")
        seen.add(chave)
        eleitos.extend(
            Eleito(
                ato_id=ato_id,
                orgao=chave[0],
                codigo=do_mapa_i.codigos[chave],
                sigla=sigla,
                ordem=ordem,
                nome=name,
                fonte_local=where,
            )
            for where, sigla, ordem, name in _eleitos_do_bloco(
                body, do_mapa_i.listas[chave], livre=chave in do_mapa_i.livres
            )
        )
    if pending:
        raise ParseError(
            f"{origem}: corrections for blocks map III does not have: {sorted(pending)}"
        )
    return eleitos


# ------------------------------------------------------------------ reading

ROLES = ("mapa_i", "mapa_ii", "mapa_iii", "anexo")


def role_of(name: str) -> str | None:
    """Return which table a member of the archive is, from its file name."""
    lowered = PurePosixPath(name).name.lower()
    if "anexo" in lowered:
        return "anexo"
    if re.search(r"mapa_?iii|mapa_3|eleitos", lowered):
        return "mapa_iii"
    if re.search(r"mapa_?ii|mapa_2|mandatos", lowered):
        return "mapa_ii"
    if re.search(r"mapa_?i|mapa_1|resultados", lowered):
        return "mapa_i"
    return None


def _unica_folha(path: Path, where: str) -> Sequence[Row]:
    """Return the rows of the only sheet of a workbook that has any, from 'CÓD' on.

    The archive of 2013 keeps two empty sheets beside each table and puts a
    column before the code, empty except for a number on the rows that a
    rectification changed. That column is dropped; anything else in it is an
    unexpected layout.
    """
    book = CalamineWorkbook.from_path(str(path))
    sheets = [
        book.get_sheet_by_name(name).to_python(skip_empty_area=False) for name in book.sheet_names
    ]
    filled = [rows for rows in sheets if any(texto(cell) for row in rows for cell in row)]
    if len(filled) != 1:
        raise ParseError(f"{where} has {len(filled)} sheets with content, expected one")
    rows = filled[0]
    margin = next(
        (row.index(cell) for row in rows for cell in row if texto(cell).upper() == "CÓD"), 0
    )
    for number, row in enumerate(rows, start=1):
        for cell in row[:margin]:
            if texto(cell) and not isinstance(cell, (int, float)):
                raise ParseError(f"{where}!{number}: {cell!r} before the code column")
    return [row[margin:] for row in rows] if margin else rows


def read_tables(
    path: Path, *, origem: str, workdir: Path
) -> tuple[dict[str, Sequence[Row]], dict[str, str]]:
    """Read the four tables of the CNE archive; return them and where each came from.

    Members are extracted one by one into ``workdir`` under fixed names, so a
    hostile member name cannot write outside it, and oversized or unexpectedly
    numerous members are refused.
    """
    try:
        return _read_tables(path, origem, workdir)
    except zipfile.BadZipFile as error:
        raise ParseError(f"{origem}: not a readable ZIP archive ({error})") from error


def _read_tables(
    path: Path, origem: str, workdir: Path
) -> tuple[dict[str, Sequence[Row]], dict[str, str]]:
    tables: dict[str, Sequence[Row]] = {}
    names: dict[str, str] = {}
    with zipfile.ZipFile(path) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        if len(members) > MAX_MEMBERS:
            raise ParseError(f"{origem}: {len(members)} members, more than expected")
        # Prefer the OpenDocument copy of each table; the others are duplicates.
        for suffix in (".ods", ".xlsx", ".xls"):
            for member in members:
                role = role_of(member.filename)
                if role is None or role in tables or not member.filename.lower().endswith(suffix):
                    continue
                if member.file_size > MAX_MEMBER_BYTES:
                    raise ParseError(f"{origem}: {member.filename} is {member.file_size} bytes")
                target = workdir / f"{role}{suffix}"
                target.write_bytes(archive.read(member))
                tables[role] = _unica_folha(target, f"{origem}: {member.filename}")
                names[role] = f"{origem}:{member.filename}"
    missing = sorted(set(ROLES) - set(tables))
    if missing:
        raise ParseError(f"{origem}: tables not found in the archive: {missing}")
    return tables, names


@dataclass(frozen=True, slots=True)
class Correcoes:
    """The versioned corrections that apply to one archive (see ``parse_mapa``)."""

    sem_votos: Mapping[Chave, str] = field(default_factory=dict[Chave, str])
    blocos: Mapping[Chave, Chave] = field(default_factory=dict[Chave, Chave])
    motivos: Mapping[Chave, str] = field(default_factory=dict[Chave, str])


def read_archive(
    path: Path, *, ato_id: str, origem: str, workdir: Path, correcoes: Correcoes | None = None
) -> Parsed:
    """Read and parse the CNE archive. ``origem`` is its manifest path."""
    tables, names = read_tables(path, origem=origem, workdir=workdir)
    correcoes = correcoes or Correcoes()
    return parse_mapa(
        tables["mapa_i"],
        tables["mapa_ii"],
        tables["mapa_iii"],
        tables["anexo"],
        ato_id=ato_id,
        origens=(names["mapa_i"], names["mapa_ii"], names["mapa_iii"], names["anexo"]),
        sem_votos=correcoes.sem_votos,
        blocos=correcoes.blocos,
        motivos=correcoes.motivos,
    )
