"""The client desk: buys or sells a large order for somebody else, spread over the day.

A client hands over an order that is far too big to trade in one go, and is promised the
day's average price, whatever happens. The desk gets a small fee for every share, plus
or minus the difference between that average and the price it really traded at.

Trading more in a minute than the market can take pushes the price away. How to split
the order comes from the player's `plan` or `work` functions, or from an even split.
"""

import math
from random import Random
from statistics import fmean, pstdev

from aegis.scenarios import _pick

from . import desk

MINUTES = 20
STOCKS = ("AXQ", "BRZ")
COMMISSION = {"AXQ": 3, "BRZ": 7}     # cents a share, and 2 more on a stormy day
PUSH = {"AXQ": 10, "BRZ": 20}         # how many cents the price would move if the desk doubled a minute's volume
BUSY = (1.7, 1.4, 1.2, 1.05, 0.95, 0.85, 0.8, 0.7, 0.65, 0.6, 0.6, 0.65, 0.7, 0.8, 0.85, 0.95, 1.05, 1.25, 1.5, 1.75)
USUAL = 42      # shares other people trade in an average minute

# Other firms that get the same order in a round. Like their traders, they know more than anybody
# really could, and get it wrong by their own amount: `blur` for how busy each minute turns out
# to be, and `luck` for how well they pick the better moments.
RIVALS = {
    "plane": {"blur": 0.8, "luck": 0.0, "about": "They forget about the order for a while, and then rush it."},
    "teacup": {"blur": 0.25, "luck": 0.05, "about": "Careful people. They'd rather be slow than sorry."},
    "lantern": {"blur": 0.25, "luck": 0.15, "about": "They've worked orders like this for forty years."},
    "magpie": {"blur": 0.5, "luck": 0.25, "about": "They can't resist a good price, even if it means trading far too much at once."},
    "ferry": {"blur": 0.2, "luck": 0.18, "about": "A machine that watches the clock and the crowd."},
    "clock": {"blur": 0.15, "luck": 0.25, "about": "Clients queue around the block to give them orders."},
}

WORK_STARTER = '''def work(left, minute, price, volumes):
    """Decide how much of the client's order to trade in this minute.

    left        the shares you still have to trade, a whole number.
    minute      which minute it is, from 0 to 19.
    price       what a share costs right now, in cents. When the client is
                selling, it's what you'd get.
    volumes     how many shares other people usually trade in each of the
                20 minutes, as a list.

    Return the number of shares to trade now, from 0 to left. Whatever is
    still left in the last minute gets traded then, at any price.
    """
    raise NotImplementedError
'''


def make_market(seed: int, product: str = "AXQ", day: str = "quiet") -> dict:
    """One client's order, and the prices and volumes of the day it has to be traded on."""
    prices = desk.make_market(seed, product=product, day=day)
    rng = Random(f"{seed}/{product}/{day}/client")
    step = desk.TICKS // MINUTES
    at = [minute * step + step // 2 for minute in range(MINUTES)]
    usual = [round(USUAL * busy * rng.uniform(0.9, 1.1)) for busy in BUSY]
    volumes = [max(5, round(size * rng.uniform(0.55, 1.5))) for size in usual]
    mids = [prices["mids"][tick] for tick in at]
    news = [[tick // step, way] for tick, way in prices["news"]]
    return {"seed": seed, "day": day, "side": rng.choice(("buy", "sell")), "shares": 10 * _pick(rng, 5, 14),
            "usual": usual, "volumes": volumes, "mids": mids, "bids": [prices["bids"][tick] for tick in at],
            "asks": [prices["asks"][tick] for tick in at], "news": news,
            "average": sum(mid * size for mid, size in zip(mids, volumes)) / sum(volumes),
            "push": PUSH[product], "commission": COMMISSION[product] + (2 if day == "storm" else 0)}


def evenly(market: dict) -> list[int]:
    """The same number of shares every minute, as near as whole shares allow."""
    shares = market["shares"]
    return [shares * (minute + 1) // MINUTES - shares * minute // MINUTES for minute in range(MINUTES)]


def run(market: dict, wanted_at) -> dict:
    """Trade the order. `wanted_at(minute, left, price)` says how many shares go in this minute."""
    left, sign = market["shares"], 1 if market["side"] == "buy" else -1
    side = market["asks"] if sign > 0 else market["bids"]
    cash, trades, parts = 0, [], []
    for minute in range(MINUTES):
        shares = left if minute == MINUTES - 1 else min(left, wanted_at(minute, left, side[minute]))
        parts.append(shares)
        if not shares:
            continue
        pushed = round(market["push"] * shares / market["volumes"][minute])
        price = side[minute] + sign * pushed
        left -= shares
        cash += shares * price
        trades.append({"tick": minute, "side": market["side"], "shares": shares, "price": price, "pushed": pushed})
    promised, fee = round(market["average"] * market["shares"]), market["commission"] * market["shares"]
    paid_push = sum(trade["shares"] * trade["pushed"] for trade in trades)
    gap = sum(trade["shares"] * sign * (side[trade["tick"]] - market["mids"][trade["tick"]]) for trade in trades)
    profit = fee + sign * (promised - cash)
    split = {"fee": fee, "push": -paid_push, "gap": -round(gap)}
    split["timing"] = profit - sum(split.values())       # trading at better or worse moments than everyone else
    return {"parts": parts, "trades": trades, "split": split, "paid": cash / market["shares"], "profit": profit, "trade_count": len(trades)}


def rival(market: dict, name: str) -> int:
    """What one of the other firms makes with the same order."""
    firm, rng = RIVALS[name], Random(f"{market['seed']}/{name}/order")
    sign, mids = 1 if market["side"] == "buy" else -1, market["mids"]
    # How far each minute's price is from those around it. A better moment is one that sticks out.
    odd = []
    for minute, mid in enumerate(mids):
        reach = min(2, minute, MINUTES - 1 - minute)
        odd.append(mid - fmean(mids[minute - reach:minute + reach + 1]))
    usual = pstdev(odd) or 1
    pull = [size * math.exp(firm["blur"] * rng.gauss(0, 1)) * max(0.0, 1 - firm["luck"] * sign * away / usual) for size, away in zip(market["volumes"], odd)]
    parts, done, so_far = [], 0, 0.0
    for part in pull:
        so_far += part
        until = round(market["shares"] * so_far / sum(pull))
        parts.append(until - done)
        done = until
    return run(market, lambda minute, left, price: parts[minute])["profit"]
