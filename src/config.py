"""Static configuration: markets, data sources, brand colours and model defaults.

Everything that describes *what* we look at lives here, so the ETL, the model and
the charts never hard-code a country, a colour or a URL.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

PRICES_FILE = DATA_DIR / "prices_hourly.csv.gz"
FX_FILE = DATA_DIR / "fx_daily.csv"
DRIVERS_FILE = DATA_DIR / "drivers_daily.csv"
PROFILES_FILE = DATA_DIR / "solar_profiles.csv"
LOG_FILE = DATA_DIR / "update_log.csv"
DIESEL_FILE = DATA_DIR / "diesel.csv"
TRADE_FILE = DATA_DIR / "china_trade.csv"

HISTORY_DAYS = 400        # first download: a bit more than one year of hourly prices
REFRESH_DAYS = 14         # each update re-downloads the last two weeks (revisions) and replaces them

# --------------------------------------------------------------------------- markets
# One entry per market. `site` is a representative utility-scale location used for the
# solar profile (PVGIS); `zone` is the price node / zone actually downloaded.
MARKETS: dict[str, dict] = {
    "ES": {
        "name": "Spain",
        "flag": "🇪🇸",
        "currency": "EUR",
        "tz": "Europe/Madrid",
        "zone": "Iberian day-ahead (OMIE, Spain)",
        "source": "Red Eléctrica (REData API)",
        "site": {"label": "Andalusia", "lat": 37.6, "lon": -5.5},
        "lat": 40.2, "lon": -3.7,
    },
    "IT": {
        "name": "Italy",
        "flag": "🇮🇹",
        "currency": "EUR",
        "tz": "Europe/Rome",
        "zone": "Day-ahead, North zone",
        "source": "Energy-Charts / SMARD (CC BY 4.0)",
        "site": {"label": "Lazio", "lat": 42.4, "lon": 12.1},
        "lat": 42.8, "lon": 12.5,
    },
    "US": {
        "name": "United States",
        "flag": "🇺🇸",
        "currency": "USD",
        "tz": "America/Los_Angeles",
        "zone": "CAISO SP15 hub, day-ahead LMP (California)",
        "source": "CAISO OASIS",
        "site": {"label": "Kern County, CA", "lat": 35.0, "lon": -118.2},
        "lat": 36.5, "lon": -119.5,
    },
    "BR": {
        "name": "Brazil",
        "flag": "🇧🇷",
        "currency": "BRL",
        "tz": "America/Fortaleza",
        "zone": "Marginal cost of operation (CMO), Northeast",
        "source": "ONS open data",
        "site": {"label": "Bahia / Piauí", "lat": -9.4, "lon": -40.5},
        "lat": -9.4, "lon": -40.5,
    },
    "MX": {
        "name": "Mexico",
        "flag": "🇲🇽",
        "currency": "MXN",
        "tz": "America/Mexico_City",
        "zone": "Day-ahead zonal price, Aguascalientes (Bajío)",
        "source": "CENACE web service",
        "site": {"label": "Aguascalientes", "lat": 21.9, "lon": -102.3},
        "lat": 21.9, "lon": -102.3,
    },
}
MARKET_CODES = list(MARKETS)

# --------------------------------------------------------------------------- drivers
# Daily market drivers from Yahoo Finance: input costs and listed tracker peers.
DRIVER_TICKERS = {
    "HRC=F": "US hot-rolled steel (USD/st)",
    "ALI=F": "Aluminium (USD/t)",
    "NXT": "Listed peer: Nextracker",
    "ARRY": "Listed peer: Array Technologies",
    "TAN": "Solar equities ETF (TAN)",
}

# --------------------------------------------------------------------------- brand
NAVY = "#0F377D"
ORANGE = "#FF8200"
INK = "#1B2433"
MUTED = "#5B6577"
GRID = "#E6E9EF"
BG = "#F4F6FA"

MARKET_COLORS = {
    "ES": ORANGE,
    "IT": NAVY,
    "US": "#56B4E9",
    "BR": "#009E73",
    "MX": "#CC79A7",
}
FIXED_COLOR = "#8C96A8"     # fixed-tilt is always the grey "benchmark"
TRACKER_COLOR = ORANGE      # the tracker is always the brand orange

# --------------------------------------------------------------------------- model defaults
DEFAULTS = {
    "capex_premium": 0.04,   # USD/Wp extra cost of a single-axis tracker vs fixed-tilt
    "opex_premium": 1.5,     # kUSD per MWp and year (extra O&M for moving parts)
    "wacc": 7.0,             # % real, after tax
    "life": 30,              # years
    "price_shift": 0,        # % change applied to the LTM price curve (scenario)
    "gain_realised": 85,     # % of the simulated tracker energy gain achieved in a real plant
}
