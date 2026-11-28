"""Tests for the battery / curtailment model and the door-to-door cost model."""
import numpy as np
import pandas as pd
import pytest

from src import battery, model, supply
from tests.test_model import _prices, _profiles


def test_arbitrage_profit_matches_hand_calculation():
    # duck curve: 5 hours at 20, 19 hours at 100 -> buy 4h at 20, sell 4h at 100
    conv = model.convert(_prices(days=10), pd.DataFrame(), "local")
    d = battery.daily_arbitrage(conv, duration=4, rte=90)
    assert d["profit"].iloc[0] == pytest.approx(0.9 * 400 - 80)


def test_battery_skips_days_without_spread():
    conv = model.convert(_prices(days=3), pd.DataFrame(), "local")
    conv["value"] = 50.0
    d = battery.daily_arbitrage(conv, duration=4, rte=88)
    assert (d["profit"] == 0).all()


def test_curtailment_counts_only_zero_price_hours():
    p = _prices(days=30)
    local = p["ts_utc"].dt.tz_convert("Europe/Madrid")
    p.loc[(local.dt.hour >= 10) & (local.dt.hour <= 14), "price"] = 0.0
    conv = model.convert(p, pd.DataFrame(), "local")
    c = battery.curtailment(conv, _profiles()).iloc[0]
    assert c["share_fixed"] == pytest.approx(1.0)        # fixed produces only 10-14h
    assert c["share_tracker"] == pytest.approx(5 / 9)    # tracker produces 8-16h
    assert 0 < c["recovered"] <= c["curtailed_tracker"]


def test_door_to_door_adds_up_and_tariff_scales():
    base = supply.door_to_door("US", diesel_usd_l=1.5, alu_usd_t=2500, tariff_pct=0)
    taxed = supply.door_to_door("US", diesel_usd_l=1.5, alu_usd_t=2500, tariff_pct=50)
    assert list(base["step"]) == supply.STEPS
    duty = taxed.set_index("step").at["Import tariff", "cost"]
    cif = base.set_index("step").loc[["Factory in China", "Truck to Shanghai", "Ocean freight"], "cost"].sum()
    assert duty == pytest.approx(0.5 * cif)
    assert (base["start"].diff().dropna() >= 0).all()


def test_diesel_drives_trucking_cost():
    cheap = supply.door_to_door("ES", diesel_usd_l=1.0, alu_usd_t=2500).set_index("step")
    dear = supply.door_to_door("ES", diesel_usd_l=2.0, alu_usd_t=2500).set_index("step")
    assert dear.at["Truck to site", "cost"] > cheap.at["Truck to site", "cost"]
    assert np.isclose(dear.at["Truck to site", "fuel"], 2 * cheap.at["Truck to site", "fuel"])
