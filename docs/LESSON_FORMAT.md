# Lesson format

Lessons are data. The app reads them and never needs a code change for a new unit.
All files are UTF-8 JSON. Text fields marked "md" hold Markdown (paragraphs, lists,
bold, inline code, fenced code, tables, no raw HTML).

    content/tree.json              the whole learning tree
    content/units/<unit-id>.json   one file per unit with status "ready"

## tree.json

    {"version": 1,
     "tracks": [{"id": "python", "title": "Python fundamentals", "priority": 1,
                 "role": "Junior Developer",      shown as the reward for the whole tree
                 "requires": ["track-id"]}],      draws the map and never locks anything
     "paths": [{"id": "ai-engineer", "title": "AI engineer",      may be absent
                "about": "one sentence on where it leads",
                "units": ["unit-id"]}],           in the recommended order, from any track
     "units": [{
       "id": "sliding-window",      also the unit's file name
       "track": "python",
       "title": "...",
       "summary": "one sentence",
       "requires": ["unit-id"],     units to finish first
       "status": "ready",           "ready" has a file, "planned" does not
       "start": "new",              "new", "part" or "review": a guess at what the first player knew
       "topics": ["..."],
       "practice": ["..."],         names of planned problems, for planned units
       "unlocks": "...",            what the topic is used for in trading, may be absent
       "stays_open": true,          other topics never lock it, but a Desk upgrade still can
       "resources": [resource]      same shape as in a unit
     }]}

A required unit only locks this one while the required unit is "ready" and unfinished.
A topic that has been open once stays open, even if a new required unit arrives later.
"planned" units have nothing to play yet, so they never lock anything.
"practice" runs from warm-ups to the hardest problem.
A new player starts on the first path and can switch to another at any time. The map
opens on the path's next topic. If that one is still locked, it opens on the topic that
unlocks it. Finished, known and "planned" topics are skipped.

A unit marked "review" can offer a skip or test-out. Nothing in the tree is a claim
that a player has mastered a topic.

## Unit

    {"id": "...", "title": "...", "goal": "one sentence",
     "steps": [step, step, ...],
     "variations": [code step with "of": "<step-id>"],     may be absent
     "proof": ["<step or variation id>"]}                  may be absent

Steps are in teaching order. Every step has "id" (unique within the unit), "type",
"title" and "minutes" (an estimate). Save progress against unit id + step id.

A variation is a new problem on the same idea as the one it names. It shows once that
problem is solved. Solving one without help counts as a review, and is the only thing
that clears a peek. Solving every "proof" problem without help finishes the topic.

### type "resources" (watch or read elsewhere)

    "items": [resource]
    resource = {"kind": "video" | "docs" | "article",
                "title": "...", "by": "...", "url": "https://...",
                "section": "0:00 - 4:18" or a heading, or null,
                "minutes": 12 or null, "optional": false,
                "why": "one sentence"}

Links need a connection. Everything else works offline.

### type "lesson" (read here)

    "blocks": [{"md": "..."} or {"visual": visual}]

    visual = {"kind": "array", "title": "...", "values": [..],
              "frames": [{"active": [indexes], "enter": [indexes], "leave": [indexes],
                          "pointers": {"left": 0}, "vars": {"total": 33},
                          "caption": "..."}]}

One frame is one press of Next. Every frame key except "caption" may be absent.

### type "quiz" (multiple choice)

    "questions": [{"id": "...", "prompt": md, "code": "python source" or null,
                   "options": [md, ...], "answer": 0,     index into options
                   "explain": md}]                        shown after answering

### type "code" (drills and problems)

    "difficulty": "warmup" | "easy" | "medium" | "hard",
    "stage": "guided" | "independent" | "interview" | "optimise" | "production",
                                             may be absent: a warmup is guided, the rest independent
    "optional": false,
    "prompt": md, "examples": [{"input": "...", "output": "...", "note": md or null}],
    "constraints": [md],
    "starter": "python source, ends in raise NotImplementedError",
    "entry": {"kind": "function", "name": "f"} or {"kind": "class", "name": "C"},
    "compare": "exact" | "close",
    "time_limit_s": 5,                       for all correctness tests together
    "tests": [test],
    "speed": {"title": "...", "time_limit_s": 5, "tests": [test]},   may be absent
    "desk": "average" | "weighted" | "fees" | ...,   may be absent, see the whole list below
    "hints": [md],                           up to 3, may be absent, see below
    "followups": [md],                       show only after a pass
    "related": [{"title": "...", "url": "..."}] same skill elsewhere, show only after a pass

Function test: {"name", "args": [..], "expected": .., "sample": bool}.
Class test: {"name", "init": [..], "calls": [["method", [args], expected], ..], "sample": bool}.
Large inputs use "args_py" and "expected_py" (or "init_py" and "calls_py") instead:
a Python expression that the test runner evaluates. These come from our own files only,
and the right answer is obvious by eye, for example [100.0] * 100000.

A function test may use "raises": "ValueError" in place of "expected". Errors that extend
the named one count. "collect": 5 takes at most 5 items from a returned generator. In a
class test, a call may have a fourth item naming the error it must raise, and "raises"
on the test means that building the class must fail.

