"""Tracker Market Intelligence: live power-market evidence for the solar tracker investment case.

Run locally:   python app.py          -> http://127.0.0.1:8050
Production:    gunicorn app:server    (see Procfile / render.yaml)
REST API:      /api on the same server (see src/api.py)
"""
from __future__ import annotations

import json
import os
import threading
from urllib.parse import quote
from datetime import datetime, timezone

import pandas as pd
from dash import Dash, Input, Output, State, callback_context, dcc, html, no_update

from src import battery as bt
from src import graphics as gx
from src import designs, model, store, supply
from src.api import register_api
from src.config import (BASE_DESIGN, BATTERY, COMPONENTS, DEFAULTS, DRIVER_TICKERS, LOGISTICS, MARKET_CODES,
                        MARKET_COLORS, MARKETS, MUTED, NAVY, ORANGE, SITE, SUPPLY, TRACKER_TYPES)
from src.etl import HS_CODES

# =========================================================================== data cache
class Cache:
    """Loads the flat files once and recomputes derived tables only when the data changes."""

    def __init__(self):
        self.version = 0
        self.updating = False
        self._conv: dict[str, pd.DataFrame] = {}
        self.reload()

    def reload(self):
        self.prices = store.load_prices()
        self.fx = store.load_fx()
        self.drivers = store.load_drivers()
        self.profiles = store.load_profiles()
        self.diesel = store.load_diesel()
        self.trade = store.load_trade()
        self.log = store.load_log()
        self._conv = {}
        self.version += 1

    def conv(self, unit: str) -> pd.DataFrame:
        if unit not in self._conv:
            self._conv[unit] = model.convert(self.prices, self.fx, unit)
        return self._conv[unit]

    def last_update(self) -> str:
        ok = self.log[self.log["status"] == "ok"] if not self.log.empty else self.log
        if ok.empty:
            return "never"
        return madrid(ok["run_at"].max())


DATA = Cache()

APP_TZ = "Europe/Madrid"  # times are shown in Spanish peninsular time (CET in winter, CEST in summer)


def madrid(ts, fmt: str = "%d %b %Y, %H:%M") -> str:
    """Format any timestamp (stored in UTC) in Madrid time, e.g. '28 Nov 2026, 15:30 CET'."""
    t = pd.to_datetime(ts, utc=True).tz_convert(APP_TZ)
    return f"{t.strftime(fmt)} {t.tzname()}"


def run_update():
    """Incremental download in a background thread, then swap the cache."""
    if DATA.updating:
        return
    DATA.updating = True
    try:
        store.update_all(verbose=False)
        DATA.reload()
    finally:
        DATA.updating = False


def start_scheduler():
    """Refresh every 3 hours, and once at start-up if the data is older than 6 hours."""
    from apscheduler.schedulers.background import BackgroundScheduler

    sched = BackgroundScheduler(timezone="UTC", daemon=True)
    sched.add_job(run_update, "interval", hours=3, id="refresh", max_instances=1, coalesce=True)
    sched.start()
    log = DATA.log
    last = pd.to_datetime(log["run_at"], utc=True).max() if not log.empty else None
    if last is None or (pd.Timestamp.now(tz="UTC") - last) > pd.Timedelta(hours=6):
        threading.Thread(target=run_update, daemon=True).start()


# =========================================================================== helpers
def fmt_money(v: float, unit: str, digits: int = 0) -> str:
    sym = {"USD": "$", "EUR": "€"}.get(unit, "")
    return f"{sym}{v:,.{digits}f}" if sym else f"{v:,.{digits}f}"


def unit_label(unit: str, code: str | None = None) -> str:
    if unit == "local" and code:
        return f"{MARKETS[code]['currency']}/MWh"
    return model.UNITS.get(unit, unit)


def capture(window_days: int) -> pd.DataFrame:
    conv = model.last_days(DATA.conv("USD"), window_days)
    return model.capture_prices(conv, DATA.profiles)


def economics(window_days: int, capex: float, opex: float, wacc: float, life: int, shift: float,
              realised: float = DEFAULTS["gain_realised"], design: str = BASE_DESIGN):
    """Tracker economics in USD (markets comparable) for the chosen tracker design.

    `capex` is the premium of the 1P single-row baseline; other designs adjust it per market.
    """
    return designs.economics(capture(window_days), design, capex, opex, wacc, life, shift, realised)


def anim(name: str, data: dict, cls: str = "") -> html.Iframe:
    """Embed one of the animated scenes in assets/anim, passing it live data in the URL."""
    src = app.get_asset_url(f"anim/{name}.html") + "?d=" + quote(json.dumps(data, separators=(",", ":")))
    return html.Iframe(src=src, className=f"anim {cls}".strip(), title=name)


def latest_driver(ticker: str, default: float) -> float:
    d = DATA.drivers[DATA.drivers["ticker"] == ticker]
    return float(d.sort_values("date")["value"].iloc[-1]) if not d.empty else default


def card(children, cls=""):
    return html.Div(children, className=f"card {cls}".strip())


def section_title(title, subtitle=None):
    return html.Div([html.H2(title), html.P(subtitle, className="subtitle") if subtitle else None],
                    className="section-title")


def slider(id_, label, lo, hi, step, value, marks, suffix=""):
    return html.Div([
        html.Label([label, html.Span(id=f"{id_}-val", className="slider-val")]),
        dcc.Slider(id=id_, min=lo, max=hi, step=step, value=value, marks=marks,
                   tooltip={"placement": "bottom", "always_visible": False}, updatemode="mouseup"),
    ], className="slider-block")


# =========================================================================== layout
LOGO = html.Div([html.Span(className="logo-sun"), html.Span(className="logo-bar")], className="logo")

header = html.Header([
    html.Div([
        LOGO,
        html.Div([
            html.H1("Tracker Market Intelligence"),
            html.P("Live power-market evidence for the single-axis tracker investment case"),
        ]),
    ], className="brand"),
    html.Div([
        html.Div([html.Span(className="live-dot"), html.Span("LIVE DATA")], className="live"),
        html.Div(id="clock", className="clock-now"),
        html.Div(id="last-update", className="last-update"),
        html.Button("Refresh now", id="btn-refresh", className="btn-ghost"),
    ], className="header-right"),
])

