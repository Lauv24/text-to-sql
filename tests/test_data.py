"""Checks on the built database and the definitions. Needs data/olist.duckdb (python -m asksql.build_db)."""
import csv
from decimal import Decimal


import pytest

from asksql.build_db import DB, RAW, TABLES
from asksql.safety import connect
from asksql.semantic import load_definitions, load_tables, measure

pytestmark = pytest.mark.skipif(not DB.exists(), reason="database not built")


@pytest.fixture(scope="module")
def con():
    with connect() as c:
        yield c


def one(con, sql):
    return con.execute(sql).fetchone()[0]


def raw_rows(name):
    with open(RAW / f"{name}.csv", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


@pytest.mark.parametrize("table", [t for t in TABLES if t != "category_names"])
def test_no_rows_lost(con, table):
    assert one(con, f"SELECT count(*) FROM {table}") == sum(1 for _ in raw_rows(TABLES[table][0]))


@pytest.mark.parametrize("table,source,column", [
    ("order_items", "olist_order_items_dataset", "price"),
    ("order_items", "olist_order_items_dataset", "freight_value"),
    ("payments", "olist_order_payments_dataset", "payment_value")])
def test_money_matches_the_csv_to_the_cent(con, table, source, column):
    assert one(con, f"SELECT sum({column}) FROM {table}") == sum(Decimal(r[column]) for r in raw_rows(source))


def test_zip_codes_keep_leading_zeros(con):
    assert one(con, "SELECT count(*) FROM customers WHERE length(customer_zip_code_prefix) <> 5") == 0


def test_geolocation_has_one_row_per_zip(con):
    assert one(con, "SELECT count(*) - count(DISTINCT zip_code_prefix) FROM geolocation") == 0


def test_every_used_category_has_an_english_name(con):
    assert one(con, """SELECT count(*) FROM products p ANTI JOIN category_names USING (product_category_name)
                       WHERE p.product_category_name IS NOT NULL""") == 0


def test_no_email_addresses_in_seller_city(con):
    assert one(con, "SELECT count(*) FROM sellers WHERE seller_city LIKE '%@%'") == 0


def test_customer_id_never_repeats(con):
    assert one(con, "SELECT max(n) FROM (SELECT count(*) n FROM orders GROUP BY customer_id)") == 1


def test_described_columns_exist(con):
    actual = {}
    for t, c in con.execute("SELECT table_name, column_name FROM duckdb_columns() WHERE NOT internal").fetchall():
        actual.setdefault(t, set()).add(c)
    described = load_tables()
    assert set(described) == set(actual)
    for table, info in described.items():
        assert set(info["columns"]) <= actual[table], table


def test_listed_values_are_complete(con):
    tables = load_tables()
    for table, column in [("orders", "order_status"), ("payments", "payment_type")]:
        text = tables[table]["columns"][column]
        listed = {x.strip(" .") for x in text.split(":")[1].split(",")}
        assert listed == {r[0] for r in con.execute(f"SELECT DISTINCT {column} FROM {table}").fetchall()}


def test_each_mistake_changes_the_number(con):
    for d in measure(con):
        assert d["right_value"] != d["wrong_value"], d["id"]


def test_definition_ids_are_unique():
    ids = [d["id"] for d in load_definitions()["definitions"]]
    assert len(ids) == len(set(ids))
