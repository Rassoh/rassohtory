"""Runs a player's answer against test cases inside a throwaway process.

Started by aegis/judge.py. Reads one JSON request on stdin and writes one JSON
reply. It compares answers with the expected values stored in the lesson files.
It contains no solutions.
"""

import contextlib
import copy
import functools
import importlib
import inspect
import itertools
import json
import math
import os
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

from aegis import clients, crosses, deals, desk, league, maker, options
from aegis._player_worker import CappedOutput, PlayerProblem, line_in, load_function
from aegis.clock import set_clock, watch, with_room
from aegis.scripted import Scripted

SHOW_LIMIT = 400


class Raised:
    """Stands for a call that raised the error a test asked for."""

    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return f"raises {self.name}"


def expecting(name, call):
    """Run `call`. If it raises the named error, or a kind of it, say so."""
    try:
        return call()
    except Exception as error:
        if name and name in {kind.__name__ for kind in type(error).__mro__}:
            return Raised(name)
        raise


def show(value) -> str:
    try:
        text = repr(value)
    except Exception as error:  # a player's own __repr__ can fail
        text = f"<{type(value).__name__}, repr failed: {error}>"
    return text if len(text) <= SHOW_LIMIT else text[: SHOW_LIMIT - 3] + "..."


def same(actual, expected, tolerance) -> bool:
    """Compare an answer with the expected one. Tuples and lists are equal."""
    if isinstance(expected, Raised) or isinstance(actual, Raised):
        return type(actual) is type(expected) and actual.name == expected.name
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(actual) is type(expected) and actual == expected
    if isinstance(expected, (list, tuple)):
        return (
            isinstance(actual, (list, tuple))
            and len(actual) == len(expected)
            and all(same(a, e, tolerance) for a, e in zip(actual, expected))
        )
    if isinstance(expected, dict):
        return (
            isinstance(actual, dict)
            and actual.keys() == expected.keys()
            and all(same(actual[key], expected[key], tolerance) for key in expected)
        )
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if tolerance is None:
            return actual == expected
        return math.isclose(actual, expected, rel_tol=tolerance, abs_tol=tolerance)
    return type(actual) is type(expected) and actual == expected


def first_difference(actual, expected, tolerance) -> str:
    """Point at the first wrong item when both answers are long lists."""
    if not isinstance(actual, (list, tuple)) or not isinstance(expected, (list, tuple)):
        return ""
    if len(actual) != len(expected):
        items = "1 item" if len(actual) == 1 else f"{len(actual)} items"
        return f"Your answer has {items}. {len(expected)} {'was' if len(expected) == 1 else 'were'} expected."
    for index, (a, e) in enumerate(zip(actual, expected)):
        if not same(a, e, tolerance):
            return f"First difference at position {index}: expected {show(e)}, got {show(a)}."
    return ""


def value_of(case, name):
    """Read a field, or its `_py` form: a short expression from our own files."""
    if name + "_py" in case:
        return eval(case[name + "_py"], {"scripted": Scripted})
    return copy.deepcopy(case.get(name))


def is_class_case(case) -> bool:
    return "calls" in case or "calls_py" in case


def is_test_file(value) -> bool:
    """Whether an input is the path of a file that a lesson made for its test."""
    return isinstance(value, str) and len(value) < 1000 and Path(value).parent == Path(tempfile.gettempdir())


def show_input(value) -> str:
    """show(), but a function appears as its name and a test's file without its folder."""
    if isinstance(value, (list, tuple)) and len(value) <= 50 and any(map(callable, value)):
        inside = ", ".join(map(show_input, value))
        return f"[{inside}]" if isinstance(value, list) else f"({inside})"
    if isinstance(value, Scripted):
        return show(value)
    if callable(value):
        return getattr(value, "__qualname__", None) or f"<{show(value)}>"
    if isinstance(value, (types.GeneratorType, types.AsyncGeneratorType)):
        return f"<{value.__qualname__}>"
    if is_test_file(value):
        return repr(f".../{Path(value).name}")
    return show(value)