controls = html.Div([
    html.Div([html.Label("Currency"),
              dcc.RadioItems(id="unit", options=[{"label": " USD", "value": "USD"},
                                                 {"label": " EUR", "value": "EUR"},
                                                 {"label": " Local", "value": "local"}],
                             value="USD", inline=True, className="radio")], className="control"),
    html.Div([html.Label("Analysis window"),
              dcc.RadioItems(id="window", options=[{"label": " 30 days", "value": 30},
                                                   {"label": " 90 days", "value": 90},
                                                   {"label": " 12 months", "value": 365}],
                             value=365, inline=True, className="radio")], className="control"),
    html.Div([html.Label("Tracker design"),
              dcc.Dropdown(id="design", value=BASE_DESIGN, clearable=False, searchable=False,
                           options=[{"label": t["name"], "value": c} for c, t in TRACKER_TYPES.items()])],
             className="control control-dd"),
    html.Div([html.Label("Focus market"),
              dcc.Dropdown(id="focus", value="ES", clearable=False, searchable=False,
                           options=[{"label": f"{MARKETS[c]['flag']}  {MARKETS[c]['name']}", "value": c}
                                    for c in MARKET_CODES])], className="control control-dd"),
], className="controls")

tab_overview = html.Div([
    html.Div(id="headline", className="headline"),
    html.Div(id="kpi-cards", className="kpi-grid"),
    html.Div([
        card([html.H3("How much more a tracker earns than fixed-tilt, per MWp and year"),
              dcc.Graph(id="g-map", config={"displayModeBar": False})], "span-2"),
        card([html.H3("Investment thesis"), html.Div(id="thesis")], "thesis-card"),
    ], className="grid-3"),
])

tab_prices = html.Div([
    section_title("Wholesale power prices",
                  "Day-ahead prices downloaded from each system operator. Day-ahead markets "
                  "publish tomorrow's prices around midday, so the latest point can be tomorrow."),
    card([
        html.Div([
            dcc.Checklist(id="markets", value=MARKET_CODES, inline=True, className="chips",
                          options=[{"label": f"{MARKETS[c]['flag']} {MARKETS[c]['name']}", "value": c}
                                   for c in MARKET_CODES]),
            dcc.Checklist(id="show-fc", options=[{"label": " 7-day forecast for focus market",
                                                  "value": "fc"}],
                          value=["fc"], className="toggle"),
        ], className="row-between"),
        dcc.Graph(id="g-daily", config={"displayModeBar": False}),
        html.Div(id="fc-note", className="note"),
    ]),
    html.Div([
        card([dcc.Graph(id="g-shape", config={"displayModeBar": False})]),
        card([dcc.Graph(id="g-heat", config={"displayModeBar": False})]),
    ], className="grid-2"),
    card([html.H3("Price statistics for the analysis window"), html.Div(id="price-table")]),
])

tab_value = html.Div([
    section_title("What a tracker is worth in each market",
                  "Live prices × typical solar output (EU JRC PVGIS) for a fixed-tilt plant and a "
                  "single-axis tracker at a representative site. Change the assumptions on the left."),
    html.Div([
        card([
            html.H3("Assumptions"),
            slider("capex", "Tracker capex premium (USc/Wp)", 1, 8, 0.5, DEFAULTS["capex_premium"] * 100,
                   {i: f"{i}" for i in range(1, 9)}),
            html.P("For a 1P single-row tracker; other designs adjust it per market (posts, motors, "
                   "ground).", className="note"),
            slider("opex", "Extra O&M (kUSD/MWp/yr)", 0, 5, 0.5, DEFAULTS["opex_premium"],
                   {i: f"{i}" for i in range(0, 6)}),
            slider("wacc", "Discount rate, WACC (%)", 4, 12, 0.5, DEFAULTS["wacc"],
                   {i: f"{i}" for i in range(4, 13, 2)}),
            slider("life", "Asset life (years)", 15, 35, 1, DEFAULTS["life"],
                   {i: f"{i}" for i in range(15, 36, 5)}),
            slider("shift", "Power price scenario (%)", -50, 50, 5, DEFAULTS["price_shift"],
                   {i: f"{i:+d}" if i else "0" for i in range(-50, 51, 25)}),
            slider("realised", "Energy gain achieved vs simulation (%)", 50, 100, 5,
                   DEFAULTS["gain_realised"], {i: f"{i}" for i in range(50, 101, 25)}),
            html.Button("Reset assumptions", id="btn-reset", className="btn-link"),
            html.P("Capture prices use the analysis window selected above. Economics are in USD "
                   "so markets compare on the same basis.", className="note"),
        ], "assumptions"),
        html.Div([
            html.Div([
                card([dcc.Graph(id="g-value", config={"displayModeBar": False})]),
                card([dcc.Graph(id="g-capture", config={"displayModeBar": False})]),
            ], className="grid-2"),
            card([dcc.Graph(id="g-waterfall", config={"displayModeBar": False})]),
        ], className="value-main"),
    ], className="value-layout"),
    card([html.Div([html.H3("Tracker economics by market (per MWp)"),
                    html.Button("Download CSV", id="btn-dl", className="btn-ghost dark")],
                   className="row-between"),
          html.Div(id="econ-table"), dcc.Download(id="dl")]),
])

tab_how = html.Div([
    section_title("How a solar tracker works",
                  "A tracker is a steel structure with a small motor that turns a row of solar panels "
                  "to follow the sun from east to west. Press play: both plants see the same sun and the "
                  "same prices; watch the counters at the bottom."),
    html.Div([
        html.Div(id="how-tracker", className="anim-box"),
        card([html.H3("Three things to remember"), html.Ol([
            html.Li([html.B("More energy. "), "Facing the sun all day gives 15-25% more kWh than a fixed panel."]),
            html.Li([html.B("Better hours. "), "The extra kWh come in the morning and evening, when power "
                     "is more expensive than at midday."]),
            html.Li([html.B("Mostly steel. "), "~36 tonnes of steel per MWp. Steel price, tariffs and "
                     "transport drive the cost."]),
        ], className="steps"),
            html.P("Tip: press 🔍 X-ray in the animation and hover over each part.", className="note")],
            "side-card"),
    ], className="grid-anim"),
    html.Div([
        card([dcc.Graph(id="g-materials", config={"displayModeBar": False})]),
        card([html.H3("The parts, one by one"), html.Div(id="parts-table")]),
    ], className="grid-2"),
    section_title("Four ways to build a tracker",
                  "All four follow the sun the same way. They differ in how many panels sit on each row (1P = "
                  "one panel in portrait, 2P = two) and how many rows share one motor. That changes the steel, "
                  "the posts, the motors and which land they fit. Pick a design in 'Tracker design' at the top."),
    html.Div([
        html.Div(id="how-designs", className="anim-box"),
        card([html.H3(id="design-title"), html.Div(id="design-facts")], "side-card"),
    ], className="grid-anim"),
    html.Div([
        card([dcc.Graph(id="g-design-specs", config={"displayModeBar": False})]),
        card([dcc.Graph(id="g-design-fit", config={"displayModeBar": False})]),
    ], className="grid-2"),
    section_title("From a factory in China to the first kWh",
                  "Most tracker parts are made in China. Follow one order door to door: the route, the "
                  "tariff, the diesel for the trucks and the land where it is built all change by country. "
                  "Change the country with 'Focus market' at the top."),
    html.Div([
        html.Div(id="how-journey", className="anim-box"),
        card([html.H3(id="country-title"), html.Div(id="country-facts")], "side-card"),
    ], className="grid-anim"),
])

