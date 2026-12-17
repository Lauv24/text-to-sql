"""Checks on the 120 test questions. Gold answers are compared with pandas in scripts/verify_gold.py."""
from collections import Counter
from pathlib import Path

import pytest
import yaml

from asksql.build_db import DB
from asksql.semantic import load_definitions

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8"))


def test_counts_and_split():
    assert Counter(q["split"] for q in QUESTIONS) == {"dev": 40, "test": 80}
    assert Counter(q["expect"] for q in QUESTIONS) == {"answer": 90, "refuse": 18, "clarify": 12}


def test_ids_and_questions_are_unique():
    assert len({q["id"] for q in QUESTIONS}) == len({q["question"] for q in QUESTIONS}) == 120


def test_traps_name_real_definitions():
    known = {d["id"] for d in load_definitions()["definitions"]}
    for q in QUESTIONS:
        assert set(q.get("definitions", [])) <= known, q["id"]


@pytest.mark.skipif(not DB.exists(), reason="database not built")
def test_gold_answers_agree_with_pandas():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import verify_gold
    assert verify_gold.main() == 0
