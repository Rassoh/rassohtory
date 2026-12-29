"""Exercise checks for Ticket 01. These call your scan_crosses function.

    python -m pytest -q tests/test_mission_01.py

Every expected answer was worked out by hand. Your code runs in a separate
process, so an endless loop is stopped. Anything you print() shows up under
"Captured stdout" when a check fails.
"""

import pytest

from aegis.runner import run_batch

pytestmark = pytest.mark.exercise

# These would fail every check the same way, so stop after the first one.
STOP_EARLY = {"syntax_error", "missing_function", "timeout"}


@pytest.fixture(autouse=True)
def current_session(request):
    global session
    session = request.session


def scan(quotes, fee, timeout=5.0):
    result = run_batch(quotes, fee, timeout=timeout)
    if result.printed:
        print(result.printed)
    if result.status in ("pending", "missing_file"):
        pytest.skip("MISSION PENDING")
    if not result.ok:
        if result.status in STOP_EARLY:
            session.shouldfail = "fix this first, then run the checks again"
        pytest.fail(result.describe(), pytrace=False)
    return result


def check(quotes, fee, expected):
    actual = scan(quotes, fee).signals
    if actual != expected:
        pytest.fail(
            f"quotes   = {quotes}\nfee      = {fee}\nexpected = {expected}\nactual   = {actual}",
            pytrace=False,
        )


def test_public_example():
    quotes = [
        (100, 102, 101, 103),
        (100, 101, 105, 106),
        (105, 106, 100, 101),
        (99, 100, 102, 103),
    ]
    check(quotes, 1, [(1, "AB", 2), (2, "BA", 2)])


def test_empty_tape():
    check([], 1, [])


def test_ordinary_quotes_do_not_cross():
    check([(100, 102, 101, 103), (200, 205, 198, 204), (50, 52, 49, 51)], 0, [])


def test_buy_on_a_sell_on_b():
    check([(1000, 1003, 1010, 1012)], 2, [(0, "AB", 3)])


def test_buy_on_b_sell_on_a():
    check([(1010, 1012, 1000, 1003)], 2, [(0, "BA", 3)])


def test_zero_fee():
    check([(100, 101, 102, 104), (102, 104, 100, 101)], 0, [(0, "AB", 1), (1, "BA", 1)])


@pytest.mark.parametrize("quote", [(500, 501, 504, 506), (504, 506, 500, 501)])
def test_gap_erased_by_fees(quote):
    check([quote], 2, [])


@pytest.mark.parametrize(
    "quote, fee",
    [((300, 301, 307, 309), 3), ((307, 309, 300, 301), 3), ((100, 101, 101, 102), 0)],
)
def test_exact_break_even(quote, fee):
    check([quote], fee, [])


def test_one_cent_of_profit():
    check([(300, 301, 308, 309)], 3, [(0, "AB", 1)])


def test_consecutive_identical_opportunities():
    check([(100, 101, 105, 106)] * 3, 1, [(0, "AB", 2), (1, "AB", 2), (2, "AB", 2)])


def test_profitable_last_row():
    check(
        [(100, 102, 101, 103), (100, 102, 101, 103), (105, 106, 100, 101)],
        1,
        [(2, "BA", 2)],
    )


def test_large_integers():
    check(
        [(1_000_000_000_000, 1_000_000_000_001, 1_000_000_000_050, 1_000_000_000_060)],
        7,
        [(0, "AB", 35)],
    )


def test_results_are_in_time_order():
    quotes = [
        (105, 106, 100, 101),
        (100, 102, 101, 103),
        (100, 101, 105, 106),
        (105, 106, 100, 101),
        (100, 101, 110, 112),
    ]
    check(quotes, 1, [(0, "BA", 2), (2, "AB", 2), (3, "BA", 2), (4, "AB", 7)])


def test_input_is_left_unchanged():
    result = scan([(100, 101, 105, 106), (100, 102, 101, 103)], 1)
    assert not result.input_changed, "scan_crosses changed the quotes list it was given"


def test_one_hundred_thousand_rows():
    # A size target, not a race. The limit is far more than one session needs.
    quotes = [(100, 102, 101, 103)] * 100_000
    quotes[0] = (100, 101, 105, 106)
    quotes[50_000] = (105, 106, 100, 101)
    quotes[99_999] = (100, 101, 105, 106)
    actual = scan(quotes, 1, timeout=20.0).signals
    assert actual == [(0, "AB", 2), (50_000, "BA", 2), (99_999, "AB", 2)]
