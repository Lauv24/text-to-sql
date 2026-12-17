"""Turn an Answer into the plain data the page draws: number, chart or table, tables used, definitions used."""

from __future__ import annotations

import re
from datetime import date, datetime

import sqlglot
from sqlglot import exp

from asksql.money import limits, money_cell, money_columns
from asksql.pipeline import Answer
from asksql.safety import TABLES
from asksql.score import number

MAX_TABLE_ROWS = 50


def tables_used(sql: str) -> list[str]:
    if not sql:
        return []
    try:
        tree = sqlglot.parse_one(sql, dialect="duckdb")
    except sqlglot.errors.SqlglotError:
        return []
    return sorted({t.name.lower() for t in tree.find_all(exp.Table)} & TABLES)


def pretty(sql: str) -> str:
    try:
        return sqlglot.parse_one(sql, dialect="duckdb").sql("duckdb", pretty=True)
    except sqlglot.errors.SqlglotError:
        return sql


def unit(column: str, money: bool) -> str:
    """Money comes from tracing the SQL. Other units are read from the name, and an unknown name gets none."""
    if money:
        return "R$"
    name = column.lower()
    if re.search(r"rate|percent|pct|share|growth|margin", name):
        return "%"
    if re.search(r"count|orders|customers|sellers|units|number|score|items|instal", name) and "value" not in name:
        return ""
    if re.search(r"day", name):
        return "days"
    return ""


def cell(v):
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d") if v.time() == datetime.min.time() else v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    n = number(v)
    return str(v) if n is None else int(n) if isinstance(v, int) else n


def view(columns: list[str], rows: list[tuple], truncated: bool, sql: str) -> dict:
    cells = [[cell(v) for v in row] for row in rows]
    numeric = [i for i in range(len(columns)) if any(number(r[i]) is not None for r in rows)
               and all(number(r[i]) is not None or r[i] is None for r in rows)]
    money = money_columns(sql, columns)
    mixed = [i for i in numeric if money[i] is None]
    units = [unit(c, money[i]) if i in numeric else "" for i, c in enumerate(columns)]
    if len(rows) == 1 and len(numeric) == 1 and len(columns) <= 2:
        others = [cells[0][i] for i in range(len(columns)) if i not in numeric]
        return {"kind": "number", "value": cells[0][numeric[0]], "unit": units[numeric[0]],
                "label": str(others[0]) if others and others[0] is not None else ""}
    if not mixed and 2 <= len(rows) <= 15 and len(columns) == 2 and 1 in numeric and all(r[1] is not None and r[1] >= 0 for r in cells):
        return {"kind": "bars", "rows": [[str(r[0]) if r[0] is not None else "none", r[1]] for r in cells], "unit": units[1],
                "columns": columns}
    for row in cells if mixed else []:
        flags = {i: money_cell(sql, columns, row, i) for i in mixed}
        for i, is_money in flags.items():  # None: the amount may be in reais, so the page says so
            row[i] = {"value": row[i], "unit": "R$" if is_money else "?" if is_money is None else ""}
    return {"kind": "table", "columns": columns, "rows": cells[:MAX_TABLE_ROWS], "units": units,
            "more": truncated or len(cells) > MAX_TABLE_ROWS, "total": None if truncated else len(cells)}


def present(answer: Answer, definitions: dict[str, dict]) -> dict:
    ran = [a for a in answer.attempts if a["sql"]]
    out = {
        "question": answer.question, "decision": answer.decision, "message": answer.message, "model": answer.model,
        "seconds": round(answer.seconds, 1), "sql": pretty(answer.sql) if answer.sql else "",
        "tables": tables_used(answer.sql) if answer.decision == "answer" else [],
        "queries": len(ran), "errors": [a["error"] for a in ran if a["error"]], "revised": answer.draft is not None,
        "definitions": [definitions[i] for i in dict.fromkeys(answer.definitions) if i in definitions], "view": None,
    }
    if answer.decision == "answer":
        out["view"] = view(answer.result.columns, answer.result.rows, answer.result.truncated, answer.sql)
        out["limits"] = limits(answer.sql)
    return out
