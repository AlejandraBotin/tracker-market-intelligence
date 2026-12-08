from __future__ import annotations

import pandas as pd

from .config import BASE_DESIGN, DESIGN_CODES, MARKETS, SITE, TRACKER_TYPES
from .model import tracker_economics


def install_delta(code: str, design: str) -> float:
    t, b, s = TRACKER_TYPES[design], TRACKER_TYPES[BASE_DESIGN], SITE[code]
    posts = (t["piles"] - b["piles"]) * s["pile_usd"] * s["rock"]
    slope = t["slope_cost"] * max(s["slope"] - 3, 0)
    return posts + t["install_extra"] + slope


def capex_premium(code: str, design: str, base_premium: float) -> float:
    t, b = TRACKER_TYPES[design], TRACKER_TYPES[BASE_DESIGN]
    return base_premium + (t["premium"] - b["premium"]) + install_delta(code, design) / 1e6


def feasible(code: str, design: str) -> bool:
    return SITE[code]["slope"] <= TRACKER_TYPES[design]["max_slope"]


def economics(cap: pd.DataFrame, design: str, base_premium: float, opex: float, wacc: float, life: int,
              shift: float, realised: float) -> pd.DataFrame:
    capex = {c: capex_premium(c, design, base_premium) for c in MARKETS}
    e = tracker_economics(cap, base_premium, opex, wacc, life, shift, realised,
                          gain_factor=TRACKER_TYPES[design]["gain"], capex_by_market=capex)
    e["design"] = design
    e["feasible"] = [feasible(c, design) for c in e["market"]]
    return e


def compare(cap: pd.DataFrame, base_premium: float, opex: float, wacc: float, life: int,
            shift: float = 0.0, realised: float = 85.0) -> pd.DataFrame:
    out = pd.concat([economics(cap, d, base_premium, opex, wacc, life, shift, realised)
                     for d in DESIGN_CODES], ignore_index=True)
    ok = out[out["feasible"]]
    best = set(map(tuple, ok.loc[ok.groupby("market")["npv"].idxmax(), ["market", "design"]].values))
    out["best"] = [(m, d) in best for m, d in zip(out["market"], out["design"])]
    return out


def best_design(cmp: pd.DataFrame) -> dict[str, str]:
    b = cmp[cmp["best"]]
    return dict(zip(b["market"], b["design"]))
