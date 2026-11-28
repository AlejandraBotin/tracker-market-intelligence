"""Smoke test: the app imports and every callback returns without errors on the stored data."""
import os

os.environ["ENABLE_SCHEDULER"] = "0"  # never hit the network from tests

import app as dash_app  # noqa: E402
from src.config import DEFAULTS, MARKET_CODES  # noqa: E402


def test_layout_builds():
    assert dash_app.app.layout is not None
    assert dash_app.server is not None


def test_overview_and_value_callbacks():
    headline, cards, fig, thesis = dash_app.overview(1, "USD", 365)
    assert len(cards) == len(MARKET_CODES)
    out = dash_app.value_tab(1, 365, "ES", DEFAULTS["capex_premium"] * 100, DEFAULTS["opex_premium"],
                             DEFAULTS["wacc"], DEFAULTS["life"], 0, DEFAULTS["gain_realised"])
    assert len(out) == 4


def test_price_callbacks_all_units():
    for unit in ("USD", "EUR", "local"):
        fig, note = dash_app.prices_daily(1, unit, MARKET_CODES, "US", ["fc"])
        assert len(fig.data) > 0
        dash_app.prices_detail(1, unit, "BR", 90)


def test_new_tabs_render():
    for design in ("1P-SR", "1P-DR", "MR", "2P"):
        assert len(dash_app.how_tab(1, "how", "BR", 365, design)) == 11
    assert len(dash_app.battery_tab(1, "battery", "ES", 90, 4, 200, 88)) == 6
    for scenario in ("today", "none", "war"):
        assert len(dash_app.supply_tab(1, "supply", "US", 480, 100, scenario)) == 5
