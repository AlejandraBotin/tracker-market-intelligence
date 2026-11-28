"""Tracker designs: 1P single-row, 1P dual-row, multi-row and 2P, compared market by market.

A design changes three things in the model:
* cost: its own structure premium, plus installation, which scales with the number of posts
  (piles) per MW and how hard the ground is in each market;
* energy: a small factor vs the 1P single-row baseline (bifacial gain for 2P, less flexible
  backtracking for linked rows);
* feasibility: linked designs need flatter land (maximum north-south slope).
"""
from __future__ import annotations

import pandas as pd

from .config import BASE_DESIGN, DESIGN_CODES, MARKETS, SITE, TRACKER_TYPES
from .model import tracker_economics


def install_delta(code: str, design: str) -> float:
    """Extra (or saved) installation cost vs 1P single-row, USD per MWp.

    posts:      fewer or more piles to drive, at the market's cost and ground hardness
    extra work: mounting panels at height (2P), drivelines (linked rows)
    slope:      earthworks where the design cannot follow the terrain (per % above 3%)
    """
    t, b, s = TRACKER_TYPES[design], TRACKER_TYPES[BASE_DESIGN], SITE[code]
    posts = (t["piles"] - b["piles"]) * s["pile_usd"] * s["rock"]
    slope = t["slope_cost"] * max(s["slope"] - 3, 0)
    return posts + t["install_extra"] + slope


def capex_premium(code: str, design: str, base_premium: float) -> float:
    """Tracker premium over fixed-tilt (USD/Wp) for a design in a market.

    `base_premium` is the user's assumption for the 1P single-row baseline.
    """
    t, b = TRACKER_TYPES[design], TRACKER_TYPES[BASE_DESIGN]
    return base_premium + (t["premium"] - b["premium"]) + install_delta(code, design) / 1e6


def feasible(code: str, design: str) -> bool:
    return SITE[code]["slope"] <= TRACKER_TYPES[design]["max_slope"]


def economics(cap: pd.DataFrame, design: str, base_premium: float, opex: float, wacc: float, life: int,
              shift: float, realised: float) -> pd.DataFrame:
    """Tracker economics for one design in every market."""
    capex = {c: capex_premium(c, design, base_premium) for c in MARKETS}
    e = tracker_economics(cap, base_premium, opex, wacc, life, shift, realised,
                          gain_factor=TRACKER_TYPES[design]["gain"], capex_by_market=capex)
    e["design"] = design
    e["feasible"] = [feasible(c, design) for c in e["market"]]
    return e


def compare(cap: pd.DataFrame, base_premium: float, opex: float, wacc: float, life: int,
            shift: float = 0.0, realised: float = 85.0) -> pd.DataFrame:
    """All designs x all markets, with the best feasible design (highest NPV) flagged."""
    out = pd.concat([economics(cap, d, base_premium, opex, wacc, life, shift, realised)
                     for d in DESIGN_CODES], ignore_index=True)
    ok = out[out["feasible"]]
    best = set(map(tuple, ok.loc[ok.groupby("market")["npv"].idxmax(), ["market", "design"]].values))
    out["best"] = [(m, d) in best for m, d in zip(out["market"], out["design"])]
    return out


def best_design(cmp: pd.DataFrame) -> dict[str, str]:
    b = cmp[cmp["best"]]
    return dict(zip(b["market"], b["design"]))
