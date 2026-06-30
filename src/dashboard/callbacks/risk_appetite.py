"""Callbacks for the Risk Appetite Dashboard page."""

import numpy as np
import pandas as pd
from dash import Input, Output, callback
import plotly.graph_objects as go

from dashboard.theme import create_figure, add_threshold_bands, COLORS


def _mini_chart(dm, series_name, title, start, end, thresholds=None, invert_drawdown=False):
    fig = create_figure(title, height=280, show_source=False)
    df = dm.get_series([series_name], start, end)
    if df.empty:
        return fig

    s = df[series_name]
    fig.add_trace(go.Scatter(
        x=s.index, y=s, mode="lines",
        line=dict(color=COLORS["navy"], width=1.5), name=series_name,
    ))

    if invert_drawdown:
        running_max = s.expanding().max()
        drawdown = (s - running_max) / running_max * 100
        fig.add_trace(go.Scatter(
            x=s.index, y=drawdown, mode="lines",
            line=dict(color=COLORS["red"], width=1), name="Drawdown %",
            fill="tozeroy", fillcolor="rgba(199,81,70,0.1)", yaxis="y2",
        ))
        fig.update_layout(yaxis2=dict(
            title="Drawdown %", overlaying="y", side="right",
            gridcolor="rgba(0,0,0,0)", range=[-50, 5],
        ))

    if thresholds:
        add_threshold_bands(fig, thresholds, data_max=s.max())

    return fig


@callback(
    Output("risk-composite", "figure"),
    Output("risk-vix", "figure"),
    Output("risk-hy-oas", "figure"),
    Output("risk-sp500", "figure"),
    Output("risk-gold", "figure"),
    Output("risk-dxy", "figure"),
    Input("global-date-range", "start_date"),
    Input("global-date-range", "end_date"),
)
def update_risk_appetite(start, end):
    from dashboard.app import get_data_manager
    dm = get_data_manager()

    # Composite risk appetite z-score
    comp_fig = create_figure("Risk Appetite Composite — avg z-score of (−VIX, −HY OAS, +S&P 500 1m ret)", height=350)
    df = dm.get_series(["vix", "hy_oas", "sp500"], start, end).dropna()
    if not df.empty:
        vix_z = (df["vix"] - df["vix"].rolling(252).mean()) / df["vix"].rolling(252).std()
        hy_z = (df["hy_oas"] - df["hy_oas"].rolling(252).mean()) / df["hy_oas"].rolling(252).std()
        sp_ret = df["sp500"].pct_change(21)
        sp_z = (sp_ret - sp_ret.rolling(252).mean()) / sp_ret.rolling(252).std()
        composite = (-vix_z + -hy_z + sp_z) / 3

        colors = [COLORS["green"] if v > 0 else COLORS["red"] for v in composite]
        comp_fig.add_trace(go.Bar(
            x=df.index, y=composite, marker_color=colors, name="Risk Appetite",
        ))
        comp_fig.add_hline(y=0, line_color=COLORS["slate"], line_width=1)
        for val in [-1, -2, 1, 2]:
            comp_fig.add_hline(y=val, line_dash="dot", line_color=COLORS["slate"], line_width=0.5)
        comp_fig.update_layout(yaxis_title="Z-Score (+ = risk-on)")

    vix_fig = _mini_chart(dm, "vix", "VIX", start, end, dm.get_thresholds("vix"))
    hy_fig = _mini_chart(dm, "hy_oas", "HY OAS", start, end, dm.get_thresholds("hy_oas"))
    sp_fig = _mini_chart(dm, "sp500", "S&P 500", start, end, invert_drawdown=True)
    gold_fig = _mini_chart(dm, "gold", "Gold", start, end)
    dxy_fig = _mini_chart(dm, "dxy", "DXY — US Dollar Index", start, end)

    return comp_fig, vix_fig, hy_fig, sp_fig, gold_fig, dxy_fig
