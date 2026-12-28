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


def destrocar(parsed: Parsed, trocas: Sequence[NomeTrocado], origem: str) -> Parsed:
    """Return what was parsed with each table under the freguesia it is of, and say so."""
    if not trocas:
        return parsed
    groups: dict[tuple[str, str], list[NomeTrocado]] = defaultdict(list)
    for troca in trocas:
        groups[normalizar(troca.concelho), troca.parte].append(troca)
    results: dict[str, Lugar] = {}  # by the code of the heading it is printed under
    elected: dict[str, str] = {}
    for group in groups.values():
        printed = Counter(normalizar(troca.freguesia) for troca in group)
        if printed != Counter(normalizar(troca.territorio) for troca in group):
            raise ParseError(f"{origem}: names of {group[0].concelho!r} that do not trade places")
        for troca in group:
            source = _lugar(parsed, troca.concelho, troca.freguesia, origem)
            target = _lugar(parsed, troca.concelho, troca.territorio, origem)
            if source.codigo in results or source.codigo == target.codigo:
                raise ParseError(f"{origem}: {troca.freguesia!r} trades places twice or with none")
            results[source.codigo] = target
            if troca.parte == COM_ELEITOS:
                elected[source.codigo] = target.codigo
    rows = Counter(row.codigo for row in parsed.resultados if row.codigo in results)
    if any(rows[code] != 1 for code in results):
        raise ParseError(f"{origem}: names that trade places without a row of results each")
    unread = {block.codigo for block in parsed.por_ler}
    if unread & set(elected):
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
