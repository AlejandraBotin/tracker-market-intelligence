import os

os.environ["ENABLE_SCHEDULER"] = "0"

import app as dash_app
from src.config import DEFAULTS, MARKET_CODES


def _callback(output_id):
    for key, cb in dash_app.app.callback_map.items():
        if output_id in key:
            return cb["callback"].__wrapped__
    raise KeyError(output_id)


def test_layout_builds():
    assert dash_app.app.layout is not None
    assert dash_app.server is not None


def test_showcase_tab():
    headline, cards, fig, thesis = dash_app.overview(1, "USD", 365)
    assert len(cards) == len(MARKET_CODES)
    for design in ("1P-SR", "1P-DR", "MR", "2P"):
        assert len(dash_app.how_tab(1, "overview", "BR", 365, design)) == 11
    assert len(dash_app.battery_tab(1, "overview", "ES", 90, 4, 200, 88)) == 6
    for scenario in ("today", "none", "war"):
        assert len(dash_app.supply_tab(1, "overview", "US", 480, 100, scenario)) == 5
    assert len(dash_app.course_highlights(1, "overview", "IT", 365)) == 4


def test_course_tabs():
    for unit in ("USD", "EUR", "local"):
        fig, _ = _callback("c-daily.figure")(1, 1, unit, "US", MARKET_CODES)
        assert len(fig.data) > 0
        assert len(_callback("c-box.figure")(1, "prices", unit, "BR", 90)) == 6
    out = _callback("v-capture.figure")(1, 1, 365, "2P", DEFAULTS["capex_premium"] * 100, DEFAULTS["opex_premium"],
                                        DEFAULTS["wacc"], DEFAULTS["life"], 0, DEFAULTS["gain_realised"])
    assert len(out) == 5
    for key in ("linear", "elasticnet", "forest"):
        assert len(_callback("f-kpis.children")(1, 1, "MX", key)) == 5
    for k in (2, 3, 6):
        assert len(_callback("k-elbow.figure")(1, 1, 365, "ES", k)) == 7
    assert len(_callback("d-sources.children")(1, "data")) == 2


def test_each_tab_shows_only_its_selectors():
    show = dash_app.show_controls
    assert show("overview") == (None, None, None, None, None)
    assert show("forecast")[:4] == ({"display": "none"},) * 3 + (None,)
    assert show("data")[4] == {"display": "none"}


def test_trained_results_are_read_from_the_file():
    from src.course_tabs import forecast_for
    if not dash_app.DATA.models:
        return
    key = ("fc", "ES", "linear")
    assert forecast_for(dash_app.DATA, "ES", "linear") is dash_app.DATA.models[key]


def test_failed_source_keeps_last_data():
    import pandas as pd
    from src import store
    rows = []
    record = lambda *a: rows.append(a)
    store._keep_last(record, "weather_ES", pd.Series(pd.to_datetime(["2026-01-01", "2026-01-05"])), RuntimeError("HTTP 429"))
    store._keep_last(record, "weather_IT", pd.Series([], dtype="datetime64[ns]"), RuntimeError("HTTP 429"))
    assert rows[0][1] == "stale" and "05 Jan 2026" in rows[0][3]
    assert rows[1][1] == "error"


def test_weather_uses_second_host_when_first_is_busy(monkeypatch):
    import pandas as pd
    from src import etl
    used = []

    def fake(url, code, params, suffix="", retries=3):
        used.append(url)
        if url == etl.FORECAST_HOSTS[0]:
            raise RuntimeError("HTTP 429")
        days = pd.date_range(params["start_date"], params["end_date"])
        return pd.DataFrame({"date": days, "wind": 1.0, "windcf": 0.1, "sun": 100.0, "temp": 15.0, "market": code})

    monkeypatch.setattr(etl, "_open_meteo", fake)
    out = etl.fetch_weather("ES", etl.utc_today())
    assert used == list(etl.FORECAST_HOSTS)
    assert len(out) == 24 and (out["kind"] == "forecast").sum() == 9
