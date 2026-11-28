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

# --------------------------------------------------------------------------- tracker anatomy
# Bill of materials of a typical 1-in-portrait single-axis tracker, per MWp (indicative,
# public industry ranges). `origin` says where it is usually made today.
COMPONENTS = [
    {"id": "module", "name": "Solar panel", "material": "Glass + aluminium frame", "kind": "aluminium",
     "t_per_mwp": 0.0, "origin": "China / SE Asia",
     "what": "Turns sunlight into electricity. Not part of the tracker, but its aluminium frame "
             "is what the tracker holds."},
    {"id": "clamps", "name": "Module clamps", "material": "Aluminium / stainless steel", "kind": "aluminium",
     "t_per_mwp": 0.3, "origin": "China",
     "what": "Small parts that fix each panel to the rails."},
    {"id": "purlins", "name": "Module rails (purlins)", "material": "Galvanised steel", "kind": "steel",
     "t_per_mwp": 4.0, "origin": "Local or China",
     "what": "Cross-beams between the torque tube and the panels."},
    {"id": "tube", "name": "Torque tube", "material": "Galvanised steel", "kind": "steel",
     "t_per_mwp": 14.0, "origin": "Local or China",
     "what": "The long steel 'spine' that rotates and carries the whole row of panels."},
    {"id": "bearing", "name": "Bearings", "material": "Steel housing + polymer bushing", "kind": "steel",
     "t_per_mwp": 1.0, "origin": "China",
     "what": "Let the torque tube turn smoothly on top of each post."},
    {"id": "piles", "name": "Posts (piles)", "material": "Galvanised steel", "kind": "steel",
     "t_per_mwp": 16.0, "origin": "Mostly local",
     "what": "Steel posts driven 1.5-3 m into the ground. The heaviest part of the tracker."},
    {"id": "drive", "name": "Slew drive + motor", "material": "Steel gear + electric motor", "kind": "steel",
     "t_per_mwp": 0.6, "origin": "China",
     "what": "The 'muscle': a small motor and gearbox that turns the row a few degrees at a time."},
    {"id": "damper", "name": "Dampers", "material": "Steel + hydraulic oil", "kind": "steel",
     "t_per_mwp": 0.2, "origin": "China / EU",
     "what": "Shock absorbers that protect the row from wind gusts."},
    {"id": "controller", "name": "Controller + sensors", "material": "Electronics", "kind": "electronics",
     "t_per_mwp": 0.05, "origin": "China",
     "what": "The 'brain': calculates where the sun is and moves the row; stows it flat in storms."},
]
STEEL_T_PER_MWP = sum(c["t_per_mwp"] for c in COMPONENTS if c["kind"] == "steel")
ALU_T_PER_MWP = sum(c["t_per_mwp"] for c in COMPONENTS if c["kind"] == "aluminium")

# --------------------------------------------------------------------------- door to door
# Route from Shanghai to each market and site conditions. Tariffs are indicative rates on
# Chinese steel structures as of November 2026 (see README for sources) and are editable in
# the app; ocean freight is an assumption (no free live container index).
SUPPLY = {
    "ES": {"port": "Valencia", "nm": 8600, "sea_days": 30, "km": 600, "customs_days": 5,
           "tariff": 0, "tariff_note": "EU: fabricated steel structures (HS 7308) 0% MFN; raw steel "
           "pays 50% above quota since Jul-2026",
           "truck_other_usd_km": 1.1, "labour_usd_mwp": 18000, "prep_usd_mwp": 4000,
           "terrain": "Rolling plains, dry summers", "vegetation": "Sparse: olive groves, holm oaks",
           "soil": "Hard, rocky in places: some pre-drilling", "scene": "olive"},
    "IT": {"port": "Genoa", "nm": 8500, "sea_days": 30, "km": 420, "customs_days": 5,
           "tariff": 0, "tariff_note": "EU: fabricated steel structures (HS 7308) 0% MFN; raw steel "
           "pays 50% above quota since Jul-2026",
           "truck_other_usd_km": 1.3, "labour_usd_mwp": 24000, "prep_usd_mwp": 6000,
           "terrain": "Hills and farmland, small plots", "vegetation": "Green: vineyards, cypress",
           "soil": "Clay, slopes need longer posts", "scene": "hills"},
    "US": {"port": "Long Beach", "nm": 5700, "sea_days": 16, "km": 200, "customs_days": 10,
           "tariff": 75, "tariff_note": "Section 232 (50%) + Section 301 (25%) on Chinese steel; "
           "pushes developers to US-made trackers",
           "truck_other_usd_km": 1.9, "labour_usd_mwp": 35000, "prep_usd_mwp": 3000,
           "terrain": "Flat Mojave desert", "vegetation": "Very sparse: scrub, Joshua trees",
           "soil": "Sandy: fast pile driving", "scene": "desert"},
    "BR": {"port": "Salvador", "nm": 11000, "sea_days": 38, "km": 520, "customs_days": 15,
           "tariff": 25, "tariff_note": "25% above quota + anti-dumping on Chinese coated steel",
           "truck_other_usd_km": 0.7, "labour_usd_mwp": 12000, "prep_usd_mwp": 9000,
           "terrain": "Semi-arid plateau (sertão)", "vegetation": "Dense: thorny caatinga scrub to clear",
           "soil": "Rocky crust under the scrub", "scene": "caatinga"},
    "MX": {"port": "Manzanillo", "nm": 6900, "sea_days": 22, "km": 560, "customs_days": 10,
           "tariff": 35, "tariff_note": "Up to 35% on steel from non-FTA countries (China) since Jan-2026",
           "truck_other_usd_km": 0.6, "labour_usd_mwp": 11000, "prep_usd_mwp": 4000,
           "terrain": "High plateau, 1,900 m", "vegetation": "Scrub, agave and cacti",
           "soil": "Volcanic, mixed hardness", "scene": "agave"},
}
LOGISTICS = {
    "china_steel_usd_t": 480,     # Chinese hot-rolled coil export price (assumption, editable)
    "processing_factor": 2.2,     # coil -> cut, formed, galvanised tracker parts
    "electronics_usd_mwp": 9000,  # drives, controllers, sensors
    "t_per_container": 20,        # heavy steel fills a 40ft container by weight
    "port_usd_container": 450,
    "litres_per_km": 0.33,        # heavy truck diesel consumption
    "factory_days": 25, "china_truck_days": 3, "install_days": 45, "commission_days": 15,
}

