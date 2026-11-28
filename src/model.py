"""Tracker economics on top of live power prices.

The question an investor asks is simple: *in which markets does a tracker pay for itself,
and by how much?* We answer it with three ingredients:

1. Hourly wholesale prices (live, last 12 months) for each market.
2. A typical hourly generation profile for a fixed-tilt plant and for a single-axis
   tracker at a representative site in each market (EU JRC PVGIS, 2018-2020 weather).
3. A small set of cost assumptions the user can change in the app.

Capture price = generation-weighted average price:
    capture = sum_h(price_h * gen_h) / sum_h(gen_h)
A tracker produces more energy (volume effect) and shifts it towards the morning and
evening shoulders, when prices are higher than at midday (shape effect).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from .config import MARKETS

UNITS = {"USD": "USD/MWh", "EUR": "EUR/MWh", "local": "local currency/MWh"}


# =========================================================================== preparation
def convert(prices: pd.DataFrame, fx: pd.DataFrame, unit: str = "USD") -> pd.DataFrame:
    """Add `value` (price in the requested unit) plus local date / hour / month columns."""
    df = prices.copy()
    df["date_utc"] = df["ts_utc"].dt.tz_localize(None).dt.normalize()
    if unit in ("USD", "EUR") and not fx.empty:
        rates = fx.set_index("date").sort_index()
        full = pd.date_range(min(rates.index.min(), df["date_utc"].min()),
                             max(rates.index.max(), df["date_utc"].max()), freq="D")
        rates = rates.reindex(full).ffill().bfill()  # weekends / holidays: last ECB fix
        long = (rates.rename_axis("date_utc").reset_index()
                     .melt(id_vars="date_utc", var_name="currency", value_name="per_eur"))
        long["usd_per_eur"] = long["date_utc"].map(rates["USD"])
        df["currency"] = df["market"].map(lambda m: MARKETS[m]["currency"])
        df = df.merge(long, on=["date_utc", "currency"], how="left")
        eur = df["price"] / df["per_eur"]
        df["value"] = eur if unit == "EUR" else eur * df["usd_per_eur"]
        df = df.drop(columns=["currency", "per_eur", "usd_per_eur"])
    else:
        df["value"] = df["price"]
    parts = []
    for code, g in df.groupby("market"):
        local = g["ts_utc"].dt.tz_convert(MARKETS[code]["tz"])
        parts.append(g.assign(local_date=local.dt.tz_localize(None).dt.normalize(),
                              hour=local.dt.hour, month=local.dt.month))
    return pd.concat(parts, ignore_index=True) if parts else df


def last_days(df: pd.DataFrame, days: int) -> pd.DataFrame:
    """Keep the last `days` days of every market (relative to each market's latest hour)."""
    keep = []
    for _, g in df.groupby("market"):
        cutoff = g["ts_utc"].max() - pd.Timedelta(days=days)
        keep.append(g[g["ts_utc"] > cutoff])
    return pd.concat(keep, ignore_index=True) if keep else df


def annual_yield(profiles: pd.DataFrame) -> pd.DataFrame:
    """Annual specific yield in MWh per MWp (= kWh per kWp) from the month x hour profile."""
    days = pd.Series([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], index=range(1, 13))
    p = profiles.assign(e=profiles["p"] * profiles["month"].map(days) / 1000)
    return p.groupby(["market", "kind"])["e"].sum().unstack("kind")


# =========================================================================== capture prices
def capture_prices(conv: pd.DataFrame, profiles: pd.DataFrame) -> pd.DataFrame:
    """Baseload and solar capture prices (fixed vs tracker) per market."""
    w = profiles.pivot_table(index=["market", "month", "hour"], columns="kind", values="p").reset_index()
    df = conv.merge(w, on=["market", "month", "hour"], how="left").fillna({"fixed": 0, "tracker": 0})
    y = annual_yield(profiles)
    rows = []
    for code, g in df.groupby("market"):
        base = g["value"].mean()
        cf = np.average(g["value"], weights=g["fixed"]) if g["fixed"].sum() else np.nan
        ct = np.average(g["value"], weights=g["tracker"]) if g["tracker"].sum() else np.nan
        solar_hours = g[g["fixed"] > 0]
        rows.append({
            "market": code,
            "baseload": base,
            "capture_fixed": cf,
            "capture_tracker": ct,
            "capture_rate_fixed": cf / base if base else np.nan,
            "capture_rate_tracker": ct / base if base else np.nan,
            "yield_fixed": y.at[code, "fixed"],
            "yield_tracker": y.at[code, "tracker"],
            "zero_price_share": (solar_hours["value"] <= 0.5).mean(),
            "hours": len(g),
        })
    out = pd.DataFrame(rows)
    out["energy_gain"] = out["yield_tracker"] / out["yield_fixed"] - 1
    out["capture_premium"] = out["capture_tracker"] - out["capture_fixed"]
    return out


# =========================================================================== economics
def annuity(rate: float, years: int) -> float:
    return years if rate == 0 else (1 - (1 + rate) ** -years) / rate


def irr(capex: float, annual: float, years: int) -> float:
    """IRR of paying `capex` today for `annual` cash flow during `years` (bisection)."""
    if annual <= 0:
        return np.nan
    lo, hi = -0.99, 5.0
    for _ in range(200):
        mid = (lo + hi) / 2
        npv = annual * annuity(mid, years) - capex
        lo, hi = (mid, hi) if npv > 0 else (lo, mid)
    return mid


def tracker_economics(cap: pd.DataFrame, capex_premium: float = 0.04, opex_premium: float = 1.5,
                      wacc: float = 7.0, life: int = 30, price_shift: float = 0.0,
                      gain_realised: float = 85.0, gain_factor: float = 1.0,
                      capex_by_market: dict | None = None) -> pd.DataFrame:
    """Value of choosing a tracker over fixed-tilt, per MWp, for every market.

    capex_premium: extra capex of the tracker in USD/Wp
    opex_premium:  extra O&M in kUSD per MWp and year
    wacc:          discount rate in %
    price_shift:   % shift applied to the whole price curve (scenario)
    gain_realised: % of the simulated (ideal) tracker energy gain that a real plant achieves,
                   to account for backtracking, row shading and availability
    gain_factor:   energy of this tracker design relative to the 1P single-row baseline
    capex_by_market: optional USD/Wp premium per market (overrides `capex_premium`)
    Prices are in the unit of `cap` (the app uses USD).
    """
    k = 1 + price_shift / 100
    r = wacc / 100
    df = cap.copy()
    df["yield_tracker"] = (df["yield_fixed"] + (df["yield_tracker"] - df["yield_fixed"]) * gain_realised / 100) \
        * gain_factor
    df["energy_gain"] = df["yield_tracker"] / df["yield_fixed"] - 1
    df["rev_fixed"] = df["yield_fixed"] * df["capture_fixed"] * k             # USD / MWp / yr
    df["rev_tracker"] = df["yield_tracker"] * df["capture_tracker"] * k
    df["volume_effect"] = (df["yield_tracker"] - df["yield_fixed"]) * df["capture_fixed"] * k
    df["shape_effect"] = df["yield_tracker"] * (df["capture_tracker"] - df["capture_fixed"]) * k
    df["opex_effect"] = -opex_premium * 1000
    df["uplift"] = df["volume_effect"] + df["shape_effect"] + df["opex_effect"]
    df["revenue_gain"] = df["rev_tracker"] / df["rev_fixed"] - 1
    if capex_by_market:
        df["capex"] = df["market"].map(capex_by_market).fillna(capex_premium) * 1e6
    else:
        df["capex"] = capex_premium * 1e6                                      # USD / MWp
    af = annuity(r, life)
    df["npv"] = df["uplift"] * af - df["capex"]
    df["value_per_wp"] = df["uplift"] * af / 1e6                               # USD/Wp an owner could pay
    df["payback"] = np.where(df["uplift"] > 0, df["capex"] / df["uplift"], np.nan)
    df["irr"] = [irr(c, u, life) for c, u in zip(df["capex"], df["uplift"])]
    return df


# =========================================================================== summaries
def daily(conv: pd.DataFrame) -> pd.DataFrame:
    """Daily average price per market (local delivery day)."""
    return (conv.groupby(["market", "local_date"], as_index=False)
                .agg(value=("value", "mean"), n=("value", "size"))
                .query("n >= 20")
                .drop(columns="n"))


def hourly_shape(conv: pd.DataFrame, profiles: pd.DataFrame, market: str) -> pd.DataFrame:
    """Average price by local hour, with fixed and tracker output for the same months."""
    g = conv[conv["market"] == market]
    price = g.groupby("hour")["value"].mean()
    months = g["month"].unique()
    prof = profiles[(profiles["market"] == market) & profiles["month"].isin(months)]
    gen = prof.pivot_table(index="hour", columns="kind", values="p", aggfunc="mean")
    out = pd.DataFrame({"price": price}).join(gen).fillna(0).reset_index()
    return out


def latest_snapshot(conv: pd.DataFrame) -> pd.DataFrame:
    """Latest complete delivery day per market vs its trailing 30-day average."""
    d = daily(conv)
    rows = []
    for code, g in d.groupby("market"):
        g = g.sort_values("local_date")
        last = g.iloc[-1]
        prev30 = g[g["local_date"] < last["local_date"]].tail(30)["value"].mean()
        rows.append({"market": code, "date": last["local_date"], "price": last["value"],
                     "avg30": prev30, "delta": last["value"] / prev30 - 1 if prev30 else np.nan,
                     "spark": g.tail(30)["value"].tolist()})
    return pd.DataFrame(rows)


# =========================================================================== forecast
def _features(s: pd.Series) -> pd.DataFrame:
    x = pd.DataFrame({"lag1": s.shift(1), "lag2": s.shift(2), "lag7": s.shift(7),
                      "mean7": s.shift(1).rolling(7).mean()})
    dow = pd.get_dummies(s.index.dayofweek, prefix="dow").astype(float)
    dow.index = s.index
    return x.join(dow)


def forecast_daily(d: pd.DataFrame, market: str, horizon: int = 7, test_days: int = 28) -> dict:
    """Ridge regression on lags + weekday vs a seasonal-naive benchmark (same day last week).

    Returns the backtest errors (one-step-ahead, last `test_days`) and a recursive
    forecast for the next `horizon` days after the last published day.
    """
    s = d[d["market"] == market].set_index("local_date")["value"].asfreq("D").interpolate()
    X, y = _features(s), s
    ok = X.notna().all(axis=1)
    X, y = X[ok], y[ok]
    train, test = X.index[:-test_days], X.index[-test_days:]
    model = Ridge(alpha=1.0).fit(X.loc[train], y.loc[train])
    pred = pd.Series(model.predict(X.loc[test]), index=test)
    naive = s.shift(7).loc[test]
    mae_model = float((pred - y.loc[test]).abs().mean())
    mae_naive = float((naive - y.loc[test]).abs().mean())

    model.fit(X, y)  # refit on everything, then roll forward day by day
    hist = s.copy()
    future = []
    for _ in range(horizon):
        nxt = hist.index[-1] + pd.Timedelta(days=1)
        ext = pd.concat([hist, pd.Series([np.nan], index=[nxt])])
        row = _features(ext).iloc[[-1]].reindex(columns=X.columns, fill_value=0.0)
        val = float(model.predict(row)[0])
        future.append((nxt, val))
        hist = pd.concat([hist, pd.Series([val], index=[nxt])])
    fc = pd.DataFrame(future, columns=["local_date", "value"])
    band = 1.28 * float((pred - y.loc[test]).std())  # ~80% band from backtest residuals
    fc["lo"], fc["hi"] = fc["value"] - band, fc["value"] + band
    return {"forecast": fc, "mae_model": mae_model, "mae_naive": mae_naive,
            "backtest": pd.DataFrame({"local_date": test, "actual": y.loc[test].values,
                                      "model": pred.values, "naive": naive.values})}
