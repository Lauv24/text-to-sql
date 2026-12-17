"""Check every gold answer a second way: pandas on the raw CSV files against the gold SQL on the built database.

Also checks that no top-N question has a tie at the cut-off, and that each ambiguous question's two readings differ.
"""
import math
import sys
from pathlib import Path

import pandas as pd
import sqlglot
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from asksql.safety import connect  # noqa: E402

RAW = ROOT / "data" / "raw"
D = pd.Timestamp


def read(name, dates=()):
    return pd.read_csv(RAW / f"{name}.csv", parse_dates=list(dates), dtype={
        "customer_zip_code_prefix": str, "seller_zip_code_prefix": str})


O = read("olist_orders_dataset", ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
                                  "order_delivered_customer_date", "order_estimated_delivery_date"])
O = O.rename(columns={"order_purchase_timestamp": "t", "order_delivered_customer_date": "arrived",
                      "order_estimated_delivery_date": "promised", "order_status": "status"})
O["y"], O["m"], O["ym"], O["day"] = O.t.dt.year, O.t.dt.month, O.t.dt.strftime("%Y-%m"), O.t.dt.normalize()
C, I = read("olist_customers_dataset"), read("olist_order_items_dataset")
P, R = read("olist_order_payments_dataset"), read("olist_order_reviews_dataset", ["review_creation_date"])
PR, S = read("olist_products_dataset"), read("olist_sellers_dataset")
EN = read("product_category_name_translation").set_index("product_category_name").product_category_name_english.to_dict()
EN |= {"pc_gamer": "pc_gamer", "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_processors"}
PR["cat"] = PR.product_category_name.map(EN)
OC = O.merge(C, on="customer_id")
IO = I.merge(OC, on="order_id").merge(PR, on="product_id").merge(S, on="seller_id")
IOD = IO[IO.status == "delivered"]
PO, RO = P.merge(OC, on="order_id"), R.merge(OC, on="order_id")
DEL = OC[(OC.status == "delivered") & OC.arrived.notna()].copy()
DEL["late"] = DEL.arrived.dt.normalize() > DEL.promised.dt.normalize()
DEL["days"] = (DEL.arrived - DEL.t).dt.total_seconds() / 86400
PAID = P.groupby("order_id").payment_value.sum()
SIZE = I.groupby("order_id").size()


def top(series, n):
    return series.sort_values(ascending=False).head(n)


def visits(frame):
    return frame.groupby("customer_unique_id").day.nunique()


def by_year(frame, f):
    return pd.Series({y: f(g) for y, g in frame.groupby("y")})


def yearly_best():
    totals = IO.groupby(["y", "cat"]).price.sum()
    return [(y, *max(((c, v) for (yy, c), v in totals.items() if yy == y), key=lambda x: x[1])) for y in (2016, 2017, 2018)]


