"""Small layout helpers shared by every tab (plain Dash html components + CSS classes)."""
from __future__ import annotations

import pandas as pd
from dash import html

from .config import MARKETS
from .model import UNITS

APP_TZ = "Europe/Madrid"  # times are shown in Spanish peninsular time (CET in winter, CEST in summer)


def madrid(ts, fmt: str = "%d %b %Y, %H:%M") -> str:
    """Format any timestamp (stored in UTC) in Madrid time, e.g. '28 Nov 2026, 15:30 CET'."""
    t = pd.to_datetime(ts, utc=True).tz_convert(APP_TZ)
    return f"{t.strftime(fmt)} {t.tzname()}"


def fmt_money(v: float, unit: str, digits: int = 0) -> str:
    sym = {"USD": "$", "EUR": "€"}.get(unit, "")
    return f"{sym}{v:,.{digits}f}" if sym else f"{v:,.{digits}f}"


def unit_label(unit: str, code: str | None = None) -> str:
    if unit == "local" and code:
        return f"{MARKETS[code]['currency']}/MWh"
    return UNITS.get(unit, unit)


def card(children, cls=""):
    return html.Div(children, className=f"card {cls}".strip())


def section_title(title, subtitle=None):
    return html.Div([html.H2(title), html.P(subtitle, className="subtitle") if subtitle else None],
                    className="section-title")


def table(headers: list[str], rows: list[list]) -> html.Table:
    return html.Table([html.Thead(html.Tr([html.Th(h) for h in headers])),
                       html.Tbody([html.Tr([c if isinstance(c, html.Td) else html.Td(c) for c in r])
                                   for r in rows])], className="tbl")
