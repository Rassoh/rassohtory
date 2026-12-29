"""The quoting desk: stands in the market with two prices and lets customers come to it.

The trading desk pays the gap between bid and ask on every trade. A market maker earns
it: buy from one customer a little below the middle, sell to the next a little above.
Two things go wrong. Shares pile up while the price moves, and when it jumps, faster
firms trade with a price that is out of date before the desk can change it.

This module makes the customers and does the trading. The two prices come from the
player's own `quote` function, or from a plain house rule that never changes its mind.
"""

from random import Random

from aegis.scenarios import _pick

from . import desk

TICKS = desk.TICKS
SHOWN = 2        # shares behind each of the desk's prices. They're topped up every ms
HOLD = 10        # the most shares the desk may hold, either way
STALE = 1        # a fast firm only bothers when a price is wrong by more than this many cents
AHEAD = 25       # how many ms ahead customers have some idea of

QUOTE_STARTER = '''def quote(bid, ask, line, position):
    """Set your own two prices. Called once for every new price.

    bid, ask    the best prices of all the other firms, in cents.
    line        your average line right now, or None if you haven't built one.
    position    the shares you hold right now, from -10 to 10. Below zero
                means you sold shares you'll have to buy back.

    Return the price you'd buy at and the price you'd sell at, as two whole
    numbers of cents: return my_bid, my_ask. Use None for a side you don't
    want to trade on.
    """
    raise NotImplementedError
'''

# `half` is how far the other firms' prices are from the middle, `drift` how much the price
# wanders each ms, `jumps` the size of a sudden move and `house` how far out the house rule stands.
STOCKS = {
    "AXQ": {"half": 6, "drift": 0.8, "jumps": (4, 9), "house": 3},
    "BRZ": {"half": 11, "drift": 1.4, "jumps": (8, 17), "house": 6},
}
ARRIVE = 0.3     # the chance of a customer in any one ms
BUSY = 0.65      # and in a street with other firms, which brings more people
JUMP = 0.018     # of a sudden move
FAST = 0.5       # and of a fast firm looking for a price that's out of date
KNOWN = 0.35     # how strongly customers lean the way the price is about to go


