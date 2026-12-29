"""The two-exchange desk: buys on one exchange and sells on the other, at the same moment.

AXQ trades on exchange A and on exchange B. Now and then their prices cross, and for a
moment a share can be bought on one for less than the other pays. The player's scanner
from Training finds those gaps. Whether to go for one is up to the player's own `chase`
function, or to a house rule that goes for all of them.

Two orders have to arrive, and each one stands alone. If only one of them gets its price,
the desk holds a share it never wanted, or owes one, and has to get rid of it at once.

This module makes the prices and does the trading. It never looks for gaps itself.
Simplified: the prices always have enough shares behind them, and nobody else reacts.
"""

from random import Random

from aegis.scenarios import _pick

from . import desk

TICKS = desk.TICKS
FEE = 1          # cents a share, for every order that trades
SHARES = 5       # how many shares each order is for
DESK_TIME = 1    # ms the exchange itself needs. The trip there comes on top
VENUES = {"AB": ("A", "B"), "BA": ("B", "A")}     # where to buy, then where to sell

CHASE_STARTER = '''def chase(quote, direction, edge, age):
    """Decide whether to go for a gap between the exchanges.

    Called every ms while your scanner sees one.

    quote       the prices right now: (a_bid, a_ask, b_bid, b_ask), in cents.
    direction   "AB" to buy on A and sell on B, "BA" for the other way round.
    edge        the cents each share makes after both fees, if both orders
                still get these prices when they arrive.
    age         for how many ms this gap has been on screen, 0 at first.

    Return True to send both orders now, or False to leave it. You get one go
    at each gap. After False, you're asked again on the next ms if it's still
    there.
    """
    raise NotImplementedError
'''

# `move` and `push` are the sizes of the two kinds of jump, and `halves` is how far each price is from the middle.
STOCKS = {
    "AXQ": {"halves": (1, 2), "drift": 0.10, "move": (5, 9), "push": (5, 10)},
    "BRZ": {"halves": (2, 4), "drift": 0.18, "move": (9, 16), "push": (9, 17)},
}
JUMP = 0.055                 # the chance of a jump in any one ms
MOVES = 0.62                 # how many of them are real moves of the price
FIRST = 0.85                 # how often exchange A is the first to move
LAG = (1, 1, 1, 1, 2, 2, 2, 3, 3, 5)       # ms until the other exchange follows
STAYS = (4, 24)              # ms that a price pushed away on one exchange takes to come back