monthly = O.groupby("ym").size()
card = P[P.payment_type == "credit_card"]
CHECKS = {
    "S01": lambda: monthly["2018-03"], "S02": lambda: (O.status == "shipped").sum(),
    "S03": lambda: (S.seller_state == "PR").sum(), "S04": lambda: I.price.max(),
    "S05": lambda: (PR.product_weight_g > 10000).sum(), "S06": lambda: (P.payment_type == "boleto").sum(),
    "S07": lambda: P[P.payment_type == "voucher"].payment_value.sum(), "S08": lambda: (R.review_score == 1).sum(),
    "S09": lambda: (I.freight_value == 0).sum(), "S10": lambda: P.payment_type.value_counts(),
    "S11": lambda: (R.review_score == 5).mean() * 100, "S12": lambda: PR.product_category_name.nunique(),
    "S13": lambda: top(S.seller_state.value_counts(), 5),
    "S14": lambda: O.promised.between(D("2017-12-01"), D("2017-12-31")).sum(),
    "S15": lambda: I.freight_value.mean(), "S16": lambda: PR.product_category_name.isna().sum(),
    "S17": lambda: O.t.max(), "S18": lambda: (R.review_creation_date.dt.year == 2017).sum(),
    "S19": lambda: (PR.product_photos_qty > 5).sum(), "S20": lambda: card.payment_installments.mean(),
    "S21": lambda: O.status.value_counts(), "S22": lambda: (O.t.dt.day_name() == "Sunday").sum(),
    "S23": lambda: P.payment_value.max(), "S24": lambda: (I.price < 20).sum(),
    "S25": lambda: (S.seller_city == "sao paulo").sum(),
    "S26": lambda: (O.order_approved_at.dt.year == 2018).sum(), "S27": lambda: PR.product_weight_g.mean(),
    "S28": lambda: R.review_score.value_counts(), "S29": lambda: I.product_id.nunique(),
    "S30": lambda: O[O.y == 2017].m.value_counts(),
    "J01": lambda: top(IOD.groupby("cat").price.sum(), 5),
    "J02": lambda: OC[(OC.customer_state == "SP") & (OC.y == 2017)].t.dt.quarter.value_counts(),
    "J03": lambda: RO.groupby("customer_state").review_score.mean(),
    "J04": lambda: top(I.groupby("seller_id").price.sum(), 10),
    "J05": lambda: top(IO.groupby("customer_state").freight_value.sum(), 5),
    "J06": lambda: IO[(IO.y == 2018) & (IO.m <= 8)].groupby("m").price.sum(),
    "J07": lambda: top(DEL.groupby("customer_state").days.mean(), 5),
    "J08": lambda: PO[PO.y == 2018].groupby("payment_type").payment_value.sum(),
    "J09": lambda: (I.groupby("order_id").seller_id.nunique() > 1).sum(),
    "J10": lambda: top(I.product_id.value_counts(), 5), "J11": lambda: IO[IO.cat == "computers"].price.mean(),
    "J12": lambda: 100 * card.order_id.nunique() / P.order_id.nunique(),
    "J13": lambda: by_year(IO, lambda g: g.groupby("order_id").size().mean()),
    "J14": lambda: (IO.groupby("seller_id").product_category_name.nunique() > 5).sum(),
    "J15": lambda: top(OC[(OC.customer_state == "RJ") & (OC.y == 2017)].m.value_counts(), 1),
    "J16": lambda: R.merge(DEL, on="order_id").groupby("late").review_score.mean(),
    "J17": lambda: top(IO.groupby("cat").filter(lambda g: len(g) >= 500).groupby("cat").freight_value.mean(), 5),
    "J18": lambda: IO[IO.seller_state != IO.customer_state].order_id.nunique(),
    "J19": lambda: IO[(IO.seller_state == "SP") & (IO.customer_state == "RJ")].price.sum(),
    "J20": lambda: [(m, 100 * (monthly[f"2018-{m:02}"] / monthly[f"2018-{m - 1:02}" if m > 1 else "2017-12"] - 1))
                    for m in range(1, 9)],
    "J21": lambda: [(m, ((O.y == 2017) & (O.m <= m)).sum()) for m in range(1, 13)],
    "J22": yearly_best,
    "J23": lambda: top(PO[PO.payment_type == "credit_card"].groupby("customer_state").payment_installments.mean(), 5),
    "J24": lambda: (P.groupby("order_id").payment_type.nunique() > 1).sum(),
    "J25": lambda: PR.cat.value_counts()[lambda s: s > 1000], "J26": lambda: IO.groupby("y").price.median(),
    "J27": lambda: 100 * (DEL.days <= 7).mean(), "J28": lambda: top(O.t.dt.hour.value_counts(), 1),
    "J29": lambda: top(IO[IO.cat == "health_beauty"].seller_id.value_counts(), 3),
    "J30": lambda: top(OC.customer_state.value_counts(normalize=True) * 100, 5),
    "J31": lambda: (IO.groupby("seller_id").t.min().dt.year == 2018).sum(),
    "J32": lambda: PAID[PAID.index.isin(O[O.ym == "2017-11"].order_id)].mean(),
    "J33": lambda: len(set(O[O.status == "canceled"].order_id) & set(R[R.review_score == 5].order_id)),
    "J34": lambda: top(OC.customer_city.value_counts(), 3),
    "J35": lambda: by_year(IO, lambda g: 100 * g.freight_value.sum() / g.price.sum()),
    "J36": lambda: top(IO.groupby("seller_state").price.agg(["size", "mean"]).query("size >= 1000")["mean"], 1),
    "T01": lambda: IOD[IOD.y == 2017].price.sum(), "T02": lambda: OC[OC.y == 2018].customer_unique_id.nunique(),
    "T03": lambda: 100 * (visits(OC[OC.y == 2018]) >= 2).mean(),
    "T04": lambda: IOD[IOD.y == 2018].groupby("order_id").price.sum().mean(),
    "T05": lambda: 100 * DEL[DEL.y == 2018].late.mean(),
    "T06": lambda: 100 * (O[O.y == 2017].status == "canceled").mean(),
    "T07": lambda: IOD[IOD.product_category_name.isna()].price.sum(),
    "T08": lambda: PAID[PAID.index.isin(IO[IO.cat == "toys"].order_id)].sum(), "T09": lambda: PAID.mean(),
    "T10": lambda: 100 * (IOD[(IOD.y == 2018) & (IOD.m < 9)].price.sum() / IOD[(IOD.y == 2017) & (IOD.m < 9)].price.sum() - 1),
    "T11": lambda: (IO.ym == "2017-11").sum(),
    "T12": lambda: IO[IO.ym.isin(["2018-01", "2018-02", "2018-03"])].seller_id.nunique(),
    "T13": lambda: top(C.drop_duplicates(["customer_unique_id", "customer_state"]).customer_state.value_counts(), 3),
    "T14": lambda: C.customer_unique_id.value_counts().max(), "T15": lambda: DEL[DEL.y == 2017].days.mean(),
    "T16": lambda: top(IOD.groupby("seller_id").price.sum(), 5),
    "T17": lambda: IOD[(IOD.y == 2018) & (IOD.m <= 6)].groupby("m").price.sum(),
    "T18": lambda: ((O.status == "canceled") & (O.y == 2018)).sum(),
    "T19": lambda: top(DEL.groupby("customer_state").late.mean() * 100, 5),
    "T20": lambda: C.customer_unique_id.value_counts().mean(),
    "T21": lambda: PAID[PAID.index.isin(SIZE[SIZE > 1].index)].mean(),
    "T22": lambda: IOD[IOD.y == 2017].price.sum() / IO[IO.y == 2017].seller_id.nunique(),
    "T23": lambda: R[R.order_id.isin(SIZE[SIZE >= 3].index)].review_score.mean(),
    "T24": lambda: (visits(OC) >= 2).sum(),
}


