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

import pandas as pd
import requests

from .config import DRIVER_TICKERS, GAS_BY_MARKET, MARKETS, WEATHER_POINTS, WIND_RATED_KMH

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
        except requests.RequestException as exc:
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


def fetch_spain(start: date, end: date) -> pd.DataFrame:
    """Spain: day-ahead spot price from Red Eléctrica's REData API (15-min since Oct-2025)."""
    url = "https://apidatos.ree.es/es/datos/mercados/precios-mercados-tiempo-real"
    rows = []
    for lo, hi in _chunks(start, end, 28):
        params = {"start_date": f"{lo}T00:00", "end_date": f"{hi}T23:59", "time_trunc": "hour"}
        js = _get(url, params).json()
        for serie in js.get("included", []):
            if serie["id"] == "600":
                rows += [(v["datetime"], v["value"]) for v in serie["attributes"]["values"]]
    df = pd.DataFrame(rows, columns=["ts_utc", "price"])
    return _to_hourly(df, "ES")


def fetch_italy(start: date, end: date) -> pd.DataFrame:
    """Italy: day-ahead price, North bidding zone, from the Energy-Charts API (CC BY 4.0)."""
    url = "https://api.energy-charts.info/price"
    rows = []
    for lo, hi in _chunks(start, end, 31):
        js = _get(url, {"bzn": "IT-North", "start": str(lo), "end": str(hi)}, retries=5, pause=15).json()
        rows += list(zip(js.get("unix_seconds", []), js.get("price", [])))
        time.sleep(6)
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
            if not name.endswith(".csv"):
                raise RuntimeError(zf.read(name)[:300].decode("utf-8", "ignore"))
            part = pd.read_csv(zf.open(name))
        part = part[part["LMP_TYPE"] == "LMP"]
        frames.append(pd.DataFrame({"ts_utc": part["INTERVALSTARTTIME_GMT"], "price": part["MW"]}))
        time.sleep(5)
    return _to_hourly(pd.concat(frames, ignore_index=True), "US")


def _oasis(query: str, lo: date, hi: date, extra: dict) -> pd.DataFrame:
    """One CAISO OASIS report (zipped CSV) for the days lo..hi."""
    params = {"queryname": query, "version": 1, "resultformat": 6,
              "startdatetime": f"{lo:%Y%m%d}T08:00-0000",
              "enddatetime": f"{hi + timedelta(days=1):%Y%m%d}T08:00-0000", **extra}
    error = ""
    for attempt in range(4):
        content = _get("https://oasis.caiso.com/oasisapi/SingleZip", params, pause=8).content
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            name = zf.namelist()[0]
            if name.endswith(".csv"):
                return pd.read_csv(zf.open(name))
            error = zf.read(name)[:600].decode("utf-8", "ignore")
        if "<m:ERR_CODE>1000<" in error:
            return pd.DataFrame()
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(error)


def fetch_caiso_forecasts(start: date, end: date) -> pd.DataFrame:
    """CAISO day-ahead forecasts for each day, published the day before: total load (daily average
    MW) and solar and wind output in the SP15 hub (daily average MW)."""
    frames = []
    for lo, hi in _chunks(start, end, 30):
        parts = []
        load = _oasis("SLD_FCST", lo, hi, {"market_run_id": "DAM"})
        if not load.empty:
            load = load[load["TAC_AREA_NAME"] == "CA ISO-TAC"]
            parts.append(load.groupby("OPR_DT")["MW"].mean().rename("load_fcst"))
        time.sleep(5)
        ren = _oasis("SLD_REN_FCST", lo, hi, {"market_run_id": "DAM"})
        if not ren.empty:
            ren = ren[ren["TRADING_HUB"] == "SP15"]
            ren_d = ren.pivot_table(index="OPR_DT", columns="RENEWABLE_TYPE", values="MW", aggfunc="mean")
            ren_d.columns = [f"{c.lower()}_fcst" for c in ren_d.columns]
            parts.append(ren_d)
        if parts:
            frames.append(pd.concat(parts, axis=1))
        time.sleep(5)
    if not frames:
        return pd.DataFrame(columns=["date", "load_fcst", "solar_fcst", "wind_fcst"])
    out = pd.concat(frames).rename_axis("date").reset_index()
    out["date"] = pd.to_datetime(out["date"])
    return out.groupby("date", as_index=False).mean()


