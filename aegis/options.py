"""The options desk: finds options that are priced wrongly, and hedges what it can't know.

All of the options are calls that run out at the end of the day. Other firms show a bid
and an ask for each, and some of these are off. The player's own pricing formula says
what each one is worth. The desk buys the cheap ones and sells the dear ones.

After that, the share price can still go anywhere. To hedge, the desk holds shares that
gain when the options lose. How many it takes comes from the player's formula as well:
price the option again with the share a little higher. How often to trade them is up to
the house rule, which always does, or the player's `hedge` function.
"""

import math
from random import Random

from . import desk

STEPS = 40                 # decisions in a day
YEAR = 252                 # trading days
MARGIN = 5                 # cents of mispricing before the desk trades an option
LOTS = 4                   # options of each kind it buys or sells
HALF = 2                   # what a share costs to trade, on each side of its price, in cents
# The opening price and how far apart the strikes are, in dollars, because formulas use dollars.
STOCKS = {"AXQ": (100.0, 1.0), "BRZ": (40.0, 0.5)}
STRIKES = 8
WILD = {"quiet": 1.0, "trend": 1.0, "news": 1.0, "storm": 1.35}     # how wild the day turns out, next to what was expected

HEDGE_STARTER = '''def hedge(needed, holding, price, left):
    """Decide how many shares to hold next to your options.

    needed      the number of shares that would cancel out a small move of
                the price right now. Below zero means shares you've sold.
    holding     the shares you hold at the moment.
    price       the share price, in cents. Every share you buy or sell
                costs you 2 cents on top.
    left        how much of the day is left, from 1.0 down to 0.

    Return the whole number of shares to hold from now on.
    """
    raise NotImplementedError
'''


def make_market(seed: int, product: str = "AXQ", day: str = "quiet") -> dict:
    """Calls with other firms' prices, and where the share price goes until they run out."""
    rng = Random(f"{seed}/{product}/{day}/options")
    (opening, apart), volatility = STOCKS[product], round(rng.uniform(0.35, 0.65), 2)
    price, path = opening, [opening]
    step = volatility * WILD[day] * math.sqrt(1 / YEAR / STEPS)
    lean = step * 0.22 * rng.choice((1, -1)) if day == "trend" else 0.0
    news = {rng.randrange(STEPS // 5, STEPS - 5): step * 5 * rng.choice((1, -1))} if day == "news" else {}
    for at in range(STEPS):
        price *= math.exp(rng.gauss(0, 1) * step + lean + news.get(at, 0))
        path.append(price)
    offers = []
    for number in range(STRIKES):
        strike = opening + apart * (number - STRIKES // 2 + 1)
        worth = 100 * call_worth(opening, strike, volatility)
        # Most prices are nearly right. A few are clearly off.
        wrong = rng.gauss(0, 1) * (4 + 0.1 * worth if rng.random() < 0.65 else 1)
        middle, half = round(worth + wrong), 1 + round(worth * 0.02)
        offers.append({"strike": strike, "bid": max(1, middle - half), "ask": max(2, middle + half)})
    return {"seed": seed, "day": day, "volatility": volatility, "path": path, "mids": [round(100 * value) for value in path],
            "offers": offers, "news": [[max(0, at - 1), "up" if move > 0 else "down"] for at, move in news.items()]}


def call_worth(price: float, strike: float, volatility: float) -> float:
    """What a call that ends today is worth on average, found by adding up where the price may end.

    The other firms' prices are built around it. A good formula gets there directly.
    """
    spread, points = volatility / math.sqrt(YEAR), 400
    total = weights = 0.0
    for number in range(points + 1):
        z = -5 + 10 * number / points
        weight = math.exp(-z * z / 2)
        total += weight * max(0.0, price * math.exp(spread * z - spread * spread / 2) - strike)
        weights += weight
    return total / weights


def house_hedge(at: int, needed: float, holding: int) -> int:
    """Always hold what's needed, to the nearest share."""
    return round(needed)


def no_hedge(at: int, needed: float, holding: int) -> int:
    return 0


def worth_and_delta(pricer, price: float, strike: float, years: float, volatility: float) -> tuple[float, float]:
    """What the player's formula says in cents, and how much that changes when the share moves by a cent."""
    nudge = price * 0.0005
    worth, higher, lower = (pricer(at, strike, years, 0.0, volatility) for at in (price, price + nudge, price - nudge))
    return 100 * worth, (higher - lower) / (2 * nudge)


def value(market: dict, pricer) -> dict:
    """Everything about the options that doesn't depend on hedging: what to trade, and its worth all day."""
    held, volatility = [], market["volatility"]
    offers = []
    for offer in market["offers"]:
        fair, _ = worth_and_delta(pricer, market["path"][0], offer["strike"], 1 / YEAR, volatility)
        lots = LOTS if offer["ask"] <= fair - MARGIN else -LOTS if offer["bid"] >= fair + MARGIN else 0
        offers.append({**offer, "fair": round(fair, 1), "lots": lots, "price": offer["ask"] if lots > 0 else offer["bid"] if lots else None})
        if lots:
            held.append((lots, offer["strike"]))
    worths, needed = [], []
    for at, price in enumerate(market["path"][:-1]):
        years = (STEPS - at) / STEPS / YEAR
        each = [(lots, *worth_and_delta(pricer, price, strike, years, volatility)) for lots, strike in held]
        worths.append(sum(lots * worth for lots, worth, _ in each))
        needed.append(-sum(lots * delta for lots, _, delta in each))
    end = market["path"][-1]
    worths.append(sum(lots * 100 * max(0.0, end - strike) for lots, strike in held))
    return {"offers": offers, "worths": worths, "needed": needed}


def run(market: dict, book: dict, hedge_at) -> dict:
    """One day of holding the options. `hedge_at(step, needed, holding)` says how many shares to hold."""
    mids = market["mids"]
    paid = sum(offer["lots"] * offer["price"] for offer in book["offers"] if offer["lots"])
    found = sum(offer["lots"] * (offer["fair"] - offer["price"]) for offer in book["offers"] if offer["lots"])
    cash, holding, costs, trades, equity, positions = -paid, 0, 0, [], [], []
    for at, needed in enumerate(book["needed"]):
        shares = hedge_at(at, needed, holding) - holding
        if shares:
            cash -= shares * mids[at] + abs(shares) * HALF
            costs += abs(shares) * HALF
            holding += shares
            trades.append({"tick": at, "side": "buy" if shares > 0 else "sell", "shares": abs(shares),
                           "price": mids[at] + (HALF if shares > 0 else -HALF), "position": holding, "needed": round(needed, 1)})
        equity.append(round(cash + holding * mids[at] + book["worths"][at]))
        positions.append(holding)
    profit = round(cash + holding * mids[-1] + book["worths"][-1] - abs(holding) * HALF)
    costs += abs(holding) * HALF
    equity.append(profit)
    positions.append(0)
    split = {"found": round(found), "costs": -costs}
    split["chance"] = profit - sum(split.values())
    return {"trades": trades, "equity": equity, "positions": positions, "split": split, "profit": profit, "trade_count": len(trades)}
