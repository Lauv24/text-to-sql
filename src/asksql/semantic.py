"""Load the business definitions and measure how far off each tempting mistake is."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_definitions() -> dict:
    return yaml.safe_load((ROOT / "semantic" / "definitions.yml").read_text(encoding="utf-8"))


def load_tables() -> dict:
    return yaml.safe_load((ROOT / "semantic" / "tables.yml").read_text(encoding="utf-8"))


def measure(con) -> list[dict]:
    """Run the right and wrong query of every definition."""
    return [{**d, "right_value": float(con.execute(d["right"]).fetchone()[0]),
             "wrong_value": float(con.execute(d["wrong"]).fetchone()[0])} for d in load_definitions()["definitions"]]