tab_battery = html.Div([
    section_title("The battery opportunity",
                  "Solar is so abundant at midday that prices fall to zero or below and energy is thrown "
                  "away (curtailed). A battery next to the tracker plant stores that cheap energy and sells "
                  "it in the evening peak. Same live prices, same plants."),
    html.Div(id="bat-kpis", className="kpi-grid kpi-4"),
    html.Div([
        html.Div(id="bat-anim", className="anim-box"),
        card([
            html.H3("Battery assumptions"),
            html.Label("Storage duration", className="mini-label"),
            dcc.RadioItems(id="bat-dur", options=[{"label": f" {h} h", "value": h} for h in (2, 4, 6)],
                           value=BATTERY["duration"], inline=True, className="radio"),
            slider("bat-capex", "Battery capex (USD/kWh)", 100, 400, 10, BATTERY["capex"],
                   {i: str(i) for i in range(100, 401, 100)}),
            slider("bat-rte", "Round-trip efficiency (%)", 75, 95, 1, BATTERY["rte"],
                   {i: str(i) for i in range(75, 96, 5)}),
            html.P("One full cycle per day: buy the cheapest hours, sell the most expensive ones of each "
                   "day (day-ahead prices are known the day before). Co-located case: 25 MW of battery "
                   "per 100 MWp of solar.", className="note"),
        ], "side-card"),
    ], className="grid-anim"),
    card([dcc.Graph(id="g-bat-day", config={"displayModeBar": False})]),
    html.Div([
        card([dcc.Graph(id="g-bat-markets", config={"displayModeBar": False})]),
        card([dcc.Graph(id="g-curtail", config={"displayModeBar": False})]),
    ], className="grid-2"),
    card([html.H3("Battery and curtailment by market"), html.Div(id="bat-table")]),
])

tab_supply = html.Div([
    section_title("Supply chain: China, tariffs, diesel",
                  "What it costs to bring a tracker made in China to a working plant. Live: diesel at the "
                  "pump in every country, aluminium price, exchange rates. Editable: Chinese steel price, "
                  "freight and tariffs."),
    html.Div([
        card([
            html.H3("Scenario"),
            slider("sc-steel", "Chinese steel price (USD/t)", 350, 800, 10, LOGISTICS["china_steel_usd_t"],
                   {i: str(i) for i in range(400, 801, 100)}),
            slider("sc-freight", "Ocean freight (% of normal)", 50, 400, 10, 100,
                   {i: f"{i}" for i in (50, 100, 200, 300, 400)}),
            html.Label("Tariffs on Chinese steel", className="mini-label"),
            dcc.RadioItems(id="sc-tariff", value="today", className="radio radio-col", options=[
                {"label": " Today's tariffs", "value": "today"},
                {"label": " No tariffs (free trade)", "value": "none"},
                {"label": " Trade war: +25 points everywhere", "value": "war"}]),
            html.P("Freight 400% ≈ a Red-Sea or pandemic-style shipping crisis.", className="note"),
        ], "assumptions"),
        html.Div([
            html.Div([
                card([dcc.Graph(id="g-landed", config={"displayModeBar": False})]),
                card([dcc.Graph(id="g-timeline", config={"displayModeBar": False})]),
            ], className="grid-2"),
        ], className="value-main"),
    ], className="value-layout"),
    html.Div([
        card([dcc.Graph(id="g-diesel", config={"displayModeBar": False})]),
        card([html.H3("Tariffs on Chinese steel by market (indicative, November 2026)"),
              html.Div(id="tariff-table")]),
    ], className="grid-2"),
    card([dcc.Graph(id="g-china", config={"displayModeBar": False})]),
    section_title("Market drivers", "Steel and aluminium, our markets' currencies and listed tracker peers."),
    html.Div([
        card([dcc.Graph(id="g-commod", config={"displayModeBar": False})]),
        card([dcc.Graph(id="g-fx", config={"displayModeBar": False})]),
    ], className="grid-2"),
    card([dcc.Graph(id="g-peers", config={"displayModeBar": False})]),
])

tab_method = html.Div([
    section_title("Data sources and methodology",
                  "Every number in the app comes from a public source and is refreshed automatically."),
    card([html.H3("Source status"), html.Div(id="source-table")]),
    html.Div([
        card([html.H3("How the tracker value is calculated"), dcc.Markdown("""
1. **Prices.** Hourly day-ahead prices for the last 12 months (15- and 30-minute
   products are averaged to the hour), converted to USD with daily ECB reference rates.
2. **Solar profiles.** For a representative utility-scale site in each market, PVGIS
   (European Commission JRC) simulates 2018-2020 hourly output of a **fixed-tilt** plant
   (optimal tilt, facing the equator) and a **single-axis tracker** (horizontal N-S axis).
   We average it to a typical day for every month.
3. **Capture price** = Σ price × output / Σ output, for each design.
   PVGIS simulates an ideal tracker, so only a share of its extra energy is counted
   (default 85%, adjustable) to allow for backtracking, row shading and availability.
4. **Extra revenue per MWp** = more energy (yield gain × fixed capture price)
   \\+ better hours (tracker yield × capture price gain) − extra O&M.
5. **Value per Wp** = present value of that extra revenue over the asset life at the
   chosen WACC. If it is above the tracker's cost premium, the tracker creates value;
   **payback** = cost premium / annual extra revenue.
6. **Forecast.** Ridge regression on lagged daily prices and weekday, benchmarked against
   a seasonal-naive forecast (same weekday last week) on the last 28 days.
7. **Curtailment and batteries.** Solar output in hours with a price ≤ 0 counts as curtailed
   (economically wasted). The battery makes one cycle per day: it charges in the cheapest hours
   and sells in the most expensive ones; a co-located battery (25 MW per 100 MWp) first absorbs
   zero-price solar.
8. **Door to door.** ~36 t of steel per MWp, priced at the Chinese steel price × processing,
   shipped in 40ft containers (~20 t each), trucked to site with today's diesel price,
   plus tariffs, site preparation and installation by country.
""")]),
        card([html.H3("Market definitions"), html.Div(id="market-table"),
              html.P("Representative zones were chosen where utility-scale solar is built. "
                     "Brazil uses the ONS marginal cost of operation (CMO), which sets the "
                     "settlement price (PLD) within regulatory bounds.", className="note")]),
    ], className="grid-2"),
    card([html.H3("REST API: the same data and models as JSON"),
          html.P("Built with Flask-RESTful on the app's own server, so any tool (Excel, Python, another "
                 "app) can use the live prices and the tracker model. Click to open:", className="note"),
          html.Ul([html.Li([html.A(url, href=url, target="_blank", className="api-link"), f" · {what}"])
                   for url, what in [
                       ("/api", "list of endpoints"),
                       ("/api/markets", "markets, zones and sources"),
                       ("/api/prices/ES?days=1&unit=EUR", "hourly prices"),
                       ("/api/prices/BR/daily?days=30", "daily averages"),
                       ("/api/forecast/IT", "7-day forecast and backtest error"),
                       ("/api/economics?design=2P&capex=4", "tracker value per market"),
                       ("/api/battery/ES?duration=4", "battery and curtailment"),
                       ("/api/status", "last update of every source")]], className="api-list")]),
    html.P("Academic project. Illustrative analysis based on public data; not investment advice.",
           className="disclaimer"),
])

