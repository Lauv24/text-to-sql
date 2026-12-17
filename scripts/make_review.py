"""Write semantic/REVIEW.md: the definitions in plain English with the measured size of each mistake."""
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from asksql.build_db import CHANGES, DB  # noqa: E402
from asksql.semantic import load_definitions, measure  # noqa: E402


def num(x: float) -> str:
    return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:,.2f}".rstrip("0").rstrip(".")


con = duckdb.connect(str(DB), read_only=True)
doc, rows = load_definitions(), measure(con)
out = ["# Definitions to review", "", f"{doc['status']} Every figure below was measured on the Olist data.", "",
       "## Choices approved by the project owner", ""]
out += [f"{i}. **{d['term']}** ({d['approved']}): {d['meaning']}" for i, d in enumerate([d for d in rows if d.get("approved")], 1)]
out += ["", "## All definitions", ""]
for d in rows:
    out += [f"### {d['term']}", "", d["meaning"], "",
            f"- {d['example']}: **{num(d['right_value'])}**",
            f"- {d['mistake']}: {num(d['wrong_value'])}", ""]
out += ["## Questions the data cannot answer", ""] + [f"- {x}" for x in doc["unavailable"]]
out += ["", "## Changes made to the raw data", ""] + [f"- {x}" for x in CHANGES]
(ROOT / "semantic" / "REVIEW.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out))
