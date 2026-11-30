"""The course tabs: Power prices, Tracker value, Price forecast, Types of day, Data & API.

Everything here uses only what is taught in the course repository:

* Dash (2_app_visualizaciones/2_Introduccion_a_Dash.py, 3_Callbacks_componentes_core.py):
  html.H2/H3/P/Div/Button, dcc.Graph, dcc.Dropdown, dcc.Checklist and @app.callback with
  Input / Output / State (the "press a button to apply" pattern).
* Plotly (2_app_visualizaciones/1_Visualizaciones_interactivas.ipynb): see course_charts.py.
* pandas (1_Introduccion_Python/5_lectura_de_datos.ipynb and exercises): read_csv, groupby,
  agg, pivot_table, value_counts, describe, shift, sort_values.
* scikit-learn (1_Introduccion_Python/6_modelos_machine_learning.ipynb): see ml.py.
* Flask-RESTful and Render (3_despliegue_apps/): see api.py, Procfile and render.yaml.
"""
from __future__ import annotations

from dash import Input, Output, State, dcc, html, no_update

from . import course_charts as cc
from . import designs, ml, model
from .config import DEFAULTS, MARKET_CODES, MARKETS
from .ui import card, madrid, section_title, table, unit_label

GRAPH = {"displayModeBar": False}


def options(values, fmt="{}", labels=None):
    """Dropdown options from a list of values, as in the course example."""
    return [{"label": labels[v] if labels else fmt.format(v), "value": v} for v in values]


def dropdown(id_, label, values, value, fmt="{}", labels=None):
    return html.Div([html.Label(label, className="mini-label"),
                     dcc.Dropdown(id=id_, options=options(values, fmt, labels), value=value, clearable=False,
                                  searchable=False)], className="dd-block")


# =========================================================================== layouts
tab_prices = html.Div([
    section_title("Wholesale power prices",
                  "Day-ahead prices downloaded from each system operator (requests.get + pandas). "
                  "Day-ahead markets publish tomorrow's prices around midday, so the latest point can be tomorrow."),
    card([
        html.Div([
            dcc.Checklist(id="markets", value=MARKET_CODES, inline=True, className="chips",
                          options=[{"label": f"{MARKETS[c]['flag']} {MARKETS[c]['name']}", "value": c}
                                   for c in MARKET_CODES]),
            html.Button("Show", id="btn-markets", n_clicks=0, className="btn-primary"),
        ], className="row-between"),
        dcc.Graph(id="c-daily", config=GRAPH),
        html.P(id="c-daily-note", className="note"),
    ]),
    html.Div([card([dcc.Graph(id="c-box", config=GRAPH)]),
              card([dcc.Graph(id="c-hist", config=GRAPH)])], className="grid-2"),
    card([dcc.Graph(id="c-profile", config=GRAPH)]),
    html.Div([card([dcc.Graph(id="c-heat", config=GRAPH)]),
              card([dcc.Graph(id="c-donut", config=GRAPH)])], className="grid-2"),
    card([html.H3("Price statistics for the analysis window (pandas describe)"), html.Div(id="c-stats")]),
])

tab_value = html.Div([
    section_title("What a tracker is worth in each market",
                  "Live prices × typical solar output (EU JRC PVGIS) for a fixed-tilt plant and a tracker "
                  "at a representative site. Choose the assumptions and press 'Calculate'."),
    html.Div([
        card([
            html.H3("Assumptions"),
            dropdown("v-capex", "Tracker capex premium (USc/Wp)", [2, 3, 4, 5, 6, 7, 8],
                     DEFAULTS["capex_premium"] * 100, "{:g} ¢/Wp"),
            dropdown("v-opex", "Extra O&M (kUSD/MWp/yr)", [0, 0.5, 1, 1.5, 2, 3], DEFAULTS["opex_premium"],
                     "{:g}k"),
            dropdown("v-wacc", "Discount rate, WACC (%)", [5, 6, 7, 8, 9, 10], DEFAULTS["wacc"], "{:g}%"),
            dropdown("v-life", "Asset life (years)", [20, 25, 30, 35], DEFAULTS["life"], "{} years"),
            dropdown("v-shift", "Power price scenario (%)", [-50, -25, 0, 25, 50], DEFAULTS["price_shift"],
                     "{:+d}%"),
            dropdown("v-realised", "Energy gain achieved vs simulation (%)", [70, 85, 100],
                     DEFAULTS["gain_realised"], "{}%"),
            html.Button("Calculate", id="btn-calc", n_clicks=0, className="btn-primary wide"),
            html.P("Capex premium is for a 1P single-row tracker; the 'Tracker design' selector adjusts it "
                   "per market. Economics are in USD so markets compare on the same basis.", className="note"),
        ], "assumptions"),
        html.Div([
            html.Div([card([dcc.Graph(id="v-capture", config=GRAPH)]),
                      card([dcc.Graph(id="v-uplift", config=GRAPH)])], className="grid-2"),
            html.Div([card([dcc.Graph(id="v-npv", config=GRAPH)]),
                      card([dcc.Graph(id="v-payback", config=GRAPH)])], className="grid-2"),
        ], className="value-main"),
    ], className="value-layout"),
    card([html.H3("Tracker economics by market (per MWp)"), html.Div(id="v-table")]),
])

