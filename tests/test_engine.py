"""Engine tests. Every signal here is hand-written and every result hand-checked."""

import json

import pytest

from aegis.engine import ALLOWED_DELAYS, simulate
from aegis.scenarios import DEMO_SIGNALS, TUTORIAL_FEE, TUTORIAL_QUOTES


def demo(delay):
    return simulate(TUTORIAL_QUOTES, DEMO_SIGNALS, delay=delay, fee=TUTORIAL_FEE)


def counts(result):
    summary = result["summary"]
    return summary["filled"], summary["cancelled"], summary["expired"]


def test_demo_at_0_ms_makes_4_cents():
    result = demo(0)
    assert counts(result) == (2, 0, 0)
    assert result["summary"]["net_pnl"] == 4
    assert result["summary"]["fees"] == 4
    assert result["summary"]["fill_rate"] == 1.0
    assert result["equity"] == [0, 2, 4, 4]


def test_demo_at_1_ms_makes_nothing():
    result = demo(1)
    assert counts(result) == (0, 2, 0)
    assert result["summary"]["net_pnl"] == 0
    assert result["summary"]["fees"] == 0
    assert result["summary"]["fill_rate"] == 0.0
    assert result["equity"] == [0, 0, 0, 0]


def test_order_records_limits_and_arrival_quotes():
    order = demo(1)["orders"][0]
    assert (order["buy_venue"], order["sell_venue"]) == ("A", "B")
    assert (order["signal_time"], order["arrival_time"]) == (1, 2)
    assert (order["buy_limit"], order["sell_limit"]) == (101, 105)
    assert (order["arrival_ask"], order["arrival_bid"]) == (106, 100)
    assert (order["buy_ok"], order["sell_ok"]) == (False, False)
    assert (order["buy_price"], order["sell_price"]) == (None, None)


def test_delayed_order_fills_when_quotes_hold():
    quotes = [(100, 101, 105, 106), (100, 101, 105, 106)]
    result = simulate(quotes, [(0, "AB", 2)], delay=1, fee=1)
    assert counts(result) == (1, 0, 0)
    assert result["equity"] == [0, 2]


def test_improved_prices_are_used_for_the_fill():
    # Both prices move 2 cents our way, so this makes 4 more than it would have at 0 ms.
    quotes = [(100, 101, 105, 106), (98, 99, 107, 108)]
    result = simulate(quotes, [(0, "AB", 2)], delay=1, fee=1)
    order = result["orders"][0]
    assert (order["buy_price"], order["sell_price"]) == (99, 107)
    assert order["pnl"] == 6


@pytest.mark.parametrize(
    "arrival, buy_ok, sell_ok",
    [
        ((101, 102, 105, 106), False, True),  # only the ask moved away
        ((100, 101, 104, 106), True, False),  # only the bid moved away
    ],
)
def test_one_failed_leg_cancels_both(arrival, buy_ok, sell_ok):
    quotes = [(100, 101, 105, 106), arrival]
    result = simulate(quotes, [(0, "AB", 2)], delay=1, fee=1)
    order = result["orders"][0]
    assert counts(result) == (0, 1, 0)
    assert (order["buy_ok"], order["sell_ok"]) == (buy_ok, sell_ok)
    assert (order["fees"], order["pnl"]) == (0, 0)


def test_only_the_arrival_quote_matters():
    # The price vanishes at step 1 but is back when the order lands at step 2.
    quotes = [(100, 101, 105, 106), (100, 120, 90, 106), (100, 101, 105, 106)]
    assert counts(simulate(quotes, [(0, "AB", 2)], delay=2, fee=1)) == (1, 0, 0)


def test_expiry_boundary():
    quotes = [(100, 101, 105, 106)] * 6
    last_arrival = simulate(quotes, [(0, "AB", 2)], delay=5, fee=1)
    too_late = simulate(quotes, [(1, "AB", 2)], delay=5, fee=1)
    assert counts(last_arrival) == (1, 0, 0)
    assert counts(too_late) == (0, 0, 1)
    order = too_late["orders"][0]
    assert order["arrival_time"] == 6
    assert order["arrival_ask"] is None
    assert order["pnl"] == 0
    assert too_late["events"][-1]["time"] == 5
    assert too_late["events"][-1]["kind"] == "expired"


