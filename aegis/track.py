"""The desk's track record: which kind of day comes next, and what the days add up to.

A real day is a market nobody has seen. It is traded once and written down for good,
so the record says something that practice on a familiar market can't.
"""

from random import Random

from . import desk

ORDINARY = 3     # how many quiet days there are for each one of every other kind
# Credits, once each, when the account first reaches this many cents.
MILESTONES = ((100, 25), (300, 50), (1_000, 100), (3_000, 200), (10_000, 400))


def kind_of_day(number: int, rng: Random) -> str:
    """Quiet at first. Each new kind arrives on its own day, then turns up now and then."""
    for name, day in desk.DAYS.items():
        if day["after"] and number == day["after"] + 1:
            return name
    others = [name for name, day in desk.DAYS.items() if day["after"] and number > day["after"]]
    return rng.choice(["quiet"] * ORDINARY + others)


def met(days: list[dict], rounds: dict) -> list[str]:
    """Kinds of day the player has been through, on a real day or in a round."""
    seen = {day["kind"] for day in days} | {day["kind"] for played in rounds.values() for day in played["last"]["days"]}
    return [name for name in desk.DAYS if name == "quiet" or name in seen]


def group(days: list[dict], name) -> list[dict]:
    """Average result for each value of `name(day)`, in the order they first came up."""
    piles: dict = {}
    for day in days:
        piles.setdefault(name(day), []).append(day["profit"])
    return [{"name": key, "days": len(profits), "average": sum(profits) / len(profits),
             "won": sum(profit > 0 for profit in profits)} for key, profits in piles.items()]


def summary(days: list[dict]) -> dict | None:
    if not days:
        return None
    profits = [day["profit"] for day in days]
    account, total = [], 0
    longest = run = 0
    for profit in profits:
        total += profit
        account.append(total)
        run = run + 1 if profit > 0 else 0
        longest = max(longest, run)
    return {"days": len(days), "account": account, "total": total, "average": total / len(days),
            "won": sum(profit > 0 for profit in profits), "best": max(profits), "worst": min(profits),
            "run": longest, "running": run, "fees": sum(day["fees"] for day in days),
            "kinds": group(days, lambda day: day["kind"]), "stocks": group(days, lambda day: day["product"]),
            "versions": group(days, setup)}


def setup(day: dict) -> str:
    """Whose code traded: "house", "7" for a version of the player's, or "quotes 7" for one from another job."""
    job, who = day.get("job", "trade"), str(day["version"] or day.get("strategy", "house"))
    return who if job == "trade" else f"{job} {who}"


def milestones(account: list[int], bonuses: dict) -> list[dict]:
    """Every milestone, and whether its credits have been paid."""
    highest = max(account, default=0)
    return [{"id": f"account-{goal}", "goal": goal, "credits": credits, "reached": highest >= goal,
             "paid": f"account-{goal}" in bonuses} for goal, credits in MILESTONES]
