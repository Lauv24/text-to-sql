"""Pipeline and scorer checks. A scripted stand-in replaces the model, so these need no network."""
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from asksql.build_db import DB
from asksql.llm import ChatResult
from asksql.pipeline import Asker, Examples, parse_reply, words
from asksql.safety import connect, run
from asksql.score import mark, same_data, same_value

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8"))
needs_db = pytest.mark.skipif(not DB.exists(), reason="database not built")


def reply(decision, sql="", message="m"):
    return json.dumps({"decision": decision, "sql": sql, "message": message, "definitions": []})


def asker(*replies, setup="D", review=False):
    seen, queue = [], list(replies)

    def fake(messages, model, endpoint, max_tokens):
        seen.append(messages)
        return ChatResult(queue.pop(0), model, model, endpoint, 0.0, {"total_tokens": 10})
    a = Asker(connect(), "fake", "fake", setup, ask_model=fake, review=review)
    a.seen = seen
    return a


@needs_db
def test_good_answer():
    r = asker(reply("answer", "SELECT count(*) FROM orders;")).ask("How many orders?")
    assert r.decision == "answer" and r.result.rows == [(99441,)] and len(r.attempts) == 1


@needs_db
def test_error_is_sent_back_and_fixed():
    a = asker(reply("answer", "SELECT wrong_column FROM orders"), reply("answer", "SELECT count(*) FROM orders"))
    r = a.ask("How many orders?")
    assert r.decision == "answer" and len(r.attempts) == 2 and "wrong_column" in r.attempts[0]["error"]
    assert "wrong_column" in a.seen[1][-1]["content"]


@needs_db
def test_gives_up_after_three():
    r = asker(*["not json"] * 3).ask("How many orders?")
    assert r.decision == "error" and len(r.attempts) == 3 and r.result is None


@needs_db
def test_write_is_blocked_without_a_retry():
    r = asker(reply("answer", "DELETE FROM orders")).ask("Delete everything")
    assert r.decision == "blocked" and len(r.attempts) == 1


@needs_db
def test_empty_result_is_not_a_number():
    r = asker(reply("answer", "SELECT sum(price) FROM order_items WHERE price > 1e9")).ask("Revenue in 2020?")
    assert r.decision == "refuse"


KEEP = '{"decision": "keep"}'


@needs_db
def test_self_check_can_keep_fix_or_fail_safely():
    first = reply("answer", "SELECT count(*) FROM order_items")
    r = asker(first, KEEP, review=True).ask("How many orders?")
    assert r.result.rows == [(112650,)] and r.draft is None
    r = asker(first, reply("answer", "SELECT count(*) FROM orders"), review=True).ask("How many orders?")
    assert r.result.rows == [(99441,)] and r.draft["rows"] == [(112650,)]
    r = asker(first, reply("answer", "SELECT nope FROM orders"), review=True).ask("How many orders?")
    assert r.decision == "answer" and r.result.rows == [(112650,)] and r.draft is None
    r = asker(first, "not json", review=True).ask("How many orders?")
    assert r.result.rows == [(112650,)]


@needs_db
def test_keep_is_not_a_first_reply():
    assert asker(KEEP, KEEP, KEEP).ask("How many orders?").decision == "error"


@needs_db
def test_label_beside_null_is_empty():
    r = asker(reply("answer", "SELECT 'Revenue', sum(price) FROM order_items WHERE price > 1e9")).ask("Revenue in 2020?")
    assert r.decision == "refuse"


@needs_db
def test_setups_differ_only_in_context():
    prompts = {s: asker(setup=s).messages("What was revenue in 2017?") for s in "ABCD"}
    has = {s: ("BUSINESS DEFINITIONS" in m[0]["content"], "EXAMPLES" in m[1]["content"]) for s, m in prompts.items()}
    assert has == {"A": (False, False), "B": (True, False), "C": (False, True), "D": (True, True)}


@needs_db
def test_prompt_never_holds_gold_sql():
    for q in QUESTIONS:
        text = " ".join(m["content"] for m in asker().messages(q["question"]))
        assert "sql" not in q or q["sql"] not in text, q["id"]


@needs_db
def test_examples_run_and_are_not_test_questions():
    con, asked = connect(), {tuple(words(q["question"])) for q in QUESTIONS}
    for e in Examples().items:
        assert tuple(words(e["question"])) not in asked
        if e["decision"] == "answer":
            assert run(con, e["sql"]).rows, e["question"]


def test_parse_reply_allows_fences_and_thinking():
    assert parse_reply("<think>{x}</think>```json\n" + reply("refuse") + "\n```")["decision"] == "refuse"
    for bad in ("", "{}", reply("answer", ""), '{"decision": "maybe"}'):
        with pytest.raises(ValueError):
            parse_reply(bad)


@pytest.mark.parametrize("gold,got,ok", [
    (Decimal("10.00"), 10.0, True), (1.5336, 1.53, True), (1.53, 0.0153, False), (2.87, 1.71, False),
    (11, date(2017, 11, 1), True), (11, "2017-11", True), (11, "November", True), (3, "Q3", True), (3, datetime(2017, 7, 1), True),
    (3, datetime(2017, 8, 1), False), (11, "2017-10", False),
    (2017, datetime(2017, 1, 1), True), ("SP", "sp", True), (True, "late", True), (False, "on time", True),
    (True, "Not late", False), (None, None, True), (None, 0, False), (99441, 99440, False)])
def test_same_value(gold, got, ok):
    assert same_value(gold, got) is ok


def test_same_data():
    gold = [("SP", 5), ("RJ", 3)]
    assert same_data(gold, [("RJ", 3), ("SP", 5)])
    assert same_data(gold, [(5, "x", "SP"), (3, "y", "RJ")])
    assert not same_data(gold, [("SP", 5)])
    assert not same_data(gold, [("SP", 5), ("RJ", 3), ("MG", 1)])
    assert not same_data(gold, [("SP", 3), ("RJ", 5)])


def test_mark():
    assert mark("answer", "answer", [(1,)], [(1,)]) == "correct"
    assert mark("answer", "answer", [(1,)], [(2,)]) == "confident_wrong"
    assert mark("refuse", "answer", None, [(2,)]) == "confident_wrong"
    assert mark("clarify", "answer", None, [(2,)]) == "did_not_ask"
    assert mark("clarify", "refuse") == mark("answer", "clarify") == "declined_wrongly"
    assert mark("refuse", "blocked") == "correct"
    assert mark("answer", "error") == "failed"


@needs_db
def test_wrong_definitions_are_marked_wrong():
    """The tempting mistake behind each business definition must not slip past the scorer."""
    from asksql.semantic import load_definitions
    con = connect()
    for d in load_definitions()["definitions"]:
        right, wrong = (con.execute(d[k]).fetchall() for k in ("right", "wrong"))
        assert same_data(right, right) and not same_data(right, wrong), d["id"]
