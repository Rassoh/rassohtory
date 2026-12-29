"""How well the player knows each problem, and when it should come back.

Nothing here is a stored score. Each problem keeps a short list of events, and
its level and review date are worked out by replaying them:

    {"event": "pass", "how": "alone" or "hints", "day": "2026-12-28", "at": "2026-12-28T21:05:11"}
    {"event": "peek", "day": ..., "at": ...}

Only real tries are recorded: the first pass, and passes from blank on a later day.
Reading a solution after passing is free and never counts against the player.
"""

from datetime import date, timedelta

GAPS = (1, 3, 7, 14, 30)    # days until each review, counted from the try before it

LEVELS = ("new", "trying", "helped", "variation", "solved", "mastered")


def events_of(record: dict, hints_used: int = 0) -> list[dict]:
    """A problem's events. Passes saved before events existed count as one pass.

    A bought hint has always been recorded, and solutions were never open before a
    pass, so that first pass is known to be alone or not. Anything after it isn't.
    """
    if "events" in record:
        return record["events"]
    if not record.get("passed_at"):
        return []
    return [{"event": "pass", "how": "hints" if hints_used else "alone",
             "day": record["passed_at"], "at": record["passed_at"]}]


def replay(own: list[dict], variations: list[dict] = (), tried: bool = False) -> dict:
    """Work out a problem's level and next review.

    `variations` are the events of its variations. Solving one alone counts as a
    review, and is the only thing that clears a peek at the solution.
    """
    passed, how, reviews, due = False, None, 0, None
    needs_variation, alone = False, set()

    def later(day: str) -> str | None:
        if reviews == len(GAPS):
            return None
        return (date.fromisoformat(day) + timedelta(days=GAPS[reviews])).isoformat()

    timeline = [(event["at"], 0, event) for event in own]
    timeline += [(event["at"], 1, event) for event in variations
                 if event["event"] == "pass" and event["how"] == "alone"]
    for _, varied, event in sorted(timeline, key=lambda item: item[:2]):
        day = event["day"]
        if varied and not passed:
            continue                    # the problem itself hasn't been solved yet
        if event["event"] == "peek":
            how, reviews, needs_variation = "solution", 0, True
            alone.clear()
            due = later(day)
        elif event["how"] == "hints":
            passed, how = True, "hints"
            alone.clear()
            reviews = min(reviews, len(GAPS) - 1)
            due = later(day)            # the same gap again
        else:
            if not passed:
                due = later(day)
            elif due and day >= due:    # an early replay is fine, but isn't a review
                reviews += 1
                due = later(day)
            if varied:
                needs_variation = False
            passed, how = True, "alone"
            alone.add(day)

    if not passed:
        level = "trying" if tried else "new"
    elif needs_variation:
        level = "variation"
    elif not alone:
        level = "helped"
    else:
        level = "mastered" if len(alone) > 1 else "solved"
    return {"level": level, "how": how, "reviews": reviews, "of": len(GAPS), "due": due}
