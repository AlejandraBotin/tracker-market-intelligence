"""REST API tests with Flask's test client (no network, no running server needed)."""
import os

os.environ["ENABLE_SCHEDULER"] = "0"

import pytest  # noqa: E402

import app as dash_app  # noqa: E402
from src.config import DESIGN_CODES, MARKETS  # noqa: E402


@pytest.fixture(scope="module")
def client():
    return dash_app.server.test_client()


def test_index_lists_endpoints(client):
    r = client.get("/api")
    assert r.status_code == 200
    assert any("/api/economics" in e for e in r.get_json()["endpoints"])


def test_markets(client):
    assert {m["code"] for m in client.get("/api/markets").get_json()} == set(MARKETS)


def test_prices_hourly_and_daily(client):
    r = client.get("/api/prices/es?days=1").get_json()
    assert r["market"] == "ES" and r["unit"] == "USD/MWh" and 20 <= r["hours"] <= 26
    d = client.get("/api/prices/BR/daily?days=5&unit=local").get_json()
    assert len(d["data"]) == 5


def test_economics_for_every_design(client):
    for design in DESIGN_CODES:
        r = client.get(f"/api/economics?design={design}&capex=4").get_json()
        assert len(r["data"]) == len(MARKETS)
        assert {"npv", "payback", "feasible"} <= set(r["data"][0])


def test_forecast_and_battery(client):
    f = client.get("/api/forecast/IT").get_json()
    assert len(f["forecast"]) == 7 and f["backtest_mae"] >= 0
    assert {"rmse", "mae", "mape", "r2"} <= set(f["test"])
    assert client.get("/api/forecast/ES?model=forest").get_json()["model"] == "Random forest"
    b = client.get("/api/battery/ES?duration=2").get_json()
    assert b["battery_per_mw"]["revenue"] > 0


def test_errors(client):
    assert client.get("/api/prices/CL").status_code == 404
    assert client.get("/api/economics?design=XX").status_code == 400
    assert client.get("/api/prices/ES?unit=GBP").status_code == 400
    assert client.get("/api/forecast/ES?model=ridge").status_code == 400


def test_dashboard_still_served(client):
    assert client.get("/").status_code == 200
