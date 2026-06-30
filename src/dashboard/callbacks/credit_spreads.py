"""Callbacks for the Credit Spread Decomposition page."""

from dash import Input, Output, callback
import plotly.graph_objects as go

from dashboard.theme import create_figure, add_threshold_bands, COLORS


@callback(
    Output("credit-hy-ig", "figure"),
    Output("credit-differential", "figure"),
    Output("credit-refi-cost", "figure"),
    Input("global-date-range", "start_date"),
    Input("global-date-range", "end_date"),
)
def update_credit_spreads(start, end):
    from dashboard.app import get_data_manager
    dm = get_data_manager()

    # Panel 1: HY OAS + IG OAS
    hy_ig_fig = create_figure("HY OAS & IG OAS", height=400)
    df = dm.get_series(["hy_oas", "ig_oas"], start, end)
    if not df.empty:
        hy_ig_fig.add_trace(go.Scatter(
            x=df.index, y=df["hy_oas"], name="HY OAS",
            line=dict(color=COLORS["navy"], width=2),
        ))
        hy_ig_fig.add_trace(go.Scatter(
            x=df.index, y=df["ig_oas"], name="IG OAS",
            line=dict(color=COLORS["steel_blue"], width=2), yaxis="y2",
        ))
        hy_thresh = dm.get_thresholds("hy_oas")
        if hy_thresh:
            add_threshold_bands(hy_ig_fig, hy_thresh, data_max=df["hy_oas"].max())
        hy_ig_fig.update_layout(
            yaxis=dict(title="HY OAS (%)"),
            yaxis2=dict(title="IG OAS (%)", overlaying="y", side="right", gridcolor="rgba(0,0,0,0)"),
        )

    # Panel 2: HY-IG spread
    diff_fig = create_figure("HY–IG Spread Differential", height=400)
    df2 = dm.get_series(["hy_ig_spread"], start, end)
    if not df2.empty:
        diff_fig.add_trace(go.Scatter(
            x=df2.index, y=df2["hy_ig_spread"], name="HY–IG Spread",
            line=dict(color=COLORS["navy"], width=2),
            fill="tozeroy", fillcolor="rgba(27,42,74,0.08)",
        ))
        thresh = dm.get_thresholds("hy_ig_spread")
        if thresh:
            add_threshold_bands(diff_fig, thresh, data_max=df2["hy_ig_spread"].max())
        diff_fig.update_layout(yaxis_title="Spread (%)")

    # Panel 3: All-in refinancing cost
    refi_fig = create_figure("All-In HY Cost = Treasury 10Y + HY OAS (refinancing window)", height=400)
    df3 = dm.get_series(["all_in_hy_cost", "treasury_10y", "hy_oas"], start, end)
    if not df3.empty:
        refi_fig.add_trace(go.Scatter(
            x=df3.index, y=df3["all_in_hy_cost"], name="All-In Cost",
            line=dict(color=COLORS["navy"], width=2.5),
        ))
        refi_fig.add_trace(go.Scatter(
            x=df3.index, y=df3["treasury_10y"], name="Treasury 10Y",
            line=dict(color=COLORS["steel_blue"], width=1, dash="dot"),
            fill="tozeroy", fillcolor="rgba(74,127,181,0.05)",
        ))
        refi_fig.add_trace(go.Scatter(
            x=df3.index, y=df3["all_in_hy_cost"], name="HY OAS (stacked)",
            line=dict(width=0), showlegend=False,
            fill="tonexty", fillcolor="rgba(27,42,74,0.08)",
        ))
        thresh = dm.get_thresholds("all_in_hy_cost")
        if thresh:
            add_threshold_bands(refi_fig, thresh, data_max=df3["all_in_hy_cost"].max())
        refi_fig.update_layout(yaxis_title="All-In Yield (%)")

    return hy_ig_fig, diff_fig, refi_fig
