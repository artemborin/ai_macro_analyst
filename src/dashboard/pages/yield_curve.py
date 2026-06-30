"""Yield Curve Snapshots page layout."""

from dash import dcc, html
from dashboard.theme import CARD_STYLE, COLORS


def layout():
    from dashboard.app import get_data_manager
    dm = get_data_manager()
    _, max_date = dm.date_range()

    return html.Div([
        html.H2("Yield Curve", style={"color": COLORS["navy"], "marginBottom": "20px"}),
        html.Div([
            html.Div([
                html.Label("Snapshot Dates (select up to 5)", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.DatePickerSingle(id="curve-date-1", date=max_date, style={"marginRight": "8px"}),
                dcc.DatePickerSingle(id="curve-date-2", date=max_date - __import__("pandas").Timedelta(days=90), style={"marginRight": "8px"}),
                dcc.DatePickerSingle(id="curve-date-3", date=max_date - __import__("pandas").Timedelta(days=365), style={"marginRight": "8px"}),
                dcc.DatePickerSingle(id="curve-date-4", date=None, style={"marginRight": "8px"}),
                dcc.DatePickerSingle(id="curve-date-5", date=None),
            ]),
        ], style={"marginBottom": "16px"}),
        html.Div([
            html.Div([
                dcc.Graph(id="curve-overlay", config={"displayModeBar": True}),
            ], style={"width": "55%", "display": "inline-block", "verticalAlign": "top"}),
            html.Div([
                dcc.Graph(id="curve-change", config={"displayModeBar": True}),
            ], style={"width": "45%", "display": "inline-block", "verticalAlign": "top"}),
        ], style=CARD_STYLE),
    ])
