"""Rounds against other trading firms.

The other firms aren't clever programs. Each one is told roughly what the stock is
really worth, which no trader ever knows, and gets it wrong by its own amount. So a
better firm is one that guesses closer and trades sooner, and nothing here shows how
to write a strategy.
"""

from random import Random

from . import desk

# `blur` is how wrong a firm's idea of the value is, compared with the usual jump of the stock.
# `edge` is how many cents of profit it wants to see before it trades, and `lots` how much of
# the position limit it uses.
FIRMS = {
    "plane": {"title": "Paper Plane Trading", "delay": 8, "blur": 0.75, "edge": 3, "lots": 0.4,
              "about": "Two friends and a laptop. They're often wrong, and always late."},
    "teacup": {"title": "Teacup Capital", "delay": 6, "blur": 0.5, "edge": 5, "lots": 0.7,
               "about": "Careful people. They trade rarely, and only when it looks obvious."},
    "lantern": {"title": "Lantern & Daughters", "delay": 5, "blur": 0.4, "edge": 4, "lots": 0.7,
                "about": "A family firm that has seen every kind of day. Steady, never brilliant."},
    "magpie": {"title": "Magpie Partners", "delay": 3, "blur": 0.45, "edge": 2, "lots": 1,
               "about": "They grab everything that glitters. Quick, with a lot of trades and a lot of fees."},
    "ferry": {"title": "Night Ferry", "delay": 2, "blur": 0.3, "edge": 3, "lots": 1,
              "about": "Engineers first, traders second. Their orders arrive before most people have decided."},
    "clock": {"title": "The Old Clocktower", "delay": 1, "blur": 0.2, "edge": 3, "lots": 1,
              "about": "Nobody knows how they do it. They've won the cup eleven times."},
}

