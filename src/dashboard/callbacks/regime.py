"""Callbacks for the Regime Heatmap + Z-Score Explorer page."""

import numpy as np
import pandas as pd
from dash import Input, Output, callback
import plotly.graph_objects as go

from dashboard.theme import create_figure, COLORS

REGIME_SERIES = [
    "treasury_2y", "treasury_5y", "treasury_10y", "treasury_30y",
    "yield_curve_10y2y", "fed_funds_rate",
    "hy_oas", "ig_oas", "hy_ig_spread",
    "financial_stress_index", "vix",
    "sp500", "hyg", "oil_wti", "gold", "dxy",
    "breakeven_5y", "breakeven_10y",
    "all_in_hy_cost",
]


@callback(
    Output("regime-heatmap", "figure"),
    Output("regime-zscore-detail", "figure"),
    Input("regime-window", "value"),
    Input("regime-detail-series", "value"),
    Input("global-date-range", "start_date"),
    Input("global-date-range", "end_date"),
)
def update_regime(window, detail_series, start, end):
    from dashboard.app import get_data_manager
    dm = get_data_manager()

    available = [s for s in REGIME_SERIES if s in dm.get_series([s]).columns]
    df = dm.get_series(available, start, end)

    # Heatmap
    heatmap_fig = create_figure("Regime Heatmap — Current State", height=max(500, len(available) * 28))

    if not df.empty and len(df) > window:
        latest = df.iloc[-1]
        change_1m = df.iloc[-1] - df.iloc[-min(21, len(df) - 1)]

        pct_1y = []
        zscore_vals = []
        for col in available:
            s = df[col].dropna()
            lookback_1y = s.tail(252)
            if len(lookback_1y) > 10:
                pct_1y.append((s.iloc[-1] >= lookback_1y).sum() / len(lookback_1y) * 100)
            else:
                pct_1y.append(np.nan)

            lookback = s.tail(window)
            if len(lookback) > 10:
                z = (s.iloc[-1] - lookback.mean()) / lookback.std() if lookback.std() > 0 else 0
                zscore_vals.append(z)
            else:
                zscore_vals.append(np.nan)

        pct_full = []
        for col in available:
            s = df[col].dropna()
            if len(s) > 10:
                pct_full.append((s.iloc[-1] >= s).sum() / len(s) * 100)
            else:
                pct_full.append(np.nan)

        col_labels = ["Current", "1M Chg", "Pctl (1Y)", "Pctl (All)", "Z-Score"]
        z_matrix = []
        text_matrix = []
        for i, col in enumerate(available):
            inverted = dm.is_inverted(col)
            pct_1y_val = pct_1y[i]
            pct_all_val = pct_full[i]
            if inverted:
                display_pct_1y = 100 - pct_1y_val if not np.isnan(pct_1y_val) else np.nan
                display_pct_all = 100 - pct_all_val if not np.isnan(pct_all_val) else np.nan
                display_z = -zscore_vals[i] if not np.isnan(zscore_vals[i]) else np.nan
            else:
                display_pct_1y = pct_1y_val
                display_pct_all = pct_all_val
                display_z = zscore_vals[i]

            z_row = [50, 50, display_pct_1y, display_pct_all, 50 + display_z * 15 if not np.isnan(display_z) else 50]
            text_row = [
                f"{latest[col]:.2f}" if not np.isnan(latest[col]) else "—",
                f"{change_1m[col]:+.2f}" if col in change_1m.index and not np.isnan(change_1m[col]) else "—",
                f"{pct_1y_val:.0f}%" if not np.isnan(pct_1y_val) else "—",
                f"{pct_all_val:.0f}%" if not np.isnan(pct_all_val) else "—",
                f"{zscore_vals[i]:+.2f}" if not np.isnan(zscore_vals[i]) else "—",
            ]
            z_matrix.append(z_row)
            text_matrix.append(text_row)

        colorscale = [
            [0, "#1B4F72"],
            [0.25, "#7FB3D8"],
            [0.5, "#FFFFFF"],
            [0.75, "#E8A087"],
            [1.0, "#C0392B"],
        ]

        heatmap_fig.add_trace(go.Heatmap(
            z=z_matrix,
            x=col_labels,
            y=available,
            text=text_matrix,
            texttemplate="%{text}",
            textfont=dict(size=11),
            colorscale=colorscale,
            showscale=False,
            zmin=0, zmax=100,
            hovertemplate="%{y}: %{text}<extra></extra>",
        ))
        heatmap_fig.update_layout(
            yaxis=dict(autorange="reversed"),
            xaxis=dict(side="top"),
        )

    # Z-Score detail
    zscore_fig = create_figure(f"Rolling Z-Score: {detail_series} ({window}d)", height=400)
    if detail_series:
        s = dm.get_series([detail_series], start, end)
        if not s.empty:
            vals = s[detail_series].dropna()
            roll_mean = vals.rolling(window).mean()
            roll_std = vals.rolling(window).std()
            z = (vals - roll_mean) / roll_std

            zscore_fig.add_trace(go.Scatter(
                x=z.index, y=z, mode="lines",
                line=dict(color=COLORS["navy"], width=1.5), name="Z-Score",
            ))

            extreme_up = z[z > 2]
            extreme_down = z[z < -2]
            if not extreme_up.empty:
                zscore_fig.add_trace(go.Scatter(
                    x=extreme_up.index, y=extreme_up, mode="markers",
                    marker=dict(color=COLORS["red"], size=6), name=">2σ", showlegend=True,
                ))
            if not extreme_down.empty:
                zscore_fig.add_trace(go.Scatter(
                    x=extreme_down.index, y=extreme_down, mode="markers",
                    marker=dict(color=COLORS["steel_blue"], size=6), name="<-2σ", showlegend=True,
                ))

            for val in [-2, -1, 1, 2]:
                zscore_fig.add_hline(y=val, line_dash="dash", line_color=COLORS["slate"], line_width=0.5)
            zscore_fig.add_hrect(y0=-1, y1=1, fillcolor="rgba(74,127,181,0.04)", line_width=0)
            zscore_fig.update_layout(yaxis_title="Z-Score")

    return heatmap_fig, zscore_fig
