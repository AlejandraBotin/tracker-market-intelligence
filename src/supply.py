"""Door to door: what it costs and how long it takes to bring a tracker from a Chinese factory
to a working solar plant in each market.

Live inputs: diesel price in each country, aluminium price, exchange rates.
Assumptions (editable in the app): Chinese steel price, ocean freight level, tariffs.
All costs are in USD per MWp of tracker.
"""
from __future__ import annotations

import math

import pandas as pd

from .config import ALU_T_PER_MWP, BASE_DESIGN, LOGISTICS, MARKETS, STEEL_T_PER_MWP, SUPPLY, TRACKER_TYPES

STEPS = ["Factory in China", "Truck to Shanghai", "Ocean freight", "Port & customs",
         "Import tariff", "Truck to site", "Site preparation", "Installation", "Commissioning"]


def diesel_usd(diesel: pd.DataFrame, fx: pd.DataFrame) -> pd.DataFrame:
    """Latest diesel price per market in local currency and USD per litre."""
    if diesel.empty:
        return pd.DataFrame(columns=["market", "date", "price", "usd"])
    last = diesel.sort_values("date").groupby("market").tail(1).copy()
    rates = fx.sort_values("date").iloc[-1] if not fx.empty else None
    def to_usd(row):
        ccy = MARKETS[row["market"]]["currency"]
        if ccy == "USD" or rates is None:
            return row["price"]
        return row["price"] / rates[ccy] * rates["USD"]
    last["usd"] = last.apply(to_usd, axis=1)
    return last.reset_index(drop=True)


def ocean_rate(nm: float, freight_index: float = 100) -> float:
    """USD per 40ft container: a base plus a distance term, scaled by the freight index (%)."""
    return (1200 + 0.2 * nm) * freight_index / 100


def door_to_door(code: str, diesel_usd_l: float, alu_usd_t: float, steel_usd_t: float | None = None,
                 tariff_pct: float | None = None, freight_index: float = 100,
                 design: str = BASE_DESIGN) -> pd.DataFrame:
    """Cost (USD/MWp) and duration (days) of every step for one market and tracker design."""
    from .designs import install_delta  # local import: designs imports model, not supply

    s, L, t = SUPPLY[code], LOGISTICS, TRACKER_TYPES[design]
    steel = steel_usd_t if steel_usd_t is not None else L["china_steel_usd_t"]
    tariff = s["tariff"] if tariff_pct is None else tariff_pct
    steel_t = STEEL_T_PER_MWP * t["steel"] / TRACKER_TYPES[BASE_DESIGN]["steel"]
    tonnes = steel_t + ALU_T_PER_MWP
    containers = tonnes / L["t_per_container"]
    # motors and controllers scale with the number of drives per MW
    electronics = L["electronics_usd_mwp"] * (0.3 + 0.7 * t["drives"] / TRACKER_TYPES[BASE_DESIGN]["drives"])

    material = steel_t * steel * L["processing_factor"] + ALU_T_PER_MWP * alu_usd_t * 1.5 + electronics
    china_truck = containers * 250
    ocean = containers * ocean_rate(s["nm"], freight_index)
    port = containers * L["port_usd_container"]
    duty = tariff / 100 * (material + china_truck + ocean)          # duty on the CIF value
    km = s["km"] * 2                                                # trucks come back empty
    fuel = containers * km * L["litres_per_km"] * diesel_usd_l
    truck = fuel + containers * km * s["truck_other_usd_km"]

    rows = [
        ("Factory in China", material, L["factory_days"], "Steel coils are cut, formed and galvanised; "
         "drives and controllers assembled"),
        ("Truck to Shanghai", china_truck, L["china_truck_days"], "Loaded into 40ft containers"),
        ("Ocean freight", ocean, s["sea_days"], f"Shanghai → {s['port']}, {s['nm']:,} nautical miles"),
        ("Port & customs", port, s["customs_days"], f"Unloading and customs clearance in {s['port']}"),
        ("Import tariff", duty, 0, s["tariff_note"]),
        ("Truck to site", truck, math.ceil(s["km"] / 450) + 1,
         f"{s['km']} km to the site; diesel {diesel_usd_l:.2f} USD/L"),
        ("Site preparation", s["prep_usd_mwp"], 20, f"{s['vegetation']}. {s['soil']}"),
        ("Installation", s["labour_usd_mwp"] + install_delta(code, design), L["install_days"],
         f"{t['piles']} posts per MWp driven, then tubes, {t['drives']:g} drives per MWp and panels"),
        ("Commissioning", 2500, L["commission_days"], "Controllers calibrated, grid connection tested"),
    ]
    df = pd.DataFrame(rows, columns=["step", "cost", "days", "detail"])
    df["start"] = df["days"].cumsum() - df["days"]
    df["market"] = code
    df["fuel"] = [fuel if r == "Truck to site" else 0 for r in df["step"]]
    df["containers"] = containers
    return df


def all_markets(diesel_tbl: pd.DataFrame, alu_usd_t: float, steel_usd_t: float | None = None,
                tariffs: dict | None = None, freight_index: float = 100,
                design: str = BASE_DESIGN) -> pd.DataFrame:
    """Door-to-door table for every market (uses the latest diesel price of each)."""
    out = []
    d = diesel_tbl.set_index("market")["usd"] if not diesel_tbl.empty else pd.Series(dtype=float)
    for code in MARKETS:
        out.append(door_to_door(code, float(d.get(code, 1.5)), alu_usd_t, steel_usd_t,
                                (tariffs or {}).get(code), freight_index, design))
    return pd.concat(out, ignore_index=True)
