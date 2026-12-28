"""Transcriptions of official maps that are images (``data/transcricoes/<ato_id>.yaml``).

The maps of the presidential elections of 1976 to 1991 have no text to read: one
row of national totals, typed from the page (ADR 0031). The transcription
says what the page prints and nothing else, and names the exact file it was made
from: a file with another checksum needs a new reading.

What the page prints must add up, or the build fails: blank, null and candidates'
votes against the voters, the valid votes against their printed total, and every
printed percentage against the votes it is of. Nothing here is computed for the
data: a figure the page does not print is left empty.

No message quotes a name.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from datetime import date
from typing import Any, cast, override

import yaml

from eleicoes_pt.cne_eleitos_regionais import validar_nome
from eleicoes_pt.cne_mapa_nacional import (
    CODIGO_TOTAL,
    MAX_LISTAS,
    NOTA_SEGUNDO_SUFRAGIO,
    NOTA_TOTAL,
    TOLERANCIA,
)
from eleicoes_pt.model import Parsed, ParseError, Presidente, Resultado, ResultadoOpcao

MAX_BYTES = 20_000
MAX_VOTOS = 20_000_000
MAX_NOTA = 500
CAMPOS = frozenset(
    {
        "ficheiro",
        "sha256",
        "pagina",
        "publicacao",
        "data",
        "inscritos",
        "votantes",
        "participacao",
        "brancos",
        "nulos",
        "validos",
        "candidatos",
        "eleito",
        "observacao",
    }
)
CAMPOS_DO_CANDIDATO = frozenset({"nome", "votos", "percentagem"})
NOTA_TRANSCRICAO = (
    "O mapa publicado é uma imagem sem texto. Os números e os nomes foram transcritos pelo "
    "projeto e conferidos com as somas e as percentagens que o próprio mapa imprime (ADR 0031)."
)


def inteiro(value: object, where: str) -> int:
    """Return a number of electors, votes or seats, which is never zero."""
    if type(value) is not int or not 0 < value <= MAX_VOTOS:
        raise ParseError(f"{where}: not a number of electors or votes")
    return value


def texto(value: object, where: str) -> str:
    """Return a short text, without quoting it where it is not one."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_NOTA:
        raise ParseError(f"{where}: not a text, or too long")
    return value.strip()


def campos(value: object, expected: frozenset[str], where: str) -> dict[str, object]:
    """Return an entry that has the fields expected of it and no other."""
    if not isinstance(value, dict) or set(cast("dict[object, object]", value)) != expected:
        raise ParseError(f"{where}: the fields must be {sorted(expected)}")
    return cast("dict[str, object]", value)


def _conferir_percentagem(printed: object, part: int, whole: int, where: str) -> None:
    if type(printed) not in (int, float):
        raise ParseError(f"{where}: not a percentage")
    # Written so that a value that is not a number fails too.
    if not abs(100 * part / whole - cast("float", printed)) <= TOLERANCIA:
        raise ParseError(f"{where}: a percentage that is not that of the figures typed")


class _SemRepetidos(yaml.SafeLoader):
    """The safe loader, refusing a key written twice in the same entry."""

    @override
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        found = super().construct_mapping(node, deep=deep)
        if len(found) != len(node.value):
            raise yaml.constructor.ConstructorError(None, None, "a field for the second time")
        return found


def ler_yaml(
    conteudo: bytes, expected: frozenset[str], max_bytes: int, origem: str
) -> dict[str, object]:
    """Return the fields of a transcription: none missing, unknown or written twice."""
    if len(conteudo) > max_bytes:
        raise ParseError(f"{origem}: larger than the {max_bytes} bytes allowed")
    try:
        loaded = cast("object", yaml.load(conteudo, Loader=_SemRepetidos))  # noqa: S506 - a safe loader
    except (yaml.YAMLError, ValueError, RecursionError) as error:
        # The text of the error quotes the line, which may be a name.
        raise ParseError(f"{origem}: not YAML ({type(error).__name__})") from None
    return campos(loaded, expected, origem)


def _ler_votos(value: object, origem: str) -> dict[str, tuple[int, object]]:
    """Return the votes and the printed percentage of each candidate, in the order of the page."""
    if not isinstance(value, list) or not 2 <= len(cast("list[object]", value)) <= MAX_LISTAS:
        raise ParseError(f"{origem}: a map without its candidates")
    votes: dict[str, tuple[int, object]] = {}
    for number, entry in enumerate(cast("list[object]", value), start=1):
        where = f"{origem}: candidatos[{number}]"
        row = campos(entry, CAMPOS_DO_CANDIDATO, where)
        name = validar_nome(texto(row["nome"], where), where)
        if name in votes:
            raise ParseError(f"{where}: a candidate for the second time")
        votes[name] = (inteiro(row["votos"], where), row["percentagem"])
    return votes


