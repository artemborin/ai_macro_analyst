"""Timeseries Explorer page layout."""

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
        html.H2("Timeseries Explorer", style={"color": COLORS["navy"], "marginBottom": "20px"}),
        html.Div([
            html.Div([
                html.Label("Series", style={"fontWeight": "600", "fontSize": "12px"}),
                dcc.Dropdown(
                    id="ts-series-select",
                    options=_series_options(),
                    value=["hy_oas"],
                    multi=True,
                    placeholder="Select series...",
                ),
            ], style={"flex": "1", "marginRight": "16px"}),
            html.Div([
                dcc.Checklist(
                    id="ts-options",
                    options=[
                        {"label": " Normalize to 100", "value": "normalize"},
                        {"label": " Dual Y-axis", "value": "dual_y"},
                        {"label": " Threshold bands", "value": "thresholds"},
                    ],
                    value=[],
                    inline=True,
                    style={"fontSize": "13px", "marginTop": "22px"},
                    inputStyle={"marginRight": "4px"},
                    labelStyle={"marginRight": "16px"},
                ),
            ]),
        ], style={"display": "flex", "alignItems": "flex-start", "marginBottom": "16px"}),
        html.Div([
            dcc.Graph(id="ts-chart", config={"displayModeBar": True, "toImageButtonOptions": {"format": "png", "scale": 3}}),
        ], style=CARD_STYLE),
        html.Div(id="ts-individual-grid"),
        html.Div([
            html.Button("Export HTML", id="ts-export-html", n_clicks=0, style={"marginRight": "8px"}),
            dcc.Download(id="ts-download"),
        ]),
    ])
