"""Storage and update orchestration.

The data lives in small flat files under data/ that are versioned in git, so the
deployed app always starts with a full year of history even on a fresh container.
Each update re-downloads the last REFRESH_DAYS days and *replaces* those rows, so
late revisions are picked up and running it twice is harmless. If one source fails,
the others are still updated and the error is written to the update log.
"""
from __future__ import annotations

import threading
import traceback
from datetime import datetime, timedelta, timezone

import pandas as pd

from . import etl
from .config import (MODELS_FILE, DAYAHEAD_FILE, DAYAHEAD_START, GAS_BY_MARKET, PRICE_DRIVERS_FILE, PRICE_DRIVERS_START, DIESEL_FILE, DRIVERS_FILE, FX_FILE, HISTORY_DAYS, LOG_FILE, MARKET_CODES,
                     MODEL_HISTORY_FILE, MODEL_HISTORY_START, PRICES_FILE, PROFILES_FILE, REFRESH_DAYS,
                     TRADE_FILE, WEATHER_FILE)

_lock = threading.Lock()


def load_prices() -> pd.DataFrame:
    if not PRICES_FILE.exists():
        return pd.DataFrame(columns=["ts_utc", "market", "price"])
    df = pd.read_csv(PRICES_FILE)
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df["price"] = df["price"].astype(float)
    return df


def load_fx() -> pd.DataFrame:
    if not FX_FILE.exists():
        return pd.DataFrame(columns=["date", "EUR", "USD", "BRL", "MXN"])
    return pd.read_csv(FX_FILE, parse_dates=["date"])


def load_drivers() -> pd.DataFrame:
    if not DRIVERS_FILE.exists():
        return pd.DataFrame(columns=["date", "ticker", "value"])
    return pd.read_csv(DRIVERS_FILE, parse_dates=["date"])


def load_profiles() -> pd.DataFrame:
    return pd.read_csv(PROFILES_FILE)


def load_diesel() -> pd.DataFrame:
    if not DIESEL_FILE.exists():
        return pd.DataFrame(columns=["date", "market", "price"])
    return pd.read_csv(DIESEL_FILE, parse_dates=["date"])


def load_trade() -> pd.DataFrame:
    if not TRADE_FILE.exists():
        return pd.DataFrame(columns=["market", "year", "hs", "partner", "value_usd", "kg"])
    return pd.read_csv(TRADE_FILE, dtype={"hs": str})


def load_weather() -> pd.DataFrame:
    if not WEATHER_FILE.exists():
        return pd.DataFrame(columns=["date", "market", "wind", "windcf", "sun", "temp", "kind"])
    return pd.read_csv(WEATHER_FILE, parse_dates=["date"])


def load_dayahead() -> pd.DataFrame:
    if not DAYAHEAD_FILE.exists():
        return pd.DataFrame(columns=["date", "market", "wind", "windcf", "sun", "temp"])
    return pd.read_csv(DAYAHEAD_FILE, parse_dates=["date"])


def save_dayahead(d1: pd.DataFrame) -> None:
    out = d1.copy()
    out[["wind", "windcf", "sun", "temp"]] = out[["wind", "windcf", "sun", "temp"]].round(4)
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    out.to_csv(DAYAHEAD_FILE, index=False)


CAISO_FCST_START = pd.Timestamp("2023-12-01").date()


def load_price_drivers_raw() -> pd.DataFrame:
    if not PRICE_DRIVERS_FILE.exists():
        return pd.DataFrame(columns=["date", "name", "value"])
    return pd.read_csv(PRICE_DRIVERS_FILE, parse_dates=["date"])


