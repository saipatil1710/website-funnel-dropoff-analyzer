"""Website Funnel Drop-off Analyzer - Streamlit dashboard.

Reads small pre-processed files from data/processed/ (made by scripts/preprocess_data.py
from the original 482 MB CSV), so it runs on Streamlit Community Cloud's free tier.
"""
import streamlit as st

from src import data, metrics
from src.charts import daily_rate_chart, event_volume_chart, funnel_chart
from src.style import PALETTE, apply_style, kpi, section

st.set_page_config(page_title="Website Funnel Analyzer", page_icon="📊", layout="wide")
apply_style()

st.markdown(
    '<div class="hero"><h1>📊 Website Funnel Drop-off Analyzer</h1>'
    "<p>October 2019 cosmetics-store events · Session-based View → Cart → Purchase analysis</p></div>",
    unsafe_allow_html=True,
)

# ---------- load data (graceful errors) ----------
missing = data.files_missing()
if missing:
    st.error(
        "Processed data files are missing: " + ", ".join(missing) +
        ". Run `python scripts/preprocess_data.py --csv <path to 2019-Oct.csv>` and commit "
        "the files in `data/processed/`."
    )
    st.stop()
daily_all, volume_all, summary = data.load_all()

import datetime as _dt
min_date = _dt.date.fromisoformat(summary["min_date"])
max_date = _dt.date.fromisoformat(summary["max_date"])

# ---------- sidebar filters ----------
with st.sidebar:
    st.header("Dashboard filters")
    selected_dates = st.date_input(
        "Session first-view date range", value=(min_date, max_date),
        min_value=min_date, max_value=max_date,
        help="The date is based on the session's first qualifying product view (UTC).",
    )
    funnel_choice = st.selectbox("Conversion step to inspect", list(metrics.METRIC_COLUMNS))
    segment_type = st.selectbox("Segment by", ["All sessions", "Brand", "Category"])
    segment_value = ""
    if segment_type != "All sessions":
        options = data.segment_options(volume_all, segment_type)
        segment_value = st.selectbox(f"Choose {segment_type.lower()}", options)
    st.divider()
    st.caption("Data: eCommerce Events History in Cosmetics Shop (Kaggle, REES46 / Open CDP).")

if isinstance(selected_dates, (tuple, list)):
    if len(selected_dates) == 2:
        start_date, end_date = selected_dates
    elif len(selected_dates) == 1:
        start_date = end_date = selected_dates[0]
    else:
        st.info("Select a start and end date to view the dashboard.")
        st.stop()
else:
    start_date = end_date = selected_dates

# ---------- calculations ----------
selected_metric = metrics.METRIC_COLUMNS[funnel_choice]
daily_sel = metrics.select_daily(daily_all, segment_type, segment_value, start_date, end_date)
if daily_sel.empty or daily_sel["view_sessions"].sum() == 0:
    st.warning("No viewed sessions match the selected date range and segment.")
    st.stop()
counts = metrics.totals(daily_sel)
daily, upper_fence = metrics.add_rates_and_flags(daily_sel, selected_metric)

# ---------- A. dataset summary ----------
section("Dataset summary", "Whole October 2019 file, before any filters.")
c = st.columns(4)
kpi(c[0], "Events loaded", f"{summary['total_events']:,}", "rows after cleaning", "#64748B")
kpi(c[1], "Unique sessions", f"{summary['unique_sessions']:,}", "distinct session IDs", "#64748B")
kpi(c[2], "Date coverage", f"{summary['min_date']}", f"to {summary['max_date']} (UTC)", "#64748B")
kpi(c[3], "Event types", f"{len(summary['event_types'])}", ", ".join(summary["event_types"]), "#64748B")

with st.expander("Dataset and funnel definitions"):
    st.markdown(
        "- Source: [eCommerce Events History in Cosmetics Shop]"
        "(https://www.kaggle.com/datasets/mkechinov/ecommerce-events-history-in-cosmetics-shop) "
        "(collected by the Open CDP project, REES46 Marketing Platform).\n"
        "- A session reaches **View** on a product view, **Cart** on a cart event after a view, and "
        "**Purchase** on a purchase after that qualifying cart.\n"
        "- Brand/category filters calculate the sequence using events from the selected segment only.\n"
        "- `remove_from_cart` does not reset progress; purchases are not matched to a specific carted product.\n"
        "- Device, campaign, landing-page and checkout fields are not available.\n"
        "- IQR flags are statistical review cues, not explanations of cause."
    )