tab_forecast = html.Div([
    section_title("Price forecast with machine learning",
                  "Supervised regression: predict the next day's average price from past prices, the calendar "
                  "and that day's weather. The model is tested on the most recent 75 days, which it never "
                  "sees while training or tuning, and compared with a naive rule (tomorrow = today)."),
    card([html.Div([
        dropdown("f-model", "Model", list(ml.MODELS), "linear", labels=ml.MODELS),
        html.Button("Train", id="btn-train", n_clicks=0, className="btn-primary"),
        html.P("Market: the 'Focus market' selector at the top.", className="note"),
    ], className="row-controls")]),
    html.Div(id="f-kpis", className="kpi-grid kpi-4"),
    html.Div([card([dcc.Graph(id="f-forecast", config=GRAPH)]),
              card([dcc.Graph(id="f-test", config=GRAPH)])], className="grid-2"),
    html.Div([card([dcc.Graph(id="f-scatter", config=GRAPH)]),
              card([dcc.Graph(id="f-errors", config=GRAPH)])], className="grid-2"),
    html.Div([
        card([html.H3("What the model knows (X) and what it predicts (y)"),
              html.Div([html.P([html.B(f"{g}: "), txt]) for g, txt in ml.FEATURE_GROUPS.items()]),
              html.P([html.B("y: "), "the day's average price minus the average of the last 7 days. The model "
                      "learns how much a day differs from last week; adding that average back gives the price."]),
              html.P("Weather: the model learns with the observed weather. Validation and test use the forecast "
                     "published the day before (Open-Meteo previous runs), which is what a trader knows when "
                     "tomorrow's price is set; the next 7 days use Open-Meteo's latest forecast.",
                     className="note")]),
        card([html.H3("How it is trained"), html.Div(id="f-training")]),
    ], className="grid-2"),
])

tab_daytypes = html.Div([
    section_title("Types of day: clustering with K-Means",
                  "Unsupervised learning: every day of every market becomes 24 numbers (the price at each hour "
                  "minus that day's average). K-Means groups days with a similar shape. Days with a deep "
                  "midday dip are the days when a tracker's morning and evening output is worth most."),
    card([html.Div([
        dropdown("k-k", "Number of types of day (k)", [2, 3, 4, 5, 6], 3),
        html.Button("Group days", id="btn-cluster", n_clicks=0, className="btn-primary"),
        html.P(id="k-note", className="note"),
    ], className="row-controls")]),
    html.Div([card([dcc.Graph(id="k-elbow", config=GRAPH)]),
              card([dcc.Graph(id="k-sil", config=GRAPH)])], className="grid-2"),
    card([dcc.Graph(id="k-profiles", config=GRAPH)]),
    html.Div([card([dcc.Graph(id="k-share", config=GRAPH)]),
              card([dcc.Graph(id="k-donut", config=GRAPH)])], className="grid-2"),
    card([html.H3("The types of day in numbers"), html.Div(id="k-table")]),
])