def show_file(path) -> str:
    """What a test's file holds before the player's code opens it."""
    file = Path(path)
    if not file.exists():
        return f"{file.name} doesn't exist yet"
    text = file.read_text(encoding="utf-8", errors="replace")
    if not text:
        return f"{file.name} is empty"
    return f"{file.name} holds:\n" + (text if len(text) <= SHOW_LIMIT else text[:SHOW_LIMIT] + "...").rstrip("\n")


def describe_call(entry, case) -> str:
    """How the case would look typed out, for the results panel."""
    inputs = value_of(case, "init" if is_class_case(case) else "args") or []
    lines = [f"{entry}({', '.join(map(show_input, inputs))})"]
    if is_class_case(case):
        calls = value_of(case, "calls")
        # A function that the player's code built is called as (3), not as .__call__(3).
        lines += [f"{'' if method == '__call__' else '.' + method}({', '.join(map(show_input, args))})" for method, args, *_ in calls[:12]]
        if len(calls) > 12:
            lines.append(f"... {len(calls)} calls in total")
    lines += ["\n" + show_file(value) for value in inputs if is_test_file(value)]
    lines += ["\n" + value.script() for value in inputs if isinstance(value, Scripted)]
    return "\n".join(lines)


def prepare(target, case):
    """Build the inputs first, so that only the player's own calls are timed.

    Returns a function that runs the case and one that says whether the inputs
    were left alone, plus the expected answer.
    """
    error = case.get("raises")
    if is_class_case(case):
        calls = [(*call, None)[:4] for call in value_of(case, "calls")]    # a fourth item names an error
        init = value_of(case, "init") or []

        def call_class():
            thing = target(*init)
            return [expecting(fails, lambda: getattr(thing, method)(*args)) if fails
                    else getattr(thing, method)(*args) for method, args, _, fails in calls]
        if error:      # the class should refuse to be built this way
            return lambda: expecting(error, call_class), lambda: True, Raised(error)
        return call_class, lambda: True, [Raised(fails) if fails else expected for _, _, expected, fails in calls]
    args, original = value_of(case, "args"), value_of(case, "args")

    def call():
        answer = target(*args)
        if isinstance(answer, types.CoroutineType):     # the player's function is an async def
            import asyncio      # slow to load, and few problems need it
            answer = asyncio.run(answer)
        if "collect" in case and hasattr(answer, "__iter__"):
            return list(itertools.islice(answer, case["collect"]))
        return answer
    unchanged = lambda: same(args, original, None)
    if error:
        return lambda: expecting(error, call), unchanged, Raised(error)
    return call, unchanged, value_of(case, "expected")


def load_libraries(files):
    """Load NumPy and pandas first if they are used, so their start-up isn't timed."""
    for file in files:
        try:
            source = open(file, encoding="utf-8").read()
        except (OSError, TypeError, UnicodeDecodeError):
            continue
        for library in ("numpy", "pandas"):
            if library in source:
                with contextlib.suppress(ImportError):
                    importlib.import_module(library)


