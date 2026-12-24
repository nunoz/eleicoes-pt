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


MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)

# Local elections: date, concelhos, freguesias, date of the INE list used as reference.
# The reference is the first census list after the act: freguesias were created
# far more often than abolished, so that list holds nearly every territory of the
# act under the code the act used (ADR 0008). Before 2013 the counts are those of
# the national row of the SGMAI workbooks, the only total published for the act.
_LOCAIS = (
    (date(1976, 12, 12), 304, 4035, date(1981, 12, 31)),
    (date(1979, 12, 16), 305, 4042, date(1981, 12, 31)),
    (date(1982, 12, 12), 305, 4050, date(1991, 12, 31)),
    (date(1985, 12, 15), 305, 4138, date(1991, 12, 31)),
    (date(1989, 12, 17), 305, 4208, date(1991, 12, 31)),
    (date(1993, 12, 12), 305, 4221, date(2001, 12, 31)),
    (date(1997, 12, 14), 305, 4241, date(2001, 12, 31)),
    (date(2001, 12, 16), 308, 4252, date(2001, 12, 31)),
    (date(2005, 10, 9), 308, 4260, date(2011, 12, 31)),
    (date(2009, 10, 11), 308, 4260, date(2011, 12, 31)),
    (date(2013, 9, 29), 308, 3092, date(2021, 12, 31)),
    (date(2017, 10, 1), 308, 3092, date(2021, 12, 31)),
    (date(2021, 9, 26), 308, 3092, date(2021, 12, 31)),
    # The 2025 revision of the INE list is a file of its own, in force on 15 March 2025.
    (date(2025, 10, 12), 308, 3259, date(2025, 3, 15)),
)


def _local(dia: date, concelhos: int, freguesias: int, referencia: date) -> Ato:
    return Ato(
        ato_id=f"al-{dia.isoformat()}",
        tipo="AL",
        data=dia,
        designacao=f"Eleições autárquicas de {dia.day} de {MESES[dia.month - 1]} de {dia.year}",
        ambito="nacional",
        concelhos=concelhos,
        freguesias=freguesias,
        territorio_ref="ine-2025" if referencia.year == 2025 else "ine-1960-2021",
        territorio_data=referencia,
    )


ATOS: dict[str, Ato] = {ato.ato_id: ato for ato in (_local(*row) for row in _LOCAIS)}
