"""REST API: the same data and models as the dashboard, as JSON.

Built with Flask-RESTful (as in the course example) on top of the Flask server that Dash
already runs, so the API is deployed at the same URL as the app:

    GET /api                              list of endpoints
    GET /api/markets                      markets, price zones, currencies and sources
    GET /api/prices/<market>              hourly prices        ?days=2&unit=USD|EUR|local
    GET /api/prices/<market>/daily        daily averages       ?days=30&unit=USD
    GET /api/forecast/<market>            7-day price forecast + test error ?model=linear|elasticnet|forest
    GET /api/economics                    tracker value per market
                                          ?design=1P-SR&window=365&capex=4&opex=1.5&wacc=7&life=30
    GET /api/battery/<market>             battery and curtailment ?window=365&duration=4&capex=200&rte=88
    GET /api/status                       last update of every data source
"""
from __future__ import annotations

import json

import pandas as pd
from flask_restful import Api, Resource, abort, reqparse

from . import battery as bt
from . import designs, ml, model
from .config import BATTERY, DEFAULTS, DESIGN_CODES, MARKETS, TRACKER_TYPES


def _records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> JSON-safe list of dicts (numpy types and timestamps converted)."""
    return json.loads(df.to_json(orient="records", date_format="iso"))


def _check_market(code: str) -> str:
    code = code.upper()
    if code not in MARKETS:
        abort(404, message=f"Unknown market '{code}'. Use one of: {', '.join(MARKETS)}")
    return code


def register_api(server, data) -> Api:
    """Attach the REST resources to the Flask `server`; `data` is the app's data cache."""
    api = Api(server)

    # ------------------------------------------------------------------ arguments
    prices_args = reqparse.RequestParser()
    prices_args.add_argument("days", type=int, default=2, location="args")
    prices_args.add_argument("unit", type=str, default="USD", choices=("USD", "EUR", "local"), location="args")

    econ_args = reqparse.RequestParser()
    econ_args.add_argument("design", type=str, default="1P-SR", choices=DESIGN_CODES, location="args")
    econ_args.add_argument("window", type=int, default=365, location="args")
    econ_args.add_argument("capex", type=float, default=DEFAULTS["capex_premium"] * 100, location="args",
                           help="tracker premium over fixed-tilt for 1P single-row, US cents per Wp")
    econ_args.add_argument("opex", type=float, default=DEFAULTS["opex_premium"], location="args")
    econ_args.add_argument("wacc", type=float, default=DEFAULTS["wacc"], location="args")
    econ_args.add_argument("life", type=int, default=DEFAULTS["life"], location="args")
    econ_args.add_argument("shift", type=float, default=0.0, location="args")
    econ_args.add_argument("realised", type=float, default=DEFAULTS["gain_realised"], location="args")

    forecast_args = reqparse.RequestParser()
    forecast_args.add_argument("model", type=str, default="linear", choices=tuple(ml.MODELS), location="args")

    bat_args = reqparse.RequestParser()
    bat_args.add_argument("window", type=int, default=365, location="args")
    bat_args.add_argument("duration", type=int, default=BATTERY["duration"], location="args")
    bat_args.add_argument("capex", type=float, default=BATTERY["capex"], location="args")
    bat_args.add_argument("rte", type=float, default=BATTERY["rte"], location="args")

    # ------------------------------------------------------------------ resources
    class Index(Resource):
        def get(self):
            return {"name": "Tracker Market Intelligence API",
                    "endpoints": [l.strip() for l in __doc__.split("\n") if l.strip().startswith("GET")]}

    class Markets(Resource):
        def get(self):
            return [{"code": c, "name": m["name"], "zone": m["zone"], "currency": m["currency"],
                     "timezone": m["tz"], "source": m["source"], "solar_site": m["site"]}
                    for c, m in MARKETS.items()]

    class Prices(Resource):
        def get(self, market):
            code, a = _check_market(market), prices_args.parse_args()
            conv = model.last_days(data.conv(a["unit"]), max(1, min(a["days"], 400)))
            g = conv[conv["market"] == code]
            local = g["ts_utc"].dt.tz_convert(MARKETS[code]["tz"])
            out = pd.DataFrame({"ts_utc": g["ts_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                "ts_local": local.dt.strftime("%Y-%m-%dT%H:%M"),
                                "price": g["value"].round(2)})
            return {"market": code, "unit": model.UNITS[a["unit"]] if a["unit"] != "local"
                    else f"{MARKETS[code]['currency']}/MWh", "hours": len(out), "data": _records(out)}

    class DailyPrices(Resource):
        def get(self, market):
            code, a = _check_market(market), prices_args.parse_args()
            d = model.daily(data.conv(a["unit"]))
            d = d[d["market"] == code].tail(max(1, min(a["days"], 400)))
            d = d.assign(local_date=d["local_date"].dt.strftime("%Y-%m-%d"), value=d["value"].round(2))
            return {"market": code, "unit": a["unit"], "data": _records(d[["local_date", "value"]])}

    class Forecast(Resource):
        def get(self, market):
            code = _check_market(market)
            a = forecast_args.parse_args()
            res = ml.train_forecast(ml.model_days(data.conv("USD"), data.model_history), code, a["model"],
                                    data.weather, data.weather_d1)
            fc = res["forecast"].assign(local_date=lambda f: f["local_date"].dt.strftime("%Y-%m-%d")).round(2)
            return {"market": code, "unit": "USD/MWh", "model": res["model_name"],
                    "inputs": res["feature_set"], "features": res["features"],
                    "weather_in_test": res["test_weather"],
                    "hyper_parameter": {res["param_name"]: res["param"]},
                    "train_days": res["n_train"], "test_days": res["n_test"],
                    "test": {k: round(v, 3) for k, v in res["test"].items()},
                    "benchmark_tomorrow_equals_today": {k: round(v, 3) for k, v in res["naive"].items()},
                    "backtest_mae": round(res["test"]["mae"], 2),
                    "forecast": _records(fc)}

    class Economics(Resource):
        def get(self):
            a = econ_args.parse_args()
            cap = model.capture_prices(model.last_days(data.conv("USD"), a["window"]), data.profiles)
            e = designs.economics(cap, a["design"], a["capex"] / 100, a["opex"], a["wacc"], a["life"],
                                  a["shift"], a["realised"])
            cols = ["market", "design", "feasible", "baseload", "capture_fixed", "capture_tracker",
                    "yield_fixed", "yield_tracker", "energy_gain", "uplift", "capex", "npv", "payback", "irr",
                    "value_per_wp"]
            return {"assumptions": a, "design": TRACKER_TYPES[a["design"]]["name"],
                    "units": {"prices": "USD/MWh", "yield": "MWh/MWp/yr", "uplift": "USD/MWp/yr",
                              "capex": "USD/MWp", "npv": "USD/MWp", "value_per_wp": "USD/Wp"},
                    "data": _records(e[cols].round(4))}

    class Battery(Resource):
        def get(self, market):
            code, a = _check_market(market), bat_args.parse_args()
            conv = model.last_days(data.conv("USD"), a["window"])
            b = bt.battery_economics(conv, a["duration"], a["rte"], a["capex"], BATTERY["opex_pct"],
                                     BATTERY["life"], DEFAULTS["wacc"])
            c = bt.curtailment(conv, data.profiles, BATTERY["ratio"], a["duration"], a["rte"])
            return {"market": code, "assumptions": a,
                    "battery_per_mw": _records(b[b["market"] == code].round(3))[0],
                    "curtailment_per_mwp": _records(c[c["market"] == code].round(4))[0]}

    class Status(Resource):
        def get(self):
            log = data.log
            if log.empty:
                return []
            last = log.groupby("source").tail(1)
            return _records(last[["source", "status", "run_at", "rows", "message"]].fillna(""))

    api.add_resource(Index, "/api")
    api.add_resource(Markets, "/api/markets")
    api.add_resource(Prices, "/api/prices/<string:market>")
    api.add_resource(DailyPrices, "/api/prices/<string:market>/daily")
    api.add_resource(Forecast, "/api/forecast/<string:market>")
    api.add_resource(Economics, "/api/economics")
    api.add_resource(Battery, "/api/battery/<string:market>")
    api.add_resource(Status, "/api/status")
    return api
