"""
Check the processed files against the ORIGINAL calculation (the funnel logic copied
from the original app.py, run directly on the raw CSV).

Usage:
    python scripts/validate_processed_data.py --csv path/to/2019-Oct.csv [--max-segments 40]

For All sessions plus a sample of brands and categories it compares:
  - viewed / cart / purchase sessions (whole month and per day)
  - raw event volume per date and event type
  - IQR upper fence and high-drop-off flags for all 3 conversion steps
Prints PASS/FAIL per check and a summary at the end.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
COLS = ["event_time", "event_type", "product_id", "user_id", "user_session", "category_code", "brand"]


def load_events(path):  # identical to original app.py
    ev = pd.read_csv(path, usecols=COLS, dtype={"event_type": "category", "category_code": "category", "brand": "category"})
    ev["event_time"] = pd.to_datetime(ev["event_time"], utc=True, errors="coerce")
    ev = ev.dropna(subset=["event_time", "event_type", "user_session"]).copy()
    ev["event_type"] = ev["event_type"].astype(str).str.lower().str.strip()
    ev["brand"] = ev["brand"].astype("string").fillna("Unknown")
    ev["category_code"] = ev["category_code"].astype("string").fillna("Unknown")
    return ev.sort_values(["user_session", "event_time"], kind="stable").reset_index(drop=True)


def original_funnel(events, seg_col, seg_val):  # identical logic to original build_session_funnel
    if seg_col:
        events = events.loc[events[seg_col].astype("string") == seg_val]
    work = events.sort_values(["user_session", "event_time"], kind="stable").copy()
    s, et = work["user_session"], work["event_type"]
    work["_view"] = et.eq("view")
    work["_view_seen"] = work.groupby(s, sort=False)["_view"].cummax()
    work["_cart"] = et.eq("cart") & work["_view_seen"]
    work["_cart_seen"] = work.groupby(s, sort=False)["_cart"].cummax()
    work["_purchase"] = et.eq("purchase") & work["_cart_seen"]
    work["_view_time"] = work["event_time"].where(work["_view"])
    sf = (work.groupby("user_session", sort=False)
          .agg(view=("_view", "any"), cart=("_cart", "any"), purchase=("_purchase", "any"),
               view_time=("_view_time", "min")).reset_index())
    sf["view_date"] = sf["view_time"].dt.date
    vis = sf.loc[sf["view"]]
    daily = (vis.groupby("view_date").agg(view_sessions=("view", "sum"), cart_sessions=("cart", "sum"),
                                          purchase_sessions=("purchase", "sum")).reset_index())
    daily["view_date"] = daily["view_date"].astype(str)
    return daily, work


def iqr_flags(daily, metric):
    d = daily.copy()
    d["view_to_cart"] = d["cart_sessions"] / d["view_sessions"]
    d["cart_to_purchase"] = d["purchase_sessions"] / d["cart_sessions"].replace(0, np.nan)
    d["view_to_purchase"] = d["purchase_sessions"] / d["view_sessions"]
    drop = 1 - d[metric]
    q1, q3 = drop.quantile([0.25, 0.75])
    fence = q3 + 1.5 * (q3 - q1)
    return fence, sorted(d.loc[drop > fence, "view_date"].tolist())


def main(csv, max_segments):
    ev = load_events(csv)
    summ = json.loads((PROC / "dataset_summary.json").read_text())
    pd_daily = pd.read_parquet(PROC / "daily_funnel.parquet")
    pd_vol = pd.read_parquet(PROC / "event_volume.parquet")
    results = []

    def check(name, ok):
        results.append(ok)
        print(("PASS  " if ok else "FAIL  ") + name)

    check("total events", summ["total_events"] == len(ev))
    check("unique sessions", summ["unique_sessions"] == ev["user_session"].nunique())
    check("date coverage", (summ["min_date"], summ["max_date"]) == (str(ev.event_time.min().date()), str(ev.event_time.max().date())))
    check("event types", summ["event_types"] == sorted(ev["event_type"].unique()))

    rng = np.random.default_rng(0)
    brands = sorted(ev["brand"].astype(str).unique())
    cats = sorted(ev["category_code"].astype(str).unique())
    sample = [("All sessions", "")]
    # always include the biggest segments plus a random sample
    top_b = ev["brand"].value_counts().head(5).index.tolist()
    top_c = ev["category_code"].value_counts().head(5).index.tolist()
    half = max_segments // 2
    rb = list(rng.choice(brands, min(half, len(brands)), replace=False))
    rc = list(rng.choice(cats, min(half, len(cats)), replace=False))
    sample += [("Brand", b) for b in dict.fromkeys(top_b + rb + ["Unknown"])]
    sample += [("Category", c) for c in dict.fromkeys(top_c + rc + ["Unknown"])]

    for seg_type, seg_val in sample:
        col = {"All sessions": None, "Brand": "brand", "Category": "category_code"}[seg_type]
        orig_daily, _ = original_funnel(ev, col, seg_val)
        got = pd_daily[(pd_daily.segment_type == seg_type) & (pd_daily.segment_value == seg_val)]
        got = got[["view_date", "view_sessions", "cart_sessions", "purchase_sessions"]].sort_values("view_date").reset_index(drop=True)
        o = orig_daily.sort_values("view_date").reset_index(drop=True)
        same = len(o) == len(got) and (o.astype({c: "int64" for c in o.columns[1:]}).equals(got.astype({c: "int64" for c in got.columns[1:]})))
        check(f"[{seg_type}:{seg_val or 'all'}] daily view/cart/purchase sessions", same)
        if same and len(o):
            for m in ["view_to_cart", "cart_to_purchase", "view_to_purchase"]:
                f1, fl1 = iqr_flags(o, m)
                f2, fl2 = iqr_flags(got, m)
                check(f"[{seg_type}:{seg_val or 'all'}] IQR fence & flags {m}", np.isclose(f1, f2, equal_nan=True) and fl1 == fl2)
        # raw event volume
        seg_ev = ev if col is None else ev.loc[ev[col].astype("string") == seg_val]
        ov = seg_ev.groupby([seg_ev.event_time.dt.date.astype(str), "event_type"]).size().rename("events").reset_index()
        ov.columns = ["event_date", "event_type", "events"]
        gv = pd_vol[(pd_vol.segment_type == seg_type) & (pd_vol.segment_value == seg_val)][["event_date", "event_type", "events"]]
        ov = ov.sort_values(["event_date", "event_type"]).reset_index(drop=True).astype({"events": "int64"})
        gv = gv.sort_values(["event_date", "event_type"]).reset_index(drop=True).astype({"events": "int64"})
        check(f"[{seg_type}:{seg_val or 'all'}] raw event volume", ov.equals(gv))

    # headline numbers quoted in README
    tot = pd_daily[pd_daily.segment_type == "All sessions"][["view_sessions", "cart_sessions", "purchase_sessions"]].sum()
    print("\nHeadline (All sessions):", tot.to_dict())
    print(f"View->cart {tot.cart_sessions/tot.view_sessions:.1%}, cart->purchase {tot.purchase_sessions/tot.cart_sessions:.1%}, view->purchase {tot.purchase_sessions/tot.view_sessions:.1%}")
    print(f"\n{sum(results)}/{len(results)} checks passed across {len(sample)} segments")
    raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--max-segments", type=int, default=40)
    a = ap.parse_args()
    main(a.csv, a.max_segments)
