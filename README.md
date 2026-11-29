# 📊 Website Funnel Drop-off Analyzer

Interactive Streamlit dashboard for a session-based **View → Cart → Purchase** funnel using October 2019 events from an online cosmetics store.

**Live app:** _add your Streamlit URL here after deploying_

## What it shows
- **Dataset summary:** total events, unique sessions, date coverage, event types
- **Filters:** first-view date range · conversion step (View→Cart, Cart→Purchase, View→Purchase) · segment (All / Brand / Category)
- **Funnel:** viewed / cart / purchase sessions, conversion %, Plotly funnel chart
- **Daily conversion & drop-off** with an IQR upper fence and high-drop-off review flags
- **Raw event volume** by calendar date and event type

## Funnel definition (unchanged from the original project)
1. A session reaches **View** when a product view occurs.
2. It reaches **Cart** when a cart event occurs after a view.
3. It reaches **Purchase** when a purchase occurs after that qualifying cart.

Limitations: `remove_from_cart` does not reset progress; purchases are not matched to a specific carted product; brand/category views use only events of the selected segment; IQR flags are review cues, not causes; one store, one month, no device/campaign/checkout fields.

## How the 482 MB CSV was made deployable
GitHub rejects files over 100 MB, so the raw CSV is **not** in this repo. `scripts/preprocess_data.py` runs the original funnel logic once, locally, and saves exactly what the dashboard needs:

| File | Content | Size |
|---|---|---|
| `data/processed/daily_funnel.parquet` | view / cart / purchase session counts per first-view date for All, every brand, every category | ~26 KB |
| `data/processed/event_volume.parquet` | raw event rows per date × event type × segment | ~45 KB |
| `data/processed/dataset_summary.json` | total events, unique sessions, dates, event types | <1 KB |

Because the dashboard only sums session counts per date, these tables give the **same numbers** as the raw data (verified below).

### Verification
`scripts/validate_processed_data.py` re-runs the original calculation on the raw CSV and compares it to the processed files. Latest run: **194/194 checks passed** on All sessions plus 37 sampled brand/category segments (top-5 brands, top-5 categories, "Unknown", and a random sample), covering total events, unique sessions, date coverage, event types, daily viewed/cart/purchase sessions, IQR fences and flags for all three conversion steps, and raw event volume. Segments not in the sample were **not individually verified**; they use the same code path. Headline totals: 826,147 viewed → 178,396 cart (21.6%) → 19,414 purchase (10.9% of cart; 2.3% overall), matching the original README.

## Run locally
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
streamlit run app.py
```

## Re-create the processed data (optional)
Download `2019-Oct.csv` from [Kaggle](https://www.kaggle.com/datasets/mkechinov/ecommerce-events-history-in-cosmetics-shop), then:
```bash
python scripts/preprocess_data.py --csv path/to/2019-Oct.csv
python scripts/validate_processed_data.py --csv path/to/2019-Oct.csv
```

## Deploy on Streamlit Community Cloud (free)
1. Push this folder to its own GitHub repo (public).
2. Go to https://share.streamlit.io → sign in with GitHub → **Create app**.
3. Choose the repo, branch `main`, main file `app.py` → **Deploy**.
4. Updating: commit and push to GitHub; the app redeploys automatically.

## Structure
```
app.py                       dashboard
src/                         data loading, metrics (IQR), charts, styling
data/processed/              small files the app reads
scripts/                     preprocess + validate
docs/                        original notebook and original app.py
.streamlit/config.toml       theme
```

## Attribution
Dataset: [eCommerce Events History in Cosmetics Shop](https://www.kaggle.com/datasets/mkechinov/ecommerce-events-history-in-cosmetics-shop), collected by the Open CDP project; please credit the dataset and REES46 Marketing Platform.
