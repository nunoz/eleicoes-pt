"""The deputies of the parliamentary elections until 1995, typed from the CNE's official maps.

These maps are images without text. Their lists of those elected were read three times, apart
from one another, and every line on which the readings differed was looked at again; what stayed
in doubt has no name in the file, only the reason (ADR 0032).

The file keeps each name as the map prints it, with the page it is on, and beside it the name a
later declaration of the journal gives instead. The numbers the map prints are what the typing is
checked against: how many each list elected, how many each constituency elects, and the total.

No message quotes a name.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import cast

from eleicoes_pt.cne_eleitos_regionais import NOTA_ORDEM, validar_nome
from eleicoes_pt.model import Eleito, Lugar, Parsed, ParseError
from eleicoes_pt.transcricao import campos, inteiro, ler_yaml, texto

MAX_BYTES = 80_000
MAX_CIRCULOS = 24
MAX_LISTAS = 12  # with someone elected, in one constituency
MAX_DEPUTADOS = 263  # those of 1976, the largest Assembly
MAX_PAGINA = 20
CAMPOS = frozenset(
    {"ficheiro", "sha256", "publicacao", "data", "deputados", "retificacao", "circulos"}
)
CAMPOS_DA_RETIFICACAO = frozenset({"ficheiro", "sha256", "publicacao"})
CAMPOS_DO_CIRCULO = frozenset({"nome", "deputados", "listas"})
CAMPOS_DA_LISTA = frozenset({"titulo", "sigla", "deputados", "eleitos"})
LIDO = frozenset({"pagina", "nome"})
RETIFICADO = frozenset({"pagina", "nome", "retificado"})
EM_DUVIDA = frozenset({"pagina", "duvida"})
RETIRADO = frozenset({"pagina", "retirado"})  # taken out at the request of the person
REGIOES = frozenset({"Açores", "Madeira"})
CONTINENTES = frozenset({"Europa", "Fora da Europa"})
NOTA_TRANSCRICAO = (
    "O mapa publicado é uma imagem sem texto. Cada nome desta fonte é uma transcrição feita pelo "
    "projeto, com a página de origem, e está escrito como o mapa o imprime, mesmo onde a grafia "
    "parece gralha, salvo os que uma declaração retificou (ADR 0032)."
)
NOTA_DUVIDAS = (
    "Nomes que ficaram em dúvida e não estão carregados: {n}. O lugar que ocupam na lista fica "
    "vago na ordem."
)
NOTA_RETIRADOS = "Nomes que não estão carregados por um pedido de remoção: {n}."
NOTA_RETIFICACAO = (
    "Uma declaração publicada no Diário da República corrige nomes do mapa; correções aplicadas: "
    "{n}. Está carregado o nome corrigido, e a linha indica os dois ficheiros."
)


@dataclass(frozen=True, slots=True)
class Documento:
    """A file of the CNE: where it is kept and its checksum."""

    ficheiro: str
    sha256: str


@dataclass(slots=True)
class _Leitura:
    """What is known while the file is read."""

    ato_id: str
    mapa: str
    retificacao: str | None
    parsed: Parsed = field(default_factory=Parsed)
    retirados: int = 0
    impressos: set[str] = field(default_factory=set)  # every name of the file, as printed too
    motivos: list[str] = field(default_factory=list)  # why each doubt is one
    retificados: int = 0
    lugares: int = 0


def _entradas(value: object, limit: int, where: str) -> list[object]:
    if not isinstance(value, list) or not 0 < len(cast("list[object]", value)) <= limit:
        raise ParseError(f"{where}: not a list, or too long")
    return cast("list[object]", value)


def _pagina(value: object, where: str) -> int:
    number = inteiro(value, where)
    if number > MAX_PAGINA:
        raise ParseError(f"{where}: not a page of the map")
    return number


def _nivel(circulo: str) -> str:
    if circulo in CONTINENTES:
        return "continente"
    return "regiao" if circulo in REGIOES else "distrito"


def _eleito(entry: object, leitura: _Leitura, where: str) -> tuple[str, str] | None:
    """Return a name and where it is printed, or None for one in doubt or taken out."""
    given = frozenset(cast("dict[str, object]", entry)) if isinstance(entry, dict) else None
    if given not in (LIDO, RETIFICADO, EM_DUVIDA, RETIRADO):
        raise ParseError(f"{where}: neither a name nor a doubt")
    row = cast("dict[str, object]", entry)
    page = f"{leitura.mapa}#p{_pagina(row['pagina'], where)}"
    if "duvida" in row:
        leitura.motivos.append(texto(row["duvida"], where))
        return None
    if "retirado" in row:
        if row["retirado"] is not True:
            raise ParseError(f"{where}: neither a name nor a doubt")
        leitura.retirados += 1
        return None
    name = validar_nome(texto(row["nome"], where), where)
    leitura.impressos.add(name)
    if "retificado" not in row:
        return name, page
    if leitura.retificacao is None:
        raise ParseError(f"{where}: a correction and no declaration that makes it")
    change = campos(row["retificado"], LIDO, where)
    corrected = validar_nome(texto(change["nome"], where), where)
    if corrected == name:
        raise ParseError(f"{where}: a correction that changes nothing")
    leitura.retificados += 1
    return corrected, f"{page}; {leitura.retificacao}#p{_pagina(change['pagina'], where)}"


def _lista(
    entry: object, codigo: str, nivel: str, leitura: _Leitura, where: str
) -> tuple[str, int]:
    """Read one list and return its sigla and how many it elected."""
    row = campos(entry, CAMPOS_DA_LISTA, where)
    texto(row["titulo"], where)
    sigla = texto(row["sigla"], where)
    elected = inteiro(row["deputados"], where)
    entries = _entradas(row["eleitos"], MAX_DEPUTADOS, where)
    if len(entries) != elected:
        raise ParseError(f"{where}: {len(entries)} names where the map says {elected}")
    names: set[str] = set()
    for number, person in enumerate(entries, start=1):
        found = _eleito(person, leitura, f"{where}: eleitos[{number}]")
        if found is None:
            continue
        name, page = found
        if name in names:
            raise ParseError(f"{where}: eleitos[{number}]: a name for the second time")
        names.add(name)
        leitura.parsed.eleitos.append(
            Eleito(leitura.ato_id, "AR", codigo, sigla, number, name, page, nivel)
        )
    return sigla, elected


def _circulo(entry: object, number: int, leitura: _Leitura, where: str) -> str:
    """Read one constituency and return its name."""
    row = campos(entry, CAMPOS_DO_CIRCULO, where)
    name = texto(row["nome"], where)
    codigo, nivel = f"{number:02d}", _nivel(name)
    lists = [
        _lista(item, codigo, nivel, leitura, f"{where}: listas[{place}]")
        for place, item in enumerate(_entradas(row["listas"], MAX_LISTAS, where), start=1)
    ]
    if len({sigla for sigla, _ in lists}) != len(lists):
        raise ParseError(f"{where}: a list for the second time")
    seats = inteiro(row["deputados"], where)
    if sum(n for _, n in lists) != seats:
        raise ParseError(f"{where}: lists that do not add up to the {seats} of the constituency")
    leitura.lugares += seats
    leitura.parsed.lugares.append(Lugar("AR", nivel, codigo, name, None, "", leitura.mapa))
    return name


def _conferir_documento(row: dict[str, object], documento: Documento, origem: str) -> None:
    if (row["ficheiro"], row["sha256"]) != (documento.ficheiro, documento.sha256):
        raise ParseError(f"{origem}: a transcription of another file than {documento.ficheiro}")


def _conferir_retificacao(value: object, documento: Documento | None, origem: str) -> str | None:
    """Return where the declaration was published, if there is one."""
    if (value is None) != (documento is None):
        raise ParseError(f"{origem}: a declaration that only the file or the catalogue has")
    if value is None or documento is None:
        return None
    row = campos(value, CAMPOS_DA_RETIFICACAO, origem)
    _conferir_documento(row, documento, origem)
    return texto(row["publicacao"], origem)


def _notas(row: dict[str, object], leitura: _Leitura, declared: str | None, origem: str) -> None:
    notes = leitura.parsed.notas
    published = texto(row["publicacao"], origem)
    notes["nota transcrição"] = f"{NOTA_TRANSCRICAO} {published}"
    notes["nota eleitos"] = NOTA_ORDEM
    if leitura.motivos:
        notes["nota dúvidas"] = NOTA_DUVIDAS.format(n=len(leitura.motivos))
    if leitura.retirados:
        notes["nota retirados"] = NOTA_RETIRADOS.format(n=leitura.retirados)
    if declared is not None and not leitura.retificados + leitura.retirados:
        raise ParseError(f"{origem}: a declaration that corrects no name")
    if declared is not None:
        notes["nota retificação"] = f"{NOTA_RETIFICACAO.format(n=leitura.retificados)} {declared}"
    names = leitura.impressos | {person.nome for person in leitura.parsed.eleitos}
    said = (published, declared or "", *leitura.motivos)
    if any(name in note for note in said for name in names):
        raise ParseError(f"{origem}: a remark that names a deputy")


def parse_deputados(
    conteudo: bytes,
    *,
    ato_id: str,
    data_ato: date,
    mapa: Documento,
    retificacao: Documento | None,
    origem: str,
) -> Parsed:
    """Return the deputies typed from the map of one parliamentary election."""
    row = ler_yaml(conteudo, CAMPOS, MAX_BYTES, origem)
    _conferir_documento(row, mapa, origem)
    if row["data"] != data_ato:
        raise ParseError(f"{origem}: not of the election of {data_ato.isoformat()}")
    declared = _conferir_retificacao(row["retificacao"], retificacao, origem)
    leitura = _Leitura(ato_id, mapa.ficheiro, retificacao.ficheiro if retificacao else None)
    names = [
        _circulo(entry, number, leitura, f"{origem}: circulos[{number}]")
        for number, entry in enumerate(_entradas(row["circulos"], MAX_CIRCULOS, origem), start=1)
    ]
    if len(set(names)) != len(names):
        raise ParseError(f"{origem}: a constituency for the second time")
    total = inteiro(row["deputados"], origem)
    if leitura.lugares != total:
        raise ParseError(f"{origem}: {leitura.lugares} seats where the map says {total}")
    _notas(row, leitura, declared, origem)
    return leitura.parsed
