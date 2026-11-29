"""Loading the small pre-processed files (cached so they load only once)."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

PROCESSED_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"
FILES = {
    "daily": PROCESSED_DIR / "daily_funnel.parquet",
    "volume": PROCESSED_DIR / "event_volume.parquet",
    "summary": PROCESSED_DIR / "dataset_summary.json",
}


def files_missing() -> list:
    return [p.name for p in FILES.values() if not p.exists()]


@st.cache_data(show_spinner="Loading data...")
def load_all():
    daily = pd.read_parquet(FILES["daily"])
    daily["view_date"] = pd.to_datetime(daily["view_date"]).dt.date
    volume = pd.read_parquet(FILES["volume"])
    volume["event_date"] = pd.to_datetime(volume["event_date"]).dt.date
    summary = json.loads(FILES["summary"].read_text())
    return daily, volume, summary


@st.cache_data
def segment_options(volume: pd.DataFrame, segment_type: str) -> list:
    """Every brand/category that appears in any event (same list as the original app)."""
    vals = volume.loc[volume["segment_type"] == segment_type, "segment_value"].unique()
    return sorted(vals)
