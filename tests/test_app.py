"""Smoke test: the app imports and every callback returns without errors on the stored data."""
import os

os.environ["ENABLE_SCHEDULER"] = "0"

import app as dash_app
from src.config import DEFAULTS, MARKET_CODES


def _callback(output_id):
    """The Python function behind the callback that writes `output_id`."""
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
