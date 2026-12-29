"""The fair value desk: trades one stock around a line the player's code draws.

Two things can decide what to hold. The house rule is fixed and belongs to the
desk: when the ask is at least `margin` cents below the line, hold one share; when
the bid is at least `margin` above it, be short one share; when the price is back at
the line, hold nothing. The other is the player's own `decide` function.

Decisions use the quote on screen at tick t. The trade happens at whatever the
quote is `delay` ticks later. One tick is 1 ms. Money is in whole cents and comes
only from trade prices, never from the line.

This module makes the market and does the trading. It does not know how to
calculate an average or trade well: with no code from the player, it does nothing.
"""

from random import Random

from aegis.scenarios import _pick

TICKS = 400
OPENING_PRICE = 10_000
MARGIN = 3
# How long an order takes: the trip to the exchange plus the time your code needs.
# Buying hardware shortens the first part. Only faster code removes the second.
TRIP, RACK_TRIP, LINK_TRIP = 2, 1, 0
SLOW_CODE, FAST_CODE = 3, 0
MAX_POSITION, BIG_POSITION = 3, 10     # shares either way, before and after the upgrade
# The busy exchange takes at most this many orders in any stretch of this many ms.
ORDERS, ORDER_WINDOW = 10, 100
ORDER_GAP = -(-ORDER_WINDOW // ORDERS)   # what the desk waits between orders without a limiter
# Markets for checking that a result isn't luck: 20 of them, or 100 with the test cluster.
OTHER_MARKETS, MORE_MARKETS = range(101, 121), range(101, 201)
ASIDE_MARKETS = range(201, 221)     # for checking a window that was chosen on OTHER_MARKETS
WINDOWS = (5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100)

STRATEGY_STARTER = '''def decide(bid, ask, line, position):
    """Decide what the desk should hold. Called once for every new price.

    bid, ask    the best prices right now, in cents. You buy at the ask and
                sell at the bid.
    line        your average line right now, or None if you haven't built one.
    position    the shares you'll hold once every order you've sent arrives.
                Below zero means you sold shares you'll have to buy back.

    Return the number of shares to hold next, from -3 to 3.
    """
    raise NotImplementedError
'''


PRODUCTS = {
    "AXQ": {"title": "AXQ", "about": "Steady, with a narrow gap between bid and ask.",
            "opening": OPENING_PRICE, "drift": 1.6, "bumps": (5, 12), "halves": (1, 2)},
    "BRZ": {"title": "BRZ", "about": "Bigger jumps, but a wide gap between bid and ask to pay for.",
            "opening": 4_000, "drift": 2.4, "bumps": (12, 26), "halves": (3, 5)},
    # Needs the player's duplicate filter, because each price is sent on two feeds.
    "CQX": {"title": "CQX", "about": "Never sits still. Its prices come on two feeds and can be late, and its exchange limits how often you order.",
            "opening": 2_500, "drift": 1.2, "bumps": (7, 15), "halves": (1, 2),
            "chance": 0.16, "fade": 0.8, "busy": True},
    # Two linked stocks. Its price is the gap between them, which one trade buys or sells.
    "DUO": {"title": "DUO", "about": "The gap between two companies in the same business, KOA and KOB. Buying DUO buys KOA and sells KOB in one go. The gap wanders off, and usually comes back.",
            "opening": 600, "drift": 0.4, "bumps": (6, 12), "halves": (2, 3), "chance": 0.0, "fade": 0.96, "wander": 10.0,
            "legs": {"names": ("KOA", "KOB"), "opening": 5_000, "drift": 22.0}},
}

# Kinds of trading day. A real day is quiet until the player has a few behind them.
DAYS = {
    "quiet": {"title": "Quiet day", "after": 0,
              "about": "The price wanders. Now and then it jumps, and the jump fades away again."},
    "trend": {"title": "One-way day", "after": 5,
              "about": "All day the price leans the same way, up or down. An average looks backwards, so it's always a little behind."},
    "news": {"title": "News day", "after": 10,
             "about": "Once or twice, news comes out and the price jumps for good. That jump doesn't fade, so what looks cheap may just be worth less now."},
    "storm": {"title": "Stormy day", "after": 15,
              "about": "More jumps, and larger ones. The gap between bid and ask is wider too, so every trade costs more."},
}
NEWS_LEAD = 6      # how many ms before the price moves a headline comes out
NEWS_LASTS = 30    # how long the desk's newswire keeps showing it

# The order book: how far apart the price levels are, and roughly how many shares wait at each.
BOOK_LEVELS = ((0, 6), (1, 8), (3, 10))
BOOK_END = 6        # an order too big for all three levels gets the rest this many cents further away


def order_delay(*, fast_code: bool, rack: bool, link: bool = False) -> int:
    """Milliseconds from deciding to trading."""
    return (LINK_TRIP if link else RACK_TRIP if rack else TRIP) + (FAST_CODE if fast_code else SLOW_CODE)


def make_market(seed: int, ticks: int = TICKS, product: str = "AXQ", day: str = "quiet") -> dict:
    """A drifting value with temporary bumps on top. Same seed and day, same market."""
    kind = PRODUCTS[product]
    rng = Random(seed)
    today = Random(f"{seed}/{product}/{day}")   # apart from `rng`, so quiet days stay as they always were
    value = float(kind["opening"])
    bump, storm = 0.0, day == "storm"
    lean = kind["drift"] * 0.17 * (1 if today.random() < 0.5 else -1) if day == "trend" else 0.0
    news = _headlines(today, ticks, kind) if day == "news" else {}
    bids, asks, values = [], [], []
    for tick in range(ticks):
        value += (rng.random() - 0.5) * kind["drift"] + news.get(tick, 0)
        if lean:
            value += lean * 2 * today.random()
        bump *= kind.get("fade", 0.86)
        if "wander" in kind:
            bump += (rng.random() - 0.5) * kind["wander"] * (1.5 if storm else 1)
        if rng.random() < kind.get("chance", 0.07) * (1.4 if storm else 1):
            bump += _pick(rng, *kind["bumps"]) * (1 if rng.random() < 0.5 else -1) * (1.5 if storm else 1)
        middle = round(value + bump + (rng.random() - 0.5) * 2)
        half = _pick(rng, *kind["halves"]) + (_pick(today, 1, 3) if storm else 0)
        bids.append(middle - half)
        asks.append(middle + half)
        values.append(value)
    market = {"seed": seed, "day": day, "bids": bids, "asks": asks,
              "mids": [(bid + ask) / 2 for bid, ask in zip(bids, asks)],
              "values": values, "usual": sum(kind["bumps"]) / 2, "news": [[tick - NEWS_LEAD, "up" if move > 0 else "down"] for tick, move in news.items()]}
    market["book"] = _book(market)
    if "legs" in kind:
        market["legs"] = _two_legs(market, kind["legs"])
    if kind.get("busy"):
        market.update(_two_feeds(rng, ticks))
    return market


def _two_legs(market: dict, legs: dict) -> dict:
    """The two stocks behind a gap. They move together, which the gap itself doesn't show."""
    rng = Random(f"{market['seed']}/{market['day']}/legs")
    price, second = float(legs["opening"]), []
    for _ in market["mids"]:
        price += (rng.random() - 0.5) * legs["drift"]
        second.append(round(price))
    return {"names": legs["names"], "prices": [[low + round(gap) for low, gap in zip(second, market["mids"])], second]}


def _headlines(rng: Random, ticks: int, kind: dict) -> dict[int, float]:
    """When news moves the price for good, and by how much."""
    first = _pick(rng, ticks // 6, ticks // 2)
    moments = [first] + ([_pick(rng, first + ticks // 6, ticks - ticks // 8)] if rng.random() < 0.5 else [])
    return {tick: 2.2 * _pick(rng, *kind["bumps"]) * (1 if rng.random() < 0.5 else -1) for tick in moments}


def _book(market: dict) -> list:
    """How many shares wait at each price level, best first: [bid sizes, ask sizes] per tick.

    Other traders often know a little about what comes next, so more shares tend to
    wait on the side the price is about to move away from. It's a hint, never a promise.
    """
    rng = Random(f"{market['seed']}/{market['day']}/book")
    mids, usual = market["mids"], market["usual"]
    book = []
    for tick, middle in enumerate(mids):
        ahead = mids[min(len(mids) - 1, tick + 8)] - middle
        lean = max(-1.0, min(1.0, ahead / usual)) * 0.6 + (rng.random() - 0.5) * 0.9
        book.append([[max(1, round(size * (1 + side * lean * (0.8 if level == 0 else 0.35)) + (rng.random() - 0.5) * 4))
                      for level, (_, size) in enumerate(BOOK_LEVELS)] for side in (1, -1)])
    return book


def _two_feeds(rng: Random, ticks: int) -> dict:
    """When each price reaches the desk. Both feeds send all of them, in order.

    Price number n belongs to tick n - 1. A feed that falls behind sends what it
    missed in one go. `one_feed_late` is how many ms the first feed alone would lag.
    """
    arrivals = [[] for _ in range(ticks)]
    late = 0
    for feed in range(2):
        ready = 0
        sent = [0] * ticks      # how many of this feed's prices have arrived by each tick
        for tick in range(ticks):
            ready = max(ready, tick + (_pick(rng, 2, 9) if tick and rng.random() < 0.06 else 0))
            if ready < ticks:
                arrivals[ready].append(tick + 1)
                sent[ready] = tick + 1
        if feed == 0:
            newest = 0
            for tick in range(ticks):
                newest = max(newest, sent[tick])
                late += newest <= tick
    return {"arrivals": arrivals, "one_feed_late": late}


def house_rule(fair: float, bid: int, ask: int, holding: int, margin: int = MARGIN) -> tuple[int, str]:
    """What the house rule wants to hold right now, and why."""
    if ask <= fair - margin:
        return 1, f"ask {ask} was at least {margin} under your line at {fair:.1f}"
    if bid >= fair + margin:
        return -1, f"bid {bid} was at least {margin} over your line at {fair:.1f}"
    if (holding > 0 and bid >= fair) or (holding < 0 and ask <= fair):
        return 0, f"price was back at your line at {fair:.1f}"
    return holding, ""


class Account:
    """One day's trading: sends orders, fills them `delay` ticks later and counts every cent.

    Slippage is what the delay cost: the price paid or got, compared with the
    price on screen when the order was sent. It is negative if the delay helped.
    `fee(shares, price)` is what the exchange charges for one trade, in cents.
    `market["screen"]` says which tick's price is on screen, if prices can be late.
    A `deep` account trades against the shares really waiting in the order book, so
    a large order gets worse prices. Otherwise every order fills at the best price.
    """

    def __init__(self, market: dict, delay: int, fee=None, deep: bool = False):
        self.bids, self.asks = market["bids"], market["asks"]
        self.last = len(self.bids) - 1
        self.screen = market.get("screen") or range(len(self.bids))
        self.book = market["book"] if deep else None
        self.legs = market["legs"]["prices"] if market.get("legs") else None     # a pair pays fees on both stocks
        self.delay, self.fee = delay, fee
        self.heading = self.position = self.cash = self.slippage = self.fees = 0  # heading: position once orders arrive
        self.arriving: dict[int, tuple[int, int, str]] = {}   # tick -> (shares, tick sent, reason)
        self.trades, self.equity, self.positions, self.in_flight = [], [], [], []

    def prices(self, shares: int, tick: int):
        """The pieces an order is filled in, best price first."""
        side, sign = (self.asks, 1) if shares > 0 else (self.bids, -1)
        left = abs(shares)
        if self.book:
            waiting = self.book[tick][1 if shares > 0 else 0]
            for (away, _), size in zip(BOOK_LEVELS, waiting):
                piece = min(left, size)
                if piece:
                    yield sign * piece, side[tick] + sign * away
                    left -= piece
        if left:
            yield sign * left, side[tick] + (sign * BOOK_END if self.book else 0)

    def fill(self, shares: int, sent: int, tick: int, reason: str) -> None:
        seen = (self.asks if shares > 0 else self.bids)[self.screen[sent]]
        for piece, price in self.prices(shares, tick):
            cost = piece * (price - seen)
            charge = self.fee(abs(piece), self.legs[0][tick] + self.legs[1][tick] if self.legs else price) if self.fee else 0
            self.cash -= piece * price + charge
            self.fees += charge
            self.slippage += cost
            self.position += piece
            self.trades.append({
                "sent": sent, "tick": tick, "side": "buy" if piece > 0 else "sell",
                "shares": abs(piece), "price": price, "seen": seen, "slippage": cost,
                "fee": charge, "position": self.position, "reason": reason,
            })

    def arrive(self, tick: int) -> None:
        if tick in self.arriving:
            shares, sent, reason = self.arriving.pop(tick)
            self.fill(shares, sent, tick, reason)

    def worth(self, tick: int) -> int:
        """Profit if everything held were closed at the prices of this tick."""
        return self.cash + self.position * (self.bids if self.position > 0 else self.asks)[tick]

    def aim(self, tick: int, target: int, reason: str) -> None:
        """Send the order that takes the desk to `target` shares."""
        # Don't send anything that could not arrive before the close.
        if target != self.heading and tick + self.delay < self.last:
            shares, self.heading = target - self.heading, target
            reason = reason or f"your strategy asked to hold {target}"
            if self.delay == 0:
                self.fill(shares, tick, tick, reason)
            else:
                self.arriving[tick + self.delay] = (shares, tick, reason)

    def end(self, tick: int) -> None:
        """Finish one tick. The last one closes whatever is still held."""
        if tick == self.last and self.position:
            self.fill(-self.position, tick, tick, "the session closed, so the desk went flat")
        self.equity.append(self.worth(tick))
        self.positions.append(self.position)
        self.in_flight.append(len(self.arriving))


def choose(ticks: int, wanted_at, allow=None, guard=None, account: Account | None = None) -> dict:
    """Ask a strategy what to hold at every tick, and send an order for each change.

    `wanted_at(tick, holding)` returns what to hold and why. `guard(tick, wanted, profit)`
    can cut that down, and needs an `account` to know the profit. `allow(tick)` can hold
    an order back, and then the strategy is asked again on the next tick.
    """
    holding, held_back = 0, 0
    targets, reasons = [], []
    for tick in range(ticks):
        if account:
            account.arrive(tick)
        wanted, reason = wanted_at(tick, holding)
        if guard:
            safe = guard(tick, wanted, account.worth(tick))
            if safe != wanted:
                wanted, reason = safe, "your risk guard stepped in"
        if wanted != holding:
            if allow is None or allow(tick):
                holding = wanted
            else:
                held_back += 1
        targets.append(holding)
        reasons.append(reason)
        if account:
            account.aim(tick, holding, reason)
            account.end(tick)
    return {"targets": targets, "reasons": reasons, "held_back": held_back}


def wait_between_orders(gap: int = ORDER_GAP):
    """The desk's own cautious rule, used until the player writes an order limiter."""
    last = None

    def allow(tick):
        nonlocal last
        if last is not None and tick - last < gap:
            return False
        last = tick
        return True
    return allow


def house_targets(market: dict, line: list[float], margin: int = MARGIN, allow=None, guard=None,
                  account: Account | None = None) -> dict:
    """What the house rule holds at each tick, and why it changed."""
    screen = market.get("screen") or range(len(line))
    quotes = [(market["bids"][at], market["asks"][at]) for at in screen]
    return choose(len(line), lambda tick, holding: house_rule(line[tick], *quotes[tick], holding, margin),
                  allow, guard, account)


def execute(market: dict, targets: list[int], *, delay: int, reasons: list[str] | None = None,
            fee=None, held_back: int = 0, deep: bool = False) -> dict:
    """What a desk with this delay would have made from the same targets. See Account."""
    ticks = len(market["bids"])
    if len(targets) != ticks:
        raise ValueError(f"There are {len(targets)} targets for {ticks} ticks.")
    account = Account(market, delay, fee, deep)
    for tick in range(ticks):
        account.arrive(tick)
        account.aim(tick, targets[tick], reasons[tick] if reasons else "")
        account.end(tick)
    return {"delay": delay, "targets": targets, "trades": account.trades, "equity": account.equity,
            "positions": account.positions, "in_flight": account.in_flight, "profit": account.cash,
            "slippage": account.slippage, "fees": account.fees, "held_back": held_back,
            "trade_count": len(account.trades)}


def trade(market: dict, line: list[float], *, delay: int, margin: int = MARGIN) -> dict:
    """The house rule from start to finish."""
    return execute(market, **house_targets(market, line, margin), delay=delay)