COURSE_MAP = [
    ("Power prices", "requests.get, pd.read_csv, groupby, pivot_table, describe; Checklist + Button + State; "
     "go.Scatter, go.Box, go.Histogram, make_subplots, go.Heatmap, go.Pie",
     "5_lectura_de_datos.ipynb · 3_Callbacks_componentes_core.py · 1_Visualizaciones_interactivas.ipynb"),
    ("Tracker value", "Python functions, groupby, weighted averages; Dropdown + Button + State; "
     "go.Bar grouped / stacked / horizontal", "3_funciones_y_clases.ipynb · 1_Visualizaciones_interactivas.ipynb"),
    ("Price forecast", "train_test_split (train / validation / test), LinearRegression, ElasticNet with "
     "StandardScaler in a Pipeline, RandomForestRegressor; RMSE, MAE, MAPE, R²", "6_modelos_machine_learning.ipynb"),
    ("Types of day", "KMeans, elbow (inertia_), silhouette_score; value_counts(normalize=True); stacked bars "
     "in %", "6_modelos_machine_learning.ipynb · 1_Visualizaciones_interactivas.ipynb"),
    ("REST API", "Flask-RESTful: Api, Resource, reqparse, abort (404)", "3_despliegue_apps/2_creacion_api_rest"),
    ("Deployment", "server = app.server, gunicorn, Procfile, render.yaml, runtime.txt, requirements.txt",
     "3_despliegue_apps/1_despliegue_apps_render"),
    ("Versioning", "Git + GitHub, virtual environment, .gitignore", "2_app_visualizaciones/0_entornos_y_git"),
]

tab_data = html.Div([
    section_title("Data, methods and REST API",
                  "Every number comes from a public source and is refreshed automatically every 3 hours."),
    card([html.H3("Which course method is used where"),
          table(["Tab", "Methods", "Course material"], [[html.Td(html.B(t)), m, html.Td(w, className="msg")]
                                                       for t, m, w in COURSE_MAP])]),
    card([html.H3("Source status"), html.Div(id="d-sources")]),
    html.Div([
        card([html.H3("How the tracker value is calculated"),
              html.P([html.B("1. Prices. "), "Hourly day-ahead prices for the last 12 months (15- and 30-minute "
                      "products averaged to the hour), converted to USD with daily ECB reference rates."]),
              html.P([html.B("2. Solar profiles. "), "For a representative site in each market, PVGIS (EU JRC) "
                      "simulates the hourly output of a fixed-tilt plant and of a single-axis tracker, averaged "
                      "to a typical day per month."]),
              html.P([html.B("3. Capture price "), "= Σ price × output / Σ output, for each design. Only 85% of "
                      "the simulated extra energy is counted (adjustable)."]),
              html.P([html.B("4. Extra revenue per MWp "), "= more energy + better-priced hours − extra O&M."]),
              html.P([html.B("5. NPV and payback. "), "Present value of the extra revenue over the asset life at "
                      "the chosen WACC, minus the tracker's extra cost; payback = extra cost / extra revenue."])]),
        card([html.H3("Market definitions"), html.Div(id="d-markets"),
              html.P("Representative zones where utility-scale solar is built. Brazil uses the ONS marginal "
                     "cost of operation (CMO), which sets the settlement price (PLD) within regulatory bounds.",
                     className="note")]),
    ], className="grid-2"),
    card([html.H3("REST API: the same data and models as JSON"),
          html.P("Built with Flask-RESTful, as in the course example, on the app's own Flask server, so it is "
                 "deployed at the same URL. Click to open:", className="note"),
          html.Div([html.P([html.A(url, href=url, target="_blank", className="api-link"), f"  ·  {what}"])
                    for url, what in [
                        ("/api", "list of endpoints"),
                        ("/api/markets", "markets, zones and sources"),
                        ("/api/prices/ES?days=1&unit=EUR", "hourly prices"),
                        ("/api/prices/BR/daily?days=30", "daily averages"),
                        ("/api/forecast/IT?model=linear", "7-day forecast and test error"),
                        ("/api/economics?design=2P&capex=4", "tracker value per market"),
                        ("/api/battery/ES?duration=4", "battery and curtailment"),
                        ("/api/status", "last update of every source")]], className="api-list")]),
    html.P("Academic project. Illustrative analysis based on public data; not investment advice.",
           className="disclaimer"),
])


# =========================================================================== cached models
_cache: dict = {}


def cached(key, fn):
    """Keep the last results of the slower models (clustering, forecasts) until the data changes."""
    if key not in _cache:
        if len(_cache) > 64:
            _cache.clear()
        _cache[key] = fn()
    return _cache[key]


