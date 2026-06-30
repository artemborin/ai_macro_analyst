"""Multivariate Regression page layout."""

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
    opts = _series_options()
    return html.Div([
        html.H2("Multivariate Regression", style={"color": COLORS["navy"], "marginBottom": "20px"}),
        html.Div([
            html.Div([
                html.Label("Target (Y)", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Dropdown(id="mv-target", options=opts, value="hy_oas", clearable=False),
            ], style={"flex": "1", "marginRight": "16px"}),
            html.Div([
                html.Label("Regressors (X₁, X₂, ...)", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Dropdown(id="mv-regressors", options=opts, value=["vix", "treasury_10y", "sp500"], multi=True),
            ], style={"flex": "2", "marginRight": "16px"}),
            html.Div([
                html.Label("Z-Score Window", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Slider(
                    id="mv-zscore-window", min=30, max=250, step=10, value=60,
                    marks={30: "30", 60: "60", 120: "120", 250: "250"},
                ),
            ], style={"flex": "1"}),
        ], style={"display": "flex", "alignItems": "flex-start", "marginBottom": "16px"}),
        html.Div([
            dcc.Graph(id="mv-actual-fitted", config={"displayModeBar": True}),
        ], style=CARD_STYLE),
        html.Div([
            html.Div([
                dcc.Graph(id="mv-residuals", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
            html.Div([
                dcc.Graph(id="mv-coefficients", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
        ], style=CARD_STYLE),
        html.Div(id="mv-stats", style={**CARD_STYLE, "fontFamily": "monospace", "fontSize": "12px", "whiteSpace": "pre-wrap"}),
    ])
