"""Callbacks for the Yield Curve page."""

import pandas as pd
from dash import Input, Output, callback
import plotly.graph_objects as go

from dashboard.theme import create_figure, COLORS, COLOR_SEQUENCE

TENORS = ["treasury_2y", "treasury_5y", "treasury_10y", "treasury_30y"]
TENOR_LABELS = ["2Y", "5Y", "10Y", "30Y"]


def _get_curve_at_date(dm, date_str):
    if not date_str:
        return None
    df = dm.get_series(TENORS)
    if df.empty:
        return None
    dt = pd.Timestamp(date_str)
    idx = df.index.get_indexer([dt], method="ffill")[0]
    if idx < 0:
        return None
    row = df.iloc[idx]
    return row.values, df.index[idx]


@callback(
    Output("curve-overlay", "figure"),
    Output("curve-change", "figure"),
    Input("curve-date-1", "date"),
    Input("curve-date-2", "date"),
    Input("curve-date-3", "date"),
    Input("curve-date-4", "date"),
    Input("curve-date-5", "date"),
)
def update_yield_curve(d1, d2, d3, d4, d5):
    from dashboard.app import get_data_manager
    dm = get_data_manager()

    dates = [d for d in [d1, d2, d3, d4, d5] if d]

    overlay_fig = create_figure("Yield Curve Snapshots", height=450)
    change_fig = create_figure("Curve Change (bps vs first date)", height=450)

    if not dates:
        return overlay_fig, change_fig

    curves = []
    for date_str in dates:
        result = _get_curve_at_date(dm, date_str)
        if result:
            curves.append(result)

    if not curves:
        return overlay_fig, change_fig

    for i, (values, actual_date) in enumerate(curves):
        overlay_fig.add_trace(go.Scatter(
            x=TENOR_LABELS, y=values,
            mode="lines+markers",
            line=dict(color=COLOR_SEQUENCE[i % len(COLOR_SEQUENCE)], width=2.5),
            marker=dict(size=8),
            name=str(actual_date.date()),
        ))

    if len(curves) > 1:
        base_values = curves[0][0]
        for i in range(1, len(curves)):
            diff_bps = (curves[i][0] - base_values) * 100
            change_fig.add_trace(go.Bar(
                x=TENOR_LABELS, y=diff_bps,
                name=f"{curves[i][1].date()} vs {curves[0][1].date()}",
                marker_color=COLOR_SEQUENCE[i % len(COLOR_SEQUENCE)],
            ))
        change_fig.update_layout(yaxis_title="Change (bps)", barmode="group")
    else:
        change_fig.add_annotation(
            x=0.5, y=0.5, xref="paper", yref="paper",
            text="Select at least 2 dates to see changes",
            showarrow=False, font=dict(size=14, color=COLORS["slate"]),
        )

    overlay_fig.update_layout(xaxis_title="Tenor", yaxis_title="Yield (%)")

    return overlay_fig, change_fig