# --------------------------------------------------------------------------- batteries
BATTERY = {
    "duration": 4,        # hours of storage (MWh per MW)
    "capex": 200,         # USD per kWh, turnkey
    "rte": 88,            # round-trip efficiency, %
    "opex_pct": 2.0,      # % of capex per year
    "life": 15,           # years
    "ratio": 0.25,        # MW of battery per MWp of solar for the co-located case
}

# --------------------------------------------------------------------------- tracker designs
# The four ways single-axis trackers are built today. Figures per MWp with ~600 Wp modules;
# indicative public industry ranges, used to compare designs on the same basis. The baseline
# (capex premium slider, bill of materials above) is the 1P single-row tracker.
TRACKER_TYPES = {
    "1P-SR": {
        "name": "1P single-row", "short": "1P single-row", "high": 1, "rows_per_drive": 1,
        "drives": 18.5, "piles": 240, "steel": 35.8, "premium": 0.040, "gain": 1.000, "max_slope": 15,
        "install_extra": 0, "slope_cost": 0,
        "what": "One module in portrait per row, and every row has its own motor.",
        "pros": "Each row moves on its own: follows uneven ground, a failure stops only one row.",
        "cons": "The most motors and controllers per MW.",
    },
    "1P-DR": {
        "name": "1P dual-row", "short": "1P dual-row", "high": 1, "rows_per_drive": 2,
        "drives": 9.3, "piles": 240, "steel": 35.0, "premium": 0.037, "gain": 0.997, "max_slope": 10,
        "install_extra": 500, "slope_cost": 400,
        "what": "One module in portrait; one motor turns two neighbouring rows through a short linkage.",
        "pros": "Half the motors and controllers of single-row.",
        "cons": "Both linked rows need similar ground; a failure stops two rows.",
    },
    "MR": {
        "name": "Multi-row (linked)", "short": "Multi-row", "high": 1, "rows_per_drive": 20,
        "drives": 1.2, "piles": 250, "steel": 37.5, "premium": 0.035, "gain": 0.995, "max_slope": 6,
        "install_extra": 1500, "slope_cost": 1000,
        "what": "A central motor moves 10-30 rows at once through a driveshaft that crosses the rows.",
        "pros": "Fewest motors: lowest electronics cost and maintenance points.",
        "cons": "Needs flat, regular land; one failure stops a whole block; backtracking less flexible.",
    },
    "2P": {
        "name": "2P (two-in-portrait)", "short": "2P", "high": 2, "rows_per_drive": 1,
        "drives": 13.9, "piles": 125, "steel": 36.5, "premium": 0.044, "gain": 1.003, "max_slope": 15,
        "install_extra": 3000, "slope_cost": 600,
        "what": "Two modules in portrait, one above the other, on a single torque tube; one motor per row.",
        "pros": "About half the posts per MW: fewer piles to drive in rocky ground; no tube shadow on "
                "the back of bifacial panels.",
        "cons": "Taller and wider: more wind load (heavier tube, dampers, storm stow), panels mounted at "
                "height, more earthworks on slopes.",
    },
}
DESIGN_CODES = list(TRACKER_TYPES)
BASE_DESIGN = "1P-SR"

# Ground conditions per market that decide which design fits: typical north-south slope (%),
# how hard the ground is to pile (0.9 = sand, 1.5 = rocky crust needing pre-drilling) and the
# installed cost of one post (USD, labour + machinery). Indicative.
SITE = {
    "ES": {"slope": 8, "rock": 1.3, "pile_usd": 55},
    "IT": {"slope": 12, "rock": 1.1, "pile_usd": 70},
    "US": {"slope": 3, "rock": 0.9, "pile_usd": 55},
    "BR": {"slope": 5, "rock": 1.5, "pile_usd": 40},
    "MX": {"slope": 7, "rock": 1.25, "pile_usd": 40},
}
