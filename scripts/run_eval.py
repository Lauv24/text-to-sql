"""Run setups over the test questions, saving each answer as it arrives so a stopped run can resume.

  python scripts/run_eval.py --model qwen/qwen3.8-27b --endpoint groq --setups A,D --ids S01,T03
The held-out questions need --split test --confirm-held-out, because they are meant to be run once.
"""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from asksql.llm import LLMError  # noqa: E402
from asksql.pipeline import Asker  # noqa: E402
from asksql.safety import connect  # noqa: E402
from asksql.score import OUTCOMES, mark  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--endpoint", required=True)
ap.add_argument("--setups", default="A,B,C,D")
ap.add_argument("--split", default="dev", choices=["dev", "test"])
ap.add_argument("--ids", default="")
ap.add_argument("--tag", default="")
ap.add_argument("--pause", type=float, default=0, help="seconds between questions, for rate limits")
ap.add_argument("--confirm-held-out", action="store_true")
a = ap.parse_args()
if a.split == "test" and not a.confirm_held_out:
    sys.exit("The held-out questions are run once. Add --confirm-held-out if this is that run.")

ids = set(filter(None, a.ids.split(",")))
questions = [q for q in yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8"))
             if q["split"] == a.split and (not ids or q["id"] in ids)]
out = ROOT / "results" / f"{a.split}_{a.model.replace('/', '_')}{'_' + a.tag if a.tag else ''}.jsonl"
out.parent.mkdir(exist_ok=True)
done = {(r["setup"], r["id"]) for r in map(json.loads, open(out, encoding="utf-8"))} if out.exists() else set()
con, failures = connect(), 0

# Question by question, not setup by setup, so a slow or changed service affects all setups alike.
with open(out, "a", encoding="utf-8") as f:
    askers = {s: Asker(con, a.model, a.endpoint, s) for s in a.setups.split(",")}
    for q in questions:
        for setup, asker in askers.items():
            if (setup, q["id"]) in done:
                continue
            try:
                r = asker.ask(q["question"])
            except LLMError as e:  # not saved, so a later run tries again
                failures += 1
                print(f"{q['id']} {setup} SERVICE ERROR {str(e)[:160]}", flush=True)
                if failures >= 5:
                    sys.exit("Stopped after 5 service errors. Run again later to resume.")
                continue
            gold = con.execute(q["sql"]).fetchall() if "sql" in q else None
            outcome = mark(q["expect"], r.decision, gold, r.result.rows if r.result else None)
            before = mark(q["expect"], r.draft["decision"], gold, r.draft["rows"]) if r.draft else outcome
            row = {"before_check": before, "id": q["id"], "type": q["type"], "expect": q["expect"], "outcome": outcome, **r.to_dict()}
            if r.result:
                row["result"]["rows"] = row["result"]["rows"][:50]
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            f.flush()
            print(f"{q['id']} {setup} {outcome:17}{r.decision:8} tries={len(r.attempts)} {r.seconds:.1f}s {r.tokens} tok", flush=True)
            time.sleep(a.pause)

rows = [json.loads(x) for x in open(out, encoding="utf-8")]
print()
for s in sorted({r["setup"] for r in rows}):
    c = Counter(r["outcome"] for r in rows if r["setup"] == s)
    print(s, f"n={sum(c.values())}", *(f"{o}={c[o]}" for o in OUTCOMES))