# ---------- B/C. funnel ----------
segment_label = "All sessions" if segment_type == "All sessions" else f"{segment_type}: {segment_value}"
section("Selected funnel view", f"First-view dates {start_date} to {end_date} · {segment_label} · {funnel_choice}")
k = st.columns(4)
kpi(k[0], "Viewed sessions", f"{counts['view']:,}", "reached View", PALETTE["view"])
kpi(k[1], "Cart sessions", f"{counts['cart']:,}", f"{counts['view_to_cart']:.1%} of viewed", PALETTE["cart"])
kpi(k[2], "Purchase sessions", f"{counts['purchase']:,}", f"{counts['cart_to_purchase']:.1%} of cart", PALETTE["purchase"])
kpi(k[3], funnel_choice, f"{counts[selected_metric]:.1%}", "selected conversion step", "#0F172A")

st.write("")
left, right = st.columns(2)
with left:
    st.plotly_chart(funnel_chart(counts), width="stretch")
with right:
    st.plotly_chart(daily_rate_chart(daily, selected_metric, funnel_choice), width="stretch")
    st.caption(f"IQR review threshold for the selected drop-off: **{upper_fence:.1%}**. "
               "Red circles mark days above it.")

# ---------- D. daily table with flags ----------
section("Daily conversion and drop-off", "Days above the IQR upper fence are marked for review, not explained.")
n_flag = int(daily["high_dropoff_flag"].sum())
if n_flag:
    flagged_days = ", ".join(d.strftime("%b %d") for d in daily.loc[daily["high_dropoff_flag"], "view_date"])
    st.markdown(f'<div class="note">⚠️ {n_flag} high-drop-off review flag(s): <b>{flagged_days}</b></div>',
                unsafe_allow_html=True)
else:
    st.markdown('<div class="note">No days exceed the IQR threshold for this selection.</div>', unsafe_allow_html=True)
table = daily[["view_date", "view_sessions", "cart_sessions", "purchase_sessions",
               "view_to_cart", "cart_to_purchase", "view_to_purchase", "selected_dropoff", "high_dropoff_flag"]].rename(columns={
    "view_date": "Date", "view_sessions": "Viewed", "cart_sessions": "Cart", "purchase_sessions": "Purchase",
    "view_to_cart": "View→Cart", "cart_to_purchase": "Cart→Purchase", "view_to_purchase": "View→Purchase",
    "selected_dropoff": f"Drop-off ({funnel_choice})", "high_dropoff_flag": "Review flag"})
st.dataframe(
    table, hide_index=True, width="stretch",
    column_config={
        "View→Cart": st.column_config.NumberColumn(format="percent"),
        "Cart→Purchase": st.column_config.NumberColumn(format="percent"),
        "View→Purchase": st.column_config.NumberColumn(format="percent"),
        f"Drop-off ({funnel_choice})": st.column_config.NumberColumn(format="percent"),
    },
)

# ---------- E. event analysis ----------
section("Raw event volume by calendar date", "Event rows grouped by their own date (different from the session-based funnel).")
vol = volume_all[(volume_all["segment_type"] == segment_type) & (volume_all["segment_value"] == segment_value)]
vol = vol[vol["event_date"].between(start_date, end_date) & vol["event_type"].isin(["view", "cart", "purchase"])]
if vol.empty:
    st.info("No events in the selected date range for this segment.")
else:
    st.plotly_chart(event_volume_chart(vol), width="stretch")
st.caption("The session funnel uses each session's first qualifying view date. "
           "The event-volume chart groups event rows by their own calendar date.")

st.markdown(
    '<div class="footer">Project: Website Funnel Drop-off Analyzer · Built with Python, Pandas, Plotly, Streamlit. '
    "Dataset: eCommerce Events History in Cosmetics Shop (Kaggle) by Open CDP / REES46 Marketing Platform. "
    "Observational data from one store in one month; the funnel does not show why users drop off.</div>",
    unsafe_allow_html=True,
)