def forecast_for(data, market: str, key: str = "linear") -> dict:
    return cached(("fc", data.version, market, key),
                  lambda: ml.train_forecast(ml.model_days(data.conv("USD"), data.model_history), market, key,
                                            data.weather, data.weather_d1))


def models_for(data, market: str):
    return cached(("cmp", data.version, market),
                  lambda: ml.compare_models(ml.model_days(data.conv("USD"), data.model_history), market,
                                            data.weather, data.weather_d1))


def clusters_for(data, window: int, k: int) -> dict:
    return cached(("km", data.version, window, k),
                  lambda: ml.cluster_days(model.last_days(data.conv("USD"), window), k))


def elbow_for(data, window: int):
    def run():
        X = ml.day_profiles(model.last_days(data.conv("USD"), window)).to_numpy()
        return ml.elbow(X), ml.silhouettes(X)
    return cached(("elbow", data.version, window), run)


def warm_up(data) -> None:
    """Train the forecasts and the clustering for every market in the background (at start-up and
    after each data update), so the tabs open instantly even on a small server."""
    for code in MARKET_CODES:
        try:
            forecast_for(data, code, "linear")
            models_for(data, code)
        except Exception:  # noqa: BLE001 - a market without data must not stop the others
            pass
    clusters_for(data, 365, 3)
    elbow_for(data, 365)


def economics_for(data, window, design, capex, opex, wacc, life, shift, realised):
    cap = model.capture_prices(model.last_days(data.conv("USD"), window), data.profiles)
    return designs.economics(cap, design, capex / 100, opex, wacc, life, shift, realised)