app = Dash(__name__, title="Tracker Market Intelligence", update_title=None,
           external_stylesheets=["https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"])
server = app.server  # needed by gunicorn
register_api(server, DATA)  # REST API on the same server: /api, /api/prices/ES, /api/economics, ...

app.layout = html.Div([
    header,
    html.Main([
        controls,
        dcc.Tabs(id="tabs", value="overview", className="tabs", children=[
            dcc.Tab(label="Investment case", value="overview", children=tab_overview,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="How it works", value="how", children=tab_how,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="Live power prices", value="prices", children=tab_prices,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="Tracker value", value="value", children=tab_value,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="Batteries", value="battery", children=tab_battery,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="Supply chain & China", value="supply", children=tab_supply,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="Data & method", value="method", children=tab_method,
                    className="tab", selected_className="tab--selected"),
        ]),
    ]),
    dcc.Store(id="version", data=DATA.version),
    dcc.Interval(id="tick", interval=60 * 1000),
])


# =========================================================================== callbacks
@app.callback(Output("version", "data"), Output("last-update", "children"),
              Output("btn-refresh", "children"), Output("clock", "children"),
              Input("tick", "n_intervals"), Input("btn-refresh", "n_clicks"), State("version", "data"))
def poll(_, clicks, current):
    """Every minute: has the background update produced new data? Also handles 'Refresh now'."""
    if callback_context.triggered_id == "btn-refresh" and clicks and not DATA.updating:
        threading.Thread(target=run_update, daemon=True).start()
    label = "Updating…" if DATA.updating else "Refresh now"
    text = f"Updated {DATA.last_update()}"
    now = madrid(pd.Timestamp.now(tz="UTC"), "%a %d %b, %H:%M")
    return (DATA.version if DATA.version != current else no_update), text, label, f"🕒 Madrid {now}"


@app.callback(Output("headline", "children"), Output("kpi-cards", "children"),
              Output("g-map", "figure"), Output("thesis", "children"),
              Input("version", "data"), Input("unit", "value"), Input("window", "value"),
              Input("design", "value"))
def overview(_, unit, window, design=BASE_DESIGN):
    econ = economics(window, DEFAULTS["capex_premium"], DEFAULTS["opex_premium"], DEFAULTS["wacc"],
                     DEFAULTS["life"], 0, DEFAULTS["gain_realised"], design)
    snap = model.latest_snapshot(DATA.conv(unit)).set_index("market")
    e = econ.set_index("market")

    gain, pb = e["revenue_gain"], e["payback"]
    win_txt = {30: "the last 30 days", 90: "the last 90 days", 365: "the last 12 months"}[window]
    headline = html.Div([
        html.Span("THE INVESTMENT CASE IN ONE LINE", className="eyebrow"),
        html.H2([f"Across our 5 markets, a {TRACKER_TYPES[design]['name']} tracker earned ",
                 html.Span(f"+{gain.min():.0%} to +{gain.max():.0%}", className="hl"),
                 " more revenue per MW than fixed-tilt over ", win_txt,
                 ", paying back its cost premium in ",
                 html.Span(f"{pb.min():.1f}–{pb.max():.1f} years", className="hl"), "."]),
    ])

    cards = []
    for code in MARKET_CODES:
        m = MARKETS[code]
        if code not in snap.index or code not in e.index:
            cards.append(card([html.H4(f"{m['flag']} {m['name']}"), html.P("No data yet")], "kpi"))
            continue
        s, r = snap.loc[code], e.loc[code]
        u = unit_label(unit, code)
        delta = s["delta"]
        cards.append(card([
            html.Div([html.Span(m["flag"], className="flag"), html.H4(m["name"])], className="kpi-head"),
            html.Div("Latest day-ahead price (daily avg)", className="kpi-label"),
            html.Div([html.Span(fmt_money(s["price"], unit, 1), className="kpi-value"),
                      html.Span(u, className="kpi-unit")]),
            html.Div([html.Span("▲" if delta >= 0 else "▼"),
                      f" {abs(delta):.0%} vs 30-day avg · {pd.Timestamp(s['date']):%d %b}"],
                     className=f"kpi-delta {'up' if delta >= 0 else 'down'}"),
            dcc.Graph(figure=gx.fig_spark(s["spark"], MARKET_COLORS[code]),
                      config={"staticPlot": True}, className="spark"),
            html.Div([
                html.Div([html.Div("Tracker uplift", className="kpi-label"),
                          html.Div(f"+${r['uplift']/1000:,.0f}k", className="kpi-small"),
                          html.Div("per MWp / yr", className="kpi-unit")]),
                html.Div([html.Div("Payback", className="kpi-label"),
                          html.Div(f"{r['payback']:.1f} yrs" if r["payback"] == r["payback"] else "n/a",
                                   className="kpi-small"),
                          html.Div("on cost premium", className="kpi-unit")]),
            ], className="kpi-foot"),
        ], "kpi"))

    bat = bt.battery_economics(model.last_days(DATA.conv("USD"), window), BATTERY["duration"], BATTERY["rte"],
                               BATTERY["capex"], BATTERY["opex_pct"], BATTERY["life"], DEFAULTS["wacc"])
    bat_best = bat.sort_values("revenue").iloc[-1]
    sc = supply.all_markets(supply.diesel_usd(DATA.diesel, DATA.fx), latest_driver("ALI=F", 2500))
    landed = sc.groupby("market")["cost"].sum()
    us_duty = sc[(sc["market"] == "US") & (sc["step"] == "Import tariff")]["cost"].sum()
    best = e["uplift"].idxmax()
    shape_best = e["capture_premium"].idxmax()
    zero = e["zero_price_share"]
    thesis = html.Ul([
        html.Li([html.B("Trackers are the default choice. "),
                 f"They produce {e['energy_gain'].min():.0%}–{e['energy_gain'].max():.0%} more energy "
                 "than fixed-tilt at the same sites."]),
        html.Li([html.B("And they sell it at better prices. "),
                 f"Midday prices are falling as solar grows; trackers shift output to the morning and "
                 f"evening. The capture premium is highest in {MARKETS[shape_best]['name']} "
                 f"(+${e.at[shape_best, 'capture_premium']:,.1f}/MWh)."]),
        html.Li([html.B(f"{MARKETS[best]['name']} offers the largest uplift: "),
                 f"+${e.at[best, 'uplift']/1000:,.0f}k per MWp every year."]),
        html.Li([html.B("Cannibalisation is real. "),
                 f"Up to {zero.max():.0%} of solar hours cleared at or near zero "
                 f"({MARKETS[zero.idxmax()]['name']}), which makes shoulder-hour output more valuable."]),
        html.Li([html.B("Batteries are the next leg. "),
                 f"A 4-hour battery next to the plant earns up to ${bat_best['revenue']/1000:,.0f}k per MW a year "
                 f"in {MARKETS[bat_best['market']]['name']} (payback {bat_best['payback']:.1f} yrs)."]),
        html.Li([html.B("Supply chain matters. "),
                 f"A tracker made in China costs {landed.min()/1e4:.1f}-{landed.max()/1e4:.1f}¢/Wp delivered "
                 f"and installed; US tariffs alone add {us_duty/1e4:.1f}¢."]),
    ], className="thesis")
    return headline, cards, gx.fig_uplift(econ), thesis


