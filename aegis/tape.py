"""Names on the tape: which broker is behind each trade that other people make.

Every broker has habits, and they stay the same from day to day. Finding out whose
trades are worth following is the player's job. So if that's you, stop reading here:
HABITS below gives it away.
"""

from random import Random

BUSY = {"Juniper": 0.035, "Mulberry": 0.03, "Osprey": 0.045, "Quill": 0.018, "Saltbox": 0.03, "Thimble": 0.012}     # how often each one trades, per ms
HABITS = {"Juniper": "late", "Mulberry": "none", "Osprey": "size", "Quill": "early", "Saltbox": "none", "Thimble": "wrong"}
AHEAD = 45          # how many ms ahead the best informed broker looks


def make_tape(market: dict) -> list[list]:
    """For every ms, the trades that other people made: [broker, "buy" or "sell", shares, price]."""
    rng = Random(f"{market['seed']}/{market['day']}/tape")
    mids, values, usual, tape = market["mids"], market["values"], market["usual"], []
    for tick, middle in enumerate(mids):
        coming = (values[min(len(values) - 1, tick + AHEAD)] - middle) / usual       # where the price will really go
        lately = (middle - mids[max(0, tick - 4)]) / usual
        trades = []
        for broker, often in BUSY.items():
            habit, shares, chance = HABITS[broker], rng.choice((1, 1, 2, 2, 3, 4, 5, 8)), rng.random()
            side = rng.choice((1, -1))
            if habit == "early":
                often *= min(4.0, 4 * abs(coming))
                side = _with(rng, coming, 0.95)
            elif habit == "size":
                side = _with(rng, coming, 0.95) if shares >= 5 else side
            elif habit == "wrong":
                often *= min(4.0, 4 * abs(coming))
                side = -_with(rng, coming, 0.9)
            elif habit == "late":
                often *= min(4.0, 0.3 + 4 * abs(lately))
                side = _with(rng, lately, 0.85)
            if chance < often:
                trades.append([broker, "buy" if side > 0 else "sell", shares, market["asks" if side > 0 else "bids"][tick]])
        tape.append(trades)
    return tape


def _with(rng: Random, way: float, sure: float) -> int:
    """The same way as `way`, except now and then."""
    return (1 if way > 0 else -1) * (1 if rng.random() < sure else -1)
