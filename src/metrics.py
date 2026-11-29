"""Funnel metrics and the IQR high-drop-off rule (same maths as the original app)."""
import numpy as np
import pandas as pd

METRIC_COLUMNS = {
    "View → cart": "view_to_cart",
    "Cart → purchase": "cart_to_purchase",
    "View → purchase": "view_to_purchase",
}


def select_daily(daily: pd.DataFrame, segment_type: str, segment_value: str, start, end) -> pd.DataFrame:
    d = daily[(daily["segment_type"] == segment_type) & (daily["segment_value"] == segment_value)]
    return d[d["view_date"].between(start, end)].sort_values("view_date")


def totals(d: pd.DataFrame) -> dict:
    view, cart, purchase = (int(d[c].sum()) for c in ["view_sessions", "cart_sessions", "purchase_sessions"])
    return {
        "view": view, "cart": cart, "purchase": purchase,
        "view_to_cart": cart / view if view else 0.0,
        "cart_to_purchase": purchase / cart if cart else 0.0,
        "view_to_purchase": purchase / view if view else 0.0,
    }


def add_rates_and_flags(d: pd.DataFrame, metric: str):
    """Daily rates, drop-off for the chosen step, IQR upper fence and review flags."""
    d = d.copy()
    d["view_to_cart"] = d["cart_sessions"] / d["view_sessions"]
    d["cart_to_purchase"] = d["purchase_sessions"] / d["cart_sessions"].replace(0, np.nan)
    d["view_to_purchase"] = d["purchase_sessions"] / d["view_sessions"]
    d["selected_dropoff"] = 1 - d[metric]
    q1, q3 = d["selected_dropoff"].quantile([0.25, 0.75])
    fence = q3 + 1.5 * (q3 - q1)
    d["high_dropoff_flag"] = d["selected_dropoff"] > fence
    return d, fence