def rows(x):
    """Any result as a sorted list of tuples."""
    if isinstance(x, pd.Series):
        x = list(x.items())
    if not isinstance(x, list):
        x = [(x,)]
    return sorted((tuple(r) for r in x), key=lambda r: [str(v) for v in r[:-1]] or [""])


def same(a, b):
    def eq(u, v):
        if isinstance(u, str) or isinstance(v, str) or hasattr(u, "year"):
            return str(u) == str(v)
        return math.isclose(float(u), float(v), rel_tol=1e-9, abs_tol=1e-9)
    return len(a) == len(b) and all(len(r) == len(s) and all(map(eq, r, s)) for r, s in zip(a, b))


def main():
    con = connect()
    questions = yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8"))
    bad = 0
    for q in questions:
        if q["expect"] == "answer":
            gold, second = rows(con.execute(q["sql"]).fetchall()), rows(CHECKS[q["id"]]())
            if not same(gold, second):
                bad += 1
                print("DISAGREE", q["id"], gold[:4], second[:4])
            tree = sqlglot.parse_one(q["sql"], dialect="duckdb")
            if tree.args.get("limit"):
                n = int(tree.args["limit"].expression.this)
                full = con.execute(tree.limit(n + 1).sql("duckdb")).fetchall()
                if full[n - 1][-1] == full[n][-1]:
                    bad += 1
                    print("TIE", q["id"], full[n - 1], full[n])
        elif q["expect"] == "clarify":
            a, b = (con.execute(r["sql"]).fetchall() for r in q["readings"])
            if a == b:
                bad += 1
                print("SAME READINGS", q["id"], a)
    answers = sum(q["expect"] == "answer" for q in questions)
    print(f"{answers} gold answers checked, {sum(q['expect'] == 'clarify' for q in questions)} ambiguous questions checked, {bad} problems")
    return bad


if __name__ == "__main__":
    sys.exit(bool(main()))