@app.callback(Output("g-daily", "figure"), Output("fc-note", "children"),
              Input("version", "data"), Input("unit", "value"), Input("markets", "value"),
              Input("focus", "value"), Input("show-fc", "value"))
def prices_daily(_, unit, markets, focus, show_fc):
    conv = DATA.conv(unit)
    d = model.daily(conv)
    if unit == "local":  # different currencies can't share an axis: show the focus market only
        markets = [focus]
    fc, note = None, ""
    if show_fc and focus in d["market"].unique():
        res = model.forecast_daily(d, focus)
        fc = {**res, "market": focus}
        better = res["mae_model"] < res["mae_naive"]
        note = (f"Forecast for {MARKETS[focus]['name']}: Ridge regression on lagged prices. "
                f"Backtest error (MAE, last 28 days) {res['mae_model']:,.1f} vs "
                f"{res['mae_naive']:,.1f} for the 'same day last week' benchmark — "
                f"{'the model beats the benchmark' if better else 'the benchmark is hard to beat'}. "
                "Shaded band ≈ 80% range.")
        if focus not in markets:
            markets = list(markets) + [focus]
    if unit == "local":
        note = "Local currencies are not comparable, so only the focus market is shown. " + note
    return gx.fig_daily(d, markets, unit_label(unit, focus), fc), note


@app.callback(Output("g-shape", "figure"), Output("g-heat", "figure"), Output("price-table", "children"),
              Input("version", "data"), Input("unit", "value"), Input("focus", "value"),
              Input("window", "value"))
def prices_detail(_, unit, focus, window):
    conv = model.last_days(DATA.conv(unit), window)
    shape = model.hourly_shape(conv, DATA.profiles, focus)
    heat = model.last_days(DATA.conv(unit), 365)
    rows = []
    for code in MARKET_CODES:
        g = conv[conv["market"] == code]["value"]
        if g.empty:
            continue
        u = unit_label(unit, code)
        rows.append(html.Tr([
            html.Td(f"{MARKETS[code]['flag']} {MARKETS[code]['name']}"),
            html.Td(f"{g.mean():,.1f}"), html.Td(f"{g.min():,.1f}"), html.Td(f"{g.max():,.1f}"),
            html.Td(f"{g.std():,.1f}"), html.Td(f"{(g <= 0).mean():.1%}"), html.Td(u)]))
    table = html.Table([html.Thead(html.Tr([html.Th(h) for h in
                        ["Market", "Average", "Min", "Max", "Volatility (σ)", "Hours ≤ 0", "Unit"]])),
                        html.Tbody(rows)], className="tbl")
    return (gx.fig_shape(shape, focus, unit_label(unit, focus)),
            gx.fig_heatmap(heat, focus, unit_label(unit, focus)), table)


@app.callback(Output("capex", "value"), Output("opex", "value"), Output("wacc", "value"),
              Output("life", "value"), Output("shift", "value"), Output("realised", "value"),
              Input("btn-reset", "n_clicks"), prevent_initial_call=True)
def reset(_):
    return (DEFAULTS["capex_premium"] * 100, DEFAULTS["opex_premium"], DEFAULTS["wacc"],
            DEFAULTS["life"], DEFAULTS["price_shift"], DEFAULTS["gain_realised"])


@app.callback(Output("g-value", "figure"), Output("g-capture", "figure"), Output("g-waterfall", "figure"),
              Output("econ-table", "children"),
              Input("version", "data"), Input("window", "value"), Input("focus", "value"),
              Input("capex", "value"), Input("opex", "value"), Input("wacc", "value"),
              Input("life", "value"), Input("shift", "value"), Input("realised", "value"),
              Input("design", "value"))
def value_tab(_, window, focus, capex, opex, wacc, life, shift, realised, design=BASE_DESIGN):
    econ = economics(window, capex / 100, opex, wacc, life, shift, realised, design)
    e = econ.set_index("market")
    rows = []
    for code in e.index:
        r = e.loc[code]
        rows.append(html.Tr([
            html.Td(f"{MARKETS[code]['flag']} {MARKETS[code]['name']}"),
            html.Td(f"{r['yield_fixed']:,.0f} → {r['yield_tracker']:,.0f}"),
            html.Td(f"+{r['energy_gain']:.1%}"),
            html.Td(f"{r['capture_fixed']:,.1f} → {r['capture_tracker']:,.1f}"),
            html.Td(f"${r['uplift']/1000:,.1f}k"),
            html.Td(f"{r['value_per_wp']*100:,.1f}¢"),
            html.Td(f"{r['payback']:.1f}" if r["payback"] == r["payback"] else "n/a"),
            html.Td(f"{r['irr']:.0%}" if r["irr"] == r["irr"] else "n/a"),
            html.Td(f"{'-' if r['npv'] < 0 else ''}${abs(r['npv'])/1000:,.0f}k",
                    className="pos" if r["npv"] > 0 else "neg"),
        ]))
    heads = ["Market", "Yield MWh/MWp (fixed → tracker)", "Energy gain", "Capture USD/MWh (fixed → tracker)",
             "Extra revenue / yr", "Value created", "Payback (yrs)", "IRR on premium", "NPV per MWp"]
    table = html.Table([html.Thead(html.Tr([html.Th(h) for h in heads])), html.Tbody(rows)], className="tbl")
    focus_row = econ[econ["market"] == focus]
    wf = gx.fig_waterfall(focus_row.iloc[0]) if not focus_row.empty else gx.empty()
    prem = float(econ.loc[econ["market"] == focus, "capex"].iloc[0]) / 1e6 if focus in set(econ["market"]) \
        else capex / 100
    return gx.fig_value(econ, prem), gx.fig_capture(econ, "USD/MWh"), wf, table


