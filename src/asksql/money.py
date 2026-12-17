"""Money in rupees. The database holds Brazilian reais, so amounts are converted for display only.

The SQL, the tests and the stored data stay in reais. Two things need care: knowing which result columns are money
(traced through the SQL, not guessed from names), and turning rupee amounts in a question into reais before it is asked.
"""

from __future__ import annotations

import re

import sqlglot
from sqlglot import exp

MONEY = {"price", "freight_value", "payment_value"}
NOT_MONEY = (exp.Count, exp.Predicate, exp.RowNumber, exp.Rank, exp.DenseRank, exp.Corr)
LIMITS = (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.EQ, exp.NEQ)


def _aliases(tree: exp.Expression) -> dict[str, list[exp.Expression]]:
    out: dict[str, list] = {}
    for a in tree.find_all(exp.Alias):
        out.setdefault(a.alias.lower(), []).append(a.this)
    return out


def _is_money(e, names: dict, seen: frozenset = frozenset()) -> bool:
    if e is None or not isinstance(e, exp.Expression):
        return False
    if isinstance(e, exp.Column):
        name = e.name.lower()
        if name in MONEY:
            return True
        return name not in seen and any(_is_money(x, names, seen | {name}) for x in names.get(name, []))
    if isinstance(e, NOT_MONEY):
        return False
    if isinstance(e, exp.Subquery):
        e = e.this
    if isinstance(e, exp.Select):
        return len(e.expressions) == 1 and _is_money(e.expressions[0], names, seen)
    if isinstance(e, exp.Case):
        return any(_is_money(i.args.get("true"), names, seen) for i in e.args["ifs"]) or _is_money(e.args.get("default"), names, seen)
    if isinstance(e, exp.If):
        return _is_money(e.args.get("true"), names, seen) or _is_money(e.args.get("false"), names, seen)
    if isinstance(e, exp.Div):  # money divided by money is a ratio
        return _is_money(e.this, names, seen) and not _is_money(e.expression, names, seen)
    if isinstance(e, (exp.Window, exp.Filter, exp.Round, exp.Cast, exp.Ordered)):
        return _is_money(e.this, names, seen)
    if isinstance(e, (exp.ArgMax, exp.ArgMin)):
        return _is_money(e.this, names, seen)
    return any(_is_money(x, names, seen) for x in e.iter_expressions())


def _branches(tree) -> list[exp.Select]:
    """The stacked queries of a UNION, or just the query itself."""
    while isinstance(tree, exp.Subquery):
        tree = tree.this
    if isinstance(tree, exp.SetOperation):
        return _branches(tree.this) + _branches(tree.expression)
    return [tree] if isinstance(tree, exp.Select) else []


def _parts(sql: str, columns: list[str]) -> list[tuple[set[str], list[bool]]]:
    """For each stacked query: the fixed texts it labels its rows with, and which of its columns are money."""
    try:
        tree = sqlglot.parse_one(sql, dialect="duckdb")
    except sqlglot.errors.SqlglotError:
        return []
    names, out = _aliases(tree), []
    for branch in _branches(tree):
        picked = branch.expressions
        if len(picked) == len(columns) and not any(p.is_star for p in picked):
            flags = [_is_money(p.unalias(), names) for p in picked]
        else:
            flags = [_is_money(exp.column(c), names) for c in columns]
        out.append(({p.unalias().this for p in picked if p.unalias().is_string}, flags))
    return out


def money_columns(sql: str, columns: list[str]) -> list[bool | None]:
    """For each result column: True if it holds money, None if a UNION stacks money and other figures in it."""
    flags = [f for _, f in _parts(sql, columns)]
    if not flags:
        return [False] * len(columns)
    return [None if len({f[i] for f in flags}) > 1 else flags[0][i] for i in range(len(columns))]


def money_cell(sql: str, columns: list[str], row: list, i: int) -> bool | None:
    """Whether one cell of a mixed column is money, found through the row's fixed label. None if it cannot be told."""
    found = {f[i] for texts, f in _parts(sql, columns) if texts & {v for v in row if isinstance(v, str)}}
    return found.pop() if len(found) == 1 else None


def limits(sql: str) -> list[float]:
    """Fixed amounts of money the query compares with, in reais."""
    try:
        tree = sqlglot.parse_one(sql, dialect="duckdb")
    except sqlglot.errors.SqlglotError:
        return []
    names, found = _aliases(tree), []

    def add(side, value):
        while isinstance(value, (exp.Cast, exp.Paren)):
            value = value.this
        if isinstance(value, exp.Literal) and value.is_number and float(value.this) and _is_money(side, names):
            found.append(float(value.this))
    for c in tree.find_all(*LIMITS):
        add(c.this, c.expression)
        add(c.expression, c.this)
    for b in tree.find_all(exp.Between):
        add(b.this, b.args["low"])
        add(b.this, b.args["high"])
    return list(dict.fromkeys(found))


SCALE = {"k": 1e3, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "crore": 1e7, "crores": 1e7, "cr": 1e7}
_N = r"\b(\d[\d,]*(?:\.\d+)?)(?![\d,]*\d)(?:\s*(k|thousand|lakhs?|lacs?|crores?|cr)\b)?"
_BEFORE, _AFTER = r"(?:₹|\brs\b\.?|\binr\b|\brupees?\b)\s*", r"\s*(?:₹|rs\b\.?|inr\b|rupees?\b)"
_JOIN = r"(\s*(?:-|–|to|and)\s*)"
_RUPEES = re.compile(rf"{_BEFORE}{_N}(?:{_JOIN}(?:{_BEFORE})?{_N}(?!\s*(?:orders|items|days|customers|sellers|products|reviews|%)))?"
                     rf"|{_N}(?:{_JOIN}{_N})?{_AFTER}", re.I)


def rupees_to_reais(text: str, rate: float) -> str:
    """Rewrite rupee amounts as reais, so the query compares like with like. Amounts in reais are left alone."""
    def one(amount, scale):
        return f"R$ {float(amount.replace(',', '')) * SCALE.get((scale or '').lower(), 1) / rate:.2f}"

    def swap(m):
        a, s, join, b, t, *rest = m.groups()
        if a is None:
            a, s, join, b, t = rest
        # "2 to 5 lakh rupees": the scale belongs to both numbers
        s = s or (t if join and m.group(1) is None else None)
        return one(a, s) + (join + one(b, t) if b else "")
    return _RUPEES.sub(swap, text)
