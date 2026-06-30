"""Pair Analysis (Bivariate Regression) page layout."""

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
        html.H2("Pair Analysis", style={"color": COLORS["navy"], "marginBottom": "20px"}),
        html.Div([
            html.Div([
                html.Label("X (Independent)", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Dropdown(id="pair-x-select", options=opts, value="vix", clearable=False),
            ], style={"flex": "1", "marginRight": "16px"}),
            html.Div([
                html.Label("Y (Dependent)", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Dropdown(id="pair-y-select", options=opts, value="hy_oas", clearable=False),
            ], style={"flex": "1", "marginRight": "16px"}),
            html.Div([
                html.Label("Rolling Window (days)", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Slider(
                    id="pair-window", min=30, max=250, step=10, value=60,
                    marks={30: "30", 60: "60", 120: "120", 250: "250"},
                ),
            ], style={"flex": "1", "marginRight": "16px"}),
            html.Div([
                dcc.Checklist(
                    id="pair-options",
                    options=[
                        {"label": " Log transform", "value": "log"},
                        {"label": " Confidence bands", "value": "ci"},
                    ],
                    value=["ci"],
                    inline=True,
                    style={"fontSize": "13px", "marginTop": "22px"},
                    inputStyle={"marginRight": "4px"},
                    labelStyle={"marginRight": "16px"},
                ),
            ]),
        ], style={"display": "flex", "alignItems": "flex-start", "marginBottom": "16px"}),
        html.Div([
            html.Div([
                dcc.Graph(id="pair-scatter", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
            html.Div([
                dcc.Graph(id="pair-residuals", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
        ], style=CARD_STYLE),
        html.Div([
            html.Div([
                dcc.Graph(id="pair-zscore", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
            html.Div([
                dcc.Graph(id="pair-rolling-corr", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
        ], style=CARD_STYLE),
        html.Div(id="pair-stats", style={**CARD_STYLE, "fontFamily": "monospace", "fontSize": "12px", "whiteSpace": "pre-wrap"}),
    ])
