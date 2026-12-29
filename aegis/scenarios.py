"""Market data: the four-row tutorial and a seeded synthetic session.

A quote is (a_bid, a_ask, b_bid, b_ask) in integer cents. Its list position is
the time step, and one step is 1 ms of simulated time.

This module only makes prices. It never works out which rows are worth trading:
that is the player's job.
"""

from dataclasses import dataclass
from random import Random

Quote = tuple[int, int, int, int]
Signal = tuple[int, str, int]

TUTORIAL_FEE = 1
TUTORIAL_QUOTES: list[Quote] = [
    (100, 102, 101, 103),
    (100, 101, 105, 106),
    (105, 106, 100, 101),
    (99, 100, 102, 103),
]

# Scripted orders for demo mode, copied from the brief's public example.
DEMO_SIGNALS: list[Signal] = [(1, "AB", 2), (2, "BA", 2)]

DEFAULT_SEED = 42
SESSION_FEE = 1
SESSION_STEPS = 400
OPENING_PRICE = 10_000

# How lively the synthetic session is. These are game settings, not estimates of
# any real market.
FAIR_MOVE_CHANCE = 0.20
SPREAD_CHANGE_CHANCE = 0.10
STALE_CHANCE = 0.02
DISLOCATION_CHANCE = 0.05


@dataclass(frozen=True)
class Scenario:
    name: str
    title: str
    seed: int | None
    fee: int
    quotes: list[Quote]


def get_scenario(name: str, seed: int = DEFAULT_SEED) -> Scenario:
    """Return a fresh "tutorial" or "session" scenario."""
    if name == "tutorial":
        return Scenario(name, "Tutorial tape", None, TUTORIAL_FEE, list(TUTORIAL_QUOTES))
    if name == "session":
        return Scenario(name, "AXQ session", seed, SESSION_FEE, generate_quotes(seed))
    raise ValueError(f"Unknown scenario {name!r}. Use 'tutorial' or 'session'.")


def generate_quotes(seed: int, steps: int = SESSION_STEPS) -> list[Quote]:
    """Generate a tape. The same seed and length always give the same tape."""
    rng = Random(seed)
    fair = OPENING_PRICE
    venues = [_Venue(rng), _Venue(rng)]
    tape = []
    for _ in range(steps):
        if rng.random() < FAIR_MOVE_CHANCE:
            fair += 1 if rng.random() < 0.5 else -1
        a_bid, a_ask = venues[0].next_quote(fair)
        b_bid, b_ask = venues[1].next_quote(fair)
        tape.append((a_bid, a_ask, b_bid, b_ask))
    return tape


class _Venue:
    """One exchange, quoting around the shared fair price.

    Two things can pull its quote away from fair for a while:
    - stale: the last quote stays on screen while fair keeps moving
    - dislocation: the whole quote shifts by a few cents, then snaps back
    """

    def __init__(self, rng: Random):
        self.rng = rng
        self.below = _pick(rng, 1, 2)
        self.above = _pick(rng, 1, 2)
        self.shift = 0
        self.shift_steps = 0
        self.stale_steps = 0
        self.quote: tuple[int, int] | None = None

    def next_quote(self, fair: int) -> tuple[int, int]:
        rng = self.rng
        if self.quote is not None and self.stale_steps > 0:
            self.stale_steps -= 1
            return self.quote
        if rng.random() < STALE_CHANCE:
            self.stale_steps = _pick(rng, 3, 12)

        if self.shift_steps > 0:
            self.shift_steps -= 1
        elif rng.random() < DISLOCATION_CHANCE:
            size = _pick(rng, 2, 8)
            self.shift = size if rng.random() < 0.5 else -size
            # Some vanish within a couple of steps, others hang around.
            lingers = rng.random() < 0.5
            self.shift_steps = _pick(rng, 4, 10) if lingers else _pick(rng, 0, 1)
        else:
            self.shift = 0

        if rng.random() < SPREAD_CHANGE_CHANCE:
            self.below = _pick(rng, 1, 2)
        if rng.random() < SPREAD_CHANGE_CHANCE:
            self.above = _pick(rng, 1, 2)

        middle = fair + self.shift
        self.quote = (middle - self.below, middle + self.above)
        return self.quote


def _pick(rng: Random, low: int, high: int) -> int:
    """Random integer from low to high inclusive.

    Built on random() because that is the only method Python promises to keep
    reproducible for a given seed across versions.
    """
    return low + int(rng.random() * (high - low + 1))
