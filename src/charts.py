"""Plotly charts."""
import plotly.express as px
import plotly.graph_objects as go

from .style import PALETTE

LAYOUT = dict(template="plotly_white", font=dict(family="sans-serif", color=PALETTE["ink"]),
              margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=-0.2))


def funnel_chart(counts: dict):
    fig = go.Figure(go.Funnel(
        y=["View", "Cart after view", "Purchase after cart"],
        x=[counts["view"], counts["cart"], counts["purchase"]],
        textinfo="value+percent initial",
        marker={"color": [PALETTE["view"], PALETTE["cart"], PALETTE["purchase"]]},
        hovertemplate="%{y}<br>%{x:,} sessions<extra></extra>",
    ))
    fig.update_layout(title="Sessions reaching each stage", **LAYOUT)
    return fig


def daily_rate_chart(daily, metric: str, label: str):
    fig = px.line(daily, x="view_date", y=metric, markers=True,
                  title=f"Daily {label.lower()} conversion",
                  labels={"view_date": "Session first-view date", metric: "Conversion rate"},
                  color_discrete_sequence=[PALETTE["view"]])
    fig.update_yaxes(tickformat=".0%")
    flagged = daily.loc[daily["high_dropoff_flag"]]
    if not flagged.empty:
        fig.add_scatter(
            x=flagged["view_date"], y=flagged[metric], mode="markers",
            name="High drop-off review flag",
            marker={"color": PALETTE["flag"], "size": 13, "symbol": "circle-open", "line": {"width": 2}},
            customdata=flagged[["selected_dropoff"]],
            hovertemplate="%{x}<br>Conversion: %{y:.1%}<br>Drop-off: %{customdata[0]:.1%}<extra></extra>",
        )
    fig.update_layout(**LAYOUT)
    return fig


def event_volume_chart(vol):
    colors = {"view": PALETTE["view"], "cart": PALETTE["cart"], "purchase": PALETTE["purchase"]}
    fig = px.line(vol, x="event_date", y="events", color="event_type", markers=True,
                  title="Recorded product event counts (calendar date, UTC)",
                  labels={"event_date": "Event calendar date", "events": "Event rows", "event_type": "Event type"},
                  color_discrete_map=colors)
    fig.update_layout(**LAYOUT)
    return fig
