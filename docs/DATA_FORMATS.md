# Data formats

Shared by the engine, the exercise and the terminal. The engine is plain Python
with no Flask, and its result can go straight to JSON.

Units: one **step** is 1 ms of simulated time. One **tick** is 1 cent. Every
price, fee and profit is an **integer number of cents**. Playback speed is a
display matter and never reaches the engine.

## Tape

`quotes` is a list of tuples `(a_bid, a_ask, b_bid, b_ask)`. The list position is
the time step, starting at 0.

## Scenario (`aegis/scenarios.py`)

`get_scenario(name, seed=42)` returns an object with `name`, `title`, `seed`,
`fee` and `quotes`.

| Name | Tape |
| --- | --- |
| `"tutorial"` | the brief's four public rows, fee 1, seed `None` |
| `"session"` | 400 synthetic snapshots, fee 1. The same seed always gives the same tape |

`DEMO_SIGNALS` is the scripted order list for the tutorial only. The session has
no signal list: those signals can only come from the player's code.

## Signal

`(time, direction, reported_edge)`: an int, `"AB"` or `"BA"`, an int. `time` is
the step on the whole tape. `reported_edge` is display-only and is never turned
into cash. The engine raises `ValueError` for malformed or duplicate signals.

## Engine (`aegis/engine.py`)

`simulate(quotes, signals, *, delay, fee)` returns the dict below. `delay` must be
in `ALLOWED_DELAYS`, which is `(0, 1, 2, 5)`. To compare two delays, call it twice
with the same quotes, signals and fee.

| Key | Meaning |
| --- | --- |
| `delay`, `fee` | the settings used |
| `orders` | one per signal, in the order given |
| `events` | what happened, in replay order |
| `equity` | cumulative realised P&L in cents at the END of each step, one per step |
| `summary` | `signals`, `filled`, `cancelled`, `expired`, `fees`, `net_pnl`, `fill_rate` |

`fill_rate` is filled divided by signals, from 0 to 1. It is null with no signals,
which the screen shows as N/A.

### Order

| Field | Meaning |
| --- | --- |
| `id` | 0-based position in the signal list |
| `direction`, `buy_venue`, `sell_venue` | `"AB"` buys on `"A"` and sells on `"B"` |
| `signal_time`, `arrival_time` | steps. `arrival_time` can be past the end of the tape |
| `buy_limit`, `sell_limit` | the ask and bid seen when the signal was raised |
| `reported_edge` | what the signal claimed |
| `status` | `"filled"`, `"cancelled"` or `"expired"` |
| `arrival_ask`, `arrival_bid` | quotes at arrival, null if expired |
| `buy_ok`, `sell_ok` | whether each limit held at arrival, null if expired |
| `buy_price`, `sell_price` | actual fill prices, null unless filled |
| `fees`, `pnl` | cents, both 0 unless filled |
| `reason` | plain-English explanation of the outcome |

### Event

`{"time": 1, "kind": "signal", "order_id": 0, "text": "..."}`. `kind` is `signal`,
`filled`, `cancelled` or `expired`. Expiries are logged on the last step, because
that is when the session closes. Orders already in flight resolve before new
signals in the same step. A 0 ms order resolves straight after its own signal.

To replay: at cursor `t`, show `quotes[t]`, every event with `time <= t`, and
`equity[0]` to `equity[t]`.

## Simplifications to label on screen

Both legs fill or neither does. There is always enough size, and our orders never
move the market. Real exchanges are independent and can leave one leg unfilled.
The session is synthetic and says nothing about real profits.
