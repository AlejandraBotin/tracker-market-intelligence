"""ETL: download wholesale power prices, FX, market drivers and solar profiles.

Every price fetcher returns the same tidy table:

    ts_utc (datetime64[ns, UTC], start of the hour) | market | price (local currency / MWh)

so the rest of the application never needs to know where a number came from.
All sources are public and need no API key.
"""
from __future__ import annotations

import io
import time
import zipfile
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import requests

from .config import DRIVER_TICKERS, MARKETS

UA = {"User-Agent": "Mozilla/5.0 (tracker-market-intelligence; academic project)"}
TIMEOUT = 60


def _get(url: str, params: dict | None = None, retries: int = 3, pause: float = 3.0) -> requests.Response:
    """GET with a polite retry on rate limits and transient errors."""
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=TIMEOUT)
            if r.status_code == 429 or r.status_code >= 500:
                last = RuntimeError(f"HTTP {r.status_code}")
                time.sleep(pause * (attempt + 1))
                continue
            r.raise_for_status()
            return r
        except requests.RequestException as exc:  # network hiccup: wait and retry
            last = exc
            time.sleep(pause * (attempt + 1))
    raise RuntimeError(f"{url} failed after {retries} attempts: {last}")


def _chunks(start: date, end: date, days: int):
    """Split [start, end] into consecutive windows of at most `days` days."""
    cur = start
    while cur <= end:
        stop = min(cur + timedelta(days=days - 1), end)
        yield cur, stop
        cur = stop + timedelta(days=1)


def _to_hourly(df: pd.DataFrame, market: str) -> pd.DataFrame:
    """Average sub-hourly values (15 or 30 min) to hourly and tag the market."""
    df = df.dropna(subset=["price"]).copy()
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True).dt.floor("h")
    out = df.groupby("ts_utc", as_index=False)["price"].mean()
    out["market"] = market
    return out[["ts_utc", "market", "price"]]


# =========================================================================== prices
def fetch_spain(start: date, end: date) -> pd.DataFrame:
    """Spain: day-ahead spot price from Red Eléctrica's REData API (15-min since Oct-2025)."""
    url = "https://apidatos.ree.es/es/datos/mercados/precios-mercados-tiempo-real"
    rows = []
    for lo, hi in _chunks(start, end, 28):
        params = {"start_date": f"{lo}T00:00", "end_date": f"{hi}T23:59", "time_trunc": "hour"}
        js = _get(url, params).json()
        for serie in js.get("included", []):
            if serie["id"] == "600":  # "Precio mercado spot"
                rows += [(v["datetime"], v["value"]) for v in serie["attributes"]["values"]]
    df = pd.DataFrame(rows, columns=["ts_utc", "price"])
    return _to_hourly(df, "ES")


def fetch_italy(start: date, end: date) -> pd.DataFrame:
    """Italy: day-ahead price, North bidding zone, from the Energy-Charts API (CC BY 4.0)."""
    url = "https://api.energy-charts.info/price"
    rows = []
    for lo, hi in _chunks(start, end, 31):
        js = _get(url, {"bzn": "IT-North", "start": str(lo), "end": str(hi)}, pause=6).json()
        rows += list(zip(js.get("unix_seconds", []), js.get("price", [])))
        time.sleep(1.5)  # the API rate-limits bursts
    df = pd.DataFrame(rows, columns=["ts_utc", "price"])
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], unit="s", utc=True)
    return _to_hourly(df, "IT")


def fetch_us(start: date, end: date) -> pd.DataFrame:
    """US: CAISO SP15 trading hub, day-ahead LMP (USD/MWh), from the OASIS API (zipped CSV)."""
    url = "https://oasis.caiso.com/oasisapi/SingleZip"
    frames = []
    for lo, hi in _chunks(start, end, 30):
        params = {
            "queryname": "PRC_LMP", "version": 1, "market_run_id": "DAM",
            "node": "TH_SP15_GEN-APND", "resultformat": 6,
            "startdatetime": f"{lo:%Y%m%d}T08:00-0000",
            "enddatetime": f"{hi + timedelta(days=1):%Y%m%d}T08:00-0000",
        }
        content = _get(url, params, pause=8).content
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            name = zf.namelist()[0]
            if not name.endswith(".csv"):  # OASIS returns an XML error file inside the zip
                raise RuntimeError(zf.read(name)[:300].decode("utf-8", "ignore"))
            part = pd.read_csv(zf.open(name))
        part = part[part["LMP_TYPE"] == "LMP"]
        frames.append(pd.DataFrame({"ts_utc": part["INTERVALSTARTTIME_GMT"], "price": part["MW"]}))
        time.sleep(5)  # OASIS allows roughly one request every 5 seconds
    return _to_hourly(pd.concat(frames, ignore_index=True), "US")


def fetch_brazil(start: date, end: date) -> pd.DataFrame:
    """Brazil: semi-hourly marginal cost of operation (CMO), Northeast subsystem, ONS open data."""
    frames = []
    for year in range(start.year, end.year + 1):
        url = f"https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/cmo_tm/CMO_SEMIHORARIO_{year}.csv"
        raw = _get(url).content
        part = pd.read_csv(io.BytesIO(raw), sep=";")
        part = part[part["id_subsistema"] == "NE"]
        ts = pd.to_datetime(part["din_instante"]).dt.tz_localize(MARKETS["BR"]["tz"])
        frames.append(pd.DataFrame({"ts_utc": ts.dt.tz_convert("UTC"), "price": part["val_cmo"]}))
    df = _to_hourly(pd.concat(frames, ignore_index=True), "BR")
    lo = pd.Timestamp(start, tz="UTC")
    hi = pd.Timestamp(end + timedelta(days=1), tz="UTC")
    return df[(df["ts_utc"] >= lo) & (df["ts_utc"] < hi)]


