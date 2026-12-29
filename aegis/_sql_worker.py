"""Runs a player's SQL query against each test's tables, inside a throwaway process.

Started by aegis/judge.py, like _judge_worker.py, and replies in the same way. Every
test gets its own SQLite database in memory. It contains no solutions.
"""

import json
import math
import re
import sqlite3
import sys
import time

MOST_ROWS = 2000     # far more than any test expects
SHOW_ROWS = 12
READING = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
COMMENTS = re.compile(r"--[^\n]*|/\*.*?(\*/|\Z)|('(?:[^']|'')*'|\"(?:[^\"]|\"\")*\")", re.DOTALL)


class QueryProblem(Exception):
    pass


def without_comments(query: str) -> str:
    return COMMENTS.sub(lambda found: found[2] or " ", query)


def open_tables(tables: dict) -> sqlite3.Connection:
    """The table names and columns come from our own lesson files."""
    database = sqlite3.connect(":memory:")
    for name, table in tables.items():
        database.execute(f'CREATE TABLE "{name}" ({", ".join(table["columns"])})')
        marks = ", ".join("?" * len(table["columns"]))
        database.executemany(f'INSERT INTO "{name}" VALUES ({marks})', table["rows"])
    database.commit()
    return database


def run_query(database, query: str, seconds: float) -> tuple[list[str], list[tuple]]:
    """Column names and rows. Raises TimeoutError, or QueryProblem with the player's mistake."""
    ends = time.monotonic() + seconds
    refused = []

    def only_reading(action, *_details):
        if action in READING:
            return sqlite3.SQLITE_OK
        refused.append(action)
        return sqlite3.SQLITE_DENY

    database.set_authorizer(only_reading)
    database.set_progress_handler(lambda: time.monotonic() > ends, 1000)
    try:
        cursor = database.execute(query)
        rows = cursor.fetchmany(MOST_ROWS + 1)
    except (sqlite3.Error, sqlite3.Warning) as error:
        if time.monotonic() > ends:
            raise TimeoutError
        if refused:
            raise QueryProblem("Only one SELECT or WITH query runs here. It can't change the tables.")
        if "one statement at a time" in str(error):
            raise QueryProblem("Write one query. There's more after the first semicolon.")
        raise QueryProblem(f"{error}.")
    if cursor.description is None:
        raise QueryProblem("Write one SELECT or WITH query.")
    if len(rows) > MOST_ROWS:
        raise QueryProblem(f"Your query returns more than {MOST_ROWS} rows, so it was stopped.")
    return [column[0] for column in cursor.description], rows


def line_of(message: str, query: str) -> int | None:
    """SQLite names the word it stopped at. That gives the line, if the word appears once."""
    named = re.search(r'near "(.+)": syntax error|no such (?:column|table|function): (\S+?)\.?$', message)
    word = named and (named[1] or named[2])
    if not word:
        return None
    places = [found.start() for found in re.finditer(rf"(?<!\w){re.escape(word)}(?!\w)", query, re.IGNORECASE)]
    return query.count("\n", 0, places[0]) + 1 if len(places) == 1 else None


def same_value(mine, wanted) -> bool:
    numbers = isinstance(mine, (int, float)) and isinstance(wanted, (int, float))
    if numbers and (isinstance(mine, float) or isinstance(wanted, float)):
        return math.isclose(mine, wanted, rel_tol=1e-6, abs_tol=1e-6)
    return mine == wanted


def same_row(mine, wanted) -> bool:
    return len(mine) == len(wanted) and all(map(same_value, mine, wanted))


def leftovers(rows, others) -> list:
    """The rows that have no partner among the others. Repeated rows need one each."""
    free = list(others)
    alone = []
    for row in rows:
        partner = next((index for index, other in enumerate(free) if same_row(row, other)), None)
        if partner is None:
            alone.append(row)
        else:
            del free[partner]
    return alone


def counted(count: int, name: str) -> str:
    return f"{count} {name}{'' if count == 1 else 's'}"


def show_row(row) -> str:
    return "(" + ", ".join("NULL" if value is None else repr(value) for value in row) + ")"


def wrong_count(mine: int, wanted: int, name: str) -> str:
    return f"Your query returns {counted(mine, name)}. {counted(wanted, name)} {'was' if wanted == 1 else 'were'} expected."


def what_is_wrong(rows, wanted, ordered: bool) -> str:
    """Empty when the answer is right."""
    if wanted and rows and len(rows[0]) != len(wanted[0]):
        return wrong_count(len(rows[0]), len(wanted[0]), "column")
    missing, extra = leftovers(wanted, rows), leftovers(rows, wanted)
    if not missing and not extra:
        if not ordered or all(map(same_row, rows, wanted)):
            return ""
        return "These are the right rows, but not in the order the task asks for."
    if len(rows) != len(wanted):
        return wrong_count(len(rows), len(wanted), "row")
    return f"Your query returns {show_row(extra[0])}, which isn't in the expected rows."


def table(columns, rows) -> dict:
    """The first rows, for the page. JSON has no infinity or bytes, so those go as text."""
    def plain(value):
        return repr(value) if isinstance(value, bytes) or value in (math.inf, -math.inf) else value
    return {"columns": columns, "rows": [list(map(plain, row)) for row in rows[:SHOW_ROWS]], "count": len(rows)}


def judge(request: dict) -> dict:
    try:
        with open(request["path"], encoding="utf-8") as file:
            query = file.read()
    except (OSError, UnicodeDecodeError) as error:
        return {"status": "missing_file", "message": str(error)}
    if not without_comments(query).strip(" \n\t;"):
        return {"status": "pending", "message": "There's no query yet. Write one that starts with SELECT or WITH."}
    results = []
    left = request["timeout"]
    for index, case in enumerate(request["cases"]):
        tables = case.get("tables") or request["tables"]
        result = {"index": index, "name": case.get("name", f"Case {index + 1}"),
                  "tables": [{"name": name, **table([column.split()[0] for column in value["columns"]], value["rows"])}
                             for name, value in tables.items()]}
        database = open_tables(tables)
        started = time.monotonic()
        try:
            columns, rows = run_query(database, query, left)
        except TimeoutError:
            results.append({**result, "status": "timeout", "message": ""})
            return {"status": "timeout", "results": results}
        except QueryProblem as problem:
            message = str(problem)
            return {"status": "sql_error", "message": message, "line": line_of(message, query), "results": results}
        finally:
            took = time.monotonic() - started
            left = max(0.01, left - took)
            database.close()
        problem = what_is_wrong(rows, case["expected"], bool(case.get("ordered")))
        results.append({**result, "status": "failed" if problem else "passed", "message": problem,
                        "expected": table(request["returns"], case["expected"]), "actual": table(columns, rows),
                        "ordered": bool(case.get("ordered")), "ms": round(took * 1000, 1)})
    return {"status": "ok", "results": results, "seconds": round(request["timeout"] - left, 2)}


if __name__ == "__main__":
    print(json.dumps(judge(json.load(sys.stdin))))
