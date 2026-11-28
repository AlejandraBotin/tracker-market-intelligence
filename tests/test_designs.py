"""Tests for the four tracker designs."""
import pandas as pd
import pytest

from src import designs, model, supply
from src.config import SITE, TRACKER_TYPES
from tests.test_model import _prices, _profiles


def _cap():
    conv = model.convert(_prices(), pd.DataFrame(), "local")
    cap = model.capture_prices(conv, _profiles())
    return cap.assign(market="ES")


def test_baseline_design_matches_plain_economics():
    cap = _cap()
    plain = model.tracker_economics(cap, 0.04, 1.5, 7, 30, 0, 85).iloc[0]
    base = designs.economics(cap, "1P-SR", 0.04, 1.5, 7, 30, 0, 85).iloc[0]
    assert base["npv"] == pytest.approx(plain["npv"])


def test_fewer_posts_cut_installation_where_ground_is_hard():
    # 2P saves posts; the saving is larger in rocky Brazil than in sandy US
    br = (TRACKER_TYPES["2P"]["piles"] - TRACKER_TYPES["1P-SR"]["piles"]) * SITE["BR"]["pile_usd"] * SITE["BR"]["rock"]
    us = (TRACKER_TYPES["2P"]["piles"] - TRACKER_TYPES["1P-SR"]["piles"]) * SITE["US"]["pile_usd"] * SITE["US"]["rock"]
    assert br < us < 0


def test_linked_rows_need_flat_land():
    assert not designs.feasible("IT", "MR")       # hilly Italy
    assert designs.feasible("US", "MR")           # flat desert
    assert designs.feasible("IT", "1P-SR")


def test_compare_flags_one_feasible_best_per_market():
    cap = _cap()
    cmp = designs.compare(cap, 0.04, 1.5, 7, 30)
    best = cmp[cmp["best"]]
    assert len(best) == 1 and best["feasible"].all()
    assert best["npv"].iloc[0] == cmp[cmp["feasible"]]["npv"].max()


def test_design_changes_door_to_door_cost():
    a = supply.door_to_door("BR", 1.3, 2800, design="1P-SR")
    b = supply.door_to_door("BR", 1.3, 2800, design="MR")
    # multi-row has far fewer motors: cheaper electronics in the factory step
    assert b.set_index("step").at["Factory in China", "cost"] != a.set_index("step").at["Factory in China", "cost"]
    assert b["containers"].iloc[0] > a["containers"].iloc[0]   # more steel (driveline)
