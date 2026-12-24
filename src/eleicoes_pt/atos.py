"""The acts the pipeline knows how to build, and what each is expected to cover."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class Ato:
    """One electoral act. The expected counts are the control totals of its coverage."""

    ato_id: str
    tipo: str  # family of the act: "AL" (local elections), ...
    data: date
    designacao: str
    ambito: str
    concelhos: int  # concelhos in force at the act
    freguesias: int  # freguesias in force at the act
    territorio_ref: str  # role, in the "territorio" catalogue group, of the reference list
    territorio_data: date  # which of the dates of that list applies to the act


ATOS: dict[str, Ato] = {
    ato.ato_id: ato
    for ato in (
        Ato(
            ato_id="al-2017-10-01",
            tipo="AL",
            data=date(2017, 10, 1),
            designacao="Eleições autárquicas de 1 de outubro de 2017",
            ambito="nacional",
            concelhos=308,
            freguesias=3092,
            territorio_ref="ine-1960-2021",
            territorio_data=date(2021, 12, 31),
        ),
        Ato(
            ato_id="al-2021-09-26",
            tipo="AL",
            data=date(2021, 9, 26),
            designacao="Eleições autárquicas de 26 de setembro de 2021",
            ambito="nacional",
            concelhos=308,
            freguesias=3092,
            territorio_ref="ine-1960-2021",
            territorio_data=date(2021, 12, 31),
        ),
    )
}
