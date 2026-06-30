"""Macro Analysis Dashboard — Plotly Dash entry point."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
from dash import Dash, dcc, html, Input, Output, callback
from data.data_manager import DataManager
from dashboard.theme import SIDEBAR_STYLE, CONTENT_STYLE, NAV_LINK_STYLE, NAV_LINK_ACTIVE_STYLE, COLORS

dm = DataManager()

PAGES = [
    {"path": "/", "label": "Timeseries Explorer", "id": "ts"},
    {"path": "/pair", "label": "Pair Analysis", "id": "pair"},
    {"path": "/multivariate", "label": "Multivariate Regression", "id": "multi"},
    {"path": "/yield-curve", "label": "Yield Curve", "id": "curve"},
    {"path": "/credit-spreads", "label": "Credit Spreads", "id": "credit"},
    {"path": "/risk-appetite", "label": "Risk Appetite", "id": "risk"},
    {"path": "/regime", "label": "Regime & Z-Scores", "id": "regime"},
]

app = Dash(__name__, suppress_callback_exceptions=True)
app.title = "Macro Dashboard"

min_date, max_date = dm.date_range()

sidebar = html.Div([
    html.H3("MACRO", style={"color": COLORS["navy"], "fontWeight": "800", "margin": "0 0 4px 0", "fontSize": "22px", "letterSpacing": "2px"}),
    html.Div("DASHBOARD", style={"color": COLORS["slate"], "fontSize": "10px", "letterSpacing": "3px", "marginBottom": "24px"}),
    html.Div([
        dcc.Link(
            p["label"],
            href=p["path"],
            id=f"nav-{p['id']}",
            style=NAV_LINK_STYLE,
        ) for p in PAGES
    ]),
    html.Hr(style={"margin": "20px 0", "borderColor": COLORS["grid"]}),
    html.Label("Date Range", style={"fontSize": "11px", "color": COLORS["slate"], "fontWeight": "600", "textTransform": "uppercase", "letterSpacing": "1px"}),
    dcc.DatePickerRange(
        id="global-date-range",
        min_date_allowed=min_date,
        max_date_allowed=max_date,
        start_date=max_date - pd.Timedelta(days=756),
        end_date=max_date,
        style={"marginTop": "8px", "fontSize": "12px"},
    ),
], style=SIDEBAR_STYLE)

content = html.Div(id="page-content", style=CONTENT_STYLE)

app.layout = html.Div([
    dcc.Location(id="url", refresh=False),
    dcc.Store(id="dm-store", data=True),
    sidebar,
    content,
])

from dashboard.pages.timeseries import layout as ts_layout
from dashboard.pages.pair_analysis import layout as pair_layout
from dashboard.pages.multivariate import layout as multi_layout
from dashboard.pages.yield_curve import layout as curve_layout
from dashboard.pages.credit_spreads import layout as credit_layout
from dashboard.pages.risk_appetite import layout as risk_layout
from dashboard.pages.regime import layout as regime_layout

import dashboard.callbacks.timeseries
import dashboard.callbacks.pair_analysis
import dashboard.callbacks.multivariate
import dashboard.callbacks.yield_curve
import dashboard.callbacks.credit_spreads
import dashboard.callbacks.risk_appetite
import dashboard.callbacks.regime

PAGE_LAYOUTS = {
    "/": ts_layout,
    "/pair": pair_layout,
    "/multivariate": multi_layout,
    "/yield-curve": curve_layout,
    "/credit-spreads": credit_layout,
    "/risk-appetite": risk_layout,
    "/regime": regime_layout,
}


@callback(Output("page-content", "children"), Input("url", "pathname"))
def render_page(pathname):
    return PAGE_LAYOUTS.get(pathname, ts_layout)()


@callback(
    [Output(f"nav-{p['id']}", "style") for p in PAGES],
    Input("url", "pathname"),
)
def update_nav_styles(pathname):
    return [
        NAV_LINK_ACTIVE_STYLE if p["path"] == pathname else NAV_LINK_STYLE
        for p in PAGES
    ]


def get_data_manager() -> DataManager:
    return dm


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8050)
