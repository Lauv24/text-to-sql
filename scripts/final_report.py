"""Compare setups on saved results, following eval/RULES.md. Usage: final_report.py file1.jsonl file2.jsonl"""
import json
import sys

import numpy as np

SEED, SAMPLES = 20261216, 10_000
data = {}
for name in sys.argv[1:]:
    rows = [json.loads(x) for x in open(name, encoding="utf-8")]
    data[rows[0]["model"]] = {(r["id"], r["setup"]): r for r in rows}


def share(model, setup, outcome, ids):
    return np.array([data[model][i, setup]["outcome"] == outcome for i in ids], float)


def interval(per_question):
    rng = np.random.default_rng(SEED)
    means = per_question[rng.integers(0, len(per_question), (SAMPLES, len(per_question)))].mean(axis=1)
    return np.percentile(means, [2.5, 97.5]) * 100


types = ["simple", "joins_and_trends", "definition_trap", "cannot_answer", "ambiguous"]
for model, rows in data.items():
    setups = sorted({s for _, s in rows})
    print(f"\n{model}")
    for s in setups:
        mine = [r for (_, t), r in rows.items() if t == s]
        count = {o: sum(r["outcome"] == o for r in mine) for o in
                 ("correct", "confident_wrong", "did_not_ask", "declined_wrongly", "failed")}
        by_type = {t: f"{sum(r['outcome'] == 'correct' for r in mine if r['type'] == t)}/{sum(r['type'] == t for r in mine)}" for t in types}
        fixed = sum(r["before_check"] != "correct" == r["outcome"] for r in mine)
        broke = sum(r["before_check"] == "correct" != r["outcome"] for r in mine)
        print(f"  {s} n={len(mine)} {count}\n     {by_type} self-check fixed {fixed}, broke {broke};",
              f"median {np.median([r['seconds'] for r in mine]):.1f}s, mean {np.mean([r['tokens'] for r in mine]):.0f} tokens")

print("\nDifferences in percentage points, with 95% intervals")
for new, old in [("B", "A"), ("D", "A"), ("D", "B"), ("C", "A")]:
    models = [m for m in data if {(next(iter(data[m]))[0], s) for s in (new, old)} <= set(data[m])]
    for outcome in ("confident_wrong", "correct"):
        for group in [[m] for m in models] + ([models] if len(models) > 1 else []):
            ids = sorted(set.intersection(*({i for i, s in data[m] if s == new} & {i for i, s in data[m] if s == old} for m in group)))
            diff = np.mean([share(m, new, outcome, ids) - share(m, old, outcome, ids) for m in group], axis=0)
            low, high = interval(diff)
            print(f"  {new} - {old} {outcome:16} {'both' if len(group) > 1 else group[0]:28} {diff.mean() * 100:+6.1f} [{low:+.1f}, {high:+.1f}] n={len(ids)}",
                  "clear" if low * high > 0 else "")
