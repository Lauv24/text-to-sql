"""Summarise result files: python scripts/show_results.py results/a.jsonl [results/b.jsonl ...] [--wrong]"""
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from asksql.safety import connect  # noqa: E402
from asksql.score import OUTCOMES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
Q = {q["id"]: q for q in yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8"))}
con = connect()
for name in [x for x in sys.argv[1:] if not x.startswith("--")]:
    rows = [json.loads(x) for x in open(name, encoding="utf-8")]
    print(f"\n## {name}")
    for s in "ABCD":
        mine = [r for r in rows if r["setup"] == s]
        types = {t: f"{sum(r['outcome'] == 'correct' for r in mine if r['type'] == t)}/{sum(r['type'] == t for r in mine)}"
                 for t in dict.fromkeys(r["type"] for r in rows)}
        print(s, len(mine), {o: sum(r["outcome"] == o for r in mine) for o in OUTCOMES}, types,
              "self-check fixed:", [r["id"] for r in mine if r.get("before_check", "correct") != "correct" == r["outcome"]],
              "broke:", [r["id"] for r in mine if r.get("before_check") == "correct" != r["outcome"]],
              "fixed on retry:", sum(r["outcome"] == "correct" and len(r["attempts"]) > 1 for r in mine))
    if "--wrong" in sys.argv:
        for r in rows:
            if r["outcome"] != "correct":
                q = Q[r["id"]]
                gold = [tuple(str(v)[:20] for v in x) for x in con.execute(q["sql"]).fetchall()[:3]] if "sql" in q else q["expect"]
                got = [tuple(str(v)[:20] for v in x) for x in r["result"]["rows"][:3]] if r["result"] else ""
                print(f"\n{r['id']} {r['setup']} {r['outcome']} | {q['question']}\n  gold {gold}\n  got  {got}\n  ",
                      " ".join((r["sql"] if r["decision"] == "answer" else r["message"]).split())[:380])
