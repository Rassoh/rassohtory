"""Side deals: small puzzles about money, answered by hand first and then by the player's code.

Every deal has VERSIONS numbered versions, the same ones for everybody. `make` builds one,
`asks` lists the questions it puts to the player's function, `check` says what is wrong
with an answer and `settle` says what a version's answers were worth. Where the next
question depends on the answers so far, there is a `turn` instead of `asks`.

A score compares that with a reference answer. Only the reference's results are kept
here, in content/deals.json. How it works is packed with the other worked solutions,
and opens once the player's code has done nearly as well.

    python -m aegis.deals     works the results out again, after a deal has changed
"""

import json
import statistics
import sys
from math import log2
from pathlib import Path
from random import Random

from . import content

VERSIONS = 200
SOLUTIONS = "side-deals"       # the name of the packed file


def _whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class Price:
    """Name one price to sixty farmers who each keep their lowest price secret."""

    entry, farmers = "name_price", 60
    starter = '''def name_price(past, resale):
    """Name one price for a crate of apples.

    past      last year's secret lowest prices, one for each of the 60
              farmers, in dollars and in no special order.
    resale    what you get for a crate when you sell it on, in dollars.

    Return your price, a whole number of dollars.
    """
    raise NotImplementedError
'''

    @staticmethod
    def _secrets(rng: Random, shape: dict, count: int) -> list[int]:
        def one():
            if shape["groups"] and rng.random() < shape["share"]:
                return rng.gauss(shape["cheap"], 4)
            return rng.triangular(shape["low"], shape["high"], shape["peak"])
        return [max(1, round(one())) for _ in range(count)]

    def make(self, number: int) -> dict:
        rng = Random(f"price/{number}")
        low = rng.randint(40, 90)
        high = low + rng.randint(35, 80)
        shape = {"low": low, "high": high, "peak": rng.uniform(low, high), "groups": rng.random() < 0.6,
                 "share": rng.uniform(0.2, 0.5), "cheap": low - rng.randint(0, 15)}
        resale = round(low + (high - low) * rng.uniform(0.6, 1.5))
        return {"past": self._secrets(rng, shape, self.farmers), "resale": resale,
                "hidden": self._secrets(Random(f"price/{number}/this year"), shape, 10 * self.farmers)}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["past"], deal["resale"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        return None if _whole(answer) and 0 <= answer <= 1000 else "It should be a whole number of dollars, from 0 to 1000."

    def settle(self, deal: dict, answers: list) -> float:
        """Profit on an average year with farmers like these."""
        sellers = sum(secret <= answers[0] for secret in deal["hidden"]) / 10
        return round(sellers * (deal["resale"] - answers[0]), 1)


class Changers:
    """Go round the money changers and come home with more than you took."""

    entry, start = "route", 1000
    kinds = ("dollars", "buttons", "marbles", "stamps", "acorns")
    starter = '''def route(rates, most):
    """Plan a walk round the money changers.

    rates    what each changer gives. rates["dollars"]["stamps"] is how many
             stamps you get for one dollar.
    most     how many swaps you have time for.

    Return the kinds of money you hold along the way, as a list. It starts
    and ends with "dollars", like ["dollars", "stamps", "acorns", "dollars"].
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"changers/{number}")
        worth = {kind: 1.0 if kind == "dollars" else rng.choice((0.02, 0.05, 0.1, 0.25, 0.5, 2, 4)) * rng.uniform(0.8, 1.2) for kind in self.kinds}
        rates = {give: {get: round(worth[give] / worth[get] * rng.uniform(0.93, 1.05), 4) for get in self.kinds if get != give} for give in self.kinds}
        return {"rates": rates, "most": rng.choice((3, 4, 4, 5, 5))}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["rates"], deal["most"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        if not isinstance(answer, list) or not answer or any(kind not in self.kinds for kind in answer):
            return f"It should be a list of {', '.join(self.kinds[:-1])} and {self.kinds[-1]}."
        if answer[0] != "dollars" or answer[-1] != "dollars":
            return "The walk has to start and end with dollars."
        if any(first == second for first, second in zip(answer, answer[1:])):
            return "You can't swap a kind of money for itself."
        return f"That's {len(answer) - 1} swaps, and there's time for {deal['most']}." if len(answer) - 1 > deal["most"] else None

    def settle(self, deal: dict, answers: list) -> float:
        """What a walk makes on top of the $1,000 it starts with."""
        money = self.start
        for give, get in zip(answers[0], answers[0][1:]):
            money *= deal["rates"][give][get]
        return round(money - self.start, 2)


class Cards:
    """Give two prices for the total of five hidden cards, while they are turned over."""

    entry, hidden, gap, quotes = "quote", 5, 4, 4
    starter = '''def quote(seen, hidden):
    """Give two prices for the total of the five cards.

    seen      the cards that have been turned over so far, as a list. It's
              empty the first time.
    hidden    how many of the five are still face down.

    Return a pair, (bid, ask), at most 4 apart. Decimals are fine.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"cards/{number}")
        deck = list(range(1, 11))
        rng.shuffle(deck)
        cards, guesses = deck[:self.hidden], []
        for turned in range(self.quotes):
            # She has no idea either: she deals the rest out in her head and believes it.
            guesses.append(sum(cards[:turned]) + sum(rng.sample(deck[turned:], self.hidden - turned)))
        return {"cards": cards, "guesses": guesses}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["cards"][:turned], self.hidden - turned] for turned in range(self.quotes)]

    def check(self, deal: dict, at: int, answer) -> str | None:
        if not isinstance(answer, list) or len(answer) != 2 or not all(_number(price) for price in answer) or answer[0] >= answer[1]:
            return "It should be two prices, the lower one first."
        return None if answer[1] - answer[0] <= self.gap + 1e-9 else f"Those are more than {self.gap} apart."

    def settle(self, deal: dict, answers: list) -> float:
        total, profit = sum(deal["cards"]), 0
        for (bid, ask), guess in zip(answers, deal["guesses"]):
            profit += ask - total if guess > ask else total - bid if guess < bid else 0
        return round(profit, 2)


class Offers:
    """Sell one van to buyers who come one at a time and never come back."""

    entry = "accept"
    starter = '''def accept(offer, left, low, high):
    """Say whether to sell the van to this buyer.

    offer    what this buyer will pay, in dollars.
    left     how many more buyers come after this one.
    low      the least anybody ever offers.
    high     the most anybody ever offers. Every amount in between is
             equally likely.

    Return True to sell, or False to wait for the next buyer.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"offers/{number}")
        low = 100 * rng.randint(10, 40)
        high = low + 100 * rng.randint(20, 40)
        return {"low": low, "high": high, "offers": [rng.randint(low, high) for _ in range(rng.randint(3, 12))]}

    def asks(self, deal: dict) -> list[list]:
        last = len(deal["offers"]) - 1
        return [[offer, last - at, deal["low"], deal["high"]] for at, offer in enumerate(deal["offers"][:-1])]

    def check(self, deal: dict, at: int, answer) -> str | None:
        return None if isinstance(answer, bool) else "It should be True or False."

    def settle(self, deal: dict, answers: list) -> float:
        """What the van sold for. The last buyer gets it if everybody else was turned away."""
        return next((offer for offer, sold in zip(deal["offers"], answers) if sold), deal["offers"][-1])

    def least(self, deal: dict) -> float:
        return deal["low"]