def _conferir(
    row: Mapping[str, object],
    turnout: Mapping[str, int],
    votes: Mapping[str, tuple[int, object]],
    origem: str,
) -> int:
    """Check the figures against one another and return the valid votes."""
    valid = sum(n for n, _ in votes.values())
    if turnout["votantes"] > turnout["inscritos"]:
        raise ParseError(f"{origem}: more voters than electors")
    if turnout["brancos"] + turnout["nulos"] + valid != turnout["votantes"]:
        raise ParseError(f"{origem}: blank, null and candidates' votes that are not the voters")
    if row["validos"] is not None and inteiro(row["validos"], origem) != valid:
        raise ParseError(f"{origem}: candidates' votes that are not the valid votes printed")
    for number, (cast_votes, share) in enumerate(votes.values(), start=1):
        _conferir_percentagem(share, cast_votes, valid, f"{origem}: candidatos[{number}]")
    if row["participacao"] is not None:
        _conferir_percentagem(
            row["participacao"], turnout["votantes"], turnout["inscritos"], origem
        )
    return valid


def _conferir_eleito(
    value: object, votes: Mapping[str, tuple[int, object]], valid: int, origem: str
) -> str | None:
    """Return who the map says was elected; None where it calls a second round instead."""
    if value is None:
        if 2 * max(n for n, _ in votes.values()) > valid:
            raise ParseError(f"{origem}: nobody elected and a candidate with most of the votes")
        return None
    name = texto(value, origem)
    if name not in votes or 2 * votes[name][0] <= valid:
        raise ParseError(f"{origem}: the candidate elected has not most of the votes")
    return name


def parse_transcricao(
    conteudo: bytes, *, ato_id: str, data_ato: date, ficheiro: str, sha256: str, origem: str
) -> Parsed:
    """Return the national totals of a presidential election typed from its map."""
    row = ler_yaml(conteudo, CAMPOS, MAX_BYTES, origem)
    if row["ficheiro"] != ficheiro or row["sha256"] != sha256:
        raise ParseError(f"{origem}: a transcription of another file than {ficheiro}")
    if row["data"] != data_ato:
        raise ParseError(f"{origem}: not of the election of {data_ato.isoformat()}")
    where = f"{ficheiro}#p{inteiro(row['pagina'], origem)}"
    turnout = {
        name: inteiro(row[name], f"{origem}: {name}")
        for name in ("inscritos", "votantes", "brancos", "nulos")
    }
    votes = _ler_votos(row["candidatos"], origem)
    valid = _conferir(row, turnout, votes, origem)
    elected = _conferir_eleito(row["eleito"], votes, valid, origem)

    texts = [texto(row[name], origem) for name in ("publicacao", "observacao") if row[name]]
    if any(name in text for name in votes for text in texts):
        raise ParseError(f"{origem}: a remark that names a candidate")

    parsed = Parsed()
    parsed.notas |= {
        "apuramento": "definitivo",
        "nota total": NOTA_TOTAL,
        "nota transcrição": f"{NOTA_TRANSCRICAO} {texto(row['publicacao'], origem)}",
    }
    if row["observacao"] is not None:
        parsed.notas["nota observação"] = texto(row["observacao"], origem)
    parsed.resultados.append(
        Resultado(
            ato_id=ato_id,
            orgao="PR",
            codigo=CODIGO_TOTAL,
            nivel="total",
            nome="Total",
            nome_pai=None,
            inscritos=turnout["inscritos"],
            votantes=turnout["votantes"],
            brancos=turnout["brancos"],
            nulos=turnout["nulos"],
            mandatos=None,
            mensagem=None,
            fonte_local=where,
        )
    )
    parsed.opcoes.extend(
        ResultadoOpcao(ato_id, "PR", CODIGO_TOTAL, "total", name, name, n, None, where)
        for name, (n, _) in votes.items()
    )
    if elected is None:
        parsed.notas["nota segundo sufrágio"] = NOTA_SEGUNDO_SUFRAGIO
    else:
        parsed.presidentes.append(
            Presidente(ato_id, CODIGO_TOTAL, elected, None, elected, where, orgao="PR")
        )
    return parsed