# =========================================================================== callbacks
def register_course_callbacks(app, data):
    """Attach the callbacks of the course tabs to the Dash app (same idea as register_api)."""

    @app.callback(Output("c-daily", "figure"), Output("c-daily-note", "children"),
                  Input("btn-markets", "n_clicks"), Input("version", "data"), Input("unit", "value"),
                  Input("focus", "value"), State("markets", "value"))
    def prices_daily(n_clicks, _, unit, focus, markets):
        d = model.daily(data.conv(unit))
        note = ""
        if unit == "local":  # different currencies cannot share an axis
            markets, note = [focus], "Local currencies are not comparable, so only the focus market is shown."
        return cc.daily_lines(d, markets or [], unit_label(unit, focus)), note

    @app.callback(Output("c-box", "figure"), Output("c-hist", "figure"), Output("c-profile", "figure"),
                  Output("c-heat", "figure"), Output("c-donut", "figure"), Output("c-stats", "children"),
                  Input("version", "data"), Input("tabs", "value"), Input("unit", "value"),
                  Input("focus", "value"), Input("window", "value"))
    def prices_detail(_, tab, unit, focus, window):
        if tab != "prices":
            return (no_update,) * 6
        conv = model.last_days(data.conv(unit), window)
        u = unit_label(unit, focus)
        box_conv = conv if unit != "local" else conv[conv["market"] == focus]
        stats = conv.groupby("market")["value"].describe()
        zero = conv.groupby("market")["value"].apply(lambda v: (v <= 0).mean())
        rows = [[f"{MARKETS[c]['flag']} {MARKETS[c]['name']}", f"{stats.at[c, 'mean']:,.1f}",
                 f"{stats.at[c, 'std']:,.1f}", f"{stats.at[c, 'min']:,.1f}", f"{stats.at[c, '25%']:,.1f}",
                 f"{stats.at[c, '50%']:,.1f}", f"{stats.at[c, '75%']:,.1f}", f"{stats.at[c, 'max']:,.1f}",
                 f"{zero[c]:.1%}", unit_label(unit, c)] for c in MARKET_CODES if c in stats.index]
        tbl = table(["Market", "Mean", "Std", "Min", "25%", "Median", "75%", "Max", "Hours ≤ 0", "Unit"], rows)
        shape = model.hourly_shape(conv, data.profiles, focus)
        return (cc.box_by_market(box_conv, u if unit == "local" else unit_label(unit)),
                cc.hist_midday_evening(conv, focus, u), cc.hourly_profile(shape, focus, u),
                cc.heatmap_month_hour(model.last_days(data.conv(unit), 365), focus, u),
                cc.donut_price_bands(conv, focus, u), tbl)

    @app.callback(Output("v-capture", "figure"), Output("v-uplift", "figure"), Output("v-npv", "figure"),
                  Output("v-payback", "figure"), Output("v-table", "children"),
                  Input("btn-calc", "n_clicks"), Input("version", "data"), Input("window", "value"),
                  Input("design", "value"),
                  State("v-capex", "value"), State("v-opex", "value"), State("v-wacc", "value"),
                  State("v-life", "value"), State("v-shift", "value"), State("v-realised", "value"))
    def value_tab(n_clicks, _, window, design, capex, opex, wacc, life, shift, realised):
        econ = economics_for(data, window, design, capex, opex, wacc, life, shift, realised)
        rows = []
        for r in econ.to_dict("records"):
            rows.append([
                f"{MARKETS[r['market']]['flag']} {MARKETS[r['market']]['name']}",
                f"{r['yield_fixed']:,.0f} → {r['yield_tracker']:,.0f}", f"+{r['energy_gain']:.1%}",
                f"{r['capture_fixed']:,.1f} → {r['capture_tracker']:,.1f}", f"${r['uplift']/1000:,.1f}k",
                f"{r['capex']/1e4:,.1f}¢",
                f"{r['payback']:.1f}" if r["payback"] == r["payback"] else "n/a",
                f"{r['irr']:.0%}" if r["irr"] == r["irr"] else "n/a",
                html.Td(f"{r['npv']/1000:+,.0f}k", className="pos" if r["npv"] > 0 else "neg")])
        tbl = table(["Market", "Yield MWh/MWp (fixed → tracker)", "Energy gain",
                     "Capture USD/MWh (fixed → tracker)", "Extra revenue / yr", "Extra cost / Wp",
                     "Payback (yrs)", "IRR", "NPV per MWp"], rows)
        return cc.capture_bars(econ), cc.uplift_stacked(econ), cc.npv_bars(econ), cc.payback_bars(econ), tbl

    @app.callback(Output("f-kpis", "children"), Output("f-forecast", "figure"), Output("f-test", "figure"),
                  Output("f-scatter", "figure"), Output("f-errors", "figure"), Output("f-training", "children"),
                  Input("btn-train", "n_clicks"), Input("version", "data"), Input("focus", "value"),
                  State("f-model", "value"))
    def forecast_tab(n_clicks, _, focus, key):
        res = forecast_for(data, focus, key)
        te, tr, nv = res["test"], res["train"], res["naive"]
        gain = 1 - te["rmse"] / nv["rmse"]
        mape = f"{te['mape']:.0%}" if te["mape"] < 10 else "n/a (prices near zero)"
        kp = [
            ("Test error (RMSE)", f"{te['rmse']:,.1f} $/MWh", f"MAE {te['mae']:,.1f} · MAPE {mape} · "
                                                             f"{res['n_test']} test days"),
            ("Naive: tomorrow = today (RMSE)", f"{nv['rmse']:,.1f} $/MWh",
             f"the model is {gain:.0%} better" if gain > 0 else f"the naive rule is {-gain:.0%} better"),
            ("R² on test", f"{te['r2']:.2f}", "1 = perfect, 0 = as good as the average"),
            ("RMSE train → test", f"{tr['rmse']:,.1f} → {te['rmse']:,.1f}",
             "test much worse: overfitting, or the market changed" if te["rmse"] > 1.5 * tr["rmse"]
             else "similar: no clear overfitting"),
        ]
        kpis = [card([html.Div(f"{MARKETS[focus]['flag']} {k}", className="kpi-label"),
                      html.Div(v, className="kpi-value"), html.Div(s, className="kpi-unit")], "kpi")
                for k, v, s in kp]
        choice = (f"{res['param_name']} = {res['param']}" if res["param"] is not None else "no hyper-parameter")
        training = html.Div([
            html.P([html.B("1. Split. "), f"train_test_split(shuffle=False): {res['n_train']} training days "
                    f"(from {res['train_start']:%d %b %Y}) and {res['n_test']} test days "
                    f"(from {res['test_start']:%d %b %Y}, the latest ones)."]),
            html.P([html.B("2. Validation. "), "The last 20% of the training days are kept apart to choose the "
                    f"inputs and the hyper-parameter. Chosen: {res['feature_set'].lower()}, {choice} "
                    f"(validation RMSE {min(res['val_scores'].values()):,.1f})."]),
            html.P([html.B("3. Fit and test. "), "The model is refitted on all training days and evaluated once "
                    f"on the test days. Weather used in the test: {res['test_weather']}."]),
            html.P([html.B("4. Forecast. "), "Refitted on every day; the next 7 days are forecast one at a time, "
                    "each forecast becoming the next day's 'price yesterday'."]),
        ])
        return (kpis, cc.forecast_line(res), cc.test_period(res), cc.predicted_vs_actual(res),
                cc.model_errors(models_for(data, focus)), training)

    @app.callback(Output("k-elbow", "figure"), Output("k-sil", "figure"), Output("k-profiles", "figure"),
                  Output("k-share", "figure"), Output("k-donut", "figure"), Output("k-table", "children"),
                  Output("k-note", "children"),
                  Input("btn-cluster", "n_clicks"), Input("version", "data"), Input("window", "value"),
                  Input("focus", "value"), State("k-k", "value"))
    def daytypes_tab(n_clicks, _, window, focus, k):
        res = clusters_for(data, window, k)
        el, sil = elbow_for(data, window)
        share = res["share"]
        rows = []
        for r in res["info"].to_dict("records"):
            s = share[share["type"] == r["name"]]
            by = dict(zip(s["market"], s["share"]))
            rows.append([html.Td(html.B(r["name"])), f"{r['midday']:+,.0f}", f"{r['evening']:+,.0f}"] +
                        [f"{by.get(c, 0):.0f}%" for c in MARKET_CODES])
        tbl = table(["Type of day", "Midday 11-15h vs day avg ($/MWh)", "Evening 18-21h vs day avg ($/MWh)"] +
                    [f"{MARKETS[c]['flag']} {MARKETS[c]['name']}" for c in MARKET_CODES], rows)
        note = (f"{len(res['days']):,} days grouped · silhouette {res['silhouette']:.2f}. "
                "Choose k where the elbow bends and the silhouette is still high.")
        return (cc.elbow_chart(el, k), cc.silhouette_chart(sil, k), cc.day_type_profiles(res),
                cc.day_type_share(res), cc.day_type_donut(res, focus), tbl, note)

    @app.callback(Output("d-sources", "children"), Output("d-markets", "children"),
                  Input("version", "data"), Input("tabs", "value"))
    def data_tab(_, tab):
        if tab != "data":
            return no_update, no_update
        log = data.log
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
                 "solar_pvgis": "Solar profiles · EU JRC PVGIS",
                 **{f"weather_{c}": f"{MARKETS[c]['flag']} Weather for the forecast · Open-Meteo" for c in MARKET_CODES},
                 **{f"weather_d1_{c}": f"{MARKETS[c]['flag']} Weather forecast made the day before · Open-Meteo"
                    for c in MARKET_CODES}}
        last_point = data.prices.groupby("market")["ts_utc"].max() if not data.prices.empty else {}
        rows = []
        for src, label in names.items():
            runs = log[log["source"] == src] if not log.empty else log
            if runs.empty:
                status, when, msg = "—", "—", ""
            else:
                last = runs.iloc[-1]
                status, when, msg = last["status"], madrid(last["run_at"]), last["message"]
            latest = madrid(last_point[src[7:]]) if src.startswith("prices_") and \
                src[7:] in getattr(last_point, "index", []) else ""
            labels = {"ok": "● OK", "error": "● Error", "stale": "● Last value"}
            css = {"ok": "ok", "error": "err", "stale": "stale"}
            badge = html.Span(labels.get(status, status), className=f"badge {css.get(status, '')}")
            rows.append([label, html.Td(badge), when, latest,
                         html.Td(str(msg) if str(msg) != "nan" else "", className="msg")])
        src_tbl = table(["Source", "Status", "Last run (Madrid time)", "Latest price hour (Madrid time)",
                         "Message"], rows)
        mkt_tbl = table(["Market", "Price zone", "Currency", "Solar site"],
                        [[f"{m['flag']} {m['name']}", m["zone"], m["currency"], m["site"]["label"]]
                         for m in MARKETS.values()])
        return src_tbl, mkt_tbl
