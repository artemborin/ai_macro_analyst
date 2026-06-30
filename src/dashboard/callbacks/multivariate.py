"""Callbacks for the Multivariate Regression page."""

import numpy as np
import pandas as pd
from dash import Input, Output, callback
import plotly.graph_objects as go
import statsmodels.api as sm
from statsmodels.stats.outliers_influence import variance_inflation_factor
from scipy import stats

from dashboard.theme import create_figure, COLORS, COLOR_SEQUENCE


@callback(
    Output("mv-actual-fitted", "figure"),
    Output("mv-residuals", "figure"),
    Output("mv-coefficients", "figure"),
    Output("mv-stats", "children"),
    Input("mv-target", "value"),
    Input("mv-regressors", "value"),
    Input("mv-zscore-window", "value"),
    Input("global-date-range", "start_date"),
    Input("global-date-range", "end_date"),
)
def update_multivariate(target, regressors, zscore_window, start, end):
    from dashboard.app import get_data_manager
    dm = get_data_manager()

    empty = create_figure("Select target and regressors")
    if not target or not regressors or len(regressors) < 1:
        return empty, empty, empty, "Select a target and at least one regressor."

    regressors = [r for r in regressors if r != target]
    if not regressors:
        return empty, empty, empty, "Regressors must differ from target."

    all_cols = [target] + regressors
    df = dm.get_series(all_cols, start, end).dropna()
    if len(df) < len(regressors) + 10:
        return empty, empty, empty, "Not enough data points for this regression."

    y = df[target].values
    X = df[regressors].values
    dates = df.index

    X_const = sm.add_constant(X)
    model = sm.OLS(y, X_const).fit()
    y_pred = model.predict(X_const)
    residuals = y - y_pred
    resid_std = residuals.std()

    # 1. Actual vs Fitted
    af_fig = create_figure(f"{target}: Actual vs Fitted", height=450)
    af_fig.add_trace(go.Scatter(
        x=dates, y=y, mode="lines",
        line=dict(color=COLORS["navy"], width=2), name="Actual",
    ))
    af_fig.add_trace(go.Scatter(
        x=dates, y=y_pred, mode="lines",
        line=dict(color=COLORS["red"], width=1.5, dash="dash"), name="Fitted",
    ))
    af_fig.add_trace(go.Scatter(
        x=np.concatenate([dates, dates[::-1]]),
        y=np.concatenate([y, y_pred[::-1]]),
        fill="toself", fillcolor="rgba(74,127,181,0.08)",
        line=dict(width=0), name="Gap", showlegend=False,
    ))
    af_fig.add_annotation(
        x=0.02, y=0.98, xref="paper", yref="paper", showarrow=False,
        text=f"R² = {model.rsquared:.3f} | Adj R² = {model.rsquared_adj:.3f} | F = {model.fvalue:.1f}",
        font=dict(size=11, color=COLORS["navy"]),
        bgcolor="rgba(255,255,255,0.8)", xanchor="left", yanchor="top",
    )
    af_fig.update_layout(yaxis_title=target)

    # 2. Residuals + z-scores
    resid_fig = create_figure("Residuals & Z-Score", height=400)
    resid_series = pd.Series(residuals, index=dates)
    roll_mean = resid_series.rolling(zscore_window).mean()
    roll_std_r = resid_series.rolling(zscore_window).std()
    z = (resid_series - roll_mean) / roll_std_r

    resid_fig.add_trace(go.Bar(
        x=dates, y=residuals,
        marker_color=[COLORS["red"] if abs(r) > 2 * resid_std else COLORS["steel_blue"] for r in residuals],
        name="Residual", yaxis="y",
    ))
    resid_fig.add_trace(go.Scatter(
        x=dates, y=z, mode="lines",
        line=dict(color=COLORS["amber"], width=2), name="Z-Score", yaxis="y2",
    ))
    for mult in [1, 2]:
        for sign in [1, -1]:
            resid_fig.add_hline(y=sign * mult * resid_std, line_dash="dot", line_color=COLORS["slate"], line_width=0.5)
    resid_fig.update_layout(
        yaxis=dict(title="Residual"),
        yaxis2=dict(title="Z-Score", overlaying="y", side="right", range=[-4, 4]),
    )

    # 3. Standardized coefficients
    coeff_fig = create_figure("Standardized Coefficients (Beta)", height=400)
    x_stds = df[regressors].std().values
    y_std = df[target].std()
    betas = model.params[1:] * x_stds / y_std

    sorted_idx = np.argsort(np.abs(betas))[::-1]
    sorted_names = [regressors[i] for i in sorted_idx]
    sorted_betas = betas[sorted_idx]

    bar_colors = [COLORS["green"] if b > 0 else COLORS["red"] for b in sorted_betas]
    coeff_fig.add_trace(go.Bar(
        x=sorted_names, y=sorted_betas,
        marker_color=bar_colors, name="Beta",
        text=[f"{b:.3f}" for b in sorted_betas], textposition="outside",
    ))
    coeff_fig.update_layout(yaxis_title="Standardized β", xaxis_title="Regressor")

    # 4. Stats
    vif_data = []
    for i in range(X.shape[1]):
        try:
            vif_val = variance_inflation_factor(X_const, i + 1)
        except Exception:
            vif_val = np.nan
        vif_data.append(vif_val)

    jb_stat, jb_p = stats.jarque_bera(residuals)[:2]
    dw = sm.stats.stattools.durbin_watson(residuals)

    lines = [
        f"Multivariate OLS: {target} ~ {' + '.join(regressors)}",
        "═" * 70,
        f"R²: {model.rsquared:.4f}    Adj R²: {model.rsquared_adj:.4f}    F: {model.fvalue:.2f} (p={model.f_pvalue:.2e})",
        f"N: {model.nobs:.0f}    Durbin-Watson: {dw:.3f}    Jarque-Bera: {jb_stat:.2f} (p={jb_p:.4f})",
        "",
        f"{'Variable':<20s} {'Coeff':>10s} {'Std Err':>10s} {'t-stat':>10s} {'p-value':>12s} {'Beta':>8s} {'VIF':>8s}",
        "─" * 70,
        f"{'const':<20s} {model.params[0]:>10.4f} {model.bse[0]:>10.4f} {model.tvalues[0]:>10.2f} {model.pvalues[0]:>12.2e} {'—':>8s} {'—':>8s}",
    ]
    for j, name in enumerate(regressors):
        p_idx = j + 1
        vif_str = f"{vif_data[j]:.1f}" if not np.isnan(vif_data[j]) else "—"
        lines.append(
            f"{name:<20s} {model.params[p_idx]:>10.4f} {model.bse[p_idx]:>10.4f} "
            f"{model.tvalues[p_idx]:>10.2f} {model.pvalues[p_idx]:>12.2e} {betas[j]:>8.3f} {vif_str:>8s}"
        )
    lines.append("─" * 70)

    vif_warn = [regressors[i] for i in range(len(regressors)) if not np.isnan(vif_data[i]) and vif_data[i] > 5]
    if vif_warn:
        lines.append(f"⚠ High VIF (>5): {', '.join(vif_warn)} — potential multicollinearity")

    return af_fig, resid_fig, coeff_fig, "\n".join(lines)