def make_market(seed: int, product: str = "AXQ", day: str = "quiet", busy: bool = False) -> dict:
    """One day's prices and everyone who comes to trade. Same seed and day, same market."""
    kind, opening = STOCKS[product], desk.PRODUCTS[product]["opening"]
    rng = Random(f"{seed}/{product}/{day}/quotes")
    storm = day == "storm"
    lean = kind["drift"] * 0.12 * rng.choice((1, -1)) if day == "trend" else 0.0
    news = {}
    if day == "news":
        first = _pick(rng, TICKS // 6, TICKS // 2)
        moments = [first] + ([_pick(rng, first + TICKS // 6, TICKS - TICKS // 8)] if rng.random() < 0.5 else [])
        news = {tick: 2 * _pick(rng, *kind["jumps"]) * rng.choice((1, -1)) for tick in moments}
    value, mids, halves = float(opening), [], []
    for tick in range(TICKS):
        value += (rng.random() - 0.5) * 2 * kind["drift"] + lean + news.get(tick, 0)
        if rng.random() < JUMP * (1.8 if storm else 1):
            value += _pick(rng, *kind["jumps"]) * rng.choice((1, -1))
        mids.append(round(value))
        halves.append(kind["half"] + (_pick(rng, 1, 4) if storm else 0))
    customers = []
    for tick, middle in enumerate(mids):
        ahead = mids[min(TICKS - 1, tick + AHEAD)] - middle
        knows = max(-1.0, min(1.0, ahead / (2 * kind["half"])))
        side, reach, shares, comes = rng.random(), rng.random(), _pick(rng, 1, 3), rng.random()
        # [wants to buy, the furthest from the middle they'd go, shares]
        customers.append([side < 0.5 + KNOWN * knows, round(reach * 1.4 * halves[tick], 1), shares] if comes < (BUSY if busy else ARRIVE) else None)
    return {"seed": seed, "day": day, "mids": mids, "bids": [mid - half for mid, half in zip(mids, halves)],
            "asks": [mid + half for mid, half in zip(mids, halves)], "customers": customers,
            "fast": [rng.random() < FAST for _ in range(TICKS)], "house": kind["house"],
            "news": [[tick - desk.NEWS_LEAD, "up" if move > 0 else "down"] for tick, move in news.items()]}


# Firms that stand in the same street. None of them is a clever program: each is told roughly
# where the price will be in a moment, which no real firm knows, and stands `away` cents from that.
# `blur` is how wrong that idea is, in cents, and `most` the shares it will hold before it stops
# taking more. All of them are for AXQ, and stand and blur more for a stock with wider prices.
RIVALS = {
    "plane": {"delay": 6, "away": 5.0, "blur": 1.6, "most": 4, "about": "Prices on a paper sign. By the time they've changed it, somebody has traded."},
    "teacup": {"delay": 5, "away": 4.6, "blur": 1.0, "most": 6, "about": "They stand well back, and wait for customers who have nowhere else to go."},
    "lantern": {"delay": 4, "away": 3.9, "blur": 1.1, "most": 8, "about": "A stall that has always been there. Fair prices, and never in a hurry."},
    "magpie": {"delay": 3, "away": 3.1, "blur": 1.3, "most": 10, "about": "They'd rather trade ten times for very little than once for a lot."},
    "ferry": {"delay": 1, "away": 3.4, "blur": 0.7, "most": 10, "about": "Their prices move before you've seen why."},
}
SOON = 6         # how many ms ahead a rival's idea of the price looks


def house_quotes(market: dict):
    """Always the same distance from the middle, whatever the desk is holding."""
    away = market["house"]
    return lambda tick, position, bid, ask: (market["mids"][tick] - away, market["mids"][tick] + away)


def rival_quotes(market: dict, name: str):
    """What one of the other firms in the street shows all day."""
    firm, rng = RIVALS[name], Random(f"{market['seed']}/{name}")
    scale, mids, wrong = market["house"] / 3, market["mids"], 0.0
    ideas = []
    for tick in range(len(mids)):
        wrong = 0.9 * wrong + 0.436 * firm["blur"] * scale * rng.gauss(0, 1)
        ideas.append((mids[tick] + mids[min(len(mids) - 1, tick + SOON)]) / 2 + wrong)

    def quotes(tick, position, bid, ask):
        lower, upper = round(ideas[tick] - firm["away"] * scale), round(ideas[tick] + firm["away"] * scale)
        # Never right across the gap, and nothing more on a side that is full.
        return (min(lower, ask - 1) if position < firm["most"] else None, max(upper, bid + 1) if position > -firm["most"] else None)
    return quotes


class Stand:
    """One firm in the street: its prices, what it holds and what it has earned so far."""

    def __init__(self, quotes_at, delay: int):
        self.quotes_at, self.delay = quotes_at, delay
        self.position = self.cash = 0
        self.split = {"customers": 0, "faster": 0, "moves": 0, "crossed": 0, "close": 0}
        self.trades, self.equity, self.positions, self.live, self.sent, self.seen = [], [], [], [], [], []

    def show(self, tick: int, bid: int, ask: int) -> None:
        """Send new prices, given everybody else's best, and put up the ones that have just arrived."""
        self.seen.append((bid, ask))
        self.sent.append(self.quotes_at(tick, self.position, bid, ask))
        since = tick - self.delay
        self.bid, self.ask = self.sent[since] if since >= 0 else (None, None)
        self.live.append([self.bid, self.ask])
        self.room = {1: min(SHOWN, HOLD - self.position), -1: min(SHOWN, HOLD + self.position)}   # shares it can still buy and sell

    def fill(self, tick: int, middle: int, shares: int, price: int, who: str) -> None:
        """`shares` is above zero when this firm buys."""
        self.position += shares
        self.cash -= shares * price
        self.split[who] += shares * (middle - price)
        self.trades.append({"tick": tick, "side": "buy" if shares > 0 else "sell", "shares": abs(shares),
                            "price": price, "middle": middle, "who": who, "position": self.position})

    def take(self, tick: int, middle: int, side: int, shares: int, price: int, who: str) -> int:
        shares = min(shares, self.room[side])
        if shares > 0:
            self.room[side] -= shares
            self.fill(tick, middle, side * shares, price, who)
        return shares


def best_on_show(tick: int, market: dict, others: list[Stand]) -> tuple[int, int]:
    """The best bid and ask of everybody but the desk, with the bid always below the ask.

    Slow firms leave prices up that the market has moved through, so one firm's bid can meet
    another's ask. The price furthest past the middle is the one that's out of date. It can
    still be traded with, but it isn't shown.
    """
    middle = market["mids"][tick]
    bids = sorted([market["bids"][tick], *(stand.bid for stand in others if stand.bid is not None)])
    asks = sorted([market["asks"][tick], *(stand.ask for stand in others if stand.ask is not None)], reverse=True)
    while bids[-1] >= asks[-1]:
        if bids[-1] - middle >= middle - asks[-1]:
            bids.pop()
        else:
            asks.pop()
    return bids[-1], asks[-1]


def run(market: dict, quotes_at, *, delay: int, rivals=()) -> dict:
    """One day of quoting. `quotes_at(tick, position, bid, ask)` returns the desk's (bid, ask).

    The bid and ask it is given are the best ones of everybody else, `rivals` included.
    Prices sent at one tick reach the exchange `delay` ticks later. Profit is split into
    pieces that always add up: the edge earned from customers, the edge lost to faster
    firms, what price moves did to the shares held, and what it cost to trade at the
    other firms' prices, by choice or when closing out.
    """
    mids, last = market["mids"], len(market["mids"]) - 1
    you = Stand(quotes_at, delay)
    others = {name: Stand(rival_quotes(market, name), RIVALS[name]["delay"]) for name in rivals}
    street = [you, *others.values()]
    count = {"you": 0, "others": 0, "left": 0}

    for tick in range(last + 1):
        middle, best_bid, best_ask = mids[tick], market["bids"][tick], market["asks"][tick]
        if tick:
            for stand in street:
                stand.split["moves"] += stand.position * (middle - mids[tick - 1])
        for stand in others.values():
            stand.show(tick, best_bid, best_ask)
        you.show(tick, *best_on_show(tick, market, list(others.values())))
        if tick < last:
            # A price sent to reach right across the gap trades at once, at the other firm's price.
            # One that only reaches across because the market has moved is simply out of date.
            seen_bid, seen_ask = you.seen[tick - delay] if tick >= delay else (0, 0)
            if you.bid is not None and you.bid >= max(you.seen[tick][1], seen_ask):
                reach_across(tick, middle, you, 1, best_ask, others)
                you.bid = None
            if you.ask is not None and you.ask <= min(you.seen[tick][0], seen_bid):
                reach_across(tick, middle, you, -1, best_bid, others)
                you.ask = None
            if market["fast"][tick]:
                # On each side, a fast firm goes for the price that is furthest out of date.
                for side in (1, -1):
                    wrong = [((price - middle) * side, at) for at, stand in enumerate(street) if (price := stand.bid if side > 0 else stand.ask) is not None and stand.room[side] > 0]
                    by, at = max(wrong, default=(0, 0))
                    if by > STALE:
                        street[at].take(tick, middle, side, SHOWN, middle + side * by, "faster")
            if market["customers"][tick]:
                buying, reach, shares = market["customers"][tick]
                side, farthest = (-1, best_ask - middle) if buying else (1, middle - best_bid)
                offers = [(((stand.ask if buying else stand.bid) - middle) * -side, len(stand.trades), at) for at, stand in enumerate(street)
                          if (stand.ask if buying else stand.bid) is not None and stand.room[side] > 0]
                # The best price wins. With equal prices, whoever has traded less.
                away, _, at = min(offers, default=(farthest, 0, 0))
                if away < farthest and away <= reach:
                    street[at].take(tick, middle, side, shares, middle - side * away, "customers")
                    count["others" if at else "you"] += 1
                else:
                    count["others" if farthest <= reach else "left"] += 1
        else:
            for stand in street:
                if stand.position:
                    stand.fill(tick, middle, -stand.position, best_bid if stand.position > 0 else best_ask, "close")
        for stand in street:
            stand.equity.append(stand.cash + stand.position * middle)
            stand.positions.append(stand.position)
    result = {"delay": delay, "trades": you.trades, "equity": you.equity, "positions": you.positions, "quotes": you.live, "split": you.split,
              "count": count, "profit": you.cash, "trade_count": len(you.trades)}
    if rivals:
        result.update(others=[list(side) for side in zip(*you.seen)], rivals={name: stand.cash for name, stand in others.items()})
    return result


def reach_across(tick: int, middle: int, you: Stand, side: int, price: int, others: dict[str, Stand]) -> None:
    """Trade at the best price on the other side, and with the firm that shows it."""
    shows = [((stand.ask if side > 0 else stand.bid) * side, at) for at, stand in enumerate(others.values())
             if (stand.ask if side > 0 else stand.bid) is not None and stand.room[-side] > 0]
    best, at = min(shows, default=(price * side, None))
    if at is None or best >= price * side:
        you.take(tick, middle, side, SHOWN, price, "crossed")
        return
    rival = list(others.values())[at]
    shares = you.take(tick, middle, side, min(SHOWN, rival.room[-side]), best * side, "crossed")
    if shares > 0:
        rival.take(tick, middle, -side, shares, best * side, "customers")