def main():
    request = json.load(sys.stdin)
    path, entry = request.get("path"), request.get("entry")
    player_files = {path, *(part["path"] for part in request.get("parts", {}).values())}
    reply_fd = os.dup(1)
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    results = []
    printed = CappedOutput()
    sys.stdout = sys.stderr = printed
    current = {}

    def reply(**fields):
        data = json.dumps({"results": results, "printed": printed.text(), **fields}).encode()
        while data:
            data = data[os.write(reply_fd, data):]
        os._exit(0)

    def on_timeout(frame):
        line = None
        while frame:
            if frame.f_code.co_filename in player_files:
                line = frame.f_lineno
                break
            frame = frame.f_back
        if current:
            results.append({**current, "status": "timeout", "line": line, "printed": sys.stdout.text()})
        reply(status="timeout", line=line, part=request.get("part"))

    load_libraries(player_files)
    watch(on_timeout)
    left = request["timeout"]   # seconds of the player's own running time
    set_clock(left)

    if request.get("asks") is not None or request.get("deal"):
        answer_asks(request, reply)

    if request.get("markets") is not None:
        if "deep" not in request:      # the app is still running the code from before an update
            reply(status="crashed", message="Aegis Quant has been updated. Close this window and open the app again.")
        trade_markets(request, reply)

    try:
        target = load_function(path, entry)
    except PlayerProblem as problem:
        reply(status=problem.status, message=problem.message, line=problem.line)
    except BaseException as error:
        text = "".join(traceback.format_exception_only(error)).strip()
        reply(status="runtime_error", message=text, line=line_in(path, error.__traceback__))

    set_clock(0)
    loading = printed
    for index, case in enumerate(request["cases"]):
        # Each case gets its own print() output, so it can be shown beside it.
        output = CappedOutput()
        sys.stdout = sys.stderr = output
        current = {"index": index, "name": case.get("name", f"Case {index + 1}"),
                   "call": describe_call(entry, case)}
        call, inputs_unchanged, expected = prepare(target, case)
        started = time.perf_counter()
        try:
            set_clock(left)
            actual = call()
            set_clock(0)
        except NotImplementedError as error:
            results.append({**current, "status": "pending",
                            "line": line_in(path, error.__traceback__)})
            sys.stdout = sys.stderr = loading
            reply(status="pending", line=line_in(path, error.__traceback__))
        except BaseException as error:
            set_clock(0)
            left = max(0.01, left - (time.perf_counter() - started))
            text = "".join(traceback.format_exception_only(error)).strip()
            results.append({**current, "status": "error", "message": text,
                            "line": line_in(path, error.__traceback__), "printed": output.text()})
            continue
        took = time.perf_counter() - started
        left = max(0.01, left - took)
        passed = same(actual, expected, request["tolerance"])
        problem = "" if passed else first_difference(actual, expected, request["tolerance"])
        if passed and request["inputs_unchanged"] and not inputs_unchanged():
            passed, problem = False, "The answer is right, but your code changed the input it was given."
        results.append({**current, "status": "passed" if passed else "failed", "message": problem,
                        "expected": show(expected), "actual": show(actual),
                        "ms": round(took * 1000, 1), "printed": output.text()})
    sys.stdout = sys.stderr = loading
    reply(status="ok", seconds=round(request["timeout"] - left, 2))


def answer_asks(request, reply):
    """Call one of the player's functions once for each list of arguments, and pass on the answers.

    With a side deal, the questions come from the deal, and `values` has a list for each version.
    """
    path, values = request["path"], []
    try:
        function = load_function(path, request["entry"])
        if request.get("deal"):
            rules = deals.DEALS[request["deal"]]["rules"]
            values = [deals.answer_version(rules, rules.make(number), function) for number in range(request["versions"])]
        for args in request.get("asks", ()):
            value = function(*args)
            json.dumps(value, allow_nan=False)
            values.append(value)
    except PlayerProblem as problem:
        reply(status=problem.status, message=problem.message, line=problem.line)
    except NotImplementedError as error:
        reply(status="pending", line=line_in(path, error.__traceback__))
    except BaseException as error:
        text = "".join(traceback.format_exception_only(error)).strip()
        reply(status="runtime_error", message=text, line=line_in(path, error.__traceback__))
    set_clock(0)
    reply(status="ok", values=values)


MOMENTS = {"clients": "in minute {}", "options": "at step {}"}     # what the desk calls a tick in its other jobs