def fetch_gas(start: date) -> pd.DataFrame:
    """Daily gas futures closes: Dutch TTF (Europe) and Henry Hub (US), long format."""
    import yfinance as yf

    rows = []
    for ticker in sorted(set(GAS_BY_MARKET.values())):
        h = yf.Ticker(ticker).history(start=str(start))["Close"].dropna()
        rows.append(pd.DataFrame({"date": pd.to_datetime(h.index.date), "name": ticker, "value": h.values}))
    return pd.concat(rows, ignore_index=True)


def fetch_ons_hydro(start: date) -> pd.DataFrame:
    """Brazil's daily reservoir storage (% of max), inflows (% of the long-term average) and demand,
    Northeast and Southeast subsystems, from ONS open data. Long format."""
    base = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/"
    specs = [("ear", "ear_subsistema_di/EAR_DIARIO_SUBSISTEMA_{y}.csv", "ear_data", "ear_verif_subsistema_percentual"),
             ("ena", "ena_subsistema_di/ENA_DIARIO_SUBSISTEMA_{y}.csv", "ena_data", "ena_bruta_regiao_percentualmlt"),
             ("load", "carga_energia_di/CARGA_ENERGIA_{y}.csv", "din_instante", "val_cargaenergiamwmed")]
    rows = []
    for key, path, date_col, col in specs:
        for y in range(start.year, utc_today().year + 1):
            df = pd.read_csv(io.BytesIO(_get(base + path.format(y=y)).content), sep=";")
            df["id_subsistema"] = df["id_subsistema"].astype(str).str.strip()
            df = df[df["id_subsistema"].isin(["NE", "SE"])]
            rows.append(pd.DataFrame({"date": pd.to_datetime(df[date_col]).dt.normalize(),
                                      "name": key + "_" + df["id_subsistema"], "value": df[col].astype(float)}))
    out = pd.concat(rows, ignore_index=True)
    out = out[out["date"] >= pd.Timestamp(start)]
    return out.groupby(["date", "name"], as_index=False)["value"].mean()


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
    """Mexico: day-ahead (MDA) zonal price for the Aguascalientes load zone, CENACE web service.

    CENACE only serves 7 days per call. `hora` runs 1..24, hour-ending, in local time.
    """
    base = "https://ws01.cenace.gob.mx:8082/SWPEND/SIM/SIN/MDA/AGUASCALIENTES"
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


def fetch_drivers(start: date) -> pd.DataFrame:
    """Daily closes for steel, aluminium and listed tracker peers (Yahoo Finance)."""
    import yfinance as yf

    data = yf.download(list(DRIVER_TICKERS), start=str(start), progress=False, auto_adjust=True)
    close = data["Close"] if isinstance(data.columns, pd.MultiIndex) else data
    close = close.dropna(how="all").rename_axis("date").reset_index()
    close["date"] = pd.to_datetime(close["date"]).dt.tz_localize(None)
    long = close.melt(id_vars="date", var_name="ticker", value_name="value").dropna()
    return long[long["ticker"].isin(DRIVER_TICKERS)].reset_index(drop=True)


