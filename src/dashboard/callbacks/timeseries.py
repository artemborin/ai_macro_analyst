"""Callbacks for the Timeseries Explorer page."""

import numpy as np
from dash import Input, Output, State, callback, dcc, html
import plotly.graph_objects as go

from dashboard.theme import create_figure, add_threshold_bands, COLOR_SEQUENCE, CARD_STYLE
from dashboard.export import fig_to_html_bytes


@callback(
    Output("ts-chart", "figure"),
    Output("ts-individual-grid", "children"),
    Input("ts-series-select", "value"),
    Input("ts-options", "value"),
    Input("global-date-range", "start_date"),
    Input("global-date-range", "end_date"),
)
def update_timeseries(selected, options, start, end):
    from dashboard.app import get_data_manager
    dm = get_data_manager()

    if not selected:
        return create_figure("Select a series"), []

    options = options or []
    normalize = "normalize" in options
    dual_y = "dual_y" in options
    show_thresh = "thresholds" in options

    df = dm.get_series(selected, start, end)
    if df.empty:
        return create_figure("No data available"), []

    title = ", ".join(selected)
    fig = create_figure(title, height=500)

    plot_df = df.copy()
    if normalize:
        first_valid = plot_df.apply(lambda s: s.dropna().iloc[0] if not s.dropna().empty else np.nan)
        plot_df = plot_df / first_valid * 100

    for i, col in enumerate(plot_df.columns):
        yaxis = "y2" if dual_y and i > 0 else "y"
        fig.add_trace(go.Scatter(
            x=plot_df.index, y=plot_df[col],
            name=col,
            line=dict(color=COLOR_SEQUENCE[i % len(COLOR_SEQUENCE)], width=2),
            yaxis=yaxis,
        ))

    if dual_y and len(selected) > 1:
        fig.update_layout(
            yaxis2=dict(
                overlaying="y",
                side="right",
                gridcolor="rgba(0,0,0,0)",
                showline=True,
            ),
        )

    if show_thresh and not normalize and len(selected) == 1:
        thresholds = dm.get_thresholds(selected[0])
        if thresholds:
            add_threshold_bands(fig, thresholds, data_max=df[selected[0]].max())

    fig.update_layout(
        xaxis=dict(rangeslider=dict(visible=True), type="date"),
    )

    # Individual plots grid (only when >1 series selected)
    grid_children = []
    if len(selected) > 1:
        cards = []
        for i, col in enumerate(selected):
            if col not in df.columns:
                continue
            s = df[col].dropna()
            if s.empty:
                continue
            mini = create_figure(col, height=300, show_source=False)
            mini.add_trace(go.Scatter(
                x=s.index, y=s, mode="lines",
                line=dict(color=COLOR_SEQUENCE[i % len(COLOR_SEQUENCE)], width=1.5),
                name=col, showlegend=False,
            ))
            if show_thresh:
                thresholds = dm.get_thresholds(col)
                if thresholds:
                    add_threshold_bands(mini, thresholds, data_max=s.max())
            cards.append(
                html.Div(
                    dcc.Graph(figure=mini, config={"displayModeBar": False}),
                    style={"width": "50%", "display": "inline-block", "verticalAlign": "top"},
                )
            )
        if cards:
            grid_children = [html.Div(cards, style=CARD_STYLE)]

    return fig, grid_children


@callback(
    Output("ts-download", "data"),
    Input("ts-export-html", "n_clicks"),
    State("ts-chart", "figure"),
    prevent_initial_call=True,
)
def export_ts_html(n_clicks, figure):
    if not figure:
        return None
    fig = go.Figure(figure)
    html_bytes = fig_to_html_bytes(fig)
    return dcc.send_bytes(html_bytes, "timeseries.html")