def price_drivers(raw: pd.DataFrame | None = None) -> pd.DataFrame:
    """Drivers per market and day, as known *before* that day: yesterday's gas close and yesterday's
    Brazilian hydro data (published the day after), and CAISO's forecasts for the day itself
    (published the day before). Gaps (weekends) carry the last value."""
    raw = load_price_drivers_raw() if raw is None else raw
    if raw.empty:
        return pd.DataFrame(columns=["date", "market"])
    wide = raw.pivot_table(index="date", columns="name", values="value", aggfunc="mean").sort_index()
    days = pd.date_range(wide.index.min(), pd.Timestamp(etl.utc_today()) + pd.Timedelta(days=10))
    lagged = wide.copy()
    lag_cols = [c for c in wide.columns if not c.endswith("_fcst")]
    lagged.index = lagged.index + pd.Timedelta(days=1)
    full = pd.DataFrame(index=days)
    full[lag_cols] = lagged[lag_cols].reindex(days).ffill()
    fc_cols = [c for c in wide.columns if c.endswith("_fcst")]
    full[fc_cols] = wide[fc_cols].reindex(days)
    full = full.rename_axis("date").reset_index()
    frames = []
    for market, ticker in GAS_BY_MARKET.items():
        if ticker in full:
            frames.append(pd.DataFrame({"date": full["date"], "market": market, "gas": full[ticker]}))
    br = [c for c in full.columns if c.startswith(("ear_", "ena_", "load_NE"))]
    if br:
        frames.append(full[["date"] + br].assign(market="BR"))
    if fc_cols:
        frames.append(full[["date"] + fc_cols].assign(market="US"))
    out = pd.concat(frames, ignore_index=True)
    return out.groupby(["market", "date"], as_index=False).first()


def save_price_drivers(raw: pd.DataFrame) -> None:
    out = raw.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    out["value"] = out["value"].astype(float).round(4)
    out.to_csv(PRICE_DRIVERS_FILE, index=False)


def load_models() -> dict:
    """Forecasts and clusters trained ahead of time (by the daily update), or {} if there are none."""
    import pickle

    if not MODELS_FILE.exists():
        return {}
    try:
        with open(MODELS_FILE, "rb") as f:
            return pickle.load(f)
    except Exception:
        return {}


def save_models(models: dict) -> None:
    import pickle

    with open(MODELS_FILE, "wb") as f:
        pickle.dump(models, f, protocol=pickle.HIGHEST_PROTOCOL)


def load_model_history() -> pd.DataFrame:
    if not MODEL_HISTORY_FILE.exists():
        return pd.DataFrame(columns=["market", "local_date", "value", "mid", "eve", "pmax", "pmin"])
    return pd.read_csv(MODEL_HISTORY_FILE, parse_dates=["local_date"])


def save_weather(weather: pd.DataFrame) -> None:
    out = weather.copy()
    out[["wind", "windcf", "sun", "temp"]] = out[["wind", "windcf", "sun", "temp"]].round(4)
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    out.to_csv(WEATHER_FILE, index=False)


def build_model_history(markets: list[str] | None = None, verbose: bool = True) -> None:
    """One-off: daily prices (USD) and their intraday shape before the 13-month window, plus the
    weather of those days, so the forecast can learn from several years instead of one.

    python update_data.py --model-history
    """
    from . import ml, model

    first_live = etl.utc_today() - timedelta(days=HISTORY_DAYS)
    hist, weather = load_model_history(), load_weather()
    for code in markets or list(MODEL_HISTORY_START):
        start = pd.Timestamp(MODEL_HISTORY_START[code]).date()
        prices = etl.PRICE_FETCHERS[code](start, first_live)
        fx = etl.fetch_fx(start - timedelta(days=10))
        days = ml.day_table(model.convert(prices, fx, "USD"))
        hist = _upsert(hist[hist["market"] != code], days, ["market", "local_date"])
        weather = _upsert(weather, etl.fetch_weather(code, start), ["market", "date"])
        if verbose:
            print(f"[model history {code}] {len(days)} days from {days['local_date'].min():%Y-%m-%d}")
    out = hist.copy()
    out["local_date"] = pd.to_datetime(out["local_date"]).dt.strftime("%Y-%m-%d")
    out.round(3).to_csv(MODEL_HISTORY_FILE, index=False)
    save_weather(weather)


