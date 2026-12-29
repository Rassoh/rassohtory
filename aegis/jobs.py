"""The desk's jobs: trading, making a market, client orders, options, and trading on two exchanges.

Each job has its own kind of day, its own function for the player to write and its own
page. `code` is where that function is saved, `part` and `entry` are its name in the
judge and in the player's file, and `kinds` are the ways to do the job: the desk's own,
the player's own, and sometimes one in between. `uses` are parts from Training, and
`opens` is one the job can't do without.
"""

from . import clients, crosses, desk, maker, options

JOBS = {
    "trade": {"code": "desk/strategy", "part": "strategy", "entry": "decide", "starter": desk.STRATEGY_STARTER, "upgrade": None,
              "market": desk.make_market, "kinds": ("house", "mine"), "bonus": "strategy", "timed": True},
    "quotes": {"code": "desk/quotes", "part": "quotes", "entry": "quote", "starter": maker.QUOTE_STARTER, "upgrade": "maker",
               "market": maker.make_market, "kinds": ("house", "mine"), "bonus": "quotes", "timed": True,
               "stocks": tuple(maker.STOCKS), "uses": (), "inputs": ("time", "limit", "memory", "news"),
               "facts": {"shown": maker.SHOWN, "hold": maker.HOLD, "away": {name: stock["house"] for name, stock in maker.STOCKS.items()}}},
    "clients": {"code": "desk/clients", "part": "work", "entry": "work", "starter": clients.WORK_STARTER, "upgrade": "clients",
                "market": clients.make_market, "kinds": ("house", "plan", "mine"), "bonus": "clients", "timed": False,
                "stocks": clients.STOCKS, "uses": ("plan",), "inputs": ("side", "shares", "average", "memory", "news"),
                "facts": {"minutes": clients.MINUTES, "fee": clients.COMMISSION}},
    "options": {"code": "desk/options", "part": "hedge", "entry": "hedge", "starter": options.HEDGE_STARTER, "upgrade": "options",
                "market": options.make_market, "kinds": ("house", "none", "mine"), "bonus": "options", "timed": False,
                "stocks": tuple(options.STOCKS), "uses": ("pricer",), "inputs": ("volatility", "step", "memory", "news"),
                "facts": {"margin": options.MARGIN, "lots": options.LOTS, "half": options.HALF, "steps": options.STEPS}},
    "crosses": {"code": "desk/crosses", "part": "chase", "entry": "chase", "starter": crosses.CHASE_STARTER, "upgrade": None, "opens": "scanner",
                "market": crosses.make_market, "kinds": ("house", "mine"), "bonus": "crosses", "timed": True, "extra_ms": crosses.DESK_TIME,
                "stocks": tuple(crosses.STOCKS), "uses": ("scanner",), "inputs": ("history", "time", "memory", "news"),
                "facts": {"fee": crosses.FEE, "shares": crosses.SHARES}},
}
