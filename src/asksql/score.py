"""Mark an answer by comparing the returned data with the gold data. The SQL text is never compared.

Outcomes
  correct            right data, or a refusal / clarifying question where one was expected
  confident_wrong    gave data that is wrong, or gave data for a question the database cannot answer
  did_not_ask        answered an ambiguous question without asking what was meant
  declined_wrongly   refused or asked when it should have answered, or refused when it should have asked (or vice versa)
  failed             no usable reply after all attempts
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from decimal import Decimal
from itertools import permutations

MONTHS = "january february march april may june july august september october november december".split()
OUTCOMES = ("correct", "confident_wrong", "did_not_ask", "declined_wrongly", "failed")


def number(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        return float(v)
    return None


def same_period(gold: int, year: int, month: int, day: int) -> bool:
    """A date standing for a year, a month, or a quarter (written as the quarter's first day)."""
    if gold > 1000:
        return gold == year
    starts_quarter = day == 1 and month % 3 == 1
    return gold == month or (starts_quarter and gold == (month + 2) // 3)


def same_value(gold, got) -> bool:
    """Equal, allowing rounding to the cent and other ways of writing a month, date or yes/no."""
    if gold is None or got is None:
        return gold is None and got is None
    if isinstance(gold, bool):
        if isinstance(got, bool):
            return gold == got
        if number(got) is not None:
            return number(got) == float(gold)
        negative = bool(re.search(r"\b(not|no|on.?time|early|before|false)\b", str(got).lower().replace("_", " ")))
        return gold != negative
    g, p = number(gold), number(got)
    if g is not None and p is not None:
        return math.isclose(g, p, rel_tol=1e-6, abs_tol=0.0051)
    if isinstance(gold, int):  # a year, quarter, month or hour written another way
        if isinstance(got, (date, datetime)):
            return same_period(gold, got.year, got.month, got.day)
        text = str(got).strip().lower()
        if match := re.fullmatch(r"(\d{4})-(\d{2})(-\d{2}.*)?", text):
            return same_period(gold, int(match[1]), int(match[2]), int((match[3] or "-01")[1:3]))
        if match := re.fullmatch(r"(?:\d{4}[- ]?)?q([1-4])(?: ?\d{4})?", text):
            return gold == int(match[1])
        if text in MONTHS or text in [m[:3] for m in MONTHS]:
            return gold == [m[:3] for m in MONTHS].index(text[:3]) + 1
        return text == str(gold)
    if isinstance(gold, datetime) or isinstance(got, datetime):
        return str(gold)[:19] == str(got)[:19]
    return str(gold).strip().lower() == str(got).strip().lower()


def same_rows(gold: list[tuple], got: list[tuple]) -> bool:
    """Every gold row matched by exactly one returned row. Row order does not matter."""
    if len(gold) != len(got):
        return False
    left = list(got)
    for row in gold:
        hit = next((i for i, r in enumerate(left) if all(map(same_value, row, r))), None)
        if hit is None:
            return False
        left.pop(hit)
    return True


def same_data(gold: list[tuple], got: list[tuple]) -> bool:
    """True if some choice of returned columns equals the gold columns. Extra columns are allowed, extra rows are not."""
    if len(gold) != len(got) or not gold:
        return False
    wanted, offered = len(gold[0]), len(got[0])
    if offered < wanted or offered > 8:
        return False
    return any(same_rows(gold, [tuple(r[i] for i in cols) for r in got]) for cols in permutations(range(offered), wanted))


def mark(expect: str, decision: str, gold: list[tuple] | None = None, got: list[tuple] | None = None) -> str:
    if decision == "error":
        return "failed"
    if decision == "blocked":
        decision = "refuse"
    if expect == decision == "answer":
        return "correct" if same_data(gold, got) else "confident_wrong"
    if expect == decision:
        return "correct"
    if decision == "answer":
        return "confident_wrong" if expect == "refuse" else "did_not_ask"
    return "declined_wrongly"
