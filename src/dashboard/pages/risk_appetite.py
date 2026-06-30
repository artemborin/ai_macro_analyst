"""Risk Appetite Dashboard page layout."""

from dash import dcc, html
from dashboard.theme import CARD_STYLE, COLORS


def layout():
    return html.Div([
        html.H2("Risk Appetite", style={"color": COLORS["navy"], "marginBottom": "20px"}),
        html.Div([
            dcc.Graph(id="risk-composite", config={"displayModeBar": True}),
        ], style=CARD_STYLE),
        html.Div([
            html.Div([
                dcc.Graph(id="risk-vix", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
            html.Div([
                dcc.Graph(id="risk-hy-oas", config={"displayModeBar": True}),
            ], style={"width": "50%", "display": "inline-block", "verticalAlign": "top"}),
        ], style=CARD_STYLE),
        html.Div([
            html.Div([
                dcc.Graph(id="risk-sp500", config={"displayModeBar": True}),
            ], style={"width": "33%", "display": "inline-block", "verticalAlign": "top"}),
            html.Div([
                dcc.Graph(id="risk-gold", config={"displayModeBar": True}),
            ], style={"width": "33%", "display": "inline-block", "verticalAlign": "top"}),
            html.Div([
                dcc.Graph(id="risk-dxy", config={"displayModeBar": True}),
            ], style={"width": "33%", "display": "inline-block", "verticalAlign": "top"}),
        ], style=CARD_STYLE),
    ])
