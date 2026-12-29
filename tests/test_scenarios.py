"""Market data tests. These check the tape itself, not what is worth trading on it."""

import hashlib

import pytest

from aegis.scenarios import DEMO_SIGNALS, get_scenario


def test_tutorial_matches_the_brief():
    scenario = get_scenario("tutorial")
    assert scenario.fee == 1
    assert scenario.quotes == [
        (100, 102, 101, 103),
        (100, 101, 105, 106),
        (105, 106, 100, 101),
        (99, 100, 102, 103),
    ]
    assert DEMO_SIGNALS == [(1, "AB", 2), (2, "BA", 2)]


def test_default_session_size_and_seed():
    scenario = get_scenario("session")
    assert scenario.seed == 42
    assert 300 <= len(scenario.quotes) <= 600


def test_same_seed_same_tape():
    assert get_scenario("session", 7).quotes == get_scenario("session", 7).quotes
    assert get_scenario("session", 7).quotes != get_scenario("session", 8).quotes


def test_seed_42_tape_has_not_drifted():
    # Saved best scores only compare fairly while this tape stays the same.
    tape = repr(get_scenario("session", 42).quotes).encode()
    assert hashlib.sha256(tape).hexdigest() == "ff52136f6e63fe3acc3649600eb40fdb3516709139644c4854b33dd5221f6a54"


@pytest.mark.parametrize("seed", range(20))
def test_quotes_are_valid(seed):
    for quote in get_scenario("session", seed).quotes:
        assert all(type(price) is int and price > 0 for price in quote)
        a_bid, a_ask, b_bid, b_ask = quote
        assert a_bid < a_ask
        assert b_bid < b_ask


def test_scenarios_do_not_share_state():
    get_scenario("tutorial").quotes.clear()
    assert len(get_scenario("tutorial").quotes) == 4


def test_unknown_scenario():
    with pytest.raises(ValueError):
        get_scenario("nope")