for _sid, _fmt in [("capex", "{:.1f}¢/Wp"), ("opex", "{:.1f}k"), ("wacc", "{:.1f}%"),
                   ("life", "{:d} yrs"), ("shift", "{:+d}%"), ("realised", "{:d}%"),
                   ("bat-capex", "${:d}/kWh"), ("bat-rte", "{:d}%"), ("sc-steel", "${:d}/t"),
                   ("sc-freight", "{:d}%")]:
    @app.callback(Output(f"{_sid}-val", "children"), Input(_sid, "value"))
    def _show(v, _f=_fmt):
        return _f.format(int(v) if "d}" in _f else v)


# --------------------------------------------------------------------------- how it works
MATERIAL_PILL = {"steel": ("Steel", "#5B6F8F"), "aluminium": ("Aluminium", "#A9B4C4"),
                 "electronics": ("Electronics", ORANGE)}


@app.callback(Output("how-tracker", "children"), Output("g-materials", "figure"), Output("parts-table", "children"),
              Output("how-journey", "children"), Output("country-title", "children"),
              Output("country-facts", "children"), Output("how-designs", "children"),
              Output("design-title", "children"), Output("design-facts", "children"),
              Output("g-design-specs", "figure"), Output("g-design-fit", "figure"),
              Input("version", "data"), Input("tabs", "value"), Input("focus", "value"), Input("window", "value"),
              Input("design", "value"))
def how_tab(_, tab="how", focus="ES", window=365, design=BASE_DESIGN):
    if tab != "how":
        return (no_update,) * 11
    m, s, td = MARKETS[focus], SUPPLY[focus], TRACKER_TYPES[design]
    conv = model.last_days(DATA.conv("USD"), window)
    shape = model.hourly_shape(conv, DATA.profiles, focus)
    tracker = anim("tracker", {"name": m["name"], "unit": "USD/MWh", "scene": s["scene"],
                               "high": td["high"], "design_name": td["name"],
                               "p": shape["price"].round(1).tolist(), "f": shape["fixed"].round(0).tolist(),
                               "t": shape["tracker"].round(0).tolist()}, "anim-tracker")

    rows = []
    for c in COMPONENTS:
        lab, col = MATERIAL_PILL[c["kind"]]
        rows.append(html.Tr([html.Td(html.B(c["name"])),
                             html.Td(html.Span(c["material"], className="pill", style={"background": col})),
                             html.Td(f"{c['t_per_mwp']:.1f} t" if c["t_per_mwp"] >= 0.1 else "—"),
                             html.Td(c["origin"]), html.Td(c["what"], className="msg")]))
    parts = html.Table([html.Thead(html.Tr([html.Th(h) for h in
                        ["Part", "Material", "Per MWp", "Usually made in", "What it does"]])),
                        html.Tbody(rows)], className="tbl")

    dz = supply.diesel_usd(DATA.diesel, DATA.fx).set_index("market")
    d_usd = float(dz["usd"].get(focus, 1.5)) if not dz.empty else 1.5
    d_loc = float(dz["price"].get(focus, d_usd)) if not dz.empty else d_usd
    steps = supply.door_to_door(focus, d_usd, latest_driver("ALI=F", 2500), design=design)
    journey = anim("journey", {
        "name": m["name"], "port": s["port"], "nm": s["nm"], "km": s["km"], "tariff": s["tariff"],
        "tariff_note": s["tariff_note"], "scene": s["scene"], "vegetation": s["vegetation"],
        "terrain": s["terrain"], "diesel_usd": round(d_usd, 3),
        "diesel_local": f"{d_loc:.2f} {m['currency']}/L", "containers": round(float(steps["containers"].iloc[0]), 2),
        "steps": steps[["step", "cost", "days", "detail"]].round(1).to_dict("records")}, "anim-journey")
    total_days, total_cost = int(steps["days"].sum()), steps["cost"].sum()
    facts = html.Div([
        html.Div([html.Span("⏱", className="fi"), html.Div([html.B(f"{total_days} days"), html.Br(),
                  html.Span("from order to first kWh")])], className="fact"),
        html.Div([html.Span("💲", className="fi"), html.Div([html.B(f"{total_cost/1e4:.1f}¢ per Wp"), html.Br(),
                  html.Span("delivered and installed")])], className="fact"),
        html.Div([html.Span("🚢", className="fi"), html.Div([html.B(f"Shanghai → {s['port']}"), html.Br(),
                  html.Span(f"{s['nm']:,} nm · {s['sea_days']} days at sea")])], className="fact"),
        html.Div([html.Span("🛃", className="fi"), html.Div([html.B(f"Tariff {s['tariff']}%"), html.Br(),
                  html.Span(s["tariff_note"])])], className="fact"),
        html.Div([html.Span("⛽", className="fi"), html.Div([html.B(f"Diesel {d_loc:.2f} {m['currency']}/L"),
                  html.Br(), html.Span(f"${d_usd:.2f}/L · {s['km']} km by truck")])], className="fact"),
        html.Div([html.Span("🌳", className="fi"), html.Div([html.B(s["vegetation"]), html.Br(),
                  html.Span(f"{s['terrain']}. {s['soil']}")])], className="fact"),
    ])
    # four designs compared, best feasible design for the focus market
    cmp = designs.compare(capture(window), DEFAULTS["capex_premium"], DEFAULTS["opex_premium"],
                          DEFAULTS["wacc"], DEFAULTS["life"], 0, DEFAULTS["gain_realised"])
    best = designs.best_design(cmp)
    keys = ["name", "short", "high", "rows_per_drive", "drives", "piles", "max_slope", "what", "pros", "cons"]
    designs_anim = anim("designs", {"types": {c: {k: t[k] for k in keys} for c, t in TRACKER_TYPES.items()},
                                    "selected": design, "best": best.get(focus), "country": m["name"]},
                        "anim-designs")
    row = cmp[(cmp["market"] == focus) & (cmp["design"] == design)].iloc[0]
    base = cmp[(cmp["market"] == focus) & (cmp["design"] == BASE_DESIGN)].iloc[0]
    fits = "fits" if row["feasible"] else "does NOT fit"
    dfacts = html.Div([
        html.P(td["what"]),
        html.Div([html.Span("👍", className="fi"), html.Div(td["pros"])], className="fact"),
        html.Div([html.Span("👎", className="fi"), html.Div(td["cons"])], className="fact"),
        html.Div([html.Span("⛰️", className="fi"), html.Div([html.B(f"{fits} {m['name']}"), html.Br(),
                  html.Span(f"typical slope {SITE[focus]['slope']}% vs max {td['max_slope']}%")])], className="fact"),
        html.Div([html.Span("💲", className="fi"), html.Div([
            html.B(f"{row['capex']/1e4:.1f}¢/Wp premium over fixed-tilt"), html.Br(),
            html.Span(f"NPV {row['npv']/1000:+,.0f}k per MWp "
                      f"({(row['npv'] - base['npv'])/1000:+,.1f}k vs 1P single-row)")])], className="fact"),
        html.Div([html.Span("★", className="fi"), html.Div([html.B(f"Best for {m['name']}: "
                  f"{TRACKER_TYPES[best[focus]]['name']}" if focus in best else "—")])], className="fact"),
    ])
    return (tracker, gx.fig_materials(COMPONENTS), parts, journey,
            f"{m['flag']} {m['name']}: the journey in numbers", facts, designs_anim,
            f"{td['name']} in {m['name']}", dfacts, gx.fig_design_specs(TRACKER_TYPES, design),
            gx.fig_design_fit(cmp, TRACKER_TYPES))


