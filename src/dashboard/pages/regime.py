"""Regime Heatmap + Z-Score Explorer page layout."""

from dash import dcc, html
from dashboard.theme import CARD_STYLE, COLORS


def _series_options():
    from dashboard.app import get_data_manager
    dm = get_data_manager()
    options = []
    for cat, series in dm.list_series().items():
        for s in series:
            options.append({"label": f"{s}  ({cat})", "value": s})
    return options


def layout():
    return html.Div([
        html.H2("Regime & Z-Scores", style={"color": COLORS["navy"], "marginBottom": "20px"}),
        html.Div([
            html.Div([
                html.Label("Z-Score Lookback", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Dropdown(
                    id="regime-window",
                    options=[
                        {"label": "3 months (63d)", "value": 63},
                        {"label": "6 months (126d)", "value": 126},
                        {"label": "1 year (252d)", "value": 252},
                    ],
                    value=252,
                    clearable=False,
                    style={"width": "200px"},
                ),
            ], style={"marginRight": "24px"}),
            html.Div([
                html.Label("Z-Score Detail Series", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Dropdown(id="regime-detail-series", options=_series_options(), value="hy_oas", clearable=False, style={"width": "300px"}),
            ]),
        ], style={"display": "flex", "alignItems": "flex-start", "marginBottom": "16px"}),
        html.Div([
            dcc.Graph(id="regime-heatmap", config={"displayModeBar": True}),
        ], style=CARD_STYLE),
        html.Div([
            dcc.Graph(id="regime-zscore-detail", config={"displayModeBar": True}),
        ], style=CARD_STYLE),
    ])