def _open_meteo(url: str, code: str, params: dict, suffix: str = "") -> pd.DataFrame:
    """Daily weather of a market: wind at 100 m (and a wind-power factor) averaged over its wind
    points, solar radiation over its solar points and temperature over its demand points.

    `suffix` selects another version of each variable, e.g. "_previous_day1" = the forecast that
    was published 24 hours earlier."""
    variables = {"wind": "wind_speed_100m", "sun": "shortwave_radiation", "temp": "temperature_2m"}
    daily = None
    for group, var in variables.items():
        pts = WEATHER_POINTS[code][group]
        js = _get(url, {**params, "latitude": ",".join(str(p[0]) for p in pts),
                        "longitude": ",".join(str(p[1]) for p in pts),
                        "hourly": var + suffix, "timezone": MARKETS[code]["tz"]}).json()
        js = js if isinstance(js, list) else [js]
        hourly = pd.concat([pd.DataFrame(x["hourly"]) for x in js], ignore_index=True)
        hourly = hourly.rename(columns={var + suffix: var})
        cols = {group: (var, "mean"), "n": (var, "size")}
        if group == "wind":
            hourly["cf"] = (hourly[var] / WIND_RATED_KMH).clip(upper=1) ** 3
            cols["windcf"] = ("cf", "mean")
        hourly["date"] = pd.to_datetime(hourly["time"]).dt.normalize()
        g = hourly.groupby("date").agg(**cols).reset_index()
        g = g[g["n"] >= 20 * len(pts)].drop(columns="n")
        daily = g if daily is None else daily.merge(g, on="date", how="inner")
    daily = daily.dropna()
    daily["market"] = code
    return daily


def fetch_weather(code: str, start: date) -> pd.DataFrame:
    """Observed weather from `start` (ERA5 archive) plus the forecast for the next 9 days.

    The archive is a few days behind, so recent and future days come from the forecast API;
    where both exist, the observed value wins.
    """
    today = utc_today()
    frames = []
    archive_end = today - timedelta(days=6)
    if start <= archive_end:
        obs = _open_meteo("https://archive-api.open-meteo.com/v1/archive", code,
                          {"start_date": str(start), "end_date": str(archive_end)})
        frames.append(obs.assign(kind="observed"))
    fc = _open_meteo("https://api.open-meteo.com/v1/forecast", code, {"past_days": 14, "forecast_days": 10})
    frames.append(fc.assign(kind=["forecast" if d.date() > today else "observed" for d in fc["date"]]))
    out = pd.concat(frames, ignore_index=True).drop_duplicates(["market", "date"], keep="first")
    return out[["date", "market", "wind", "windcf", "sun", "temp", "kind"]].sort_values("date").reset_index(drop=True)


def fetch_weather_dayahead(code: str, start: date, end: date) -> pd.DataFrame:
    """Weather forecast for each day as published the day before (Open-Meteo previous runs)."""
    d1 = _open_meteo("https://previous-runs-api.open-meteo.com/v1/forecast", code,
                     {"start_date": str(start), "end_date": str(end)}, suffix="_previous_day1")
    return d1[["date", "market", "wind", "windcf", "sun", "temp"]].sort_values("date").reset_index(drop=True)


def _pvgis(lat: float, lon: float, tracker: bool) -> pd.DataFrame:
    """Hourly PV output (W per kWp) for 2018-2020 from the EU JRC PVGIS API."""
    params = {
        "lat": lat, "lon": lon, "peakpower": 1, "loss": 14, "pvcalculation": 1,
        "startyear": 2018, "endyear": 2020, "outputformat": "json",
    }
    if tracker:
        params["trackingtype"] = 1
    else:
        params["optimalinclination"] = 1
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


LITRES_PER_GALLON = 3.78541


def diesel_spain() -> pd.DataFrame:
    """Average 'Gasóleo A' price over ~11,000 Spanish stations, live (Ministry for Energy)."""
    url = ("https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/"
           "PreciosCarburantes/EstacionesTerrestres/")
    from curl_cffi import requests as creq

    js = creq.get(url, headers={"Accept": "application/json"}, impersonate="chrome", timeout=120).json()
    vals = [float(x["Precio Gasoleo A"].replace(",", ".")) for x in js["ListaEESSPrecio"]
            if x.get("Precio Gasoleo A")]
    day = pd.to_datetime(js["Fecha"], dayfirst=True).normalize()
    return pd.DataFrame({"date": [day], "market": "ES", "price": [sum(vals) / len(vals)]})


def _get_content(url: str) -> bytes:
    """Download a file; if the site drops the connection (some government sites block servers
    in the cloud), retry once like a browser does with curl_cffi."""
    try:
        return _get(url, retries=2).content
    except RuntimeError:
        from curl_cffi import requests as creq

        r = creq.get(url, impersonate="chrome", timeout=120)
        r.raise_for_status()
        return r.content


