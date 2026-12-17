"""Server and display checks. The model is replaced, so these need no network."""
from datetime import datetime
from decimal import Decimal

import pytest

from asksql.build_db import DB
from asksql.llm import LLMError
from asksql.money import limits, money_columns, rupees_to_reais
from asksql.present import tables_used, unit, view

if not DB.exists():
    pytest.skip("database not built", allow_module_level=True)

from starlette.testclient import TestClient  # noqa: E402

from app import server  # noqa: E402

client = TestClient(server.app)  # not started, so the real models and database connection stay out of these tests


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(server, "limiter", server.Limiter(per_visitor=3, per_day=5))


class Fake:
    model = "fake"

    def __init__(self, error=None):
        self.error, self.asked = error, []

    def ask(self, question):
        from asksql.pipeline import Answer
        from asksql.safety import connect, run
        self.asked.append(question)
        if self.error:
            raise self.error
        sql = "SELECT count(*) AS orders FROM orders"
        con = connect()
        result = run(con, sql)
        con.close()
        return Answer(question, "B", "answer", sql, "Counts orders.", ["orders_placed", "made_up"], result,
                      [{"sql": sql, "error": None}], model="fake")


def test_server_starts_with_the_tested_setup():
    with TestClient(server.app):
        assert [(a.model, a.setup, a.review) for a in server.askers] == [(m, "B", True) for m, _ in server.MODELS]