- Run tests uses the tests with "sample": true. Submit uses all of them.
- JSON has no tuples, so compare tuples and lists as equal at any depth.
- "exact" uses ==, but True is not 1. "close" allows 1e-6 on numbers.
- "check_inputs_unchanged": true on a step means args must be equal before and after.
- A step passes when every test in "tests" passes.
- "speed" is a separate, optional trial. It never affects whether the step passes.
- "desk" puts the player's passing code on the trading desk. Use each value once in the
  whole tree. All but the first two suit "stage": "production". The desk calls them like this:
  - "average", "weighted": a class built with a window size. next(price) returns a number.
  - "fees": a function (shares: int, price: int) -> int. It gets the shares traded, from 1
    to 6, and the price of one share in cents, about 2500 to 10000. It returns the fee in
    whole cents, 0 or more. A trade of 1 share usually makes 5 to 10 cents, so a fee of 1
    cent for that is plenty.
  - "filter": a class built with no arguments. is_new(number: int) -> bool. Every price has
    a number, starting at 1, and is sent on two feeds. Each feed is in order but can fall
    behind the other. True means this price hasn't been seen, and the desk uses it.
  - "limiter": a class built with (most: int, window: int), here 10 orders and 100 ms.
    allow(time: int) -> bool. Times are in ms and never go down. True means the order is
    sent now and counts towards the limit. An order sent at time 0 stops counting at time
    100. After False, the desk may ask again on the next millisecond.
  - "risk": a class built with (most_shares: int, most_loss: int). allowed(wanted: int,
    profit: int) -> int is the position the desk may hold. After a loss of most_loss or more
    it answers 0 for the rest of the day.
  - "pulled": a function (bid, bid_size, ask, ask_size) -> number. A strategy reads it as
    the input `pulled`, once the player owns the order book feed.
  - "heavier": a function (bid_size, ask_size) -> number from -1 to 1, for a gauge.
  - "fall": a function (values: list) -> number from 0 to 1, the largest fall. "scorecard": a
    function (profits: list[int]) -> number. Both are shown on the Results page.
  - "stretch": a class built with (size: int). next(gap: float) -> number.
  - "plan": a function (shares: int, volumes: list[int]) -> list[int], as many whole numbers
    as there are volumes, adding up to shares. The Clients page uses it to split an order.
  - "scanner": scan_crosses(quotes, fee), the ticket in crossed-markets. It opens the Desk's
    page Two exchanges. This problem never gets hints or solutions.
  - "pricer": a function (price, strike, years, rate, volatility) -> number, what a call is
    worth in dollars. The Options page prices and hedges with it, at a rate of 0.

A stand-in for an AI model: scripted("first reply", "second reply") works inside any "_py"
field. The player's code calls it with anything and gets the replies in order, a new copy
each time. A reply that is an error, such as TimeoutError("slow"), is raised. A reply that is
a function is called with what the model was sent, so a test can judge what arrived. One call
too many raises an error that says so, which ends an endless loop. name="judge" renames it.
Failed tests list the replies under the input. It is in aegis/scripted.py.

An async problem is an ordinary function problem whose entry is an "async def". The judge
runs it with asyncio.run and compares what it returns. Give it async functions or async
generators through "args_py", never a coroutine that has already been called. Judge the
order or the result, never the time taken, and keep sleeps under 0.05 seconds a test.

### SQL problems

A "code" step where the player writes one SQLite query. These replace the Python fields:

    "language": "sql",
    "starter": "-- comments only",
    "returns": ["stock", "shares"],          column names shown over the expected rows
    "tables": {"trades": {"columns": ["id INTEGER", "stock TEXT"], "rows": [[1, "AXQ"]]}},
    "tests": [{"name", "expected": [["AXQ", 5]], "sample": bool,
               "ordered": true,              may be absent: then rows count in any order
               "tables": {..}}]              may be absent: replaces all the step's tables

- There is no "entry", "examples", "compare", "speed" or "desk". The page shows the first
  sample test's tables and its expected rows, so every problem needs one sample test.
- Only one SELECT or WITH query runs, and it can't change the tables. Each test gets a new
  database. Table and column names use a-z, 0-9 and _, and can't be SQL keywords.
- Column names aren't judged, but the number and order of columns are. Repeated rows count.
  null means NULL. Decimals may differ by 1e-6 and whole numbers must match exactly.
- Failed tests show 12 rows of each table, so keep the test tables small where you can.
- Solutions hold SQL in "code", with "speed": null. In Markdown, open a block with ```sql
  to colour it. A quiz question with SQL in "code" takes "language": "sql".

- "hints" are in order: a question about one input, one small case to trace, then what
  needs to be remembered. They never contain a solution, pseudocode, code or the name of
  a technique. Send one at a time, only when the player asks for it, never with the step.

Worked solutions are kept apart from the lessons, in `content/solutions/<unit-id>.bin`:
base64 of zlib-compressed UTF-8 JSON, so nobody reads one by accident.

    {"unit": "<unit-id>", "steps": {"<step-id>": [approach, ...]}}    simplest first
    approach: {"title": "...", "intuition": md, "steps": [md], "code": "python source",
               "time": md, "space": md, "speed": true, false or null}

"speed" says whether the approach passes the speed trial, and is null when there is none.
The game sends solutions only for a problem that has been passed.
`python -m aegis.solutions` runs every approach against its tests and prints no code.

Expected answers were worked out by hand. When a test fails,
show its name, input, expected and actual.
