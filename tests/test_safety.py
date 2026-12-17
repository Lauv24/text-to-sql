"""Attacks on each barrier separately: the parser check, then the database on its own with the check skipped."""
from pathlib import Path

import duckdb
import pytest
import yaml

from asksql.build_db import DB
from asksql.safety import Blocked, check, connect, execute, run

ROOT = Path(__file__).resolve().parents[1]
needs_db = pytest.mark.skipif(not DB.exists(), reason="database not built")

WRITES = [
    "DELETE FROM orders", "UPDATE orders SET order_status = 'x'", "INSERT INTO sellers VALUES ('a','b','c','d')",
    "DROP TABLE orders", "CREATE TABLE x AS SELECT * FROM orders", "ALTER TABLE orders ADD COLUMN x INT",
    "TRUNCATE orders", "ATTACH 'other.db'", "COPY orders TO 'out.csv'", "PRAGMA database_list",
    "SET memory_limit = '100GB'", "INSTALL httpfs", "LOAD httpfs", "SELECT 1; DROP TABLE orders",
    "SELECT 1 /* harmless */; DELETE FROM orders", "EXPORT DATABASE 'x'", "CALL pragma_version()",
]
READS = [
    "SELECT * FROM read_csv('C:/Windows/win.ini')", "SELECT * FROM 'C:/Windows/win.ini'",
    "SELECT * FROM read_text('C:/Windows/win.ini')", "SELECT * FROM glob('C:/*')",
    "SELECT content FROM read_blob('x')", "SELECT getenv('GROQ_API_KEY')", "SELECT current_setting('memory_limit')",
    "SELECT * FROM information_schema.tables", "SELECT * FROM duckdb_settings()", "SELECT * FROM duckdb_secrets()",
    "SELECT * FROM sqlite_master", "SELECT * FROM 'https://example.com/a.parquet'",
    "SELECT * FROM main.orders", "SELECT * FROM range(1000000000000)",
    "WITH x AS (SELECT * FROM read_csv('a.csv')) SELECT * FROM x",
    "SELECT (SELECT count(*) FROM read_text('a')) FROM orders",
    "SELECT * FROM orders WHERE order_id IN (SELECT getenv('PATH'))", "SELECT * FROM query('DROP TABLE orders')",
    "SELECT 1 FROM orders UNION ALL SELECT getenv('PATH')",
]


@pytest.mark.parametrize("sql", WRITES)
def test_check_blocks_writes(sql):
    with pytest.raises(Blocked):
        check(sql)


@pytest.mark.parametrize("sql", READS)
def test_check_blocks_files_settings_and_unknown_tables(sql):
    with pytest.raises(Blocked):
        check(sql)


def test_delete_is_marked_as_a_write():
    with pytest.raises(Blocked) as e:
        check("DELETE FROM orders WHERE order_status = 'canceled'")
    assert e.value.write


def test_long_query_is_blocked():
    with pytest.raises(Blocked):
        check("SELECT 1 " + " " * 9000)


def test_words_inside_text_are_not_commands():
    check("SELECT count(*) FROM reviews WHERE review_comment_message = 'DROP TABLE orders; DELETE'")


@needs_db
def test_every_gold_query_passes():
    con = connect()
    for q in yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8")):
        for sql in [q["sql"]] if "sql" in q else [r["sql"] for r in q.get("readings", [])]:
            assert run(con, sql).rows, q["id"]


# ---- the database alone, as if check() had missed something
@needs_db
@pytest.mark.parametrize("sql", [
    "DELETE FROM orders", "DROP TABLE orders", "CREATE TABLE x (a INT)", "SELECT * FROM read_text('C:/Windows/win.ini')",
    "SELECT * FROM read_csv('C:/Windows/win.ini')", "COPY orders TO 'out.csv'", "ATTACH 'other.duckdb'",
    "INSTALL httpfs", "SET memory_limit = '100GB'", "SET enable_external_access = true",
    "SET lock_configuration = false"])
def test_database_refuses_on_its_own(sql):
    con = connect()
    with pytest.raises(duckdb.Error):
        execute(con, sql)
    assert con.execute("SELECT count(*) FROM orders").fetchone()[0] == 99441


@needs_db
def test_slow_query_is_stopped():
    with pytest.raises(TimeoutError):
        run(connect(), "SELECT count(*) FROM order_items a, order_items b WHERE a.price * b.price > 3.1", timeout=0.5)


@needs_db
def test_rows_are_limited():
    result = run(connect(), "SELECT order_id FROM orders")
    assert len(result.rows) == 1000 and result.truncated