def diesel_italy() -> pd.DataFrame:
    """Average self-service 'Gasolio' price over Italian stations, daily (MIMIT open data)."""
    raw = _get_content("https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv").decode("utf-8", "replace")
    first, body = raw.split("\n", 1)
    df = pd.read_csv(io.StringIO(body), sep="|")
    g = df[(df["descCarburante"] == "Gasolio") & (df["isSelf"] == 1)]["prezzo"]
    g = g[(g > 0.5) & (g < 5)]
    day = pd.to_datetime(first.replace("Estrazione del", "").strip())
    return pd.DataFrame({"date": [day], "market": "IT", "price": [g.mean()]})


def diesel_us() -> pd.DataFrame:
    """US average retail No.2 diesel, weekly (EIA), converted from USD/gallon to USD/litre."""
    raw = _get("https://www.eia.gov/dnav/pet/hist_xls/EMD_EPD2D_PTE_NUS_DPGw.xls").content
    df = pd.read_excel(io.BytesIO(raw), sheet_name="Data 1", skiprows=2)
    df.columns = ["date", "price"]
    df = df.dropna().tail(110)
    return pd.DataFrame({"date": pd.to_datetime(df["date"]), "market": "US",
                         "price": df["price"].astype(float) / LITRES_PER_GALLON})


def diesel_brazil() -> pd.DataFrame:
    """Average 'Diesel S10' price from the ANP weekly survey (last 4 weeks), BRL/litre."""
    url = ("https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/"
           "shpc/qus/ultimas-4-semanas-diesel-gnv.csv")
    df = pd.read_csv(io.BytesIO(_get_content(url)), sep=";", encoding="utf-8-sig", decimal=",")
    df = df[df["Produto"] == "DIESEL S10"]
    df["date"] = pd.to_datetime(df["Data da Coleta"], dayfirst=True)
    week = df["date"].dt.to_period("W-SAT").dt.end_time.dt.normalize()
    out = df.groupby(week)["Valor de Venda"].mean().reset_index()
    out.columns = ["date", "price"]
    out["market"] = "BR"
    return out


def diesel_mexico() -> pd.DataFrame:
    """Average diesel price over ~10,000 Mexican stations reported to the CRE, MXN/litre."""
    import xml.etree.ElementTree as ET

    raw = _get("https://publicacionexterna.azurewebsites.net/publicaciones/prices").content
    root = ET.fromstring(raw)
    vals = [float(p.text) for p in root.iter("gas_price") if p.get("type") == "diesel" and p.text]
    vals = [v for v in vals if 10 < v < 60]
    day = pd.Timestamp(utc_today())
    return pd.DataFrame({"date": [day], "market": "MX", "price": [sum(vals) / len(vals)]})


DIESEL_FETCHERS = {"ES": diesel_spain, "IT": diesel_italy, "US": diesel_us,
                   "BR": diesel_brazil, "MX": diesel_mexico}


COMTRADE_CODES = {"ES": 724, "IT": 380, "US": 842, "BR": 76, "MX": 484}
HS_CODES = {
    "7308": "Steel structures (tracker tubes, piles, frames)",
    "7610": "Aluminium structures (rails, frames)",
    "854143": "Solar PV modules",
}


def fetch_china_trade(years=(2022, 2023, 2024)) -> pd.DataFrame:
    """Imports from China and from the world, by market and product (UN Comtrade, USD)."""
    url = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
    rev = {v: k for k, v in COMTRADE_CODES.items()}
    rows = []
    for year in years:
        params = {"reporterCode": ",".join(map(str, COMTRADE_CODES.values())), "period": year,
                  "partnerCode": "156,0", "cmdCode": ",".join(HS_CODES), "flowCode": "M"}
        js = _get(url, params, pause=5).json()
        for r in js.get("data", []):
            rows.append({"market": rev[r["reporterCode"]], "year": r["refYear"], "hs": str(r["cmdCode"]),
                         "partner": "China" if r["partnerCode"] == 156 else "World",
                         "value_usd": r["primaryValue"], "kg": r.get("netWgt")})
        time.sleep(2)
    return pd.DataFrame(rows)


def utc_today() -> date:
    return datetime.now(timezone.utc).date()