# --------------------------------------------------------------------------- batteries
HOME_MWH = 3.5  # average household consumption per year (order of magnitude, EU/LatAm)


@app.callback(Output("bat-kpis", "children"), Output("bat-anim", "children"), Output("g-bat-day", "figure"),
              Output("g-bat-markets", "figure"), Output("g-curtail", "figure"), Output("bat-table", "children"),
              Input("version", "data"), Input("tabs", "value"), Input("focus", "value"), Input("window", "value"),
              Input("bat-dur", "value"), Input("bat-capex", "value"), Input("bat-rte", "value"))
def battery_tab(_, tab="battery", focus="ES", window=365, dur=4, capex=200, rte=88):
    if tab != "battery":
        return (no_update,) * 6
    conv = model.last_days(DATA.conv("USD"), window)
    bat = bt.battery_economics(conv, dur, rte, capex, BATTERY["opex_pct"], BATTERY["life"], DEFAULTS["wacc"])
    cur = bt.curtailment(conv, DATA.profiles, BATTERY["ratio"], dur, rte)
    avg = bt.average_day(conv, DATA.profiles, focus, dur)
    b, c = bat.set_index("market"), cur.set_index("market")
    m = MARKETS[focus]
    plant = 100  # MWp
    kp = [
        ("Solar energy at ≤ 0 prices", f"{c.at[focus, 'curtailed_tracker'] * plant:,.0f} MWh",
         f"{c.at[focus, 'share_tracker']:.1%} of a 100 MWp tracker plant's year"),
        ("Saved by a 25 MW battery", f"{c.at[focus, 'recovered'] * plant:,.0f} MWh",
         f"≈ {c.at[focus, 'recovered'] * plant / HOME_MWH:,.0f} homes for a year"),
        ("Battery earnings", f"${b.at[focus, 'revenue'] / 1000:,.0f}k",
         f"per MW per year · {b.at[focus, 'spread']:,.0f} $/MWh daily spread"),
        ("Battery payback", f"{b.at[focus, 'payback']:.1f} yrs" if b.at[focus, "payback"] == b.at[focus, "payback"]
         else "n/a", f"capex ${capex}/kWh · IRR {b.at[focus, 'irr']:.0%}"),
    ]
    kpis = [card([html.Div(f"{m['flag']} {m['name'].upper()} · {k[0]}", className="kpi-label"),
                  html.Div(k[1], className="kpi-value"), html.Div(k[2], className="kpi-unit")], "kpi")
            for k in kp]
    anim_el = anim("battery", {"name": m["name"], "unit": "USD/MWh", "rte": rte,
                               "p": avg["price"].round(1).tolist(), "t": avg["tracker"].round(0).tolist(),
                               "z": avg["zero_share"].round(2).tolist(), "a": avg["action"].tolist()},
                   "anim-battery")
    rows = []
    for code in MARKET_CODES:
        if code not in b.index:
            continue
        rows.append(html.Tr([
            html.Td(f"{MARKETS[code]['flag']} {MARKETS[code]['name']}"),
            html.Td(f"{c.at[code, 'share_fixed']:.1%} → {c.at[code, 'share_tracker']:.1%}"),
            html.Td(f"{c.at[code, 'recovered'] * plant:,.0f} MWh"),
            html.Td(f"${b.at[code, 'spread']:,.0f}"),
            html.Td(f"${b.at[code, 'revenue']/1000:,.0f}k"),
            html.Td(f"{b.at[code, 'payback']:.1f}" if b.at[code, "payback"] == b.at[code, "payback"] else "n/a"),
            html.Td(f"{b.at[code, 'irr']:.0%}" if b.at[code, "irr"] == b.at[code, "irr"] else "n/a"),
            html.Td(f"{'-' if b.at[code, 'npv'] < 0 else ''}${abs(b.at[code, 'npv'])/1e6:,.2f}M",
                    className="pos" if b.at[code, "npv"] > 0 else "neg")]))
    heads = ["Market", "Solar energy at ≤0 price (fixed → tracker)", "Saved per 100 MWp / yr",
             "Daily spread", "Battery revenue / MW / yr", "Payback (yrs)", "IRR", "NPV per MW"]
    table = html.Table([html.Thead(html.Tr([html.Th(h) for h in heads])), html.Tbody(rows)], className="tbl")
    return (kpis, anim_el, gx.fig_battery_day(avg, focus, "USD/MWh"), gx.fig_battery_markets(bat),
            gx.fig_curtailment(cur), table)


# --------------------------------------------------------------------------- supply chain
@app.callback(Output("g-landed", "figure"), Output("g-timeline", "figure"), Output("g-diesel", "figure"),
              Output("g-china", "figure"), Output("tariff-table", "children"),
              Input("version", "data"), Input("tabs", "value"), Input("focus", "value"),
              Input("sc-steel", "value"), Input("sc-freight", "value"), Input("sc-tariff", "value"),
              Input("design", "value"))
