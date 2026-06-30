"""Credit Spread Decomposition page layout."""

from dash import dcc, html
from dashboard.theme import CARD_STYLE, COLORS


def layout():
    return html.Div([
        html.H2("Credit Spreads", style={"color": COLORS["navy"], "marginBottom": "20px"}),
        html.Div([
            dcc.Graph(id="credit-hy-ig", config={"displayModeBar": True}),
        ], style=CARD_STYLE),
        html.Div([
            html.Div([
                dcc.Graph(id="credit-differential", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
            html.Div([
                dcc.Graph(id="credit-refi-cost", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
        ], style=CARD_STYLE),
    ])
