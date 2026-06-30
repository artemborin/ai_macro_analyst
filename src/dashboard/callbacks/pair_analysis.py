"""Callbacks for the Pair Analysis (Bivariate Regression) page."""

import numpy as np
import pandas as pd
from dash import Input, Output, callback
import plotly.graph_objects as go
import statsmodels.api as sm
from scipy import stats

from dashboard.theme import create_figure, COLORS, COLOR_SEQUENCE


@callback(
    Output("pair-scatter", "figure"),
    Output("pair-residuals", "figure"),
    Output("pair-zscore", "figure"),
    Output("pair-rolling-corr", "figure"),
    Output("pair-stats", "children"),
    Input("pair-x-select", "value"),
    Input("pair-y-select", "value"),
    Input("pair-window", "value"),
    Input("pair-options", "value"),
    Input("global-date-range", "start_date"),
    Input("global-date-range", "end_date"),
)
def update_pair(x_name, y_name, window, options, start, end):
    from dashboard.app import get_data_manager
    dm = get_data_manager()

    options = options or []
    use_log = "log" in options
    show_ci = "ci" in options

    empty = create_figure("Select series")
    if not x_name or not y_name:
        return empty, empty, empty, empty, "Select X and Y series."

    df = dm.get_series([x_name, y_name], start, end).dropna()
    if len(df) < 10:
        return empty, empty, empty, empty, "Not enough data points."

    x = df[x_name].values
    y = df[y_name].values
    dates = df.index

    if use_log:
        x = np.log(np.maximum(x, 1e-10))
        y = np.log(np.maximum(y, 1e-10))

    X = sm.add_constant(x)
    model = sm.OLS(y, X).fit()
    y_pred = model.predict(X)
    residuals = y - y_pred
    resid_std = residuals.std()

    # 1. Scatter + regression
    scatter_fig = create_figure(f"{y_name} vs {x_name}", height=400)

    date_nums = (dates - dates.min()).days
    scatter_fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers",
        marker=dict(
            color=date_nums, colorscale="Viridis", size=5, opacity=0.7,
            colorbar=dict(title="Days", tickvals=[date_nums.min(), date_nums.max()],
                          ticktext=[str(dates.min().date()), str(dates.max().date())]),
        ),
        name="Observations",
        text=[str(d.date()) for d in dates],
        hovertemplate=f"{x_name}: %{{x:.3f}}<br>{y_name}: %{{y:.3f}}<br>%{{text}}",
    ))

    x_line = np.linspace(x.min(), x.max(), 100)
    X_line = sm.add_constant(x_line)
    y_line = model.predict(X_line)
    scatter_fig.add_trace(go.Scatter(
        x=x_line, y=y_line, mode="lines",
        line=dict(color=COLORS["red"], width=2, dash="dash"),
        name=f"OLS: Y = {model.params[0]:.3f} + {model.params[1]:.3f}·X",
    ))

    if show_ci:
        pred = model.get_prediction(X_line)
        ci = pred.summary_frame(alpha=0.05)
        scatter_fig.add_trace(go.Scatter(
            x=np.concatenate([x_line, x_line[::-1]]),
            y=np.concatenate([ci["mean_ci_upper"].values, ci["mean_ci_lower"].values[::-1]]),
            fill="toself", fillcolor="rgba(199,81,70,0.1)",
            line=dict(width=0), name="95% CI", showlegend=True,
        ))

    scatter_fig.add_annotation(
        x=0.02, y=0.98, xref="paper", yref="paper", showarrow=False,
        text=f"R² = {model.rsquared:.3f} | p = {model.f_pvalue:.2e} | N = {len(x)}",
        font=dict(size=11, color=COLORS["navy"]),
        bgcolor="rgba(255,255,255,0.8)", xanchor="left", yanchor="top",
    )
    scatter_fig.update_layout(xaxis_title=x_name, yaxis_title=y_name)

    # 2. Residuals vs time
    resid_fig = create_figure("Residuals", height=400)
    colors = [COLORS["red"] if abs(r) > 2 * resid_std else COLORS["steel_blue"] for r in residuals]
    resid_fig.add_trace(go.Bar(
        x=dates, y=residuals, marker_color=colors, name="Residual",
    ))
    for mult, dash in [(1, "dot"), (2, "dash")]:
        for sign in [1, -1]:
            resid_fig.add_hline(
                y=sign * mult * resid_std, line_dash=dash,
                line_color=COLORS["slate"], line_width=1,
                annotation_text=f"{'+'if sign>0 else '-'}{mult}σ" if sign > 0 else None,
                annotation_position="top right",
            )
    resid_fig.update_layout(yaxis_title="Residual")

    # 3. Residual z-scores
    zscore_fig = create_figure("Residual Z-Score (rolling)", height=400)
    resid_series = pd.Series(residuals, index=dates)
    roll_mean = resid_series.rolling(window).mean()
    roll_std = resid_series.rolling(window).std()
    z = (resid_series - roll_mean) / roll_std

    zscore_fig.add_trace(go.Scatter(
        x=dates, y=z, mode="lines",
        line=dict(color=COLORS["navy"], width=1.5), name="Z-Score",
    ))
    for val in [-2, -1, 1, 2]:
        zscore_fig.add_hline(
            y=val, line_dash="dash", line_color=COLORS["slate"], line_width=1,
            annotation_text=f"{val:+d}σ" if val > 0 else None,
        )
    zscore_fig.add_hrect(y0=-2, y1=2, fillcolor="rgba(74,127,181,0.05)", line_width=0)
    zscore_fig.update_layout(yaxis_title="Z-Score")

    # 4. Rolling correlation
    corr_fig = create_figure("Rolling Correlation", height=400)
    x_series = pd.Series(x, index=dates)
    y_series = pd.Series(y, index=dates)
    for w, color, dash_style in [(60, COLORS["steel_blue"], "solid"), (window, COLORS["navy"], "solid")]:
        rc = x_series.rolling(w).corr(y_series)
        label = f"{w}d"
        if w == 60 and window == 60:
            continue
        corr_fig.add_trace(go.Scatter(
            x=dates, y=rc, mode="lines",
            line=dict(color=color, width=1.5, dash=dash_style), name=label,
        ))
    if window != 60:
        rc_60 = x_series.rolling(60).corr(y_series)
        corr_fig.add_trace(go.Scatter(
            x=dates, y=rc_60, mode="lines",
            line=dict(color=COLORS["steel_blue"], width=1, dash="dot"), name="60d",
        ))
    else:
        rc = x_series.rolling(60).corr(y_series)
        corr_fig.add_trace(go.Scatter(
            x=dates, y=rc, mode="lines",
            line=dict(color=COLORS["navy"], width=1.5), name="60d",
        ))
    corr_fig.add_hline(y=0, line_dash="solid", line_color=COLORS["slate"], line_width=0.5)
    corr_fig.update_layout(yaxis_title="Correlation", yaxis_range=[-1.05, 1.05])

    # 5. Stats text
    jb_stat, jb_p = stats.jarque_bera(residuals)[:2]
    dw = sm.stats.stattools.durbin_watson(residuals)
    stats_text = (
        f"OLS Regression: {y_name} = {model.params[0]:.4f} + {model.params[1]:.4f} × {x_name}\n"
        f"─────────────────────────────────────────\n"
        f"R²:              {model.rsquared:.4f}\n"
        f"Adj. R²:         {model.rsquared_adj:.4f}\n"
        f"F-statistic:     {model.fvalue:.2f}  (p = {model.f_pvalue:.2e})\n"
        f"N observations:  {model.nobs:.0f}\n"
        f"─────────────────────────────────────────\n"
        f"Coefficient      Estimate    Std Err    t-stat     p-value\n"
        f"const            {model.params[0]:>10.4f}  {model.bse[0]:>9.4f}  {model.tvalues[0]:>8.2f}  {model.pvalues[0]:>10.2e}\n"
        f"{x_name:<16s} {model.params[1]:>10.4f}  {model.bse[1]:>9.4f}  {model.tvalues[1]:>8.2f}  {model.pvalues[1]:>10.2e}\n"
        f"─────────────────────────────────────────\n"
        f"Durbin-Watson:   {dw:.3f}\n"
        f"Jarque-Bera:     {jb_stat:.2f}  (p = {jb_p:.4f})\n"
        f"Residual Std:    {resid_std:.4f}\n"
    )

    return scatter_fig, resid_fig, zscore_fig, corr_fig, stats_text