def trade_markets(request, reply):
    """Run the desk one millisecond at a time, using every part the player has built.

    `parts` holds the player's files: "filter" drops prices that come twice, "line"
    turns prices into a fair value, "strategy" decides what to hold, "risk" can cut
    that down, "limiter" says whether an order may be sent and "fees" works out what a
    trade costs. No part is ever given a later price. Each market starts afresh.

    Decisions are made once, at the desk's own `delay`. The other `delays` replay the
    same orders, to show what a faster or slower desk would have got for them.
    """
    parts, limit, loaded, deep = request["parts"], request["limit"], {}, request["deep"]
    now = {"part": None, "where": "while loading", "tick": None}

    def using(part):
        request["part"] = now["part"] = part

    def ask(part, call, *args, needs, valid):
        """Call the player's code and check that the desk can use the answer."""
        using(part)
        name = getattr(call, "__name__", part)
        when = "" if now["tick"] is None else f"{MOMENTS.get(request['job'], 'at {} ms').format(now['tick'])}, "
        now["where"] = f"{when}on {name}({', '.join(map(show, args))})"
        value = call(*args)
        if not valid(value):
            raise PlayerProblem("invalid_output", f"{name} returned {show(value)}. {needs}")
        return value

    def is_number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    def is_whole(value):
        return isinstance(value, int) and not isinstance(value, bool)

    def build(part, *init):
        using(part)
        now["where"] = "while building it"
        return loaded[part](*init)

    def watch(market):
        """Read the prices as they arrive. Returns which one is on screen, and the line.

        `market["heard"]` keeps the new prices of each tick for anything else that wants them.
        """
        ticks = len(market["mids"])
        arrivals = market.get("arrivals")
        line = build("line", *parts["line"]["init"]) if "line" in loaded else None
        fresh = build("filter") if arrivals else None
        screen, levels, shown, level = [], [], None, None
        heard = market["heard"] = [[] for _ in range(ticks)]
        for tick in range(ticks):
            now["tick"] = tick
            for number in arrivals[tick] if arrivals else [tick + 1]:
                if fresh and not ask("filter", fresh.is_new, number, needs="The desk needs True or False.",
                                     valid=lambda value: isinstance(value, bool)):
                    continue
                shown = number - 1
                heard[tick].append(market["mids"][shown])
                if line:
                    level = float(ask("line", line.next, market["mids"][shown], needs="The desk needs a number.", valid=is_number))
            if shown is None:
                raise PlayerProblem("invalid_output", "is_new turned away the very first price, so the screen is empty.")
            screen.append(shown)
            levels.append(level)
        return screen, levels if line else None

    def gate(market):
        """What may hold an order back. Only the busy exchange limits orders."""
        if not market.get("arrivals"):
            return None
        if "limiter" not in loaded:
            return desk.wait_between_orders()
        limiter = build("limiter", desk.ORDERS, desk.ORDER_WINDOW)

        def allow(tick):
            now["tick"] = tick
            return ask("limiter", limiter.allow, tick, needs="The desk needs True or False.",
                       valid=lambda value: isinstance(value, bool))
        return allow

    def guard():
        if "risk" not in loaded:
            return None
        checker = build("risk", limit, request["most_loss"])

        def check(tick, wanted, profit):
            now["tick"] = tick
            return ask("risk", checker.allowed, wanted, profit,
                       needs=f"It should be a whole number from -{limit} to {limit}.", valid=is_position)
        return check

    def is_position(value):
        return is_whole(value) and -limit <= value <= limit

    # In a round with a smaller limit, a strategy made for the big one isn't wrong, only cut short.
    most = max(limit, request["asks_up_to"])

    def more_inputs(market, part="strategy", ways=None):
        """What the player's code asked for by name, beyond the four inputs it always gets.

        Returns a function that finds the values for one tick. `ways` says how to find
        each of them, if it isn't the trading desk that asks.
        """
        using(part)
        now["where"] = "while loading"
        function = loaded[part]
        extra = list(inspect.signature(function).parameters.values())[4:]
        memory = {}
        ways = {**ways, "memory": lambda tick: memory} if ways else {
            "time": lambda tick: tick,
            "limit": lambda tick: limit,
            "memory": lambda tick: memory,
            "book": lambda tick: book_at(market, market["screen"][tick]),
            "news": lambda tick: headline(market, tick),
            "trades": lambda tick: [tuple(trade) for trade in market["tape"][tick]],
            "pulled": lambda tick: pulled_at(market, market["screen"][tick]),
            "stretch": stretch_of(market),
        }
        found = {}
        for item in extra:
            if item.kind in (item.VAR_POSITIONAL, item.VAR_KEYWORD):
                continue
            need = request["inputs"].get(item.name, "missing")
            if need is None:
                found[item.name] = ways[item.name]
            elif item.default is item.empty:
                ready = ", ".join(name for name, need in request["inputs"].items() if need is None)
                raise PlayerProblem("missing_input", f"{function.__name__} asks for {item.name}, " + (
                    f"which needs {need} first." if need != "missing" else f"but the desk has nothing by that name. Besides the first four, it can ask for {ready}."),
                    function.__code__.co_firstlineno if hasattr(function, "__code__") else None)
        return lambda tick: {name: way(tick) for name, way in found.items()}

    def headline(market, tick):
        """The latest headline, for as long as the newswire shows it."""
        return next((word for at, word in reversed(market["news"]) if at <= tick < at + desk.NEWS_LASTS), None)

    def book_at(market, at):
        """A new copy each time, so a strategy can't change what the next one sees."""
        best, sizes = (market["bids"][at], market["asks"][at]), market["book"][at]
        return {name: [(price + sign * away, shares) for (away, _), shares in zip(desk.BOOK_LEVELS, waiting)]
                for name, sign, price, waiting in zip(("bids", "asks"), (-1, 1), best, sizes)}

    def pulled_at(market, at):
        (bid_size, *_), (ask_size, *_) = market["book"][at]
        value = ask("pulled", loaded["pulled"], market["bids"][at], bid_size, market["asks"][at], ask_size,
                    needs="The desk needs a number.", valid=is_number)
        return float(value)

    def stretch_of(market):
        """How unusual the price is, from the player's own class. It's only fed if it is asked for."""
        gauge, latest = None, 0.0

        def at(tick):
            nonlocal gauge, latest
            gauge = gauge or build("stretch", request["size"])
            for price in market["heard"][tick]:
                latest = float(ask("stretch", gauge.next, price, needs="The desk needs a number.", valid=is_number))
            using("strategy")
            return latest
        return at

    def fee(shares, price):
        return ask("fees", loaded["fees"], shares, price, needs="The desk needs a whole number of cents, 0 or more.",
                   valid=lambda value: is_whole(value) and value >= 0)

    def gauge(market):
        """Which side of the book is heavier at each tick, for the picture beside it."""
        if "heavier" not in loaded:
            return None
        return [ask("heavier", loaded["heavier"], market["book"][at][0][0], market["book"][at][1][0],
                    needs="The desk needs a number.", valid=is_number) for at in market["screen"]]

    def is_price(value):
        return value is None or is_whole(value) and value > 0

    def is_pair(value):
        return (isinstance(value, (tuple, list)) and len(value) == 2 and all(map(is_price, value))
                and (None in value or value[0] < value[1]))

    def players_own(part, name, market, ways=None):
        """The player's function for one of the desk's other jobs, ready to be asked at each tick.

        It's loaded again for each day, so nothing it remembers leaks into the next one.
        """
        now["tick"] = None
        using(part)
        loaded[part] = load_function(parts[part]["path"], parts[part]["entry"])
        extras = more_inputs(market, part, ways)

        def at(tick, *args, needs, valid):
            now["tick"] = tick
            more = extras(tick)
            call = functools.partial(loaded[part], **more)
            call.__name__ = name
            return ask(part, call, *args, needs=needs, valid=valid)
        return at

    def quoting(market):
        """A day of standing in the market with two prices, once for every delay.

        What the desk holds depends on how soon its prices arrive, so the player's
        code runs again each time.
        """
        _, line = watch(market)
        market["screen"] = range(len(market["mids"]))
        answer = {"line": line, "results": {}}
        for delay in request["delays"]:
            results = {"house": maker.run(market, maker.house_quotes(market), delay=delay, rivals=request["firms"])}
            if "quotes" in loaded:
                quote = players_own("quotes", "quote", market)
                results["mine"] = maker.run(market, lambda tick, position, bid, ask: quote(
                    tick, bid, ask, line and line[tick], position,
                    needs="The desk needs two whole prices, the lower one first. Use None for a side you don't want.", valid=is_pair), delay=delay, rivals=request["firms"])
            answer["results"][delay] = results
        return answer

    def working(market):
        """A client's order, split evenly, by the player's plan and by the player's own code."""
        def follow(plan):
            return lambda minute, left, price: plan[minute]

        results = {"house": clients.run(market, follow(clients.evenly(market)))}
        if "plan" in loaded:
            now["tick"] = None
            wanted = ask("plan", loaded["plan"], market["shares"], list(market["usual"]), needs=f"The desk needs {clients.MINUTES} whole numbers that add up to {market['shares']}.",
                         valid=lambda value: isinstance(value, list) and len(value) == clients.MINUTES
                         and all(is_whole(part) and part >= 0 for part in value) and sum(value) == market["shares"])
            results["plan"] = clients.run(market, follow(wanted))
        if "work" in loaded:
            def average(minute):
                sizes = market["volumes"][:minute]
                return sum(price * size for price, size in zip(market["mids"], sizes)) / sum(sizes) if sizes else market["mids"][0]
            work = players_own("work", "work", market, {
                "side": lambda minute: market["side"], "shares": lambda minute: market["shares"], "average": average,
                "news": lambda minute: next((word for at, word in reversed(market["news"]) if at <= minute < at + 2), None)})
            results["mine"] = clients.run(market, lambda minute, left, price: work(
                minute, left, minute, price, list(market["usual"]), needs=f"It should be a whole number from 0 to {left}.",
                valid=lambda value: is_whole(value) and 0 <= value <= left))
        return {"results": {request["delay"]: results}, "firms": {name: clients.rival(market, name) for name in request["firms"]}}

    def dealing(market):
        """A day of options, hedged by the house, not at all, and by the player's own code."""
        def pricer(*args):
            return float(ask("pricer", loaded["pricer"], *args, needs="An option is worth a number that isn't below 0.",
                             valid=lambda value: is_number(value) and value > -1e-6))
        now["tick"] = None
        book = options.value(market, pricer)
        results = {"house": options.run(market, book, options.house_hedge), "none": options.run(market, book, options.no_hedge)}
        if "hedge" in loaded:
            hedge = players_own("hedge", "hedge", market, {
                "volatility": lambda step: market["volatility"], "step": lambda step: step,
                "news": lambda step: next((word for at, word in reversed(market["news"]) if at <= step < at + 3), None)})
            results["mine"] = options.run(market, book, lambda step, needed, holding: hedge(
                step, needed, holding, market["mids"][step], 1 - step / options.STEPS, needs="It should be a whole number of shares, from -500 to 500.",
                valid=lambda value: is_whole(value) and -500 <= value <= 500))
        return {"offers": book["offers"], "needed": book["needed"], "results": {request["delay"]: results}}

    def crossing(market):
        """Two exchanges: the player's scanner finds the gaps, then the house or the player's own code picks some."""
        now["tick"] = None
        quotes = market["quotes"] = [tuple(row) for row in market["quotes"]]
        found = ask("scanner", loaded["scanner"], list(quotes), crosses.FEE, needs="The desk needs a list of (row, direction, edge), as in Training.",
                    valid=lambda value: isinstance(value, list) and all(
                        isinstance(item, (tuple, list)) and len(item) == 3 and is_whole(item[0]) and 0 <= item[0] < len(quotes)
                        and item[1] in crosses.VENUES and is_whole(item[2]) for item in value))
        gaps = crosses.gaps_in(found)
        chosen = {"house": crosses.choose(gaps, lambda tick, gap, age: True)}
        if "chase" in loaded:
            chase = players_own("chase", "chase", market, {
                "history": lambda tick: quotes[:tick + 1], "time": lambda tick: tick, "news": lambda tick: headline(market, tick)})
            chosen["mine"] = crosses.choose(gaps, lambda tick, gap, age: chase(
                tick, quotes[tick], gap["direction"], gap["edges"][age], age, needs="The desk needs True or False.", valid=lambda value: isinstance(value, bool)))
        return {"gaps": [{"at": gap["at"], "direction": gap["direction"], "edge": gap["edges"][0], "lasted": len(gap["edges"])} for gap in gaps],
                "results": {delay: {name: crosses.run(market, gaps, goes, delay=delay, rivals=request["firms"]) for name, goes in chosen.items()} for delay in request["delays"]}}

    other_jobs = {"quotes": quoting, "clients": working, "options": dealing, "crosses": crossing}

    answers = []
    try:
        for part, code in parts.items():
            using(part)
            loaded[part] = load_function(code["path"], code["entry"])
        for market in request["markets"]:
            if request["job"] in other_jobs:
                now["tick"] = None
                answers.append(other_jobs[request["job"]](market))
                continue
            now["tick"] = None
            screen, line = watch(market)
            market["screen"] = screen
            quotes = [(market["bids"][at], market["asks"][at]) for at in screen]
            charge = fee if "fees" in loaded else None
            chosen = {}
            if line:
                chosen["house"] = desk.house_targets(market, line, allow=gate(market), guard=guard(),
                                                     account=desk.Account(market, request["delay"], charge, deep))
            if "strategy" in loaded:
                now["tick"] = None
                using("strategy")
                # Loaded again for each market, so nothing it remembers leaks into the next one.
                loaded["strategy"] = load_function(parts["strategy"]["path"], parts["strategy"]["entry"])
                extras = more_inputs(market)

                def wanted_at(tick, holding):
                    now["tick"] = tick
                    using("strategy")
                    more = extras(tick)
                    call = functools.partial(loaded["strategy"], **more)
                    call.__name__ = "decide"
                    wanted = ask("strategy", call, *quotes[tick], line and line[tick], holding,
                                 needs=f"It should be a whole number from -{most} to {most}.",
                                 valid=lambda value: is_whole(value) and -most <= value <= most)
                    return max(-limit, min(limit, wanted)), ""
                chosen["mine"] = desk.choose(len(screen), wanted_at, gate(market), guard(),
                                             desk.Account(market, request["delay"], charge, deep))
            now["tick"] = None
            answers.append({"line": line, "screen": screen if market.get("arrivals") else None, "gauge": gauge(market), "results": {
                delay: {name: desk.execute(market, **orders, delay=delay, fee=charge, deep=deep)
                        for name, orders in chosen.items()} for delay in request["delays"]},
                "firms": {name: league.compete(market, league.FIRMS[name], limit=limit, fee=charge, deep=deep)
                          for name in request["firms"]}})
    except PlayerProblem as problem:
        reply(status=problem.status, part=now["part"], message=problem.message, where=now["where"], line=problem.line)
    except NotImplementedError as error:
        reply(status="pending", part=now["part"], line=line_in(parts[now["part"]]["path"], error.__traceback__))
    except BaseException as error:
        text = "".join(traceback.format_exception_only(error)).strip()
        reply(status="runtime_error", part=now["part"], message=text, where=now["where"],
              line=line_in(parts[now["part"]]["path"], error.__traceback__))
    set_clock(0)
    reply(status="ok", answers=answers)


if __name__ == "__main__":
    with_room(main)
