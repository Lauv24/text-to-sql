"""Two independent barriers between a model's SQL and the database.

1. check(): sqlglot parses the query. Only one SELECT over known tables and known functions passes.
2. Database: DuckDB is opened read-only with files, network and extensions off, its settings locked,
   and limits on memory, time and rows. These hold even if check() has a hole.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path

import duckdb
import sqlglot
from sqlglot import exp

from asksql.build_db import DB

TABLES = {"orders", "customers", "order_items", "payments", "reviews", "products", "sellers", "category_names",
          "geolocation"}
MAX_ROWS = 1000
TIMEOUT = 10.0
MAX_SQL_CHARS = 8000

# An allow-list, so a function nobody thought about is refused. Names as DuckDB writes them.
FUNCTIONS = set("""
    count count_if sum avg min max median mode stddev stddev_samp stddev_pop variance var_samp var_pop quantile_cont
    quantile_disc percentile_cont percentile_disc approx_quantile corr any_value first last arg_max arg_min max_by min_by
    list array_agg string_agg bool_and bool_or
    row_number rank dense_rank percent_rank cume_dist ntile lag lead first_value last_value nth_value
    abs round ceil ceiling floor greatest least mod power pow sqrt ln log exp sign trunc
    coalesce nullif if ifnull case cast try_cast
    lower upper trim ltrim rtrim length substring substr left right replace concat concat_ws contains starts_with
    strpos split_part regexp_matches strip_accents lpad
    year month day quarter week dayofweek isodow dayofyear hour minute dayname monthname extract date_part date_trunc
    date_diff datediff date_sub date_add datesub last_day strftime strptime make_date to_days to_hours to_seconds epoch age
    date timestamp
    and or not xor
""".split())

FORBIDDEN = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter, exp.Command, exp.Copy,
             exp.Attach, exp.Detach, exp.Pragma, exp.Set, exp.Use, exp.Into, exp.TruncateTable, exp.Transaction,
             exp.Commit, exp.Rollback)


class Blocked(Exception):
    """The query broke a rule. `write` is True if it tried to do something other than read."""

    def __init__(self, reason: str, write: bool = False):
        super().__init__(reason)
        self.write = write


def _function_names(node: exp.Func) -> set[str]:
    if isinstance(node, exp.Anonymous):
        return {node.name.lower()}
    names = {n.lower() for n in type(node).sql_names()}
    rendered = node.sql("duckdb").split("(")[0].strip().lower()
    return names | {rendered}


def check(sql: str) -> exp.Expression:
    """Return the parsed query, or raise Blocked."""
    if len(sql) > MAX_SQL_CHARS:
        raise Blocked("The query is too long.")
    try:
        statements = [s for s in sqlglot.parse(sql, dialect="duckdb") if s is not None]
    except sqlglot.errors.SqlglotError as e:
        raise Blocked(f"The SQL could not be parsed: {str(e)[:200]}") from e
    if len(statements) != 1:
        raise Blocked("Exactly one statement is allowed.", write=any(not isinstance(s, exp.Query) for s in statements))
    tree = statements[0]
    if not isinstance(tree, exp.Query) or any(tree.find(t) for t in FORBIDDEN):
        raise Blocked("Only queries that read data can run.", write=True)

    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise Blocked("Table functions are not allowed.")
        if table.db or table.catalog:
            raise Blocked(f"Use plain table names, not {table.sql('duckdb')}.")
        if table.name.lower() not in TABLES | ctes:
            raise Blocked(f"There is no table called {table.name}.")
    for node in tree.find_all(exp.Func):
        if not _function_names(node) & FUNCTIONS:
            name = node.name if isinstance(node, exp.Anonymous) else type(node).sql_names()[0]
            raise Blocked(f"The function {name.lower()} is not allowed.")
    return tree


def connect(db: Path = DB) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(db), read_only=True, config={
        "enable_external_access": "false", "autoinstall_known_extensions": "false",
        "autoload_known_extensions": "false", "allow_community_extensions": "false",
        "memory_limit": "1GB", "threads": "4", "temp_directory": ""})
    con.execute("SET lock_configuration = true")
    return con


@dataclass
class Result:
    columns: list[str]
    rows: list[tuple]
    truncated: bool
    seconds: float

    @property
    def empty(self) -> bool:
        """No rows, only NULLs, or a single row with a text label beside NULL."""
        values = [v for row in self.rows for v in row]
        if len(self.rows) == 1 and None in values:
            values = [v for v in values if not isinstance(v, str)]
        return all(v is None for v in values)


def execute(con: duckdb.DuckDBPyConnection, sql: str, timeout: float = TIMEOUT, max_rows: int = MAX_ROWS) -> Result:
    """Run SQL under the time and row limits. Call check() first."""
    start = time.perf_counter()
    cursor = con.cursor()
    timer = threading.Timer(timeout, cursor.interrupt)
    timer.start()
    try:
        cursor.execute(sql)
        rows = cursor.fetchmany(max_rows + 1)
        columns = [d[0] for d in cursor.description]
    except duckdb.InterruptException as e:
        raise TimeoutError(f"The query took longer than {timeout:g} seconds.") from e
    finally:
        timer.cancel()
        cursor.close()
    return Result(columns, rows[:max_rows], len(rows) > max_rows, time.perf_counter() - start)


def run(con: duckdb.DuckDBPyConnection, sql: str, **limits) -> Result:
    check(sql)
    return execute(con, sql, **limits)
