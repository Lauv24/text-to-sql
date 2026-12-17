"""Write eval/REVIEW_SAMPLE.md: 15 questions in plain English for a person to check."""
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
NOTES = {
    "T01": "Item prices on delivered orders placed in 2017. Shipping left out.",
    "T02": "Different people, not order records.",
    "T03": "People who ordered on two or more different days in 2018, out of everyone who ordered in 2018.",
    "T05": "Delivered orders that arrived after the promised day. Arriving on the day is on time.",
    "T10": "January to August of each year, because the 2018 data stops being complete after August.",
    "T18": "Status canceled only. Unavailable orders are not included.",
    "T21": "Total paid on those orders, divided by the number of orders. Shipping is included in what people paid.",
    "T24": "People who ordered on two or more different days at any time.",
    "J27": "168 hours is 7 days, counted from the moment of purchase.",
}
con = duckdb.connect(str(ROOT / "data" / "olist.duckdb"), read_only=True)
Q = {q["id"]: q for q in yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8"))}
out = ["# Test questions to check", "", "For each one, ask: is this what a manager asking the question would expect?", "",
       "## Questions with an answer", ""]
for i, note in NOTES.items():
    value = con.execute(Q[i]["sql"]).fetchone()[0]
    out += [f"**{i}. {Q[i]['question']}**", "", f"Answer: {float(value):,.2f}".removesuffix(".00"), "", f"How: {note}", ""]
out += ["## Questions the app should refuse", ""]
out += [f"- **{i}. {Q[i]['question']}** {Q[i]['reason']}." for i in ("U03", "U09", "U13")]
out += ["", "## Questions the app should ask about first", ""]
out += [f"- **{i}. {Q[i]['question']}** Could mean: {' / '.join(r['meaning'].lower() for r in Q[i]['readings'])}."
        for i in ("A01", "A03", "A10")]
(ROOT / "eval" / "REVIEW_SAMPLE.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
print("\n".join(out))