def make_market(seed: int, product: str = "AXQ", day: str = "quiet") -> dict:
    """One day's prices on both exchanges. Same seed and day, same market."""
    kind, opening = STOCKS[product], desk.PRODUCTS[product]["opening"]
    rng = Random(f"{seed}/{product}/{day}/crosses")
    storm, lean = day == "storm", rng.choice((1, -1))
    news = {}
    if day == "news":
        first = _pick(rng, TICKS // 6, TICKS // 2)
        for tick in [first] + ([first + _pick(rng, TICKS // 5, TICKS // 3)] if rng.random() < 0.5 else []):
            news[tick] = rng.choice((1, -1)) * round(1.6 * _pick(rng, *kind["move"]))
    value, venues = opening, [_Venue(rng, kind, opening, storm) for _ in "AB"]
    quotes = []
    for tick in range(TICKS):
        if rng.random() < kind["drift"]:            # small steps reach both exchanges together
            step = lean if day == "trend" and rng.random() < 0.6 else rng.choice((1, -1))
            value += step
            for venue in venues:
                venue.follow(tick, value)
        jump = news.get(tick, 0)
        moves = bool(jump)
        if not jump and rng.random() < JUMP * (1.5 if storm else 1):
            moves = rng.random() < MOVES
            side = lean if day == "trend" and rng.random() < 0.8 else rng.choice((1, -1))
            jump = side * round(_pick(rng, *kind["move" if moves else "push"]) * (1.3 if storm else 1))
        if jump:
            leads = rng.random() < FIRST
            leader, other = venues if leads else venues[::-1]
            if moves:
                value += jump
                leader.follow(tick, value)
                other.follow(tick + rng.choice(LAG), value)
            else:           # somebody trades a lot in one place, which is usually B, and the price there comes back
                other.push(tick, jump, _pick(rng, *STAYS))
        quotes.append((*venues[0].quote(tick), *venues[1].quote(tick)))
    mids = [(a_bid + a_ask) / 2 for a_bid, a_ask, _, _ in quotes]
    return {"seed": seed, "day": day, "quotes": quotes, "mids": mids,
            "news": [[max(0, tick - desk.NEWS_LEAD), "up" if move > 0 else "down"] for tick, move in news.items()]}


class _Venue:
    """One exchange. It learns about the price at its own pace, and can be pushed away from it."""

    def __init__(self, rng: Random, kind: dict, value: int, storm: bool):
        self.rng, self.kind, self.value, self.wide = rng, kind, value, int(storm)
        self.coming: list[tuple[int, int]] = []
        self.away, self.back_at = 0, 0
        self.halves = [_pick(rng, *kind["halves"]) for _ in range(2)]

    def follow(self, tick: int, value: int) -> None:
        self.coming.append((tick, value))

    def push(self, tick: int, size: int, stays: int) -> None:
        self.away, self.back_at = size, tick + stays

    def quote(self, tick: int) -> tuple[int, int]:
        # News of an older price that arrives late never replaces a newer one.
        for at, value in [item for item in self.coming if item[0] <= tick]:
            self.value = value
        self.coming = [item for item in self.coming if item[0] > tick]
        if tick >= self.back_at:
            self.away = 0
        if self.rng.random() < 0.08:
            self.halves[self.rng.random() < 0.5] = _pick(self.rng, *self.kind["halves"])
        middle = self.value + self.away
        return middle - self.halves[0] - self.wide, middle + self.halves[1] + self.wide


# Other firms after the same gaps. `sees` is how many of the gaps they notice. They're told
# which ones will last, and `right` is how often they get that right. Below `edge` cents
# a gap doesn't interest them.
RIVALS = {
    "plane": {"delay": 7, "sees": 0.7, "right": 0.78, "edge": 1, "about": "They see a gap, discuss it, and send the orders. Now and then the gap is still there."},
    "teacup": {"delay": 5, "sees": 0.8, "right": 0.88, "edge": 3, "about": "Small gaps aren't worth the postage, they say. They only go for large ones."},
    "lantern": {"delay": 4, "sees": 0.6, "right": 0.88, "edge": 2, "about": "One of them watches A and the other watches B. It works better than it sounds."},
    "magpie": {"delay": 3, "sees": 0.9, "right": 0.85, "edge": 1, "about": "They go for nearly everything, and are left holding one half of it quite often."},
    "ferry": {"delay": 2, "sees": 0.5, "right": 0.9, "edge": 2, "about": "They rent the shortest cable in town."},
    "clock": {"delay": 1, "sees": 0.3, "right": 0.92, "edge": 4, "about": "Always first when they come. Luckily, they only come for the best ones."},
}


def gaps_in(signals: list[tuple[int, str, int]]) -> list[dict]:
    """Groups what the player's scanner found into gaps: the same direction, ms after ms."""
    gaps, latest = [], {}
    for tick, direction, edge in signals:
        gap = latest.get(direction)
        if gap is None or gap["at"] + len(gap["edges"]) != tick:
            gap = latest[direction] = {"at": tick, "direction": direction, "edges": []}
            gaps.append(gap)
        gap["edges"].append(edge)
    return gaps


def choose(gaps: list[dict], chase_at) -> list[tuple[int, int]]:
    """Which gaps to go for, and when. `chase_at(tick, gap, age)` is asked once a ms until it says yes."""
    moments = sorted((gap["at"] + age, number, age) for number, gap in enumerate(gaps) for age in range(len(gap["edges"])))
    chosen = {}
    for tick, number, age in moments:
        if number not in chosen and chase_at(tick, gaps[number], age):
            chosen[number] = tick
    return list(chosen.items())


def send(market: dict, gaps: list[dict], chosen: list[tuple[int, int]], delay: int) -> list[dict]:
    """Send the orders for the chosen gaps, and see what's left of each when they arrive."""
    quotes = market["quotes"]
    return [{"gap": number, "tick": tick, "age": tick - gaps[number]["at"],
             **_arrive(quotes, tick, tick + delay, gaps[number]["direction"], len(quotes) - 1)} for number, tick in chosen]


def rival_picks(market: dict, gaps: list[dict], name: str) -> list[tuple[int, int]]:
    """The gaps another firm goes for, always the moment they appear."""
    firm, rng = RIVALS[name], Random(f"{market['seed']}/{name}/crosses")
    picks = []
    for number, gap in enumerate(gaps):
        [go] = send(market, gaps, [(number, gap["at"])], firm["delay"])
        notices, right = rng.random() < firm["sees"], rng.random() < firm["right"]
        if notices and gap["edges"][0] >= firm["edge"] and (go["got"] == "both") == right:
            picks.append((number, gap["at"]))
    return picks


def first_come(goes: dict[str, list[dict]]) -> None:
    """There are only enough shares for the first pair of orders to reach a gap. A tie goes to the player."""
    winners = {}
    for name, firm in goes.items():
        for go in firm:
            if go["got"] == "both" and (go["gap"] not in winners or go["arrives"] < winners[go["gap"]][0]):
                winners[go["gap"]] = go["arrives"], name
    for name, firm in goes.items():
        for go in firm:
            if go["got"] == "both" and winners[go["gap"]][1] != name:
                go.update(got="beaten", buy=None, sell=None, profit=0)


def run(market: dict, gaps: list[dict], chosen: list[tuple[int, int]], *, delay: int, rivals=()) -> dict:
    """A day of going for gaps, alone or in a race with other firms."""
    quotes, last = market["quotes"], len(market["quotes"]) - 1
    everyone = {"you": send(market, gaps, chosen, delay), **{name: send(market, gaps, rival_picks(market, gaps, name), RIVALS[name]["delay"]) for name in rivals}}
    if rivals:
        first_come(everyone)
    goes = everyone["you"]
    change = [0] * len(quotes)
    for go in goes:
        change[min(last, go["arrives"])] += go["profit"]
    equity, total = [], 0
    for amount in change:
        total += amount
        equity.append(total)
    split = {name: sum(go["profit"] for go in goes if go["got"] == name) for name in ("both", "one")}
    count = {name: sum(go["got"] == name for go in goes) for name in ("both", "one", "none", "late", "beaten")}
    traded = [go for go in goes if go["got"] in ("both", "one")]
    return {"goes": goes, "equity": equity, "split": split, "count": {**count, "left": len(gaps) - len(goes)}, "profit": total,
            "fees": 2 * FEE * SHARES * len(traded), "trade_count": 2 * len(traded),
            **({"rivals": {name: sum(go["profit"] for go in everyone[name]) for name in rivals}} if rivals else {})}


def _arrive(quotes, tick: int, arrives: int, direction: str, last: int) -> dict:
    """What happens to one pair of orders when it reaches the exchanges."""
    buy_on, sell_on = VENUES[direction]
    limits = _side(quotes[tick], buy_on)[1], _side(quotes[tick], sell_on)[0]
    order = {"arrives": arrives, "limits": limits, "got": "late", "buy": None, "sell": None, "closed": None, "profit": 0}
    if arrives > last:
        return order
    now = quotes[arrives]
    ask, bid = _side(now, buy_on)[1], _side(now, sell_on)[0]
    if ask <= limits[0]:
        order["buy"] = ask
    if bid >= limits[1]:
        order["sell"] = bid
    order["got"] = {0: "both", 1: "one", 2: "none"}[(order["buy"], order["sell"]).count(None)]
    if order["got"] == "one":       # get out at once, at the best price on either exchange
        order["closed"] = max(now[0], now[2]) if order["sell"] is None else min(now[1], now[3])
    if order["got"] in ("both", "one"):
        bought = order["closed"] if order["buy"] is None else order["buy"]
        sold = order["closed"] if order["sell"] is None else order["sell"]
        order["profit"] = SHARES * (sold - bought - 2 * FEE)
    return order


def _side(quote, venue: str) -> tuple[int, int]:
    return (quote[0], quote[1]) if venue == "A" else (quote[2], quote[3])
