"""Tables a source prints under the name of another freguesia of the same concelho.

A correction says of which freguesia each of them is (ADR 0026). It gives no figure
and no name: what the source prints under one name goes, whole, to the other.
"""

from __future__ import annotations

import dataclasses
from collections import Counter, defaultdict
from typing import TYPE_CHECKING

from eleicoes_pt.cne_mapa_al import normalizar
from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.overrides import COM_ELEITOS

if TYPE_CHECKING:
    from collections.abc import Sequence

    from eleicoes_pt.model import Lugar
    from eleicoes_pt.overrides import NomeTrocado

MARCA = "nota nome trocado"


def _lugar(parsed: Parsed, concelho: str, freguesia: str, origem: str) -> Lugar:
    found = [
        place
        for place in parsed.lugares
        if place.nivel == "freguesia"
        and normalizar(place.pai or "") == normalizar(concelho)
        and normalizar(place.nome) == normalizar(freguesia)
    ]
    if len(found) != 1:
        raise ParseError(f"{origem}: {len(found)} headings {freguesia!r} of {concelho!r}")
    return found[0]


def _destinos(
    parsed: Parsed, trocas: Sequence[NomeTrocado], origem: str
) -> dict[str, tuple[NomeTrocado, Lugar]]:
    """Return where each table goes, by the code of the heading it is printed under."""
    groups: dict[tuple[str, str], list[NomeTrocado]] = defaultdict(list)
    for troca in trocas:
        groups[normalizar(troca.concelho), troca.parte].append(troca)
    found: dict[str, tuple[NomeTrocado, Lugar]] = {}
    for group in groups.values():
        names = Counter(normalizar(troca.freguesia) for troca in group)
        if names != Counter(normalizar(troca.territorio) for troca in group):
            raise ParseError(f"{origem}: names of {group[0].concelho!r} that do not trade places")
        for troca in group:
            source = _lugar(parsed, troca.concelho, troca.freguesia, origem)
            target = _lugar(parsed, troca.concelho, troca.territorio, origem)
            if source.codigo in found or source.codigo == target.codigo:
                raise ParseError(f"{origem}: {troca.freguesia!r} trades places twice or with none")
            found[source.codigo] = troca, target
    return found


def destrocar(parsed: Parsed, trocas: Sequence[NomeTrocado], origem: str) -> Parsed:
    """Return what was parsed with each table under the freguesia it is of, and say so."""
    if not trocas:
        return parsed
    found = _destinos(parsed, trocas, origem)
    printed = Counter((row.codigo, str(row.inscritos)) for row in parsed.resultados)
    if any(printed[code, troca.inscritos] != 1 for code, (troca, _) in found.items()):
        raise ParseError(f"{origem}: a table that is no longer the one its correction is about")
    results = {code: place for code, (_, place) in found.items()}
    elected = {
        code: place.codigo for code, (troca, place) in found.items() if troca.parte == COM_ELEITOS
    }
    if any(block.codigo in elected for block in parsed.por_ler):
        raise ParseError(f"{origem}: names that trade places over a block that is not read")
    notes = dict(parsed.notas)
    notes[MARCA] = " ".join(
        [
            (
                "A fonte imprime este quadro sob o nome de outra freguesia do concelho; está aqui na "
                "freguesia de que é, com os números impressos."
            ),
            *dict.fromkeys(troca.motivo for troca in trocas),
        ]
    )
    return dataclasses.replace(
        parsed,
        resultados=[
            dataclasses.replace(
                row,
                codigo=place.codigo,
                nome=place.nome,
                nome_pai=place.pai,
                mensagem="; ".join(filter(None, (row.mensagem, MARCA))),
            )
            if (place := results.get(row.codigo)) is not None
            else row
            for row in parsed.resultados
        ],
        opcoes=[
            dataclasses.replace(option, codigo=results[option.codigo].codigo)
            if option.codigo in results
            else option
            for option in parsed.opcoes
        ],
        eleitos=[
            dataclasses.replace(person, codigo=elected.get(person.codigo, person.codigo))
            for person in parsed.eleitos
        ],
        notas=notes,
    )
