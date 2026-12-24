"""The d'Hondt highest-averages method, as Portuguese electoral law applies it.

Seats go one at a time to the list with the highest quotient ``votes / (seats
already won + 1)``. When quotients are equal and not every tied list can be
served, the seat goes to the list with **fewer** votes (for local elections,
Lei Orgânica n.º 1/2001, artigo 13.º). Lists with the same number of votes that
tie for the last seats cannot be told apart by the law; that case is reported,
never decided here.

Quotients are exact fractions, so there is no rounding anywhere.
"""

from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction


class EmpateError(ValueError):
    """Lists with equal votes tie for a seat; the method cannot decide."""


def dhondt(votos: Mapping[str, int], mandatos: int) -> dict[str, int]:
    """Return the seats of each list. Lists without votes get none."""
    if mandatos < 0:
        raise ValueError(f"negative number of seats: {mandatos}")
    if any(v < 0 for v in votos.values()):
        raise ValueError("negative number of votes")
    seats = dict.fromkeys(votos, 0)
    running = {lista: v for lista, v in votos.items() if v > 0}
    if mandatos and not running:
        raise ValueError("seats to allocate but no list has votes")
    for remaining in range(mandatos, 0, -1):
        quotients = {lista: Fraction(v, seats[lista] + 1) for lista, v in running.items()}
        top = max(quotients.values())
        # Tied lists, fewer votes first.
        tied = sorted(
            (lista for lista, q in quotients.items() if q == top), key=running.__getitem__
        )
        if len(tied) > remaining:
            cut = running[tied[remaining - 1]]
            if cut == running[tied[remaining]]:
                raise EmpateError(f"lists with {cut} votes tie for the last seat: {sorted(tied)}")
            for lista in tied[:remaining]:
                seats[lista] += 1
            return seats
        seats[tied[0]] += 1
    return seats