class Stakes:
    """Decide what part of your money to put on each of twelve bets."""

    entry, bets, lives, start = "stake", 12, 101, 100
    starter = '''def stake(chance, pays):
    """Say what part of your money to put on this bet.

    chance    how likely you are to win, from 0 to 1.
    pays      what you win for every dollar you put on, on top of getting
              the dollar back. If you lose the bet, that money is gone.

    Return a number from 0 for nothing to 1 for everything.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"stakes/{number}")
        bets = []
        for _ in range(self.bets):
            chance = rng.randint(3, 17) / 20
            worth = rng.uniform(0.8, 1.6)      # what a dollar on this bet comes back as, on average
            bets.append([chance, max(0.1, round(worth / chance - 1, 1))])
        return {"bets": bets, "won": [rng.random() < chance for chance, _ in bets]}

    def asks(self, deal: dict) -> list[list]:
        return [list(bet) for bet in deal["bets"]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        return None if _number(answer) and 0 <= answer <= 1 else "It should be a number from 0 to 1."

    def settle(self, deal: dict, answers: list) -> float:
        """The middle result of many lives with these stakes, as the times the money doubled."""
        rng = Random(repr(deal["bets"]))
        ends = []
        for _ in range(self.lives):
            money = self.start
            for (chance, pays), part in zip(deal["bets"], answers):
                money *= 1 + part * pays if rng.random() < chance else 1 - part
            ends.append(money)
        return round(log2(max(0.01, statistics.median(ends)) / self.start), 3)


class Loaves:
    """Bake tomorrow's bread tonight, before knowing who will come."""

    entry, weeks, days = "bake", 8, ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    starter = '''def bake(past, day, cost, price, leftover):
    """Decide tonight how many loaves to bake for tomorrow.

    past        the last eight weeks, oldest first. Each entry is a pair, a
                day and how many loaves people wanted, like ("Sat", 84).
    day         which day tomorrow is, "Mon" to "Sun".
    cost        what a loaf costs you to bake, in dollars.
    price       what a loaf sells for, in dollars.
    leftover    what the pig farmer pays for a loaf nobody bought, in dollars.

    Return how many loaves to bake, a whole number.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"loaves/{number}")
        usual = rng.randint(25, 60)
        busy = {day: rng.uniform(0.75, 1.15) for day in self.days} | {day: rng.uniform(1.3, 2.4) for day in ("Sat", "Sun")}
        spread, wet = rng.uniform(0.15, 0.4), rng.uniform(0.1, 0.45)

        def wanted(rng: Random, day: str) -> int:
            # On a wet day, few people go out for bread.
            return max(0, round(usual * busy[day] * rng.gauss(1, spread) * (0.35 if rng.random() < wet else 1)))

        price = rng.randint(30, 80) / 10
        cost = round(price * rng.choice((rng.uniform(0.08, 0.3), rng.uniform(0.6, 0.85))), 1)
        later, day = Random(f"loaves/{number}/tomorrow"), rng.choice(self.days)
        return {"past": [[day, wanted(rng, day)] for _ in range(self.weeks) for day in self.days], "day": day,
                "cost": cost, "price": price, "leftover": round(cost * rng.uniform(0, 0.6), 1),
                "hidden": [wanted(later, day) for _ in range(400)]}

    def asks(self, deal: dict) -> list[list]:
        return [[deal[name] for name in ("past", "day", "cost", "price", "leftover")]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        return None if _whole(answer) and 0 <= answer <= 1000 else "It should be a whole number of loaves, from 0 to 1000."

    def settle(self, deal: dict, answers: list) -> float:
        """Profit on an average day like tomorrow."""
        baked = answers[0]
        sold = statistics.fmean(min(baked, wanted) for wanted in deal["hidden"])
        return round(sold * deal["price"] + (baked - sold) * deal["leftover"] - baked * deal["cost"], 2)


class Battery:
    """Fill a battery when power is cheap and sell it when it's dear."""

    entry, hours = "plan", 24
    starter = '''def plan(prices, size, rate, wear):
    """Plan a day for a battery that starts empty.

    prices    the price of one unit of power in each of the 24 hours, in
              dollars. It can be below 0: then you're paid to take it.
    size      how many units the battery holds.
    rate      how many units can go in or out in one hour, at most.
    wear      what every unit you sell costs you in wear, in dollars.

    Return a list with one whole number for each hour: 2 to buy two units,
    -2 to sell two, 0 to wait. Whatever is left at the end is worth nothing.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"battery/{number}")
        usual, sun, evening = rng.randint(35, 70), rng.uniform(10, 65), rng.uniform(15, 70)
        noise, prices = rng.uniform(4, 16), []
        for hour in range(self.hours):
            price = usual + 0.5 * evening * max(0, 1 - abs(hour - 7.5) / 2.5) + evening * max(0, 1 - abs(hour - 18.5) / 3.5) - sun * max(0, 1 - abs(hour - 12.5) / 4)
            prices.append(round(price + rng.gauss(0, noise)))
        rate = rng.randint(1, 3)
        return {"prices": prices, "size": rng.randint(rate + 1, 4 * rate + 1), "rate": rate, "wear": rng.randint(1, 12)}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["prices"], deal["size"], deal["rate"], deal["wear"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        if not isinstance(answer, list) or len(answer) != self.hours or not all(_whole(units) for units in answer):
            return "It should be a list of 24 whole numbers."
        held = 0
        for hour, units in enumerate(answer):
            held += units
            if abs(units) > deal["rate"]:
                return f"In hour {hour} that's more than {deal['rate']} at once."
            if not 0 <= held <= deal["size"]:
                return f"After hour {hour} the battery would hold {held}, and it holds 0 to {deal['size']}."
        return None

    def settle(self, deal: dict, answers: list) -> float:
        return -sum(units * price + max(0, -units) * deal["wear"] for units, price in zip(answers[0], deal["prices"]))


class Bids:
    """Bid in secret for a jar of coins that nobody has counted."""

    entry, steps = "bid", 400
    starter = '''def bid(guess, spread, cuts):
    """Write down one secret bid for a jar of coins.

    guess     your own guess at what's in the jar, in dollars.
    spread    how far off a guess can be, in dollars. Everybody's guess is
              up to this much too high or too low, and every amount in
              between is equally likely.
    cuts      one number for each of the other buyers: how much they take
              off their own guess to get their bid, in dollars.

    The highest bid wins the jar and pays what it bid.
    Return your bid, in dollars. Decimals are fine.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"bids/{number}")
        spread, worth = rng.randint(10, 60), rng.randint(250, 700)
        usual = rng.uniform(0.4, 2.2)       # some crowds are careful, and some aren't
        cuts = [round(spread * usual * rng.uniform(0.7, 1.3)) for _ in range(rng.choice((1, 2, 2, 3, 4, 6)))]
        guess, *theirs = (round(worth + rng.uniform(-spread, spread)) for _ in range(len(cuts) + 1))
        return {"guess": guess, "spread": spread, "cuts": cuts, "worth": worth, "theirs": theirs}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["guess"], deal["spread"], deal["cuts"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        return None if _number(answer) and 0 <= answer <= 10000 else "It should be a number of dollars, from 0 to 10000."

    def settle(self, deal: dict, answers: list) -> float:
        """The average profit of this bid, over everything the jar could hold given your guess."""
        spread, total = deal["spread"], 0.0
        for step in range(self.steps):
            worth = deal["guess"] - spread + 2 * spread * (step + 0.5) / self.steps
            wins = 1.0
            for cut in deal["cuts"]:
                # This buyer stays below your bid if their guess is less than the bid plus their cut.
                wins *= min(1.0, max(0.0, (answers[0] + cut - worth + spread) / (2 * spread)))
            total += wins * (worth - answers[0])
        return round(total / self.steps, 3)


class Cafe:
    """Guess how many people will come to a café tomorrow."""

    entry, days, pays, takes = "tomorrow", 40, 60, 3
    starter = '''def tomorrow(past):
    """Guess how many people will come to the café tomorrow.

    past    how many came on each of the last 40 days, oldest first.

    Return your guess. Decimals are fine.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"cafe/{number}")
        usual, noise = rng.uniform(60, 160), rng.uniform(4, 16)
        wander = noise * rng.choice((0.04, 0.15, 0.35, 0.7))
        changes = rng.randrange(8, self.days - 3) if rng.random() < 0.4 else None      # an office opens nearby, or moves away
        past = []
        for day in range(self.days):
            usual += rng.gauss(0, wander) + (rng.choice((-1, 1)) * rng.uniform(25, 50) if day == changes else 0)
            past.append(max(0, round(usual + rng.gauss(0, noise))))
        later = Random(f"cafe/{number}/tomorrow")
        return {"past": past, "hidden": [max(0, round(usual + later.gauss(0, wander) + later.gauss(0, noise))) for _ in range(400)]}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["past"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        return None if _number(answer) and 0 <= answer <= 1000 else "It should be a number from 0 to 1000."

    def settle(self, deal: dict, answers: list) -> float:
        """What the owner pays for this guess, over everything tomorrow could bring."""
        return round(self.pays - self.takes * statistics.fmean(abs(came - answers[0]) for came in deal["hidden"]), 2)


class Hands:
    """Rock, paper, scissors against somebody with a habit."""

    entry, rounds, moves = "play", 30, ("rock", "paper", "scissors")
    starter = '''def play(theirs):
    """Choose your next move in rock, paper, scissors.

    theirs    every move this opponent has made so far, oldest first, like
              ["rock", "rock", "paper"]. It's empty in the first round.

    Return "rock", "paper" or "scissors".
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"hands/{number}")
        habit, often, moves = rng.choice(("likes one", "sticks", "goes round", "answers", "answers", "none")), rng.uniform(0.6, 0.85), []
        liked, turn, after = rng.choice(self.moves), rng.choice((1, 2)), {move: rng.choice(self.moves) for move in self.moves}
        for _ in range(self.rounds):
            last = moves[-1] if moves else liked
            usual = {"likes one": liked, "sticks": last, "goes round": self.moves[(self.moves.index(last) + turn) % 3], "answers": after[last]}.get(habit)
            moves.append(usual if usual and rng.random() < often else rng.choice(self.moves))
        return {"moves": moves}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["moves"][:played]] for played in range(self.rounds)]

    def check(self, deal: dict, at: int, answer) -> str | None:
        return None if answer in self.moves else "It should be \"rock\", \"paper\" or \"scissors\"."

    def settle(self, deal: dict, answers: list) -> float:
        """A dollar for every win, less a dollar for every loss."""
        ahead = [(self.moves.index(mine) - self.moves.index(theirs)) % 3 for mine, theirs in zip(answers, deal["moves"])]
        return ahead.count(1) - ahead.count(2)


class Teams:
    """Share a firm's money between five teams whose good and bad days may come together."""

    entry, count, days, year = "share", 5, 60, 252
    starter = '''def share(results):
    """Share the firm's money between five teams.

    results    five lists, one for each team. Each holds what that team made
               on each of the last 60 days, in dollars for every $1,000 it had.

    Return a list with each team's part of the money. No part is below 0,
    and together they make 1.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"teams/{number}")
        size = [rng.choice((3, 5, 8, 14, 25)) * rng.uniform(0.8, 1.25) for _ in range(self.count)]
        same = rng.sample(range(self.count), rng.choice((0, 2, 3, 3, 4)))       # these teams share an idea, whether they know it or not
        shared = [rng.uniform(0.75, 0.97) if team in same else 0.0 for team in range(self.count)]
        skill = 1.0 / self.year ** 0.5                                         # every team is equally good, which nobody can tell from 60 days
        results = [[] for _ in range(self.count)]
        for _ in range(self.days):
            idea = rng.gauss(0, 1)
            for team in range(self.count):
                own = (1 - shared[team] ** 2) ** 0.5 * rng.gauss(0, 1)
                results[team].append(round(size[team] * (skill + shared[team] * idea + own), 1))
        return {"results": results, "hidden": {"size": size, "shared": shared, "skill": skill}}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["results"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        if not isinstance(answer, list) or len(answer) != self.count or not all(_number(part) and part >= 0 for part in answer):
            return "It should be a list of five numbers, none below 0."
        return None if abs(sum(answer) - 1) < 1e-6 else f"Those parts make {round(sum(answer), 4)} together, and they have to make 1."

    def settle(self, deal: dict, answers: list) -> float:
        """The firm's score over a year: its average day, divided by how much its days differ."""
        size, shared, skill = (deal["hidden"][name] for name in ("size", "shared", "skill"))
        moves = [part * each for part, each in zip(answers[0], size)]
        together = sum(move * link for move, link in zip(moves, shared)) ** 2
        alone = sum(move ** 2 * (1 - link ** 2) for move, link in zip(moves, shared))
        return round(skill * sum(moves) / (together + alone) ** 0.5 * self.year ** 0.5, 3)

    def least(self, deal: dict) -> float:
        return 1.0      # what giving everything to one team scores, whichever it is


class Pitches:
    """Find the best place for a cart, while every day spent looking is a day of sales."""

    entry, count, days = "choose", 5, 60
    starter = '''def choose(seen, left):
    """Choose where to put the cart today.

    seen    every day so far, oldest first, as (place, dollars) pairs, such as
            [(3, 41), (0, 28)]. It's empty on the first day.
    left    how many days are left, with today.

    Return a place, from 0 to 4.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"pitches/{number}")
        middle = rng.randint(40, 90)
        usual = [max(8.0, rng.gauss(middle, 12)) for _ in range(self.count)]
        luck = rng.uniform(15, 40)
        return {"sales": [[max(0, round(rng.gauss(each, luck))) for _ in range(self.days)] for each in usual], "hidden": usual}

    def turn(self, deal: dict, answers: list) -> list | None:
        """What to ask next, given the answers so far. A place sells whatever it sells on its next day."""
        if len(answers) == self.days:
            return None
        return [[(place, deal["sales"][place][day]) for day, place in enumerate(answers)], self.days - len(answers)]

    def check(self, deal: dict, at: int, answer, before: list) -> str | None:
        return None if _whole(answer) and 0 <= answer < self.count else "It should be a place, from 0 to 4."

    def settle(self, deal: dict, answers: list) -> float:
        """What those days sell on average, so a lucky Tuesday doesn't count."""
        return round(sum(deal["hidden"][place] for place in answers), 1)

    def least(self, deal: dict) -> float:
        return self.days * statistics.fmean(deal["hidden"])       # moving somewhere at random every day


class Drops:
    """Find the highest floor a phone survives, when a broken phone costs more than a climb."""

    entry = "floor"
    starter = '''def floor(safe, broken, phone, climb):
    """Choose the floor to drop the next phone from.

    safe      the highest floor a phone has survived so far. 0 at the start.
    broken    the lowest floor that has broken one so far. At the start it's
              the top floor, which nothing survives.
    phone     what a broken phone costs, in dollars.
    climb     what every drop costs, broken or not, in dollars.

    Return a floor above safe and below broken.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"drops/{number}")
        floors, climb = rng.randint(20, 90), rng.choice((2, 5, 10))
        phone = climb * rng.choice((1, 2, 5, 15, 40, 80))
        return {"floors": floors, "phone": phone, "climb": climb, "pays": round(floors * climb * 0.55 + phone * 1.5 + 6 * climb), "breaks": rng.randint(1, floors)}

    def known(self, deal: dict, answers: list) -> tuple[int, int]:
        """The highest floor that's safe and the lowest that breaks a phone, after these drops."""
        return (max([0, *(floor for floor in answers if floor < deal["breaks"])]),
                min([deal["floors"], *(floor for floor in answers if floor >= deal["breaks"])]))

    def turn(self, deal: dict, answers: list) -> list | None:
        safe, broken = self.known(deal, answers)
        return None if broken - safe == 1 else [safe, broken, deal["phone"], deal["climb"]]

    def check(self, deal: dict, at: int, answer, before: list) -> str | None:
        safe, broken = self.known(deal, before)
        return None if _whole(answer) and safe < answer < broken else f"It should be a floor from {safe + 1} to {broken - 1}."

    def settle(self, deal: dict, answers: list) -> float:
        return deal["pays"] - deal["climb"] * len(answers) - deal["phone"] * sum(floor >= deal["breaks"] for floor in answers)


class Hall:
    """Take the bookings that pay best together, when a hall can only hold one at a time."""

    entry, opens, closes = "choose", 8, 24
    starter = '''def choose(bookings, clean):
    """Choose which bookings to take for the hall.

    bookings    everyone who asked, as (start, end, pays). The hours are whole
                numbers from 8 to 24, and pays is in dollars.
    clean       how many hours the hall needs between two bookings.

    Return the positions of the bookings you take, as a list like [0, 3, 4].
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng, bookings = Random(f"hall/{number}"), []
        for _ in range(rng.randint(9, 14)):
            length = rng.choice((1, 2, 2, 3, 3, 4, 5, 7))
            start = rng.randint(self.opens, self.closes - length)
            bookings.append([start, start + length, 10 * max(2, round((length + 1) * rng.uniform(1.5, 7)))])
        return {"bookings": sorted(bookings), "clean": rng.choice((0, 0, 1))}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["bookings"], deal["clean"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        bookings = deal["bookings"]
        if not isinstance(answer, list) or not all(_whole(each) and 0 <= each < len(bookings) for each in answer) or len(set(answer)) < len(answer):
            return f"It should be a list of different positions, from 0 to {len(bookings) - 1}."
        taken = sorted(answer, key=lambda each: bookings[each])
        clash = next(((one, two) for one, two in zip(taken, taken[1:]) if bookings[two][0] < bookings[one][1] + deal["clean"]), None)
        return clash and f"Bookings {clash[0]} and {clash[1]} are too close together."

    def settle(self, deal: dict, answers: list) -> float:
        return sum(deal["bookings"][each][2] for each in answers[0])


class Repairs:
    """Decide who gets their machine back first, when everybody loses money while they wait."""

    entry = "order"
    starter = '''def order(jobs):
    """Decide in which order to repair the machines.

    jobs    every machine in the shop, as (hours, loses): how long the repair
            takes, and what its owner loses in every hour until it's done.

    Return the positions of the jobs in the order you'd do them, such as
    [2, 0, 1].
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"repairs/{number}")
        return {"jobs": [[rng.choice((1, 1, 2, 2, 3, 4, 5, 6, 8, 10)), 5 * rng.choice((1, 1, 2, 3, 4, 6, 8, 12, 16))] for _ in range(rng.randint(6, 9))]}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["jobs"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        count = len(deal["jobs"])
        return None if isinstance(answer, list) and all(map(_whole, answer)) and sorted(answer) == list(range(count)) else f"It should hold every position from 0 to {count - 1} once."

    def settle(self, deal: dict, answers: list) -> float:
        """What everybody loses together, as a number below zero."""
        clock = lost = 0
        for each in answers[0]:
            hours, loses = deal["jobs"][each]
            clock += hours
            lost += clock * loses
        return -lost

    def least(self, deal: dict) -> float:
        return self.settle(deal, [list(range(len(deal["jobs"])))])      # first come, first served


class Rounds:
    """Share delivery rounds between drivers, who are all paid until the last one is back."""

    entry = "share"
    starter = '''def share(rounds, drivers):
    """Share the delivery rounds between the drivers.

    rounds     how many minutes each round takes.
    drivers    how many drivers there are.

    Return which driver does each round, as a list with one number from 0 to
    drivers - 1 for every round.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"rounds/{number}")
        drivers = rng.choice((2, 3, 3, 4))
        return {"rounds": [rng.choice((10, 15, 20, 25, 35, 45, 60, 80)) + rng.randint(0, 9) for _ in range(drivers * rng.choice((2, 3, 3, 4)) + rng.randint(0, 1))], "drivers": drivers}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["rounds"], deal["drivers"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        if not isinstance(answer, list) or len(answer) != len(deal["rounds"]) or not all(_whole(each) and 0 <= each < deal["drivers"] for each in answer):
            return f"It should be {len(deal['rounds'])} numbers from 0 to {deal['drivers'] - 1}."
        return None

    def settle(self, deal: dict, answers: list) -> float:
        """The wages, as a number below zero: a dollar a minute for each driver, until everyone is back."""
        busy = [0] * deal["drivers"]
        for minutes, driver in zip(deal["rounds"], answers[0]):
            busy[driver] += minutes
        return -max(busy) * deal["drivers"]

    def least(self, deal: dict) -> float:
        return self.settle(deal, [[at % deal["drivers"] for at in range(len(deal["rounds"]))]])     # taking turns


class Cables:
    """Connect towns to an exchange, when a cable can cost more than the towns on it will pay."""

    entry, towns = "dig", 9
    starter = '''def dig(rents, cables):
    """Choose which cables to dig.

    rents     what each town pays if it's connected to the exchange, in
              dollars. Town 0 is the exchange itself, and pays nothing.
    cables    every cable you could dig, as (town, town, cost).

    A town is connected if some way leads to town 0 along cables you dug.

    Return the positions of the cables to dig, as a list like [0, 2, 5].
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"cables/{number}")
        while True:
            places = [[rng.randint(4, 96), rng.randint(6, 54)] for _ in range(self.towns)]
            far = lambda one, two: ((places[one][0] - places[two][0]) ** 2 + (places[one][1] - places[two][1]) ** 2) ** 0.5
            pairs = sorted((far(one, two), one, two) for one in range(self.towns) for two in range(one + 1, self.towns))
            if pairs[0][0] > 15:
                break
        near = {(one, two) for town in range(self.towns) for _, one, two in [pair for pair in pairs if town in pair[1:]][:3]}
        cables = [[one, two, 10 * round(length * rng.uniform(0.8, 1.6))] for length, one, two in pairs if (one, two) in near]
        return {"places": places, "rents": [0] + [10 * rng.randint(4, 48) for _ in range(self.towns - 1)], "cables": cables}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["rents"], deal["cables"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        most = len(deal["cables"]) - 1
        return None if isinstance(answer, list) and all(_whole(each) and 0 <= each <= most for each in answer) and len(set(answer)) == len(answer) \
            else f"It should be a list of different positions, from 0 to {most}."

    def settle(self, deal: dict, answers: list) -> float:
        reached, dug = {0}, [deal["cables"][each] for each in answers[0]]
        for _ in dug:
            reached |= {town for one, two, _ in dug if one in reached or two in reached for town in (one, two)}
        return sum(deal["rents"][town] for town in reached) - sum(cost for *_, cost in dug)


class Bag:
    """Draw coins from a bag until you've had enough, or until the stones have."""

    entry = "again"
    starter = '''def again(coins, stones, won):
    """Decide whether to draw once more.

    coins     the coins still in the bag, in dollars.
    stones    how many stones are still in the bag, 2 or 1.
    won       how many dollars you hold.

    The first stone you draw takes half of what you hold. The second takes all
    of it, and ends the game.

    Return True to draw again, or False to stop and keep what you hold.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"bag/{number}")
        coins = sorted(rng.choice((1, 2, 5, 5, 10, 10, 20, 50)) for _ in range(rng.randint(5, 10)))
        return {"coins": coins, "draws": rng.sample([*coins, 0, 0], len(coins) + 2)}

    def held(self, deal: dict, answers: list) -> tuple[int, float]:
        """How many stones have come out, and what's held, after these answers."""
        stones, won = 0, 0
        for drawn in deal["draws"][:sum(answers)]:
            stones += drawn == 0
            won = won + drawn if drawn else won / 2 if stones == 1 else 0
        return stones, won

    def turn(self, deal: dict, answers: list) -> list | None:
        stones, won = self.held(deal, answers)
        left = sorted(coin for coin in deal["draws"][len(answers):] if coin)
        return None if stones == 2 or not left or answers and not answers[-1] else [left, 2 - stones, won]

    def check(self, deal: dict, at: int, answer, before: list) -> str | None:
        return None if isinstance(answer, bool) else "It should be True or False."

    def settle(self, deal: dict, answers: list) -> float:
        return self.held(deal, answers)[1]


class Flats:
    """Say what a flat will sell for, from thirty others that were sold."""

    entry = "worth"
    starter = '''def worth(sales, flat):
    """Say what a flat will sell for.

    sales    thirty flats that were sold, as (size, floor, walk, price): the
             size in square metres, the floor, the minutes it takes to walk to
             the station, and the price in thousands of dollars.
    flat     the one for sale now, as (size, floor, walk).

    Return its price, in thousands of dollars. Decimals are fine.
    """
    raise NotImplementedError
'''

    def make(self, number: int) -> dict:
        rng = Random(f"flats/{number}")
        start, metre, up, walk = rng.uniform(20, 160), rng.uniform(4, 9), rng.uniform(0, 14), rng.uniform(1, 9)
        flat = lambda: [rng.randint(35, 130), rng.randint(0, 12), rng.randint(2, 30)]
        value = lambda one: start + metre * one[0] + up * one[1] - walk * one[2]
        sales = [flat() for _ in range(30)]
        prices = [round(value(one) * (rng.uniform(0.35, 0.6) if rng.random() < 0.06 else 1) + rng.gauss(0, 18)) for one in sales]
        new = flat()
        return {"sales": [[*one, max(20, price)] for one, price in zip(sales, prices)], "flat": new, "hidden": value(new)}

    def asks(self, deal: dict) -> list[list]:
        return [[deal["sales"], deal["flat"]]]

    def check(self, deal: dict, at: int, answer) -> str | None:
        return None if _number(answer) and abs(answer) < 1e6 else "It should be a number, in thousands of dollars."

    def settle(self, deal: dict, answers: list) -> float:
        """$100, less a dollar for every thousand the answer is out by."""
        return round(max(-100, 100 - abs(answers[0] - deal["hidden"])), 1)


# In the order the topics come up in Training.
DEALS = {
    "pitches": {"title": "Where to park the cart", "needs": "loops-and-state", "rules": Pitches(), "credits": (40, 80), "scores": (80, 95),
                "short": "Five places, sixty days, and every day spent looking is a day of sales."},
    "hands": {"title": "Rock, paper, scissors", "needs": "dicts-and-sets", "rules": Hands(), "credits": (40, 80), "scores": (50, 95),
              "short": "A dollar a round, against people who think they have no habits."},
    "price": {"title": "Name one price", "needs": "sorting", "rules": Price(), "credits": (40, 80), "scores": (90, 98),
              "short": "Sixty farmers, sixty secrets and one price for all of them."},
    "cafe": {"title": "How many tomorrow?", "needs": "sliding-window", "rules": Cafe(), "credits": (40, 80), "scores": (85, 97),
             "short": "Forty days at a café, and one guess about the next."},
    "drops": {"title": "How far can it fall?", "needs": "binary-search", "rules": Drops(), "credits": (50, 100), "scores": (70, 97),
              "short": "Find the floor that breaks a phone, without breaking too many."},
    "bag": {"title": "One more?", "needs": "recursion", "rules": Bag(), "credits": (50, 100), "scores": (88, 95),
            "short": "A bag of coins with two stones in it. Stop whenever you like."},
    "rounds": {"title": "Everybody goes home together", "needs": "heaps", "rules": Rounds(), "credits": (50, 100), "scores": (85, 97),
               "short": "All drivers are paid until the last one is back."},
    "hall": {"title": "Rent out the hall", "needs": "intervals", "rules": Hall(), "credits": (50, 100), "scores": (90, 99),
             "short": "A dozen people want the same hall, and most of them can't have it."},
    "repairs": {"title": "Who goes first?", "needs": "greedy", "rules": Repairs(), "credits": (40, 80), "scores": (85, 99),
                "short": "A shop full of broken machines, and every owner loses money while they wait."},
    "changers": {"title": "The money changers", "needs": "backtracking", "rules": Changers(), "credits": (50, 100), "scores": (75, 100),
                 "short": "Swap money until you come home with more than you left with."},
    "cables": {"title": "Which towns to connect", "needs": "joining-groups", "rules": Cables(), "credits": (60, 120), "scores": (75, 97),
               "short": "Digging costs money, and not every town is worth the trouble."},
    "battery": {"title": "Charge low, sell high", "needs": "dynamic-programming", "rules": Battery(), "credits": (60, 120), "scores": (75, 100),
                "short": "One battery, 24 hourly prices, and sometimes you're paid to take the power."},
    "cards": {"title": "Make me a market", "needs": "probability", "rules": Cards(), "credits": (50, 100), "scores": (75, 95),
              "short": "Two prices for five hidden cards. Traders get asked this in interviews."},
    "offers": {"title": "Take it or leave it", "needs": "expected-value", "rules": Offers(), "credits": (50, 100), "scores": (92, 99),
               "short": "Buyers come one at a time, and nobody comes back."},
    "loaves": {"title": "Loaves for tomorrow", "needs": "statistics", "rules": Loaves(), "credits": (50, 100), "scores": (90, 98),
               "short": "Bake too many and they go to the pigs. Bake too few and people leave."},
    "stakes": {"title": "How much to risk", "needs": "returns", "rules": Stakes(), "credits": (60, 120), "scores": (60, 97),
               "short": "Twelve bets, and you know the odds. Going broke is still easy."},
    "flats": {"title": "What will it sell for?", "needs": "linear-algebra", "rules": Flats(), "credits": (60, 120), "scores": (70, 97),
              "short": "Thirty flats that were sold, one that wasn't, and a cousin who got a bargain."},
    "bids": {"title": "The highest bid wins", "needs": "numerical-methods", "rules": Bids(), "credits": (60, 120), "scores": (80, 98),
             "short": "A jar of coins, and nobody knows what's in it. Winning can be bad news."},
    "teams": {"title": "Share out the money", "needs": "diversification", "rules": Teams(), "credits": (60, 120), "scores": (85, 97),
              "short": "Five teams and one pile of money. Some of them are making the same bet."},
}


def question(rules, deal: dict, answers: list) -> list | None:
    """What to ask the player's function next, or None once this version is over."""
    if hasattr(rules, "turn"):
        return rules.turn(deal, answers)
    asks = rules.asks(deal)
    return asks[len(answers)] if len(answers) < len(asks) else None


def first_problem(rules, deal: dict, answers: list) -> tuple[int, str] | None:
    """The first answer that the deal can't use, and why."""
    for at, answer in enumerate(answers):
        problem = rules.check(deal, at, answer, answers[:at]) if hasattr(rules, "turn") else rules.check(deal, at, answer)
        if problem:
            return at, problem
    return None


def answer_version(rules, deal: dict, function) -> list:
    """Put one version to a function. Stops where an answer leaves no next question to ask."""
    def copied(value):      # so the function can't change the deal, or an answer it has given
        return json.loads(json.dumps(value, allow_nan=False))

    if not hasattr(rules, "turn"):
        return [copied(function(*copied(args))) for args in rules.asks(deal)]
    answers = []
    while (args := rules.turn(deal, answers)) is not None:
        answers.append(copied(function(*copied(args))))
        if rules.check(deal, len(answers) - 1, answers[-1], answers[:-1]):
            break
    return answers


def reference(root: Path = content.CONTENT) -> dict[str, list[float]]:
    """What the reference answer made on every version of every deal."""
    return json.loads((root / "deals.json").read_text(encoding="utf-8"))


def score(name: str, yours: list[float], theirs: list[float]) -> int:
    """How good a set of results is, where the reference answer's is 100."""
    rules = DEALS[name]["rules"]
    least = [rules.least(rules.make(number)) if hasattr(rules, "least") else 0 for number in range(len(yours))]
    return max(0, round(100 * (sum(yours) - sum(least)) / (sum(theirs) - sum(least))))


def play(name: str, answer) -> list[float]:
    """What a function makes on every version. For our own code only: the player's runs in the judge."""
    rules, results = DEALS[name]["rules"], []
    for number in range(VERSIONS):
        deal = rules.make(number)
        answers = answer_version(rules, deal, answer)
        assert not first_problem(rules, deal, answers), (name, number, answers)
        results.append(rules.settle(deal, answers))
    return results


def main() -> int:
    """Run the packed reference answers and write down what they made."""
    found = {}
    for name, approaches in content.load_solutions(SOLUTIONS).items():
        space: dict = {}
        exec(approaches[-1]["code"], space)       # our own file, checked in with the lessons
        found[name] = play(name, space[DEALS[name]["rules"].entry])
        print(f"{name}: {sum(found[name]):,.1f} over {VERSIONS} versions")
    (content.CONTENT / "deals.json").write_text(json.dumps(found, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
