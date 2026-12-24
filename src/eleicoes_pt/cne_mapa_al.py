"""Parser for the CNE official map of local elections (Mapa Oficial), as spreadsheets.

The CNE publishes the map of each act as an archive with four tables:

* **map I**: registered, voters, blank, null and the votes of each list, one row
  per organ and territory (CM and AM per concelho, AF per freguesia);
* **map II**: percentage and seats (``%`` and ``M``) of each list;
* **map III**: the names of the elected, in blocks: a row with the territory and
  the organ, a row of list labels, then names in the column of their list; lists
  beyond the fourth continue under a second row of labels;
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
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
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
_NOTA = re.compile(r"\s*(\((?:\d+|[A-Za-z])\))\s*$")
_LEGENDA = re.compile(r"\s*(\((?:\d+|[A-Za-z])\))\s*(.*)")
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
    letters = {
        match.group(1): index
        for index, cell in enumerate(header)
        if (match := _ANNEX_SIGLA.fullmatch(texto(cell).upper()))
    }
    if not letters:
        raise ParseError(f"{origem}: no '[A]SIGLA' columns in the annex header")
    decoded: dict[Chave, Letras] = {}
    for linha in _linhas(rows, start + 1, c_org, origem):
        entry: Letras = {}
        for letter, index in letters.items():
            sigla = texto(linha.cell(index))
            if sigla:
                entry[letter] = (sigla, texto(linha.cell(index + 1)) or None)
        decoded[linha.chave] = entry
    return decoded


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
            marker = str(match.group(1)).upper()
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
) -> dict[Chave, Valores]:
    """Read map II: the seats of each list, per row, keyed by column."""
    start = _find_header(mapa_ii, origem)
    c_org = _column_of(mapa_ii[start - 1 : start + 1], "ÓRG", origem)
    colunas = _colunas(mapa_ii, start, c_org + 1, origem)
    units = mapa_ii[start + 1]
    for index in colunas.todas():
        if (texto(units[index]), texto(units[index + 1])) != ("%", "M"):
            raise ParseError(f"{origem}: column {index} is not a '%'/'M' pair")
    return {
        linha.chave: _valores(linha, colunas, anexo.get(linha.chave, {}), 2)
        for linha in _linhas(mapa_ii, start + 2, c_org, origem)
    }


def parse_mapa(
    mapa_i: Sequence[Row],
    mapa_ii: Sequence[Row],
    mapa_iii: Sequence[Row],
    anexo_rows: Sequence[Row],
    *,
    ato_id: str,
    origens: tuple[str, str, str, str],
) -> Parsed:
    """Parse the four tables of one official map into rows."""
    o_i, o_ii, o_iii, o_anexo = origens
    anexo = parse_anexo(anexo_rows, o_anexo)
    mandatos = _ler_mandatos(mapa_ii, anexo, o_ii)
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
    listas: dict[Chave, dict[str, str]] = {}  # per row: label key -> sigla as in map I
    codigos: dict[Chave, str] = {}
    last_row = start
    for linha in _linhas(mapa_i, start + 1, c_org, o_i):
        last_row = int(linha.where.rsplit("!", 1)[1])
        if linha.chave not in mandatos:
            raise ParseError(f"{linha.where}: {linha.chave} is in map I but not in map II")
        votos = _valores(linha, colunas, anexo.get(linha.chave, {}), 1)
        seats = _juntar(votos, mandatos[linha.chave], linha.where)
        codigo = codigo_de(linha.cell(0), linha.where)
        codigos[linha.chave] = codigo
        # Labels map III may use for each list: its sigla and its full name.
        aliases = {chave_sigla(name): sigla for sigla, _, name in votos.values() if name}
        aliases.update({chave_sigla(sigla): sigla for sigla, _, _ in votos.values()})
        listas[linha.chave] = aliases
        nivel = "freguesia" if linha.orgao == "AF" else "concelho"
        figures, nota = _turnout(linha, turnout_columns)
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
                mensagem=f"nota {nota}" if nota else None,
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
            )
            for column, (sigla, value, name) in votos.items()
        )
    if not codigos:
        raise ParseError(f"{o_i}: no data rows")
    missing = sorted(set(mandatos) - set(codigos))
    if missing:
        raise ParseError(f"{o_ii}: in map II but not in map I: {missing[:5]}")
    for marker, note in _legenda(mapa_i, last_row).items():
        parsed.notas[f"nota {marker}"] = note

    parsed.eleitos.extend(_parse_eleitos(mapa_iii, listas, codigos, ato_id, o_iii))
    return parsed


def _blocos(
    rows: Sequence[Row], origem: str
) -> Iterator[tuple[Chave, list[tuple[str, dict[int, str]]]]]:
    """Yield each block of map III: its key and its non-empty rows (where, cells)."""
    start = _find_header(rows, origem)
    c_org = _column_of([rows[start]], "ÓRG", origem)
    chave: Chave | None = None
    body: list[tuple[str, dict[int, str]]] = []
    for number, row in enumerate(rows[start + 1 :], start=start + 2):
        where = f"{origem}!{number}"
        cells = {i: texto(c) for i, c in enumerate(row) if texto(c)}
        if not cells:
            continue
        if cells.get(c_org) in ORGAOS_LOCAIS and not isinstance(row[1], (int, float)):
            if chave is not None:
                yield chave, body
            chave, body = _chave(cells[c_org], row, where)[0], []
        elif chave is None:
            raise ParseError(f"{where}: text before the first block: {list(cells.values())!r}")
        else:
            body.append((where, cells))
    if chave is not None:
        yield chave, body


def _eleitos_do_bloco(
    body: list[tuple[str, dict[int, str]]], known: dict[str, str]
) -> Iterator[tuple[str, str | None, int, str]]:
    """Yield (where, sigla, position, name) for the names of one block.

    Where no list stood (a plenary of electors) the names come without labels
    and have no sigla. Otherwise the first row is always list labels. A later row is a second row of labels
    only if every cell is a list of that territory not yet used; anything else
    is names. A label that matches no list of map I is kept as printed, so the
    mismatch stays visible downstream.
    """
    if not known:  # no list stood: a plenary of electors, the names come without labels
        names = [(where, name) for where, cells in body for name in cells.values()]
        yield from ((where, None, ordem, name) for ordem, (where, name) in enumerate(names, 1))
        return
    columns: dict[int, str] = {}
    counts: dict[str, int] = {}
    siglas = set(known.values())
    for where, cells in body:
        labels = {i: known.get(chave_sigla(v.lstrip("+ ")), v) for i, v in cells.items()}
        distinct = len(set(labels.values())) == len(labels)
        fresh = distinct and all(v in siglas and v not in counts for v in labels.values())
        if not columns or fresh:
            if not distinct or set(labels.values()) & set(counts):
                raise ParseError(f"{where}: repeated list label in {list(cells.values())!r}")
            columns = labels
            counts.update(dict.fromkeys(labels.values(), 0))
            continue
        for index, name in cells.items():
            sigla = columns.get(index)
            if sigla is None:
                raise ParseError(f"{where}: name {name!r} under no list label")
            if " " not in name:
                raise ParseError(f"{where}: {name!r} is neither a known list nor a full name")
            counts[sigla] += 1
            yield where, sigla, counts[sigla], name


def _parse_eleitos(
    rows: Sequence[Row],
    listas: dict[Chave, dict[str, str]],
    codigos: dict[Chave, str],
    ato_id: str,
    origem: str,
) -> list[Eleito]:
    """Read map III: the elected of each organ and territory, in list order."""
    eleitos: list[Eleito] = []
    seen: set[Chave] = set()
    for chave, body in _blocos(rows, origem):
        if chave in seen or chave not in listas:
            raise ParseError(f"{origem}: block {chave} is repeated or is not in map I")
        seen.add(chave)
        eleitos.extend(
            Eleito(
                ato_id=ato_id,
                orgao=chave[0],
                codigo=codigos[chave],
                sigla=sigla,
                ordem=ordem,
                nome=name,
                fonte_local=where,
            )
            for where, sigla, ordem, name in _eleitos_do_bloco(body, listas[chave])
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
                book = CalamineWorkbook.from_path(str(target))
                if len(book.sheet_names) != 1:
                    raise ParseError(f"{origem}: {member.filename} has several sheets")
                sheet = book.get_sheet_by_name(book.sheet_names[0])
                tables[role] = sheet.to_python(skip_empty_area=False)
                names[role] = f"{origem}:{member.filename}"
    missing = sorted(set(ROLES) - set(tables))
    if missing:
        raise ParseError(f"{origem}: tables not found in the archive: {missing}")
    return tables, names


def read_archive(path: Path, *, ato_id: str, origem: str, workdir: Path) -> Parsed:
    """Read and parse the CNE archive. ``origem`` is its manifest path."""
    tables, names = read_tables(path, origem=origem, workdir=workdir)
    return parse_mapa(
        tables["mapa_i"],
        tables["mapa_ii"],
        tables["mapa_iii"],
        tables["anexo"],
        ato_id=ato_id,
        origens=(names["mapa_i"], names["mapa_ii"], names["mapa_iii"], names["anexo"]),
    )