ROUNDS = [
    {"id": "first-week", "title": "First week", "products": ["AXQ"], "days": ["quiet"] * 5,
     "firms": ["plane", "teacup", "lantern"], "place": 2, "credits": 50, "needs": [],
     "brief": "Five quiet days with AXQ, against three small firms. The house rule can take part, but a slow desk will struggle to win with it."},
    {"id": "own-idea", "title": "Your own idea", "products": ["AXQ"], "days": ["quiet"] * 4 + ["trend"],
     "firms": ["plane", "teacup", "lantern", "magpie"], "place": 2, "credits": 80, "needs": ["mine"],
     "brief": "The house rule has to stay at home for this one. Four quiet days, and one where the price leans the same way all day."},
    {"id": "wide-gaps", "title": "Wide gaps", "products": ["BRZ"], "days": ["quiet", "storm", "quiet", "trend", "quiet"],
     "firms": ["teacup", "lantern", "magpie", "ferry"], "place": 2, "credits": 120, "needs": ["mine", "brz"],
     "brief": "BRZ jumps a long way, but costs a lot to get in and out of. One of the five days is stormy."},
    {"id": "after-the-toll", "title": "After the toll", "products": ["AXQ", "BRZ"], "days": ["quiet", "trend", "quiet"], "fees": True,
     "firms": ["lantern", "magpie", "ferry", "clock"], "place": 3, "credits": 160, "needs": ["mine", "brz", "fees"],
     "brief": "Three days with AXQ, then three with BRZ, all with the same code. Everyone pays fees, so trading for a cent or two doesn't pay."},
    {"id": "two-feeds", "title": "Two feeds", "products": ["CQX"], "days": ["quiet", "storm", "quiet", "trend", "news"],
     "firms": ["lantern", "magpie", "ferry", "clock"], "place": 3, "credits": 200, "needs": ["mine", "filter"],
     "brief": "CQX never sits still, its prices can arrive late, and its exchange limits your orders. Nobody else has an easier time."},
    {"id": "twins", "title": "Twins", "products": ["DUO"], "days": ["quiet", "trend", "quiet", "storm", "news"],
     "firms": ["plane", "teacup", "lantern", "magpie"], "place": 2, "credits": 220, "needs": ["mine", "twins"],
     "brief": "Five days with DUO, the gap between two linked stocks. It wanders further and longer than a jump in one stock, so what worked before may be too impatient here."},
    {"id": "headlines", "title": "Headlines", "products": ["AXQ", "BRZ"], "days": ["news"] * 3,
     "firms": ["lantern", "magpie", "ferry", "clock"], "place": 2, "credits": 250, "needs": ["mine", "brz", "wire"],
     "brief": "Six days, and all of them have news. The other firms read the papers too."},
    {"id": "deep-water", "title": "Deep water", "products": ["BRZ"], "days": ["quiet", "storm", "trend", "news", "quiet", "storm"], "fees": True,
     "firms": ["lantern", "magpie", "ferry", "clock"], "place": 2, "credits": 300, "needs": ["mine", "brz", "limit", "fees"],
     "brief": "Everyone may hold 10 shares, so a bad idea costs three times as much. Large orders use up the shares waiting at the best price."},
    {"id": "aegis-cup", "title": "The Aegis Cup", "products": ["AXQ", "BRZ", "CQX"], "days": ["quiet", "trend", "news", "storm"], "fees": True,
     "firms": list(FIRMS), "place": 1, "credits": 500, "needs": ["mine", "brz", "filter", "limit", "fees"],
     "brief": "Three stocks, four kinds of day, twelve days in all. One strategy has to handle everything, against every firm in town. Only first place counts."},
    {"id": "somebody-knows", "title": "Somebody knows", "after": "own-idea", "products": ["AXQ"], "days": ["trend", "quiet", "news", "quiet", "trend"],
     "firms": ["teacup", "lantern", "magpie", "ferry"], "place": 2, "credits": 250, "needs": ["mine", "names"],
     "brief": "Five days with AXQ, and every trade on them has a broker's name beside it. The other firms never look at the names."},
    # Rounds for the player's quotes. Everyone stands in the same street, waiting for the same customers.
    {"id": "own-stall", "title": "A stall of your own", "job": "quotes", "after": "own-idea", "products": ["AXQ"], "days": ["quiet"] * 3 + ["trend"],
     "firms": ["plane", "teacup", "lantern"], "place": 2, "credits": 250, "needs": ["quote", "maker"],
     "brief": "Three other firms show their own prices beside yours. More customers come than when you're alone, but each one goes to whoever has the best price."},
    {"id": "busy-street", "title": "The busy street", "job": "quotes", "after": "own-stall", "products": ["AXQ", "BRZ"], "days": ["quiet", "storm", "trend", "news"],
     "firms": ["teacup", "lantern", "magpie", "ferry"], "place": 2, "credits": 400, "needs": ["quote", "maker", "brz"],
     "brief": "Four firms, two stocks and every kind of day. Magpie Partners always try to stand a cent or two closer. Night Ferry moves its prices before most people see why."},
    # And for the player's `chase`. Everyone goes for the same gaps, and only the first to arrive gets the shares.
    {"id": "first-across", "title": "First across", "job": "crosses", "after": "first-week", "products": ["AXQ"], "days": ["quiet"] * 3 + ["trend"],
     "firms": ["plane", "teacup", "lantern"], "place": 2, "credits": 200, "needs": ["chase", "scanner"],
     "brief": "Three other firms watch the same two exchanges. There are only enough shares for the first pair of orders to arrive, so a gap may be gone because somebody else took it."},
    {"id": "photo-finish", "title": "Photo finish", "job": "crosses", "after": "first-across", "products": ["AXQ", "BRZ"], "days": ["quiet", "storm", "trend", "news"],
     "firms": ["lantern", "magpie", "ferry", "clock"], "place": 2, "credits": 400, "needs": ["chase", "scanner", "brz"],
     "brief": "Two of these firms are quicker than you are, unless you've bought every upgrade there is. They can't be everywhere, though, and they aren't always right."},
    # And for client orders. Every firm gets the same order on the same day, and nobody gets in anybody's way.
    {"id": "same-order", "title": "The same order", "job": "clients", "after": "first-week", "products": ["AXQ"], "days": ["quiet"] * 4 + ["storm"],
     "firms": ["plane", "teacup", "lantern"], "place": 2, "credits": 200, "needs": ["work", "clients"],
     "brief": "A large client gives four firms the same order every day for a week, and then compares. This is how real clients find out who's good at it."},
    {"id": "preferred-firm", "title": "The preferred firm", "job": "clients", "after": "same-order", "products": ["AXQ", "BRZ"], "days": ["quiet", "storm", "news", "quiet"],
     "firms": ["lantern", "magpie", "ferry", "clock"], "place": 2, "credits": 400, "needs": ["work", "clients", "brz"],
     "brief": "The client is only keeping two firms, and there are five of you. Eight orders in two stocks, with storms and headlines in between."},
]


def compete(market: dict, firm: dict, *, limit: int, fee=None, deep: bool = False) -> int:
    """What one of the other firms makes on one day."""
    rng = Random(f"{market['seed']}/{firm['title']}")
    usual = market["usual"] * firm["blur"]
    most = max(1, round(limit * firm["lots"]))
    wrong = usual * rng.gauss(0, 1)
    account, holding = desk.Account(market, firm["delay"], fee, deep), 0
    allow = desk.wait_between_orders() if market.get("arrivals") else None
    screen = market.get("screen") or range(len(market["bids"]))
    for tick, at in enumerate(screen):
        account.arrive(tick)
        wrong = 0.93 * wrong + 0.37 * usual * rng.gauss(0, 1)
        side, _ = desk.house_rule(market["values"][at] + wrong, market["bids"][at], market["asks"][at],
                                  (holding > 0) - (holding < 0), firm["edge"])
        if side * most != holding and (allow is None or allow(tick)):
            holding = side * most
        account.aim(tick, holding, "")
        account.end(tick)
    return account.cash


def standings(yours: list[int], others: dict[str, list[int]]) -> list[dict]:
    """Everyone's total, best first. A tie goes to the player."""
    table = [{"id": name, "title": FIRMS[name]["title"], "days": days, "total": sum(days)} for name, days in others.items()]
    table.append({"id": "you", "title": "You", "days": yours, "total": sum(yours)})
    table.sort(key=lambda row: (-row["total"], row["id"] != "you"))
    return [{**row, "place": place} for place, row in enumerate(table, 1)]