def fetch_mexico(start: date, end: date) -> pd.DataFrame:
    """Mexico: day-ahead (MDA) zonal price for the Hermosillo load zone, CENACE web service.

    CENACE only serves 7 days per call. `hora` runs 1..24, hour-ending, in local time.
    """
    base = "https://ws01.cenace.gob.mx:8082/SWPEND/SIM/SIN/MDA/HERMOSILLO"
    rows = []
    for lo, hi in _chunks(start, end, 7):
        url = f"{base}/{lo:%Y/%m/%d}/{hi:%Y/%m/%d}/JSON"
        js = _get(url).json()
        for res in js.get("Resultados", []):
            rows += [(v["fecha"], int(v["hora"]), float(v["pz"])) for v in res.get("Valores", [])]
    df = pd.DataFrame(rows, columns=["fecha", "hora", "price"])
    if df.empty:
        return pd.DataFrame(columns=["ts_utc", "market", "price"])
    local = pd.to_datetime(df["fecha"]) + pd.to_timedelta(df["hora"] - 1, unit="h")
    df["ts_utc"] = local.dt.tz_localize(MARKETS["MX"]["tz"]).dt.tz_convert("UTC")
    return _to_hourly(df, "MX")


PRICE_FETCHERS = {
    "ES": fetch_spain,
    "IT": fetch_italy,
    "US": fetch_us,
    "BR": fetch_brazil,
    "MX": fetch_mexico,
}


# =========================================================================== FX
def fetch_fx(start: date) -> pd.DataFrame:
    """ECB reference rates: units of USD, BRL and MXN per 1 EUR (business days)."""
    url = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD+BRL+MXN.EUR.SP00.A"
    raw = _get(url, {"format": "csvdata", "startPeriod": str(start)}).text
    df = pd.read_csv(io.StringIO(raw))
    wide = df.pivot(index="TIME_PERIOD", columns="CURRENCY", values="OBS_VALUE")
    wide.index = pd.to_datetime(wide.index)
    wide["EUR"] = 1.0
    wide = wide.rename_axis("date").reset_index()
    wide.columns.name = None
    return wide[["date", "EUR", "USD", "BRL", "MXN"]]


# =========================================================================== drivers
def fetch_drivers(start: date) -> pd.DataFrame:
    """Daily closes for steel, aluminium and listed tracker peers (Yahoo Finance)."""
    import yfinance as yf  # imported lazily: optional at runtime

    data = yf.download(list(DRIVER_TICKERS), start=str(start), progress=False, auto_adjust=True)
    close = data["Close"] if isinstance(data.columns, pd.MultiIndex) else data
    close = close.dropna(how="all").rename_axis("date").reset_index()
    close["date"] = pd.to_datetime(close["date"]).dt.tz_localize(None)
    long = close.melt(id_vars="date", var_name="ticker", value_name="value").dropna()
    return long[long["ticker"].isin(DRIVER_TICKERS)].reset_index(drop=True)


# =========================================================================== solar profiles
def _pvgis(lat: float, lon: float, tracker: bool) -> pd.DataFrame:
    """Hourly PV output (W per kWp) for 2018-2020 from the EU JRC PVGIS API."""
    params = {
        "lat": lat, "lon": lon, "peakpower": 1, "loss": 14, "pvcalculation": 1,
        "startyear": 2018, "endyear": 2020, "outputformat": "json",
    }
    if tracker:
        params["trackingtype"] = 1          # single horizontal axis, north-south (standard utility tracker)
    else:
        params["optimalinclination"] = 1    # fixed tilt at the optimal angle, facing the equator
        params["aspect"] = 0 if lat >= 0 else 180
    js = _get("https://re.jrc.ec.europa.eu/api/v5_3/seriescalc", params).json()
    df = pd.DataFrame(js["outputs"]["hourly"])
    df["ts_utc"] = pd.to_datetime(df["time"], format="%Y%m%d:%H%M", utc=True).dt.floor("h")
    return df[["ts_utc", "P"]]


def fetch_solar_profiles() -> pd.DataFrame:
    """Typical generation profile per market, kind (fixed / tracker), month and local hour.

    Output column `p` is the average output in W per kWp for that month and hour; the
    annual yield in kWh/kWp is sum over hours x days in the month / 1000.
    """
    out = []
    for code, m in MARKETS.items():
        for kind in ("fixed", "tracker"):
            df = _pvgis(m["site"]["lat"], m["site"]["lon"], tracker=(kind == "tracker"))
            local = df["ts_utc"].dt.tz_convert(m["tz"])
            prof = (df.assign(month=local.dt.month, hour=local.dt.hour)
                      .groupby(["month", "hour"], as_index=False)["P"].mean()
                      .rename(columns={"P": "p"}))
            prof["market"], prof["kind"] = code, kind
            out.append(prof)
            time.sleep(1)
    res = pd.concat(out, ignore_index=True)
    return res[["market", "kind", "month", "hour", "p"]]


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


def safe_numeric(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce").astype(float).replace([np.inf, -np.inf], np.nan)
