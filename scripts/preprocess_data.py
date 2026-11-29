"""
Preprocess the raw 2019-Oct.csv (about 482 MB) into small files the app can load.

Why this is exact (not approximate):
The dashboard only ever uses, per segment (All / one brand / one category):
  1. the number of sessions reaching View / Cart / Purchase, grouped by the
     date of the session's first qualifying view, and
  2. the number of raw event rows per calendar date and event type.
So we compute exactly those numbers here, using the ORIGINAL funnel rules,
and save them. The app then only sums and filters small tables.

Usage (from the project root):
    python scripts/preprocess_data.py --csv path/to/2019-Oct.csv
"""
import argparse
import json
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ["event_time", "event_type", "product_id", "user_id",
                    "user_session", "category_code", "brand"]
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"


def load_events(csv_path: str) -> pd.DataFrame:
    """Same cleaning steps as the original app.py / notebook."""
    events = pd.read_csv(
        csv_path, usecols=REQUIRED_COLUMNS,
        dtype={"event_type": "category", "category_code": "category", "brand": "category"},
    )
    events["event_time"] = pd.to_datetime(events["event_time"], utc=True, errors="coerce")
    events = events.dropna(subset=["event_time", "event_type", "user_session"]).copy()
    events["event_type"] = events["event_type"].astype(str).str.lower().str.strip()
    events["brand"] = events["brand"].astype("string").fillna("Unknown")
    events["category_code"] = events["category_code"].astype("string").fillna("Unknown")
    return events.sort_values(["user_session", "event_time"], kind="stable").reset_index(drop=True)


def session_funnel(events: pd.DataFrame, group_keys: list) -> pd.DataFrame:
    """
    Original funnel rules, applied per (session [+ segment value]) group:
      view     = a product view happened
      cart     = a cart event after a view
      purchase = a purchase event after that qualifying cart
    group_keys is ["user_session"] for All sessions, or ["user_session", "<segment col>"]
    so each segment uses only ITS OWN events (same as the original app).
    """
    extra = [k for k in group_keys if k != "user_session"]
    work = events[["user_session", "event_time", "event_type"] + extra].copy()
    et = work["event_type"]
    work["_view"] = et.eq("view")
    work["_view_seen"] = work.groupby(group_keys, sort=False, observed=True)["_view"].cummax()
    work["_cart"] = et.eq("cart") & work["_view_seen"]
    work["_cart_seen"] = work.groupby(group_keys, sort=False, observed=True)["_cart"].cummax()
    work["_purchase"] = et.eq("purchase") & work["_cart_seen"]
    work["_view_time"] = work["event_time"].where(work["_view"])
    out = (work.groupby(group_keys, sort=False, observed=True)
           .agg(view=("_view", "any"), cart=("_cart", "any"),
                purchase=("_purchase", "any"), view_time=("_view_time", "min"))
           .reset_index())
    out["view_date"] = out["view_time"].dt.date
    return out


def daily_counts(sf: pd.DataFrame, seg_col) -> pd.DataFrame:
    """Sessions with a view, grouped by first-view date (and segment value)."""
    sf = sf.loc[sf["view"]]
    keys = ([seg_col] if seg_col else []) + ["view_date"]
    d = (sf.groupby(keys, observed=True)
         .agg(view_sessions=("view", "sum"), cart_sessions=("cart", "sum"),
              purchase_sessions=("purchase", "sum")).reset_index())
    if seg_col is None:
        d.insert(0, "segment_value", "")
    else:
        d = d.rename(columns={seg_col: "segment_value"})
    return d


def main(csv_path: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Loading and cleaning CSV ...")
    events = load_events(csv_path)
    print(f"  {len(events):,} clean events")

    # ---- dataset summary ----
    summary = {
        "total_events": int(len(events)),
        "unique_sessions": int(events["user_session"].nunique()),
        "min_date": str(events["event_time"].min().date()),
        "max_date": str(events["event_time"].max().date()),
        "event_types": sorted(events["event_type"].unique().tolist()),
    }

    # ---- daily funnel counts for All / Brand / Category ----
    parts = []
    print("Funnel: all sessions ...")
    p = daily_counts(session_funnel(events, ["user_session"]), None)
    p.insert(0, "segment_type", "All sessions")
    parts.append(p)
    for seg_type, col in [("Brand", "brand"), ("Category", "category_code")]:
        print(f"Funnel: by {seg_type.lower()} ...")
        p = daily_counts(session_funnel(events, ["user_session", col]), col)
        p.insert(0, "segment_type", seg_type)
        parts.append(p)
    daily = pd.concat(parts, ignore_index=True)
    daily["view_date"] = pd.to_datetime(daily["view_date"]).dt.date.astype(str)
    for c in ["view_sessions", "cart_sessions", "purchase_sessions"]:
        daily[c] = daily[c].astype("int32")

    # ---- raw event volume per calendar date / event type ----
    events["event_date"] = events["event_time"].dt.date.astype(str)
    vol_parts = []
    allv = events.groupby(["event_date", "event_type"]).size().rename("events").reset_index()
    allv.insert(0, "segment_value", "")
    allv.insert(0, "segment_type", "All sessions")
    vol_parts.append(allv)
    for seg_type, col in [("Brand", "brand"), ("Category", "category_code")]:
        v = (events.groupby([col, "event_date", "event_type"]).size()
             .rename("events").reset_index().rename(columns={col: "segment_value"}))
        v.insert(0, "segment_type", seg_type)
        vol_parts.append(v)
    volume = pd.concat(vol_parts, ignore_index=True)
    volume["events"] = volume["events"].astype("int32")

    for df in (daily, volume):
        for c in ("segment_type", "segment_value"):
            df[c] = df[c].astype(str)

    daily.to_parquet(OUT_DIR / "daily_funnel.parquet", index=False, compression="zstd")
    volume.to_parquet(OUT_DIR / "event_volume.parquet", index=False, compression="zstd")
    (OUT_DIR / "dataset_summary.json").write_text(json.dumps(summary, indent=2))
    print("Saved:", *(f"{f.name} ({f.stat().st_size/1024:.0f} KB)" for f in OUT_DIR.iterdir()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    main(ap.parse_args().csv)
