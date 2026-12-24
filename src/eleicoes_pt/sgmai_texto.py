"""Parser for the SGMAI text files of the European elections of 1987 to 1999.

Each act is one ZIP archive of fixed-width records, in two layouts.

**1987, 1989 and 1994**: three members, ``Pe<yy>d.txt`` (districts, the two
regions and the national row), ``Pe<yy>c.txt`` (concelhos) and ``Pe<yy>f.txt``
(freguesias). A record is the code (6 characters), the name (30), the message
(3), the numbers of concelhos (3) and freguesias (4), a field that is always
zero (3), electors, voters, blank and null votes (7 each), and then one group
per list: sigla (9), votes (7), seats (3). Trailing spaces are cut. The files
print no date: the year is in the name of each member, and is checked.

**1999**: one member, ``ELPE``, of records of 820 characters, described by a
note inside the archive (``pe99fich.doc``): code (6), year (2), kind of row
(1: ``P`` country, ``R`` region, ``D`` district, ``C`` concelho, ``F``
freguesia), kind of election (3), date (6, ``ddmmyy``), activity (1), name
(40), message (3), concelhos (3), freguesias (4), seats (3), seats not yet
allotted (3), electors and voters (7 each), a percentage (5), blank votes (7),
a percentage (5), null votes (7), a percentage (5), the number of lists (2),
and twenty groups of sigla (15), votes (7), percentage (5), seats (3) and
percentage of seats (5). The date and the kind of election are checked on
every record. Percentages are not read.

The members list the same territories for every act; a record whose message
says that the territory did not exist at the act carries no figures and is not
a territory of the act. The meaning of the messages is given only by the note
``pe99msg.doc`` of the 1999 archive, in whose words they are kept.

The deputies are elected by the whole country, so seats are read on the
national record only; elsewhere the seat fields hold zeros, which are not
seats. Like every parser here, this one reports what the source says.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from eleicoes_pt.model import CODIGO, Parsed, ParseError, Resultado, ResultadoOpcao

ORGAOS = ("PE",)
CODIFICACAO = "cp850"
MAX_MEMBROS = 8
MAX_BYTES = 8_000_000  # of one member, unpacked
NORMAL, INEXISTENTE = "000", "500"
NIVEIS = {"P": "pais", "R": "regiao", "D": "distrito", "C": "concelho", "F": "freguesia"}

# The messages, as the note pe99msg.doc of the 1999 archive words them (read on
# 2026-12-24). The older archives use the same codes and explain none.
LEGENDA = {
    "001": "CONCELHO CRIADO EM 1998. FREGUESIAS DESTACADAS DE GUIMARAES FELGUEIRAS LOUSADA",
    "002": "CONCELHO CRIADO EM 1998. FREGUESIAS DESTACADAS DE LOURES",
    "003": "CONCELHO CRIADO EM 1998. FREGUESIAS DESTACADAS DE SANTO TIRSO",
    "004": "5 FREGUESIAS DESTACADAS EM 1998 PARA O CONCELHO DE VIZELA",
    "005": "1 FREGUESIA DESTACADA EM 1998 PARA O CONCELHO DE VIZELA",
    "006": "7 FREGUESIAS DESTACADAS EM 1998 PARA O CONCELHO DE ODIVELAS",
    "007": "8 FREGUESIAS DESTACADAS EM 1998 PARA O CONCELHO DE TROFA",
    "100": "A VOTACAO DOS RESIDENTES NOS PAISES DA CEE NAO ESTA INCLUIDA",
    "500": "CIRCULO NAO EXISTENTE NESTA DATA",
    "600": "NÃO HOUVE VOTAÇÃO",
}
NOTA_LEGENDA = (
    "O significado das mensagens vem da nota pe99msg.doc do arquivo das europeias de 1999; "
    "os arquivos de 1987, 1989 e 1994 usam os mesmos códigos e não os explicam."
)
NOTA_SEM_DATA = (
    "Os ficheiros não trazem a data do ato; o ano consta do nome de cada ficheiro do arquivo."
)
NOTA_MANDATOS = (
    "O ficheiro dá {total} mandatos e {por_atribuir} por atribuir: os mandatos de cada lista "
    "não constam."
)
NOTA_DOCUMENTOS = "O arquivo traz também {nomes}, que descrevem o registo e as mensagens."

_MEMBRO = re.compile(r"pe(\d{2})([cdf])\.txt", re.IGNORECASE)
_DIGITOS = re.compile(r"[0-9]+")
_CABECA, _GRUPO = 77, 19  # widths of the fixed part and of one list, 1987 to 1994
_REGISTO, _FIXO, _LISTA, _LISTAS = 820, 120, 35, 20  # the record of 1999


@dataclass(frozen=True, slots=True)
class _Registo:
    """One record, whatever the layout: text fields still as printed."""

    nivel: str
    codigo: str
    nome: str
    mensagem: str
    figuras: tuple[str, str, str, str]  # electors, voters, blank and null votes
    mandatos: tuple[str, str] | None  # seats and seats not allotted, where printed
    listas: tuple[tuple[str, str, str], ...]  # sigla, votes, seats
    where: str


def _numero(text: str, where: str) -> int:
    digits = text.strip()
    if not _DIGITOS.fullmatch(digits):
        raise ParseError(f"{where}: {text!r} is not a count")
    return int(digits)


def _forma(codigo: str) -> str:
    if codigo.endswith("0000"):
        return "distrito"
    return "concelho" if codigo.endswith("00") else "freguesia"


def _codigo(text: str, nivel: str, where: str) -> str:
    """Return the code of a record, checked against the level the record is of."""
    if not CODIGO.fullmatch(text):
        raise ParseError(f"{where}: {text!r} is not a territory code")
    expected = nivel if nivel in ("concelho", "freguesia") else "distrito"
    if _forma(text) != expected:
        raise ParseError(f"{where}: {text} is not a {nivel} code")
    return text


def _linhas(content: bytes, origem: str) -> list[tuple[int, str]]:
    try:
        text = content.decode(CODIFICACAO)
    except UnicodeDecodeError as error:  # pragma: no cover - cp850 maps every byte
        raise ParseError(f"{origem}: not {CODIFICACAO} text") from error
    found = [(number, line) for number, line in enumerate(text.splitlines(), start=1) if line]
    if not found:
        raise ParseError(f"{origem}: no records")
    return found


def _antigo(content: bytes, tipo: str, origem: str) -> list[_Registo]:
    """Read one member of the archives of 1987 to 1994."""
    found: list[_Registo] = []
    for number, line in _linhas(content, origem):
        where = f"{origem}!{number}"
        groups = max(0, -(-(len(line) - _CABECA) // _GRUPO))
        width = _CABECA + groups * _GRUPO
        # Only the spaces that end the last field are cut from a record.
        if len(line) < _CABECA - 6 or width - len(line) > 6:
            raise ParseError(f"{where}: a record of {len(line)} characters")
        record = line.ljust(width)
        nome = " ".join(record[6:36].split())
        if tipo == "c":
            nivel = "concelho"
        elif tipo == "f":
            nivel = "freguesia"
        elif nome == "TOTAL NO PAIS":
            nivel = "pais"
        else:
            nivel = "regiao" if nome.startswith("R. A. ") else "distrito"
        if record[46:49].strip() != "0":
            raise ParseError(f"{where}: unexpected value {record[46:49]!r} after the freguesias")
        listas = tuple(
            (part[:9].strip(), part[9:16], part[16:19])
            for part in (record[start : start + _GRUPO] for start in range(_CABECA, width, _GRUPO))
        )
        found.append(
            _Registo(
                nivel,
                _codigo(record[:6], nivel, where),
                nome,
                record[36:39].strip() or NORMAL,
                (record[49:56], record[56:63], record[63:70], record[70:77]),
                None,
                listas,
                where,
            )
        )
    return found


def _novo(content: bytes, data_ato: date, origem: str) -> list[_Registo]:
    """Read the member of the archive of 1999."""
    found: list[_Registo] = []
    dia = data_ato.strftime("%d%m%y")
    for number, line in _linhas(content, origem):
        where = f"{origem}!{number}"
        if len(line) != _REGISTO:
            raise ParseError(f"{where}: a record of {len(line)} characters, not {_REGISTO}")
        if line[9:12] != "PE " or line[12:18] != dia:
            raise ParseError(
                f"{where}: the record is of {line[9:12].strip()!r} on {line[12:18]!r}, "
                f"not of the European election of {data_ato.isoformat()}"
            )
        if line[8] not in NIVEIS:
            raise ParseError(f"{where}: unknown kind of row {line[8]!r}")
        nivel = NIVEIS[line[8]]
        groups = [
            line[start : start + _LISTA] for start in range(_FIXO, _FIXO + _LISTAS * _LISTA, _LISTA)
        ]
        listas = tuple((part[:15].strip(), part[15:22], part[27:30]) for part in groups)
        filled = sum(1 for sigla, _, _ in listas if sigla)
        if _numero(line[118:120], where) != filled:
            raise ParseError(f"{where}: {line[118:120]} lists announced, {filled} printed")
        found.append(
            _Registo(
                nivel,
                _codigo(line[:6], nivel, where),
                " ".join(line[19:59].split()),
                line[59:62].strip() or NORMAL,
                (line[75:82], line[82:89], line[94:101], line[106:113]),
                (line[69:72], line[72:75]),
                listas,
                where,
            )
        )
    return found


def _mandatos(registo: _Registo) -> tuple[int | None, bool]:
    """Return the seats the record gives the act and whether its lists have seats.

    Only the national record has seats. Where it says that seats are still to
    be allotted, the zeros of its lists are not seats either.
    """
    if registo.mandatos is None:
        return None, registo.nivel == "pais"
    total, waiting = (_numero(text, registo.where) for text in registo.mandatos)
    if registo.nivel != "pais":
        if total or waiting:
            raise ParseError(f"{registo.where}: seats printed on a {registo.nivel} record")
        return None, False
    if waiting not in (0, total):
        raise ParseError(f"{registo.where}: {waiting} of {total} seats still to be allotted")
    return total, waiting == 0


def _listas(registo: _Registo, com_mandatos: bool) -> list[tuple[str, int, int | None]]:
    """Return (sigla, votes, seats) of each list a record fills."""
    found: list[tuple[str, int, int | None]] = []
    for sigla, votos, mandatos in registo.listas:
        seats = _numero(mandatos, registo.where) if mandatos.strip() else 0
        if not sigla:
            if votos.strip("0 ") or seats:
                raise ParseError(f"{registo.where}: votes without the name of a list")
            continue
        if seats and not com_mandatos:
            raise ParseError(f"{registo.where}: {seats} seats printed where none are allotted")
        if sigla in {name for name, _, _ in found}:
            raise ParseError(f"{registo.where}: list {sigla!r} appears twice")
        found.append((sigla, _numero(votos, registo.where), seats if com_mandatos else None))
    return found


def _juntar(registos: Sequence[_Registo], *, ato_id: str, orgao: str, origem: str) -> Parsed:
    parsed = Parsed(notas={"nota legenda": NOTA_LEGENDA})
    seen: set[tuple[str, str]] = set()
    for registo in registos:
        if registo.mensagem not in LEGENDA and registo.mensagem != NORMAL:
            raise ParseError(f"{registo.where}: unknown message {registo.mensagem!r}")
        figuras = [_numero(text, registo.where) for text in registo.figuras]
        if registo.mensagem == INEXISTENTE:
            if any(figuras) or any(sigla for sigla, _, _ in registo.listas):
                raise ParseError(f"{registo.where}: figures on a territory that did not exist")
            continue
        if (registo.nivel, registo.codigo) in seen:
            raise ParseError(f"{registo.where}: code {registo.codigo} appears twice")
        seen.add((registo.nivel, registo.codigo))
        total, com_mandatos = _mandatos(registo)
        if total and not com_mandatos and registo.mandatos is not None:
            parsed.notas["nota mandatos"] = NOTA_MANDATOS.format(
                total=total, por_atribuir=_numero(registo.mandatos[1], registo.where)
            )
        mensagem = None
        if registo.mensagem != NORMAL:
            mensagem = LEGENDA[registo.mensagem]
            parsed.notas[f"mensagem {registo.mensagem}"] = mensagem
        parsed.resultados.append(
            Resultado(
                ato_id=ato_id,
                orgao=orgao,
                codigo=registo.codigo,
                nivel=registo.nivel,
                nome=registo.nome,
                nome_pai=None,
                inscritos=figuras[0],
                votantes=figuras[1],
                brancos=figuras[2],
                nulos=figuras[3],
                mandatos=total,
                mensagem=mensagem,
                fonte_local=registo.where,
            )
        )
        parsed.opcoes.extend(
            ResultadoOpcao(
                ato_id=ato_id,
                orgao=orgao,
                codigo=registo.codigo,
                nivel=registo.nivel,
                sigla=sigla,
                denominacao=None,
                votos=votos,
                mandatos=seats,
                fonte_local=registo.where,
            )
            for sigla, votos, seats in _listas(registo, com_mandatos)
        )
    if not parsed.resultados:
        raise ParseError(f"{origem}: no data records")
    if sum(1 for row in parsed.resultados if row.nivel == "pais") != 1:
        raise ParseError(f"{origem}: expected one national record")
    return parsed


def _membros(conteudo: bytes, origem: str) -> dict[str, bytes]:
    """Return the members of the archive, read in memory and never unpacked to disk."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(conteudo))
    except zipfile.BadZipFile as error:
        raise ParseError(f"{origem}: not a ZIP archive") from error
    with archive:
        infos = archive.infolist()
        if not 0 < len(infos) <= MAX_MEMBROS:
            raise ParseError(f"{origem}: {len(infos)} members in the archive")
        found: dict[str, bytes] = {}
        for info in infos:
            name = info.filename.strip()
            if info.flag_bits & 0x1 or info.file_size > MAX_BYTES or name in found:
                raise ParseError(f"{origem}: unexpected member {name!r}")
            try:
                with archive.open(info) as member:
                    content = member.read(MAX_BYTES + 1)
            except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as error:
                raise ParseError(f"{origem}: cannot read the member {name!r}") from error
            if len(content) > MAX_BYTES:
                raise ParseError(f"{origem}: the member {name!r} is too large")
            found[name] = content
    return found