def test_pages_and_data():
    for path in ("/", "/web/app.js", "/web/style.css", "/api/samples", "/api/results", "/api/definitions", "/api/currency"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert "default-src 'self'" in r.headers["content-security-policy"]
    assert client.get("/web/../server.py").status_code == 404


def test_answer(monkeypatch):
    monkeypatch.setattr(server, "askers", [Fake()])
    out = client.post("/api/ask", json={"question": "How many orders?"}).json()
    assert out["view"] == {"kind": "number", "value": 99441, "unit": "", "label": ""}
    assert out["tables"] == ["orders"] and [d["id"] for d in out["definitions"]] == ["orders_placed"]


def test_reply_to_a_clarifying_question(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(server, "askers", [fake])
    out = client.post("/api/ask", json={"question": "Who is best?", "asked": "By what?", "reply": "orders"}).json()
    assert out["question"] == "Who is best?" and out["reply"] == "orders"
    assert "By what?" in fake.asked[0] and "orders" in fake.asked[0]


def test_second_model_takes_over_and_errors_stay_private(monkeypatch):
    broken = Fake(LLMError("secret detail"))
    monkeypatch.setattr(server, "askers", [broken, Fake()])
    assert client.post("/api/ask", json={"question": "x"}).status_code == 200
    monkeypatch.setattr(server, "askers", [broken])
    r = client.post("/api/ask", json={"question": "x"})
    assert r.status_code == 503 and "secret" not in r.text
    monkeypatch.setattr(server, "askers", [Fake(RuntimeError("secret detail"))])
    r = client.post("/api/ask", json={"question": "x"})
    assert r.status_code == 500 and "secret" not in r.text


@pytest.mark.parametrize("body", [{}, {"question": ""}, {"question": "x" * 301}, {"question": "x", "reply": "y" * 201}, [1]])
def test_bad_requests(body):
    assert client.post("/api/ask", json=body).status_code == 400


def test_limit(monkeypatch):
    monkeypatch.setattr(server, "askers", [Fake()])
    codes = [client.post("/api/ask", json={"question": "x"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_daily_limit_is_shared():
    limiter = server.Limiter(per_visitor=3, per_day=2)
    assert limiter.allow("a") is None and limiter.allow("b") is None and "today" in limiter.allow("c")


def test_views():
    assert view(["label", "revenue"], [("2017", Decimal("10.50"))], False, "SELECT '2017' AS label, sum(price) AS revenue FROM order_items")["unit"] == "R$"
    assert view(["m", "n"], [(1, 5), (2, 6)], False, "")["kind"] == "bars"
    assert view(["m", "change"], [(1, 5), (2, -6)], False, "")["kind"] == "table"
    assert view(["m", "change"], [(1, None), (2, 6)], False, "")["kind"] == "table"
    long = view(["id", "n"], [(str(i), i) for i in range(60)], False, "")
    assert len(long["rows"]) == 50 and long["more"] and long["total"] == 60
    assert view(["t"], [(datetime(2018, 1, 1),)], False, "")["rows"] == [["2018-01-01"]]


def test_units_and_tables():
    assert [unit(c, False) for c in ("late_rate", "payments", "orders", "avg_days", "thing")] == ["%", "", "", "days", ""]
    assert tables_used("WITH x AS (SELECT * FROM orders) SELECT * FROM x JOIN reviews USING (order_id)") == ["orders", "reviews"]


@pytest.mark.parametrize("sql, expected", [
    ("SELECT sum(price) AS total FROM order_items", [True]),
    ("SELECT count(*) AS payments, avg(payment_value) AS thing FROM payments", [False, True]),
    ("SELECT sum(price) / count(DISTINCT order_id) AS x FROM order_items", [True]),
    ("SELECT 100.0 * sum(freight_value) / sum(price) AS x FROM order_items", [False]),
    ("WITH m AS (SELECT seller_id, sum(price) AS s FROM order_items GROUP BY 1) SELECT seller_id, s, rank() OVER (ORDER BY s DESC) AS r FROM m", [False, True, False]),
    ("WITH m AS (SELECT sum(price) AS s FROM order_items) SELECT * FROM m", [True]),
    ("SELECT count(*) FILTER (WHERE price > 5) AS n FROM order_items", [False]),
    ("SELECT sum(CASE WHEN price > 5 THEN 1 ELSE 0 END) AS n FROM order_items", [False]),
    ("SELECT sum(CASE WHEN order_item_id = 1 THEN price ELSE 0 END) AS n FROM order_items", [True]),
    ("SELECT round(median(price), 2) AS m, (SELECT max(price) FROM order_items) AS top FROM order_items", [True, True]),
])
def test_money_is_traced_through_the_sql(sql, expected):
    assert money_columns(sql, ["s"] if sql.endswith("* FROM m") else [f"c{i}" for i in range(len(expected))]) == expected


def test_limits():
    assert limits("SELECT count(*) FROM order_items WHERE price > 250.5 AND order_item_id > 1") == [250.5]
    assert limits("WITH t AS (SELECT sum(payment_value) AS p FROM payments GROUP BY order_id) SELECT count(*) FROM t WHERE p BETWEEN 10 AND 20") == [10, 20]


@pytest.mark.parametrize("text, expected", [
    ("orders above ₹5,000?", "orders above R$ 250.00?"), ("above Rs. 5000", "above R$ 250.00"),
    ("over 5000 rupees", "over R$ 250.00"), ("more than 2 lakh rupees", "more than R$ 10000.00"),
    ("between ₹500 and 1000", "between R$ 25.00 and R$ 50.00"), ("between 500 and 1000 rupees", "between R$ 25.00 and R$ 50.00"),
    ("items below R$20", "items below R$20"), ("the first 5000 orders in 2018", "the first 5000 orders in 2018"),
    ("above ₹500 and 5 items", "above R$ 25.00 and 5 items"), ("sellers with 10 orders 5 times", "sellers with 10 orders 5 times"),
    ("orders above ₹500 in 2018", "orders above R$ 25.00 in 2018"),
])
def test_rupees_in_a_question(text, expected):
    assert rupees_to_reais(text, 20) == expected


def test_question_reaches_the_model_in_reais(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(server, "askers", [fake])
    monkeypatch.setitem(server.CURRENCY, "rate", 20)
    out = client.post("/api/ask", json={"question": "Orders above ₹500?"}).json()
    assert fake.asked == ["Orders above R$ 25.00?"] and out["question"] == "Orders above ₹500?"


def test_stacked_figures_are_converted_row_by_row():
    sql = "SELECT 'units' AS metric, count(*) AS value FROM order_items UNION ALL SELECT 'revenue', sum(price) FROM order_items"
    v = view(["metric", "value"], [("units", 5), ("revenue", 9.5)], False, sql)
    assert v["kind"] == "table"
    assert v["rows"] == [["units", {"value": 5, "unit": ""}], ["revenue", {"value": 9.5, "unit": "R$"}]]
    assert view(["metric", "value"], [("other", 5), ("thing", 9)], False, sql)["rows"][0][1]["unit"] == "?"
