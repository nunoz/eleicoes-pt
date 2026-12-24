"""Tests for the d'Hondt method, including the Portuguese tie rule."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eleicoes_pt.dhondt import EmpateError, dhondt


def test_textbook_example() -> None:
    # The worked example usually given for the Portuguese rule: 4 lists, 7 seats,
    # with the last seat tied between A (12000/4) and D (3000/1).
    assert dhondt({"A": 12000, "B": 7500, "C": 4500, "D": 3000}, 7) == {
        "A": 3,
        "B": 2,
        "C": 1,
        "D": 1,
    }


def test_real_council() -> None:
    # Câmara Municipal de Vila de Rei, 2017 (official map): 5 seats.
    votes = {"CDS-PP": 70, "PPD/PSD": 1231, "PS": 577, "PCP-PEV": 63}
    assert dhondt(votes, 5) == {"CDS-PP": 0, "PPD/PSD": 4, "PS": 1, "PCP-PEV": 0}


def test_tie_for_the_last_seat_goes_to_the_list_with_fewer_votes() -> None:
    # 300/3 = 100/1: the third seat is tied and goes to the smaller list.
    assert dhondt({"A": 300, "B": 100}, 3) == {"A": 2, "B": 1}
    # With one more seat both quotients are served and the tie does not matter.
    assert dhondt({"A": 300, "B": 100}, 4) == {"A": 3, "B": 1}


def test_equal_votes_for_the_last_seat_cannot_be_decided() -> None:
    with pytest.raises(EmpateError, match="tie for the last seat"):
        dhondt({"A": 100, "B": 100}, 1)
    with pytest.raises(EmpateError):
        dhondt({"A": 100, "B": 100, "C": 10}, 3)
    assert dhondt({"A": 100, "B": 100}, 2) == {"A": 1, "B": 1}


def test_lists_without_votes_get_no_seats() -> None:
    assert dhondt({"A": 10, "B": 0}, 3) == {"A": 3, "B": 0}
    assert dhondt({"A": 10, "B": 5}, 0) == {"A": 0, "B": 0}
    assert dhondt({}, 0) == {}


def test_invalid_input_is_refused() -> None:
    with pytest.raises(ValueError, match="negative number of seats"):
        dhondt({"A": 1}, -1)
    with pytest.raises(ValueError, match="negative number of votes"):
        dhondt({"A": -1}, 1)
    with pytest.raises(ValueError, match="no list has votes"):
        dhondt({"A": 0}, 1)


votes_strategy = st.dictionaries(
    st.sampled_from("ABCDEFGH"), st.integers(min_value=0, max_value=200_000), min_size=1
).filter(lambda votes: sum(votes.values()) > 0)
seats_strategy = st.integers(min_value=0, max_value=60)


def _allocate(votes: dict[str, int], seats: int) -> dict[str, int] | None:
    try:
        return dhondt(votes, seats)
    except EmpateError:
        return None


@given(votes_strategy, seats_strategy)
def test_every_seat_is_allocated(votes: dict[str, int], seats: int) -> None:
    result = _allocate(votes, seats)
    if result is not None:
        assert sum(result.values()) == seats
        assert set(result) == set(votes)
        assert all(result[lista] == 0 for lista, v in votes.items() if v == 0)


@given(votes_strategy, seats_strategy)
def test_more_votes_never_means_fewer_seats(votes: dict[str, int], seats: int) -> None:
    result = _allocate(votes, seats)
    if result is not None:
        for a, votes_a in votes.items():
            for b, votes_b in votes.items():
                if votes_a > votes_b:
                    assert result[a] >= result[b]


@given(votes_strategy, seats_strategy)
def test_each_list_gets_at_least_its_lower_quota(votes: dict[str, int], seats: int) -> None:
    result = _allocate(votes, seats)
    if result is not None:
        total = sum(votes.values())
        for lista, v in votes.items():
            assert result[lista] >= v * seats // total


@given(votes_strategy, seats_strategy)
def test_one_more_seat_takes_none_away(votes: dict[str, int], seats: int) -> None:
    before, after = _allocate(votes, seats), _allocate(votes, seats + 1)
    if before is not None and after is not None:
        assert all(after[lista] >= before[lista] for lista in votes)


@given(votes_strategy, seats_strategy, st.integers(min_value=2, max_value=7))
def test_scaling_the_votes_changes_nothing(votes: dict[str, int], seats: int, k: int) -> None:
    scaled = {lista: v * k for lista, v in votes.items()}
    assert _allocate(votes, seats) == _allocate(scaled, seats)


@given(votes_strategy, seats_strategy)
def test_winning_quotients_beat_losing_ones(votes: dict[str, int], seats: int) -> None:
    result = _allocate(votes, seats)
    if result is not None:
        # The last quotient that won a seat is never below the next quotient of any list.
        for a, won in result.items():
            for b, other in result.items():
                if won:
                    assert votes[a] * (other + 1) >= votes[b] * won