def parse_arquivo(
    conteudo: bytes, *, ato_id: str, data_ato: date, orgao: str, origem: str
) -> Parsed:
    """Parse one archive; ``origem`` is its path under ``data/raw``."""
    if orgao not in ORGAOS:
        raise ParseError(f"{origem}: unknown organ {orgao!r}")
    membros = _membros(conteudo, origem)
    if "ELPE" in membros:
        outros = sorted(name for name in membros if name != "ELPE")
        if not all(name.lower().endswith(".doc") for name in outros):
            raise ParseError(f"{origem}: unexpected members {outros}")
        registos = _novo(membros["ELPE"], data_ato, f"{origem}:ELPE")
        parsed = _juntar(registos, ato_id=ato_id, orgao=orgao, origem=origem)
        if outros:
            parsed.notas["nota documentos"] = NOTA_DOCUMENTOS.format(nomes=", ".join(outros))
        return parsed
    tipos: dict[str, str] = {}
    for name in membros:
        match = _MEMBRO.fullmatch(name)
        if match is None:
            raise ParseError(f"{origem}: unexpected member {name!r}")
        if int(match.group(1)) != data_ato.year % 100:
            raise ParseError(f"{origem}: the member {name!r} is not for {data_ato.year}")
        tipos[match.group(2).lower()] = name
    if sorted(tipos) != ["c", "d", "f"]:
        raise ParseError(f"{origem}: expected the members c, d and f, found {sorted(membros)}")
    registos = [
        registo
        for tipo in ("d", "c", "f")
        for registo in _antigo(membros[tipos[tipo]], tipo, f"{origem}:{tipos[tipo]}")
    ]
    parsed = _juntar(registos, ato_id=ato_id, orgao=orgao, origem=origem)
    parsed.notas["nota data"] = NOTA_SEM_DATA
    return parsed
