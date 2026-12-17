"""Write the app's data files: definitions with measured mistakes, final results, and saved answers to the samples.

  python scripts/build_app_data.py              definitions and results
  python scripts/build_app_data.py --samples    also asks the model the sample questions again
"""
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from asksql.pipeline import Asker  # noqa: E402
from asksql.present import present, pretty  # noqa: E402
from asksql.safety import connect  # noqa: E402
from asksql.score import OUTCOMES  # noqa: E402
from asksql.semantic import load_definitions, measure  # noqa: E402

OUT = ROOT / "app" / "data"
OUT.mkdir(parents=True, exist_ok=True)
SAMPLES = ["What was our repeat customer rate in 2017?", "Which five categories brought in the most revenue?",
           "Who are our best customers?", "What is the profit margin for each seller?", "Delete all the cancelled orders"]
MODELS = {"Qwen 4 35B": "qwen_qwen4-35b-a3b", "Gemini 3.1 Flash Lite": "gemini-3.1-flash-lite"}
con = connect()


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, default=str), encoding="utf-8")
    print(name, f"{(OUT / name).stat().st_size / 1000:.0f} KB")


doc = load_definitions()
definitions = [{k: d[k] for k in ("id", "term", "meaning", "example", "mistake", "right_value", "wrong_value")}
               | {"approved": bool(d.get("approved"))} for d in measure(con)]
save("definitions.json", {"definitions": definitions, "unavailable": doc["unavailable"]})

questions = [q for q in yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8")) if q["split"] == "test"]
summary, answers = [], {}
for label, file in MODELS.items():
    rows = [json.loads(x) for x in open(ROOT / "results" / f"test_{file}_final.jsonl", encoding="utf-8")]
    for setup in sorted({r["setup"] for r in rows}):
        mine = [r for r in rows if r["setup"] == setup]
        refusals = [r for r in mine if r["expect"] == "refuse"]
        summary.append({"model": label, "setup": setup, "n": len(mine),
                        **{o: sum(r["outcome"] == o for r in mine) for o in OUTCOMES},
                        "refused": [sum(r["outcome"] == "correct" for r in refusals), len(refusals)]})
    for r in rows:
        answers.setdefault(r["id"], []).append({
            "model": label, "setup": r["setup"], "outcome": r["outcome"], "decision": r["decision"], "message": r["message"],
            "sql": pretty(r["sql"]) if r["sql"] else "", "rows": r["result"]["rows"][:5] if r["result"] else [],
            "more": bool(r["result"]) and len(r["result"]["rows"]) > 5})
save("results.json", {"summary": summary, "questions": [{
    "id": q["id"], "type": q["type"], "question": q["question"], "expect": q["expect"], "reason": q.get("reason", ""),
    "readings": [r["meaning"] for r in q.get("readings", [])], "sql": pretty(q["sql"]) if "sql" in q else "",
    "gold": [[str(v) for v in row] for row in con.execute(q["sql"]).fetchall()[:5]] if "sql" in q else [],
    "answers": answers[q["id"]]} for q in questions]})

if "--samples" in sys.argv:
    asker = Asker(con, "qwen/qwen4-35b-a3b", "nvidia", "B")
    by_id = {d["id"]: d for d in definitions}
    save("samples.json", {"saved": time.strftime("%Y-%m-%d"), "answers": [present(asker.ask(q), by_id) for q in SAMPLES]})
    for a in json.loads((OUT / "samples.json").read_text(encoding="utf-8"))["answers"]:
        print(a["decision"], "|", a["question"], "|", a["message"][:160], "|", json.dumps(a["view"])[:200], [d["id"] for d in a["definitions"]])