def load_log() -> pd.DataFrame:
    if not LOG_FILE.exists():
        return pd.DataFrame(columns=["run_at", "source", "status", "rows", "message"])
    return pd.read_csv(LOG_FILE)


def _upsert(old: pd.DataFrame, new: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Append `new` and keep the latest value for every key (idempotent re-runs)."""
    if old.empty:
        out = new
    else:
        out = pd.concat([old, new], ignore_index=True).drop_duplicates(keys, keep="last")
    return out.sort_values(keys).reset_index(drop=True)


def _log(entries: list[dict]) -> None:
    log = pd.concat([load_log(), pd.DataFrame(entries)], ignore_index=True)
    log.tail(500).to_csv(LOG_FILE, index=False)


def _start_date(dates: pd.Series, full: bool):
    """First day to download: full history, or the last REFRESH_DAYS before the latest row."""
    today = etl.utc_today()
    if full or dates.empty:
        return today - timedelta(days=HISTORY_DAYS)
    last = pd.to_datetime(dates, utc=True).max().date()
    return min(last, today) - timedelta(days=REFRESH_DAYS)


def _save_prices(prices: pd.DataFrame) -> None:
    out = prices.copy()
    out["ts_utc"] = pd.to_datetime(out["ts_utc"], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    out["price"] = out["price"].astype(float).round(3)
    out.to_csv(PRICES_FILE, index=False, compression="gzip")


def update_all(full: bool = False, markets: list[str] | None = None,
               with_profiles: bool = False, verbose: bool = True) -> list[dict]:
    """Download what is new from every source. Returns one log entry per source."""
    with _lock:
        run_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        entries = []
        end = etl.utc_today() + timedelta(days=1)

        def record(source, status, rows, msg=""):
            entries.append({"run_at": run_at, "source": source, "status": status,
                            "rows": rows, "message": str(msg)[:300]})
            if verbose:
                print(f"[{source}] {status} rows={rows} {msg}".strip())

        prices = load_prices()
        for code in markets or MARKET_CODES:
            try:
                start = _start_date(prices.loc[prices["market"] == code, "ts_utc"], full)
                new = etl.PRICE_FETCHERS[code](start, end)
                if new.empty:
                    raise RuntimeError("source returned no rows")
                prices = _upsert(prices, new, ["market", "ts_utc"])
                _save_prices(prices)
                record(f"prices_{code}", "ok", len(new))
            except Exception as exc:
                record(f"prices_{code}", "error", 0, exc)
                if verbose:
                    traceback.print_exc()
        if not prices.empty:
            cutoff = pd.Timestamp(etl.utc_today() - timedelta(days=HISTORY_DAYS), tz="UTC")
            _save_prices(prices[pd.to_datetime(prices["ts_utc"], utc=True) >= cutoff])

        try:
            fx_old = load_fx()
            fx_new = etl.fetch_fx(_start_date(fx_old["date"], full))
            _upsert(fx_old, fx_new, ["date"]).to_csv(FX_FILE, index=False)
            record("fx_ecb", "ok", len(fx_new))
        except Exception as exc:
            record("fx_ecb", "error", 0, exc)

        try:
            dr_old = load_drivers()
            dr_new = etl.fetch_drivers(_start_date(dr_old["date"], full))
            if dr_new.empty:
                raise RuntimeError("Yahoo Finance returned no rows")
            dr_new["value"] = dr_new["value"].round(4)
            _upsert(dr_old, dr_new, ["ticker", "date"]).to_csv(DRIVERS_FILE, index=False)
            record("drivers_yahoo", "ok", len(dr_new))
        except Exception as exc:
            record("drivers_yahoo", "error", 0, exc)

        weather = load_weather()
        for code in markets or MARKET_CODES:
            try:
                new = etl.fetch_weather(code, _start_date(weather.loc[weather["market"] == code, "date"], full))
                weather = _upsert(weather, new, ["market", "date"])
                record(f"weather_{code}", "ok", len(new))
            except Exception as exc:
                record(f"weather_{code}", "error", 0, exc)
        save_weather(weather)

        d1 = load_dayahead()
        for code in markets or MARKET_CODES:
            try:
                have = d1.loc[d1["market"] == code, "date"]
                start = (pd.Timestamp(DAYAHEAD_START).date() if full or have.empty
                         else pd.to_datetime(have).max().date() - timedelta(days=REFRESH_DAYS))
                new = etl.fetch_weather_dayahead(code, start, etl.utc_today() + timedelta(days=1))
                d1 = _upsert(d1, new, ["market", "date"])
                record(f"weather_d1_{code}", "ok", len(new))
            except Exception as exc:
                record(f"weather_d1_{code}", "error", 0, exc)
        save_dayahead(d1)

        pdr = load_price_drivers_raw()
        sources = [("gas", lambda s: etl.fetch_gas(s), lambda n: n.endswith("=F")),
                   ("ons_hydro", lambda s: etl.fetch_ons_hydro(s),
                    lambda n: n.startswith(("ear_", "ena_")) or n in ("load_NE", "load_SE")),
                   ("caiso_forecasts",
                    lambda s: etl.fetch_caiso_forecasts(max(s, CAISO_FCST_START), etl.utc_today() + timedelta(days=1))
                    .melt(id_vars="date", var_name="name", value_name="value"), lambda n: n.endswith("_fcst"))]
        for name, fetch, mine in sources:
            try:
                have = pdr.loc[pdr["name"].map(mine), "date"] if not pdr.empty else pd.Series(dtype="datetime64[ns]")
                start = (pd.Timestamp(PRICE_DRIVERS_START).date() if full or have.empty
                         else pd.to_datetime(have).max().date() - timedelta(days=REFRESH_DAYS))
                new = fetch(start).dropna()
                pdr = _upsert(pdr, new, ["name", "date"])
                record(f"drivers_{name}", "ok", len(new))
            except Exception as exc:
                record(f"drivers_{name}", "error", 0, exc)
        if not pdr.empty:
            save_price_drivers(pdr)

        diesel = load_diesel()
        for code, fetch in etl.DIESEL_FETCHERS.items():
            try:
                new = fetch()
                new["price"] = new["price"].astype(float).round(4)
                diesel = _upsert(diesel, new, ["market", "date"])
                record(f"diesel_{code}", "ok", len(new))
            except Exception as exc:
                have = diesel[diesel["market"] == code]
                if have.empty:
                    record(f"diesel_{code}", "error", 0, exc)
                else:
                    last_day = pd.to_datetime(have["date"]).max()
                    record(f"diesel_{code}", "stale", 0,
                           f"Source not reachable this time; using the last price, from {last_day:%d %b %Y}")
        diesel.to_csv(DIESEL_FILE, index=False)

        if with_profiles or full or not TRADE_FILE.exists():
            try:
                trade = etl.fetch_china_trade()
                if trade.empty:
                    raise RuntimeError("Comtrade returned no rows")
                trade.to_csv(TRADE_FILE, index=False)
                record("trade_comtrade", "ok", len(trade))
            except Exception as exc:
                record("trade_comtrade", "error", 0, exc)

        if with_profiles or not PROFILES_FILE.exists():
            try:
                prof = etl.fetch_solar_profiles()
                prof["p"] = prof["p"].round(2)
                prof.to_csv(PROFILES_FILE, index=False)
                record("solar_pvgis", "ok", len(prof))
            except Exception as exc:
                record("solar_pvgis", "error", 0, exc)

        _log(entries)
        return entries
