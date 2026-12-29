"""The execution engine: what happens to a signal after it is raised.

A signal seen at step t reaches the exchanges at step t + delay. Its limits are
the prices that were on screen at t. On arrival both legs must still be available
within their limits, otherwise neither trades.

Teaching simplification: pairs fill all-or-nothing, there is always enough size,
and our orders never move the market. Real exchanges are independent and can
leave one leg unfilled.

The engine takes signals as given. It does not look for opportunities, and it
never turns a signal's reported edge into cash.
"""

from collections.abc import Sequence

from aegis.accounting import settle_pair
from aegis.scenarios import Quote, Signal

ALLOWED_DELAYS = (0, 1, 2, 5)

# Direction -> (venue we buy on, venue we sell on)
VENUES = {"AB": ("A", "B"), "BA": ("B", "A")}


def simulate(
    quotes: Sequence[Quote], signals: Sequence[Signal], *, delay: int, fee: int
) -> dict:
    """Replay signals against a tape and return a JSON-ready record."""
    if delay not in ALLOWED_DELAYS:
        raise ValueError(f"Delay must be one of {ALLOWED_DELAYS}, got {delay!r}.")
    if type(fee) is not int or fee < 0:
        raise ValueError(f"Fee must be a whole number of cents, 0 or more, got {fee!r}.")
    _check_signals(signals, len(quotes))

    orders = [
        _execute(order_id, signal, quotes, delay, fee)
        for order_id, signal in enumerate(signals)
    ]
    return {
        "delay": delay,
        "fee": fee,
        "orders": orders,
        "events": _events(orders, len(quotes)),
        "equity": _equity(orders, len(quotes)),
        "summary": _summary(orders),
    }


def _check_signals(signals: Sequence[Signal], steps: int) -> None:
    """Reject malformed signals. Nothing is repaired or dropped quietly."""
    seen = set()
    for signal in signals:
        if not isinstance(signal, (tuple, list)) or len(signal) != 3:
            raise ValueError(f"A signal needs a time, direction and edge, got {signal!r}.")
        time, direction, reported_edge = signal
        if type(time) is not int or not 0 <= time < steps:
            raise ValueError(f"Signal time {time!r} is not a step on this tape.")
        if not isinstance(direction, str) or direction not in VENUES:
            raise ValueError(f"Direction must be 'AB' or 'BA', got {direction!r}.")
        if type(reported_edge) is not int:
            raise ValueError(f"Reported edge must be whole cents, got {reported_edge!r}.")
        if (time, direction) in seen:
            raise ValueError(f"Signal {direction!r} at step {time} was given twice.")
        seen.add((time, direction))


def _execute(
    order_id: int, signal: Signal, quotes: Sequence[Quote], delay: int, fee: int
) -> dict:
    signal_time, direction, reported_edge = signal
    buy_venue, sell_venue = VENUES[direction]
    buy_limit = _ask(quotes[signal_time], buy_venue)
    sell_limit = _bid(quotes[signal_time], sell_venue)
    arrival_time = signal_time + delay
    order = {
        "id": order_id,
        "direction": direction,
        "buy_venue": buy_venue,
        "sell_venue": sell_venue,
        "signal_time": signal_time,
        "arrival_time": arrival_time,
        "buy_limit": buy_limit,
        "sell_limit": sell_limit,
        "reported_edge": reported_edge,
        "status": "expired",
        "arrival_ask": None,
        "arrival_bid": None,
        "buy_ok": None,
        "sell_ok": None,
        "buy_price": None,
        "sell_price": None,
        "fees": 0,
        "pnl": 0,
        "reason": "",
    }
    if arrival_time >= len(quotes):
        order["reason"] = (
            f"The order would have arrived at {arrival_time} ms, "
            f"after the last quote at {len(quotes) - 1} ms."
        )
        return order

    ask = _ask(quotes[arrival_time], buy_venue)
    bid = _bid(quotes[arrival_time], sell_venue)
    order["arrival_ask"] = ask
    order["arrival_bid"] = bid
    order["buy_ok"] = ask <= buy_limit
    order["sell_ok"] = bid >= sell_limit

    if order["buy_ok"] and order["sell_ok"]:
        order["status"] = "filled"
        order["buy_price"] = ask
        order["sell_price"] = bid
        order["fees"], order["pnl"] = settle_pair(ask, bid, fee)
        order["reason"] = (
            f"Both limits held. Bought on {buy_venue} at {ask} "
            f"and sold on {sell_venue} at {bid}."
        )
    else:
        order["status"] = "cancelled"
        problems = []
        if not order["buy_ok"]:
            problems.append(
                f"{buy_venue}'s ask rose to {ask}, above the buy limit of {buy_limit}"
            )
        if not order["sell_ok"]:
            problems.append(
                f"{sell_venue}'s bid fell to {bid}, below the sell limit of {sell_limit}"
            )
        order["reason"] = f"Both legs cancelled: {' and '.join(problems)}."
    return order


def _bid(quote: Quote, venue: str) -> int:
    return quote[0] if venue == "A" else quote[2]


def _ask(quote: Quote, venue: str) -> int:
    return quote[1] if venue == "A" else quote[3]


def _events(orders: list[dict], steps: int) -> list[dict]:
    """Everything that happened, in replay order.

    Expiries are logged on the last step, when the session closes. Within a step,
    orders already in flight resolve before new signals appear.
    """
    keyed = []
    for order in orders:
        order_id, seen = order["id"], order["signal_time"]
        text = (
            f"{order['direction']} signal: buy on {order['buy_venue']} up to "
            f"{order['buy_limit']}, sell on {order['sell_venue']} from "
            f"{order['sell_limit']}."
        )
        keyed.append(((seen, 1, order_id, 0), "signal", order_id, text))

        if order["status"] == "expired":
            key = (steps - 1, 2, order_id, 1)
        elif order["arrival_time"] == seen:
            key = (seen, 1, order_id, 1)
        else:
            key = (order["arrival_time"], 0, order_id, 1)
        keyed.append((key, order["status"], order_id, order["reason"]))

    keyed.sort(key=lambda item: item[0])
    return [
        {"time": key[0], "kind": kind, "order_id": order_id, "text": text}
        for key, kind, order_id, text in keyed
    ]


def _equity(orders: list[dict], steps: int) -> list[int]:
    """Cumulative realised P&L at the end of each step."""
    change = [0] * steps
    for order in orders:
        if order["status"] == "filled":
            change[order["arrival_time"]] += order["pnl"]
    total = 0
    equity = []
    for amount in change:
        total += amount
        equity.append(total)
    return equity


def _summary(orders: list[dict]) -> dict:
    counts = {"filled": 0, "cancelled": 0, "expired": 0}
    for order in orders:
        counts[order["status"]] += 1
    return {
        "signals": len(orders),
        **counts,
        "fees": sum(order["fees"] for order in orders),
        "net_pnl": sum(order["pnl"] for order in orders),
        "fill_rate": counts["filled"] / len(orders) if orders else None,
    }