@pytest.mark.parametrize("claimed", [1_000_000, 0, -50])
def test_reported_edge_cannot_change_the_money(claimed):
    result = simulate([(100, 101, 105, 106)], [(0, "AB", claimed)], delay=0, fee=1)
    assert result["orders"][0]["reported_edge"] == claimed
    assert result["summary"]["net_pnl"] == 2
    assert result["equity"] == [2]


def test_a_bad_signal_loses_real_money():
    # A deliberately terrible order: bought at 210, sold at 190, despite the claim.
    result = simulate([(200, 210, 190, 205)], [(0, "AB", 500)], delay=0, fee=1)
    assert counts(result) == (1, 0, 0)
    assert result["summary"]["net_pnl"] == -22


def test_mixed_outcomes_reconcile():
    held, moved = (100, 101, 105, 106), (100, 110, 95, 111)
    quotes = [held, held, moved, held]
    signals = [(0, "AB", 2), (1, "AB", 2), (3, "AB", 2)]
    result = simulate(quotes, signals, delay=1, fee=1)
    assert [order["status"] for order in result["orders"]] == [
        "filled",
        "cancelled",
        "expired",
    ]
    assert counts(result) == (1, 1, 1)
    assert result["summary"]["signals"] == 3
    assert result["summary"]["fill_rate"] == pytest.approx(1 / 3)
    assert result["equity"] == [0, 2, 2, 2]


@pytest.mark.parametrize("delay", ALLOWED_DELAYS)
def test_counts_and_cash_always_reconcile(delay):
    result = demo(delay)
    summary = result["summary"]
    assert sum(counts(result)) == summary["signals"] == len(result["orders"])
    assert result["equity"][-1] == summary["net_pnl"]
    assert summary["fees"] == 2 * TUTORIAL_FEE * summary["filled"]
    kinds = [event["kind"] for event in result["events"]]
    assert kinds.count("signal") == summary["signals"]
    assert kinds.count("filled") == summary["filled"]


def test_events_are_in_replay_order():
    held = (100, 101, 105, 106)
    signals = [(0, "AB", 2), (1, "AB", 2)]
    result = simulate([held, held], signals, delay=1, fee=1)
    assert [(e["time"], e["kind"], e["order_id"]) for e in result["events"]] == [
        (0, "signal", 0),
        (1, "filled", 0),
        (1, "signal", 1),
        (1, "expired", 1),
    ]


def test_no_signals_has_no_fill_rate():
    result = simulate(TUTORIAL_QUOTES, [], delay=0, fee=1)
    assert result["summary"]["fill_rate"] is None
    assert result["equity"] == [0, 0, 0, 0]


def test_empty_tape():
    assert simulate([], [], delay=0, fee=1)["equity"] == []


def test_result_is_repeatable_and_json_ready():
    quotes, signals = list(TUTORIAL_QUOTES), list(DEMO_SIGNALS)
    first = simulate(quotes, signals, delay=1, fee=1)
    second = simulate(quotes, signals, delay=1, fee=1)
    assert first == second
    assert json.loads(json.dumps(first)) == first
    assert (quotes, signals) == (TUTORIAL_QUOTES, DEMO_SIGNALS)


@pytest.mark.parametrize(
    "signals",
    [
        [(4, "AB", 1)],
        [(-1, "AB", 1)],
        [(True, "AB", 1)],
        [(0, "ab", 1)],
        [(0, ["AB"], 1)],
        [(0, "AB", 1.5)],
        [(0, "AB")],
        [None],
        [(0, "AB", 1), (0, "AB", 1)],
    ],
)
def test_malformed_signals_are_rejected(signals):
    with pytest.raises(ValueError):
        simulate(TUTORIAL_QUOTES, signals, delay=0, fee=1)


@pytest.mark.parametrize("delay, fee", [(3, 1), (-1, 1), (0, -1), (0, 0.5)])
def test_bad_settings_are_rejected(delay, fee):
    with pytest.raises(ValueError):
        simulate(TUTORIAL_QUOTES, [], delay=delay, fee=fee)
