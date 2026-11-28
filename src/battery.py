"""Battery opportunity: price arbitrage and solar curtailment, from the same live prices.

Two questions, explained for non-specialists:

* **Curtailment**: when the wholesale price is zero or negative, a solar plant earns nothing
  (or pays) for what it produces, so in practice it switches part of the output off. That
  energy is lost. How much of a plant's energy falls in those hours?
* **Battery**: a battery charges in the cheapest hours (often those same sunny hours) and sells
  in the most expensive ones (evening peak). How much does it earn, and how much of the
  curtailed solar energy could it save?

Simplifications (stated in the app): one full cycle per day, charge in the cheapest hours and
discharge in the most expensive hours of each day, perfect foresight of day-ahead prices
(they are published the day before, so this is realistic for day-ahead trading).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .model import annuity, irr

ZERO = 0.5  # USD/MWh: prices at or below this count as "zero-price" hours


def daily_arbitrage(conv: pd.DataFrame, duration: int = 4, rte: float = 88.0) -> pd.DataFrame:
    """Profit per MW of battery for every market and day (USD).

    Charges `duration` MWh in the cheapest hours and sells `duration` x RTE in the priciest.
    Skips the day (profit 0) when the spread does not cover the losses.
    """
    rows = []
    for (code, day), g in conv.groupby(["market", "local_date"]):
        v = np.sort(g["value"].to_numpy())
        if len(v) < 20:
            continue
        n = min(duration, len(v) // 2)
        buy, sell = v[:n].sum(), v[-n:].sum()
        profit = max(rte / 100 * sell - buy, 0.0)
        rows.append((code, day, profit, v[-n:].mean() - v[:n].mean()))
    return pd.DataFrame(rows, columns=["market", "local_date", "profit", "spread"])


def battery_economics(conv: pd.DataFrame, duration: int = 4, rte: float = 88.0, capex: float = 200.0,
                      opex_pct: float = 2.0, life: int = 15, wacc: float = 7.0) -> pd.DataFrame:
    """Annual revenue, payback, IRR and NPV of a 1 MW battery with `duration` hours."""
    d = daily_arbitrage(conv, duration, rte)
    capex_mw = capex * 1000 * duration                 # USD per MW
    rows = []
    for code, g in d.groupby("market"):
        rev = g["profit"].mean() * 365
        net = rev - capex_mw * opex_pct / 100
        rows.append({"market": code, "revenue": rev, "net": net, "spread": g["spread"].mean(),
                     "capex": capex_mw, "cycling_days": (g["profit"] > 0).mean(),
                     "payback": capex_mw / net if net > 0 else np.nan,
                     "irr": irr(capex_mw, net, life),
                     "npv": net * annuity(wacc / 100, life) - capex_mw})
    return pd.DataFrame(rows)


def curtailment(conv: pd.DataFrame, profiles: pd.DataFrame, ratio: float = 0.25, duration: int = 4,
                rte: float = 88.0) -> pd.DataFrame:
    """Solar energy produced in zero-price hours, and how much a co-located battery recovers.

    Everything per MWp of solar and per year. The battery (`ratio` MW per MWp, `duration` h)
    absorbs up to its capacity of zero-price solar every day and sells it in the evening peak.
    """
    w = profiles.pivot_table(index=["market", "month", "hour"], columns="kind", values="p").reset_index()
    df = conv.merge(w, on=["market", "month", "hour"], how="left").fillna({"fixed": 0, "tracker": 0})
    cap_mwh = ratio * duration                          # MWh of storage per MWp
    rows = []
    for code, g in df.groupby("market"):
        days = g["local_date"].nunique()
        scale = 365 / max(days, 1)
        zero = g["value"] <= ZERO
        out = {"market": code}
        for kind in ("fixed", "tracker"):
            gen = g[kind] / 1000                        # MWh per MWp in that hour
            out[f"total_{kind}"] = gen.sum() * scale
            out[f"curtailed_{kind}"] = gen[zero].sum() * scale
            out[f"share_{kind}"] = gen[zero].sum() / gen.sum() if gen.sum() else np.nan
        # per day: curtailed tracker energy the battery can store, sold at that day's peak hours
        gg = g.assign(cur=np.where(zero, g["tracker"] / 1000, 0.0))
        daily = gg.groupby("local_date").agg(cur=("cur", "sum"),
                                             peak=("value", lambda s: np.sort(s.to_numpy())[-duration:].mean()))
        stored = np.minimum(daily["cur"], cap_mwh)
        out["recovered"] = stored.sum() * scale
        out["recovered_value"] = (stored * rte / 100 * daily["peak"]).sum() * scale
        rows.append(out)
    return pd.DataFrame(rows)


def average_day(conv: pd.DataFrame, profiles: pd.DataFrame, market: str, duration: int = 4) -> pd.DataFrame:
    """Average hourly price, solar output and share of zero-price days, with battery actions."""
    g = conv[conv["market"] == market]
    by_hour = g.groupby("hour").agg(price=("value", "mean"),
                                    zero_share=("value", lambda s: (s <= ZERO).mean()))
    prof = profiles[(profiles["market"] == market) & profiles["month"].isin(g["month"].unique())]
    gen = prof.pivot_table(index="hour", columns="kind", values="p", aggfunc="mean")
    out = by_hour.join(gen).fillna(0).reset_index()
    order = out["price"].rank(method="first")
    out["action"] = np.where(order <= duration, "charge",
                             np.where(order > len(out) - duration, "discharge", "idle"))
    return out
