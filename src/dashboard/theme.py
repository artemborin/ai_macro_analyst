"""Plotly theme and styling for the macro dashboard."""

import plotly.graph_objects as go
import plotly.io as pio

COLORS = {
    "navy": "#1B2A4A",
    "steel_blue": "#4A7FB5",
    "slate": "#6B7B8D",
    "red": "#C75146",
    "green": "#2D8B57",
    "amber": "#D4A843",
    "purple": "#7B68AE",
    "light_gray": "#E8ECF0",
    "bg": "#FFFFFF",
    "text": "#2C3E50",
    "grid": "#E0E4E8",
    "sidebar_bg": "#F7F9FB",
}

COLOR_SEQUENCE = [
    COLORS["navy"],
    COLORS["steel_blue"],
    COLORS["red"],
    COLORS["green"],
    COLORS["amber"],
    COLORS["purple"],
    COLORS["slate"],
]

FONT_FAMILY = "Segoe UI, -apple-system, BlinkMacSystemFont, Arial, sans-serif"

TEMPLATE = go.layout.Template(
    layout=go.Layout(
        font=dict(family=FONT_FAMILY, size=12, color=COLORS["text"]),
        paper_bgcolor=COLORS["bg"],
        plot_bgcolor=COLORS["bg"],
        colorway=COLOR_SEQUENCE,
        xaxis=dict(
            gridcolor=COLORS["grid"],
            griddash="dot",
            linecolor=COLORS["grid"],
            showline=True,
            zeroline=False,
        ),
        yaxis=dict(
            gridcolor=COLORS["grid"],
            griddash="dot",
            linecolor=COLORS["grid"],
            showline=True,
            zeroline=False,
        ),
        margin=dict(l=60, r=30, t=80, b=60),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=11),
        ),
        hovermode="x unified",
    )
)

pio.templates["macro"] = TEMPLATE
pio.templates.default = "macro"


def create_figure(title="", height=500, width=None, show_source=True, **kwargs) -> go.Figure:
    fig = go.Figure()
    layout_kwargs = dict(
        title=dict(text=title, font=dict(size=16, color=COLORS["navy"]), x=0, xanchor="left"),
        height=height,
        template="macro",
    )
    if width:
        layout_kwargs["width"] = width
    if show_source:
        layout_kwargs["annotations"] = [
            dict(
                text="Source: FRED, Yahoo Finance",
                xref="paper", yref="paper",
                x=1, y=-0.12,
                showarrow=False,
                font=dict(size=9, color=COLORS["slate"]),
                xanchor="right",
            )
        ]
    layout_kwargs.update(kwargs)
    fig.update_layout(**layout_kwargs)
    return fig


def add_threshold_bands(fig, thresholds: list[dict], yaxis="y", data_max=None):
    for t in thresholds:
        y1 = t["max"]
        if data_max is not None:
            cap = data_max * 1.15
            if t["min"] > cap:
                continue
            y1 = min(y1, cap)
        fig.add_hrect(
            y0=t["min"], y1=y1,
            fillcolor=t["color"],
            line_width=0,
            annotation_text=t["label"],
            annotation_position="right",
            annotation_font_size=9,
            annotation_font_color=COLORS["slate"],
            yref=yaxis,
        )


SIDEBAR_STYLE = {
    "position": "fixed",
    "top": 0,
    "left": 0,
    "bottom": 0,
    "width": "240px",
    "padding": "20px 16px",
    "backgroundColor": COLORS["sidebar_bg"],
    "borderRight": f"1px solid {COLORS['grid']}",
    "overflowY": "auto",
    "zIndex": 1000,
}

CONTENT_STYLE = {
    "marginLeft": "260px",
    "padding": "24px 32px",
}

NAV_LINK_STYLE = {
    "display": "block",
    "padding": "8px 12px",
    "margin": "2px 0",
    "borderRadius": "6px",
    "color": COLORS["text"],
    "textDecoration": "none",
    "fontSize": "13px",
}

NAV_LINK_ACTIVE_STYLE = {
    **NAV_LINK_STYLE,
    "backgroundColor": COLORS["navy"],
    "color": "#FFFFFF",
    "fontWeight": "600",
}

CARD_STYLE = {
    "backgroundColor": "#FFFFFF",
    "borderRadius": "8px",
    "border": f"1px solid {COLORS['grid']}",
    "padding": "20px",
    "marginBottom": "16px",
}
