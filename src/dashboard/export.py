"""Export helpers for dashboard charts."""

import io
from pathlib import Path

import plotly.graph_objects as go

EXPORTS_DIR = Path(__file__).resolve().parents[2] / "exports"


def export_html(fig: go.Figure, filename: str) -> Path:
    EXPORTS_DIR.mkdir(exist_ok=True)
    path = EXPORTS_DIR / f"{filename}.html"
    fig.write_html(str(path), include_plotlyjs=True, full_html=True)
    return path


def export_png(fig: go.Figure, filename: str, scale: int = 3) -> Path:
    EXPORTS_DIR.mkdir(exist_ok=True)
    path = EXPORTS_DIR / f"{filename}.png"
    fig.write_image(str(path), scale=scale, width=1200, height=600)
    return path


def export_pdf(fig: go.Figure, filename: str) -> Path:
    EXPORTS_DIR.mkdir(exist_ok=True)
    path = EXPORTS_DIR / f"{filename}.pdf"
    fig.write_image(str(path), width=1200, height=600)
    return path


def fig_to_html_bytes(fig: go.Figure) -> bytes:
    return fig.to_html(include_plotlyjs=True, full_html=True).encode("utf-8")


def fig_to_png_bytes(fig: go.Figure, scale: int = 3) -> bytes:
    return fig.to_image(format="png", scale=scale, width=1200, height=600)
