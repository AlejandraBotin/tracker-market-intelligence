"""Unit tests for the tracker economics: no network needed."""
import numpy as np
import pandas as pd
import pytest

from src import model


def _profiles(market="ES"):
    """Toy profiles: fixed produces 10-14h, tracker 8-16h with the same peak."""
    rows = []
    for month in range(1, 13):
        for hour in range(24):
            fixed = 500 if 10 <= hour <= 14 else 0
            tracker = 500 if 8 <= hour <= 16 else 0
            rows += [(market, "fixed", month, hour, fixed), (market, "tracker", month, hour, tracker)]
    return pd.DataFrame(rows, columns=["market", "kind", "month", "hour", "p"])


def _prices(market="ES", days=30):
    """Duck curve: cheap at midday (10-14h), expensive in the shoulders."""
    ts = pd.date_range("2026-06-01", periods=24 * days, freq="h", tz="UTC")
    local = ts.tz_convert("Europe/Madrid")
    price = np.where((local.hour >= 10) & (local.hour <= 14), 20.0, 100.0)
    return pd.DataFrame({"ts_utc": ts, "market": market, "price": price})


def test_convert_local_keeps_price():
    conv = model.convert(_prices(), pd.DataFrame(), "local")
    assert np.allclose(conv["value"], conv["price"])
    assert {"hour", "month", "local_date"} <= set(conv.columns)


def test_convert_usd_uses_ecb_rate():
    fx = pd.DataFrame({"date": pd.date_range("2026-05-25", "2026-07-05"), "EUR": 1.0,
                       "USD": 1.1, "BRL": 6.0, "MXN": 20.0})
    conv = model.convert(_prices(days=2), fx, "USD")
    assert np.allclose(conv["value"], conv["price"] * 1.1)


def test_tracker_captures_higher_price_in_duck_curve():
    conv = model.convert(_prices(), pd.DataFrame(), "local")
    cap = model.capture_prices(conv, _profiles()).iloc[0]
    assert cap["capture_fixed"] == pytest.approx(20.0)
    assert cap["capture_tracker"] > cap["capture_fixed"]
    assert cap["energy_gain"] == pytest.approx(9 / 5 - 1)


def test_economics_bridge_adds_up():
    conv = model.convert(_prices(), pd.DataFrame(), "local")
    cap = model.capture_prices(conv, _profiles())
    e = model.tracker_economics(cap, capex_premium=0.04, opex_premium=1.0, gain_realised=100).iloc[0]
    assert e["rev_fixed"] + e["volume_effect"] + e["shape_effect"] == pytest.approx(e["rev_tracker"])
    assert e["uplift"] == pytest.approx(e["rev_tracker"] - e["rev_fixed"] - 1000)
    assert e["payback"] == pytest.approx(40_000 / e["uplift"])


def test_irr_matches_annuity():
    r = model.irr(100.0, 10.0, 30)
    assert 10.0 * model.annuity(r, 30) == pytest.approx(100.0, rel=1e-6)
    assert np.isnan(model.irr(100.0, -5.0, 30))


def test_forecast_shapes():
    days = pd.date_range("2026-01-01", periods=120, freq="D")
    d = pd.DataFrame({"market": "ES", "local_date": days,
                      "value": 50 + 10 * np.sin(np.arange(120) / 7 * 2 * np.pi)})
    res = model.forecast_daily(d, "ES", horizon=7)
    assert len(res["forecast"]) == 7
    assert res["forecast"]["local_date"].min() == days[-1] + pd.Timedelta(days=1)
    assert res["mae_model"] >= 0


def test_gain_realised_scales_the_extra_energy():
    conv = model.convert(_prices(), pd.DataFrame(), "local")
    cap = model.capture_prices(conv, _profiles())
    full = model.tracker_economics(cap, gain_realised=100).iloc[0]
    half = model.tracker_economics(cap, gain_realised=50).iloc[0]
    assert half["energy_gain"] == pytest.approx(full["energy_gain"] / 2)
    assert half["uplift"] < full["uplift"]
