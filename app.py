"""Tracker Market Intelligence: live power-market evidence for the solar tracker investment case.

Run locally:   python app.py          -> http://127.0.0.1:8050
Production:    gunicorn app:server    (see Procfile / render.yaml)
"""
from __future__ import annotations

import os
import threading
from datetime import datetime, timezone

import pandas as pd
from dash import Dash, Input, Output, State, callback_context, dcc, html, no_update

from src import graphics as gx
from src import model, store
from src.config import DEFAULTS, DRIVER_TICKERS, MARKET_CODES, MARKET_COLORS, MARKETS, MUTED, NAVY, ORANGE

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
        ts = pd.to_datetime(ok["run_at"].max(), utc=True)
        return f"{ts:%d %b %Y, %H:%M} UTC"


DATA = Cache()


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


def economics(window_days: int, capex: float, opex: float, wacc: float, life: int, shift: float,
              realised: float = DEFAULTS["gain_realised"]):
    """Tracker economics are always computed in USD so markets are comparable."""
    conv = model.last_days(DATA.conv("USD"), window_days)
    cap = model.capture_prices(conv, DATA.profiles)
    return model.tracker_economics(cap, capex, opex, wacc, life, shift, realised)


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

tab_drivers = html.Div([
    section_title("Market drivers",
                  "What moves tracker costs and sentiment: steel and aluminium (the main input), "
                  "exchange rates in our markets and listed tracker peers."),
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
""")]),
        card([html.H3("Market definitions"), html.Div(id="market-table"),
              html.P("Representative zones were chosen where utility-scale solar is built. "
                     "Brazil uses the ONS marginal cost of operation (CMO), which sets the "
                     "settlement price (PLD) within regulatory bounds.", className="note")]),
    ], className="grid-2"),
    html.P("Academic project. Illustrative analysis based on public data; not investment advice.",
           className="disclaimer"),
])

app = Dash(__name__, title="Tracker Market Intelligence", update_title=None,
           external_stylesheets=["https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"])
server = app.server  # needed by gunicorn

app.layout = html.Div([
    header,
    html.Main([
        controls,
        dcc.Tabs(id="tabs", value="overview", className="tabs", children=[
            dcc.Tab(label="Investment case", value="overview", children=tab_overview,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="Live power prices", value="prices", children=tab_prices,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="Tracker value", value="value", children=tab_value,
                    className="tab", selected_className="tab--selected"),
            dcc.Tab(label="Market drivers", value="drivers", children=tab_drivers,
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
              Output("btn-refresh", "children"),
              Input("tick", "n_intervals"), Input("btn-refresh", "n_clicks"), State("version", "data"))
def poll(_, clicks, current):
    """Every minute: has the background update produced new data? Also handles 'Refresh now'."""
    if callback_context.triggered_id == "btn-refresh" and clicks and not DATA.updating:
        threading.Thread(target=run_update, daemon=True).start()
    label = "Updating…" if DATA.updating else "Refresh now"
    text = f"Updated {DATA.last_update()}"
    return (DATA.version if DATA.version != current else no_update), text, label


@app.callback(Output("headline", "children"), Output("kpi-cards", "children"),
              Output("g-map", "figure"), Output("thesis", "children"),
              Input("version", "data"), Input("unit", "value"), Input("window", "value"))
def overview(_, unit, window):
    econ = economics(window, DEFAULTS["capex_premium"], DEFAULTS["opex_premium"], DEFAULTS["wacc"],
                     DEFAULTS["life"], 0)
    snap = model.latest_snapshot(DATA.conv(unit)).set_index("market")
    e = econ.set_index("market")

    gain, pb = e["revenue_gain"], e["payback"]
    win_txt = {30: "the last 30 days", 90: "the last 90 days", 365: "the last 12 months"}[window]
    headline = html.Div([
        html.Span("THE INVESTMENT CASE IN ONE LINE", className="eyebrow"),
        html.H2([f"Across our 5 markets, a single-axis tracker earned ",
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
                 f"Up to {zero.max():.0%} of solar hours cleared at or below zero "
                 f"({MARKETS[zero.idxmax()]['name']}), which makes shoulder-hour output more valuable."]),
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
              Input("life", "value"), Input("shift", "value"), Input("realised", "value"))
def value_tab(_, window, focus, capex, opex, wacc, life, shift, realised):
    econ = economics(window, capex / 100, opex, wacc, life, shift, realised)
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
            html.Td(f"${r['npv']/1000:,.0f}k", className="pos" if r["npv"] > 0 else "neg"),
        ]))
    heads = ["Market", "Yield MWh/MWp (fixed → tracker)", "Energy gain", "Capture USD/MWh (fixed → tracker)",
             "Extra revenue / yr", "Value created", "Payback (yrs)", "IRR on premium", "NPV per MWp"]
    table = html.Table([html.Thead(html.Tr([html.Th(h) for h in heads])), html.Tbody(rows)], className="tbl")
    focus_row = econ[econ["market"] == focus]
    wf = gx.fig_waterfall(focus_row.iloc[0]) if not focus_row.empty else gx.empty()
    return gx.fig_value(econ, capex / 100), gx.fig_capture(econ, "USD/MWh"), wf, table


for _sid, _fmt in [("capex", "{:.1f}¢/Wp"), ("opex", "{:.1f}k"), ("wacc", "{:.1f}%"),
                   ("life", "{:d} yrs"), ("shift", "{:+d}%"), ("realised", "{:d}%")]:
    @app.callback(Output(f"{_sid}-val", "children"), Input(_sid, "value"))
    def _show(v, _f=_fmt):
        return _f.format(int(v) if "d}" in _f else v)


@app.callback(Output("dl", "data"), Input("btn-dl", "n_clicks"),
              State("window", "value"), State("capex", "value"), State("opex", "value"),
              State("wacc", "value"), State("life", "value"), State("shift", "value"),
              State("realised", "value"), prevent_initial_call=True)
def download(_, window, capex, opex, wacc, life, shift, realised):
    econ = economics(window, capex / 100, opex, wacc, life, shift, realised).round(4)
    econ.insert(1, "name", econ["market"].map(lambda c: MARKETS[c]["name"]))
    return dcc.send_data_frame(econ.to_csv, f"tracker_economics_{datetime.now():%Y%m%d}.csv", index=False)


# Tabs only mount their content when opened, so these callbacks also listen to the tab.
@app.callback(Output("g-commod", "figure"), Output("g-fx", "figure"), Output("g-peers", "figure"),
              Input("version", "data"), Input("tabs", "value"))
def drivers_tab(_, tab="drivers"):
    if tab != "drivers":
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
             "solar_pvgis": "Solar profiles · EU JRC PVGIS"}
    last_point = DATA.prices.groupby("market")["ts_utc"].max() if not DATA.prices.empty else {}
    rows = []
    for src, label in names.items():
        runs = log[log["source"] == src] if not log.empty else log
        if runs.empty:
            status, when, msg = "—", "—", ""
        else:
            last = runs.iloc[-1]
            status, when, msg = last["status"], last["run_at"][:16].replace("T", " "), last["message"]
        latest = ""
        if src.startswith("prices_") and src[7:] in getattr(last_point, "index", []):
            latest = f"{last_point[src[7:]]:%d %b %Y %H:%M} UTC"
        badge = html.Span("● OK" if status == "ok" else ("● Error" if status == "error" else status),
                          className=f"badge {'ok' if status == 'ok' else 'err' if status == 'error' else ''}")
        rows.append(html.Tr([html.Td(label), html.Td(badge), html.Td(when), html.Td(latest),
                             html.Td(str(msg) if str(msg) != "nan" else "", className="msg")]))
    src_tbl = html.Table([html.Thead(html.Tr([html.Th(h) for h in
                          ["Source", "Status", "Last run (UTC)", "Latest price hour", "Message"]])),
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