def supply_tab(_, tab="supply", focus="ES", steel=480, freight=100, tariff="today", design=BASE_DESIGN):
    if tab != "supply":
        return (no_update,) * 5
    tariffs = {c: (0 if tariff == "none" else SUPPLY[c]["tariff"] + (25 if tariff == "war" else 0))
               for c in MARKET_CODES}
    dz = supply.diesel_usd(DATA.diesel, DATA.fx)
    tab_ = supply.all_markets(dz, latest_driver("ALI=F", 2500), steel, tariffs, freight, design)
    totals = tab_.groupby("market")["cost"].sum()
    rows = [html.Tr([html.Td(f"{MARKETS[c]['flag']} {MARKETS[c]['name']}"), html.Td(f"{tariffs[c]}%"),
                     html.Td(SUPPLY[c]["tariff_note"], className="msg"),
                     html.Td(f"{tab_[(tab_.market == c) & (tab_.step == 'Import tariff')]['cost'].sum()/1e4:.1f}¢"),
                     html.Td(f"{totals[c]/1e4:.1f}¢")]) for c in MARKET_CODES]
    table = html.Div([html.Table([html.Thead(html.Tr([html.Th(h) for h in
                      ["Market", "Tariff applied", "Rule today", "Tariff cost / Wp", "Total cost / Wp"]])),
                      html.Tbody(rows)], className="tbl"),
                      html.P("Indicative rates from public sources (US Section 232/301, EU steel regulation "
                             "2026/1384, Mexico non-FTA tariff decree, Brazil Gecex quotas). Check the official "
                             "schedules before any decision.", className="note")])
    return (gx.fig_landed_cost(tab_), gx.fig_timeline(tab_, focus), gx.fig_diesel(dz),
            gx.fig_china_share(DATA.trade, HS_CODES), table)


@app.callback(Output("dl", "data"), Input("btn-dl", "n_clicks"),
              State("window", "value"), State("capex", "value"), State("opex", "value"),
              State("wacc", "value"), State("life", "value"), State("shift", "value"),
              State("realised", "value"), State("design", "value"), prevent_initial_call=True)
def download(_, window, capex, opex, wacc, life, shift, realised, design=BASE_DESIGN):
    econ = economics(window, capex / 100, opex, wacc, life, shift, realised, design).round(4)
    econ.insert(1, "name", econ["market"].map(lambda c: MARKETS[c]["name"]))
    return dcc.send_data_frame(econ.to_csv, f"tracker_economics_{datetime.now():%Y%m%d}.csv", index=False)


# Tabs only mount their content when opened, so these callbacks also listen to the tab.
@app.callback(Output("g-commod", "figure"), Output("g-fx", "figure"), Output("g-peers", "figure"),
              Input("version", "data"), Input("tabs", "value"))
def drivers_tab(_, tab="supply"):
    if tab != "supply":
        return no_update, no_update, no_update
    dr = DATA.drivers
    labels = DRIVER_TICKERS
    commod = gx.fig_indexed(dr[dr["ticker"].isin(["HRC=F", "ALI=F"])], labels,
                            "Steel and aluminium: the tracker's main inputs",
                            {"HRC=F": NAVY, "ALI=F": MUTED})
    peers = gx.fig_indexed(dr[dr["ticker"].isin(["NXT", "ARRY", "TAN"])], labels,
                           "Listed tracker peers vs solar equities",
                           {"NXT": ORANGE, "ARRY": NAVY, "TAN": "#8C96A8"})
    fx = DATA.fx.copy()
    fx_long = pd.DataFrame()
    if not fx.empty:
        per_usd = pd.DataFrame({"date": fx["date"], "EUR": fx["USD"] / fx["EUR"],
                                "BRL": fx["USD"] / fx["BRL"], "MXN": fx["USD"] / fx["MXN"]})
        per_usd = per_usd[per_usd["date"] >= per_usd["date"].max() - pd.Timedelta(days=365)]
        fx_long = per_usd.melt(id_vars="date", var_name="ticker", value_name="value")
    fxfig = gx.fig_indexed(fx_long, {"EUR": "Euro", "BRL": "Brazilian real", "MXN": "Mexican peso"},
                           "Our markets' currencies vs the US dollar (up = stronger)",
                           {"EUR": NAVY, "BRL": MARKET_COLORS["BR"], "MXN": MARKET_COLORS["MX"]})
    return commod, fxfig, peers


@app.callback(Output("source-table", "children"), Output("market-table", "children"),
              Input("version", "data"), Input("tabs", "value"))
def method_tab(_, tab="method"):
    if tab != "method":
        return no_update, no_update
    log = DATA.log
    names = {**{f"prices_{c}": f"{MARKETS[c]['flag']} {MARKETS[c]['name']} prices · {MARKETS[c]['source']}"
                for c in MARKET_CODES},
             "fx_ecb": "Exchange rates · European Central Bank",
             "drivers_yahoo": "Steel, aluminium and peers · Yahoo Finance",
             "diesel_ES": "🇪🇸 Diesel · Ministry for Energy (live)",
             "diesel_IT": "🇮🇹 Diesel · MIMIT (daily)",
             "diesel_US": "🇺🇸 Diesel · EIA (weekly)",
             "diesel_BR": "🇧🇷 Diesel · ANP (weekly)",
             "diesel_MX": "🇲🇽 Diesel · CRE (daily)",
             "trade_comtrade": "Imports from China · UN Comtrade (annual)",
             "solar_pvgis": "Solar profiles · EU JRC PVGIS"}
    last_point = DATA.prices.groupby("market")["ts_utc"].max() if not DATA.prices.empty else {}
    rows = []
    for src, label in names.items():
        runs = log[log["source"] == src] if not log.empty else log
        if runs.empty:
            status, when, msg = "—", "—", ""
        else:
            last = runs.iloc[-1]
            status, when, msg = last["status"], madrid(last["run_at"]), last["message"]
        latest = ""
        if src.startswith("prices_") and src[7:] in getattr(last_point, "index", []):
            latest = madrid(last_point[src[7:]])
        badge = html.Span("● OK" if status == "ok" else ("● Error" if status == "error" else status),
                          className=f"badge {'ok' if status == 'ok' else 'err' if status == 'error' else ''}")
        rows.append(html.Tr([html.Td(label), html.Td(badge), html.Td(when), html.Td(latest),
                             html.Td(str(msg) if str(msg) != "nan" else "", className="msg")]))
    src_tbl = html.Table([html.Thead(html.Tr([html.Th(h) for h in
                          ["Source", "Status", "Last run (Madrid time)", "Latest price hour (Madrid time)", "Message"]])),
                          html.Tbody(rows)], className="tbl")
    mrows = [html.Tr([html.Td(f"{m['flag']} {m['name']}"), html.Td(m["zone"]), html.Td(m["currency"]),
                      html.Td(m["site"]["label"])]) for m in MARKETS.values()]
    mkt_tbl = html.Table([html.Thead(html.Tr([html.Th(h) for h in
                          ["Market", "Price zone", "Currency", "Solar site"]])), html.Tbody(mrows)],
                         className="tbl")
    return src_tbl, mkt_tbl


if os.getenv("ENABLE_SCHEDULER", "1") == "1":
    start_scheduler()

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=int(os.getenv("PORT", 8050)))
