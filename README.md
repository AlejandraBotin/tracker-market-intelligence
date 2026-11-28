<div align="center">

# ☀️ Tracker Market Intelligence

### Live power-market evidence for the solar tracker investment case 🔆📈

![Status](https://img.shields.io/badge/status-live-brightgreen)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Dash](https://img.shields.io/badge/Dash%20%2B%20Plotly-dashboard-orange)
![Data](https://img.shields.io/badge/data-refreshed%20every%203h-brightgreen)
![Tests](https://img.shields.io/badge/tests-pytest-informational)

🎓 *Desarrollo de Aplicaciones para la Visualización de Datos* · Universidad Pontificia Comillas (ICAI)

**🌐 Live app: https://tracker-market-intelligence.onrender.com** · API: https://tracker-market-intelligence.onrender.com/api

</div>

---

## 🎯 The problem

A solar tracker manufacturer preparing a **strategic plan and equity story** has to convince
investors (or a buyer) of one thing: *trackers create value for the plants that buy them, in
the markets where the company sells.*

Today that argument is built from static reports (Wood Mackenzie, BNEF) that are expensive,
published once or twice a year and say nothing about **this week's power prices**. But the
value of a tracker depends precisely on those prices:

- ☀️ As solar grows, **midday power prices collapse** (the "duck curve"). In some markets prices
  are at or below zero for a large share of sunny hours.
- 🔄 A single-axis tracker follows the sun, so it produces **more energy** (+15-25%) and, crucially,
  produces it in the **morning and evening shoulders**, when power is worth more.
- 💶 So the tracker premium is not a fixed number: it moves with every day of market prices.

**Tracker Market Intelligence** turns that into a live, investor-friendly dashboard: it downloads
wholesale power prices every few hours for the company's five target markets and recalculates
how much more a tracker earns than a fixed-tilt plant, its payback and the value it creates.

> 🔒 The company behind the equity story is not named. All data is public.

## ✅ Objectives

- 📈 Show investors, with **live public data**, why single-axis trackers create value in the
  company's five target markets (Spain, Italy, United States, Brazil, Mexico).
- 💶 Measure that value per market (capture price, extra revenue per MWp, payback, IRR, NPV) and let
  the user **change the assumptions** and see the effect straight away.
- 🎬 Explain the product to **non-specialists**: how a tracker works, what it is made of, the four
  ways to build one, and its journey from a factory in China to the first kWh.
- 🔋 Size adjacent opportunities and risks: **batteries and curtailment**, the **supply chain**
  (imports from China, tariffs, diesel and freight).
- 🔮 Add a **forecast** and benchmark it against a naive model, so its value is explicit.
- ⚙️ Keep the data **up to date automatically**, serve it through a **REST API**, and deploy the app
  at a **public URL** with structured, tested code.

## 🗓️ Work plan and iterations

The project was developed **locally over several iterations**, testing each version before moving
on. The repository was updated with the consolidated, tested version once the investor version
was stable, and from then on it is deployed automatically on every push.

| Phase | When | What was done |
|---|---|---|
| 📝 Proposal | Oct 2026 | Proposal PDF and repository with the initial README (market sizing idea) |
| 🧪 Iteration 1 · first prototype (local) | Oct 2026 | Dash prototype: PV additions by segment, attach rates, retrofit, regional prices, daily ECB / steel / REE data and panel forecasts on illustrative data |
| 🔁 Iteration 2 · investor focus (local) | Nov 2026 | Refocus on the equity story: live power prices in five markets, tracker value model (capture price, payback, NPV), brand design, tests |
| 🔁 Iteration 3 · explain and extend (local) | Nov 2026 | Animated explainers, batteries and curtailment, supply chain (China, tariffs, live diesel), four tracker designs, REST API, Madrid time |
| 🚀 Release | 28 Nov 2026 | Code pushed to GitHub in blocks, CI tests on every push, deployed on Render |
| 🎤 Presentation | 30 Nov 2026 | Live demo of the deployed app |
| ⏭️ Next steps | — | Market size by segment (utility-scale additions × attach rate + retrofit) from the original proposal, upload of the team's Excel/CSV, PostgreSQL storage, more markets (e.g. Chile, which needs an API key) |

## 🌍 Markets

| Market | Price used | Source (no API key) |
|---|---|---|
| 🇪🇸 Spain | Day-ahead spot (OMIE) | Red Eléctrica REData API |
| 🇮🇹 Italy | Day-ahead, North zone | Energy-Charts / SMARD (CC BY 4.0) |
| 🇺🇸 United States | CAISO SP15 day-ahead LMP (California) | CAISO OASIS |
| 🇧🇷 Brazil | Marginal cost of operation (CMO), Northeast | ONS open data |
| 🇲🇽 Mexico | Day-ahead zonal price, Aguascalientes | CENACE web service |

Plus: 💱 ECB exchange rates, 🔩 steel & aluminium futures and listed tracker peers (Yahoo Finance),
☀️ hourly solar output for fixed-tilt vs tracker plants from the EU JRC **PVGIS** model, and:

| Supply chain data | Source (no API key) |
|---|---|
| ⛽ Diesel at the pump | 🇪🇸 Ministry for Energy (live, ~11,000 stations) · 🇮🇹 MIMIT (daily) · 🇺🇸 EIA (weekly) · 🇧🇷 ANP (weekly) · 🇲🇽 CRE (daily, ~10,000 stations) |
| 🇨🇳 Imports from China | UN Comtrade: steel structures (HS 7308), aluminium structures (HS 7610), PV modules (HS 854143) |
| 🛃 Tariffs on Chinese steel | Indicative rates, Nov-2026: US Section 232 + 301, EU steel regulation 2026/1384, Mexico non-FTA decree, Brazil Gecex quotas (editable scenario in the app) |

## 🖥️ What the app shows

| Tab | Question it answers |
|---|---|
| **Investment case** | The thesis in one line, a KPI card per market (latest price, trend, tracker uplift, payback) and where the extra revenue comes from |
| **How it works** 🎬 | For non-specialists: an animated fixed-tilt vs tracker day with real prices, an X-ray of every part and its material (steel / aluminium / electronics), and an animated door-to-door journey from a factory in China to the first kWh in each country (port, tariff, live diesel, landscape and vegetation) |
| **Live power prices** | Daily prices with a 7-day forecast, *when the sun shines vs when power is worth more* (price by hour vs solar output), an hourly heatmap and price statistics |
| **Tracker value** | Capture price of fixed-tilt vs tracker, value created per Wp vs the tracker's cost premium, revenue bridge and a full economics table, all driven by assumption sliders (capex premium, O&M, WACC, life, price scenario) with CSV export |
| **Batteries** 🔋 | Curtailment (solar energy produced at zero or negative prices, fixed vs tracker), what a battery earns buying cheap and selling dear, energy saved, payback, plus an animated day of a solar plant with a battery |
| **Supply chain & China** 🚢 | Cost of a tracker made in China delivered and installed, by step (materials, freight, tariff, trucking, installation), timeline from order to first kWh, live diesel prices, share of imports from China, tariff scenarios, and market drivers (steel, aluminium, FX, listed peers) |
| **Data & method** | Live status of every source, methodology and market definitions |

Global controls: currency (USD / EUR / local), analysis window (30 days / 90 days / 12 months),
**tracker design** and focus market.

### 🔧 Tracker designs

| Design | What it is | Strength | Weakness |
|---|---|---|---|
| **1P single-row** | One panel in portrait per row, one motor per row | Follows uneven ground; a failure stops one row | Most motors per MW |
| **1P dual-row** | One motor turns two neighbouring rows | Half the motors | Both rows need similar ground |
| **Multi-row (linked)** | One central motor + driveshaft moves 10-30 rows | Fewest motors | Needs flat land; one failure stops a block |
| **2P** | Two panels in portrait on one tube | ~Half the posts per MW (rocky soils), no tube shadow on bifacial rear | More wind load, work at height, earthworks on slopes |

Each design changes the structure premium, posts and motors per MWp, steel, installation
(posts × ground hardness, work at height, earthworks above 3% slope) and a small energy factor;
linked designs are only allowed where the typical slope is below their limit. The app flags the
design with the highest NPV in each market (all figures indicative, in `src/config.py`).

## 📐 Methodology

1. **Prices**: hourly day-ahead prices (15/30-min products averaged to the hour), converted
   with daily ECB reference rates.
2. **Solar profiles**: PVGIS hourly output 2018-2020 at a representative utility-scale site
   per market, for a fixed-tilt plant (optimal tilt) and a single-axis tracker (horizontal N-S
   axis), averaged to a typical day per month.
3. **Capture price** = Σ price × output / Σ output.
4. **Extra revenue per MWp** = more energy (yield gain × fixed capture price)
   \+ better-priced hours (tracker yield × capture-price gain) − extra O&M.
   Only a share of the simulated energy gain is counted (default 85%) for backtracking and shading.
5. **Value per Wp** = present value of the extra revenue over the asset life at the chosen WACC,
   compared with the tracker's cost premium → NPV, payback and IRR.
6. **Forecast**: Ridge regression on lagged daily prices + weekday, benchmarked against a
   seasonal-naive forecast (same weekday last week) on the last 28 days.
7. **Curtailment & batteries**: solar output in hours with price ≤ 0 counts as curtailed. A battery
   makes one cycle per day (charge in the cheapest hours, sell in the priciest); the co-located case
   (25 MW / 100 MWh per 100 MWp) first absorbs zero-price solar.
8. **Door to door**: ~36 t of steel per MWp at the Chinese steel price × processing, ~1.8 forty-foot
   containers per MWp, ocean freight by distance, tariff on the CIF value, trucking with today's
   diesel price (round trip), and site preparation / installation by country.

## 🔌 REST API

The same data and models are served as JSON with **Flask-RESTful**, on the Flask server Dash
already runs, so the API is deployed at the same URL as the app (`src/api.py`).

| Method | Route | Returns |
|---|---|---|
| `GET` | `/api` | List of endpoints |
| `GET` | `/api/markets` | Markets, price zones, currencies, sources |
| `GET` | `/api/prices/<market>?days=2&unit=USD` | Hourly prices (`unit` = USD, EUR or local) |
| `GET` | `/api/prices/<market>/daily?days=30` | Daily average prices |
| `GET` | `/api/forecast/<market>` | 7-day forecast + backtest error vs benchmark |
| `GET` | `/api/economics?design=2P&capex=4&wacc=7&window=365` | Tracker value per market for a design |
| `GET` | `/api/battery/<market>?duration=4&capex=200` | Battery economics and curtailment |
| `GET` | `/api/status` | Last update of every data source |

Unknown markets return `404`, invalid parameters `400`.

```bash
curl "http://127.0.0.1:8050/api/economics?design=2P&capex=4.5"
python api_client.py                                   # example client (local)
python api_client.py https://tracker-market-intelligence.onrender.com   # against the deployed app
```

## ⚙️ Architecture

```
            ┌──────────── public APIs (no keys) ────────────┐
            │ REE · Energy-Charts · CAISO · ONS · CENACE     │
            │ ECB FX · Yahoo Finance · PVGIS                 │
            └───────────────────────┬────────────────────────┘
                                    │ src/etl.py  (one tidy hourly table)
                                    ▼
   GitHub Actions (daily) ──► src/store.py ──► data/*.csv  (versioned snapshot)
   APScheduler (every 3h) ──►   upsert last 14 days, log every run
                                    │
                                    ▼
                         src/model.py  capture prices, economics, forecast
                                    │
                                    ▼
                  src/graphics.py + app.py  (Dash + Plotly)  ──► Render
```

- If a source fails, the others still update; the error is logged and shown in the app.
- Each update re-downloads the last 14 days and replaces them, so revisions are picked up and
  re-runs are safe.
- The snapshot in `data/` means the deployed app always starts with 13 months of history.

## 🚀 Run locally

```bash
python3 -m venv ~/.venvs/visualizacion
source ~/.venvs/visualizacion/bin/activate
pip install -r requirements.txt
python app.py                 # http://127.0.0.1:8050
```

Update the data by hand:

```bash
python update_data.py            # incremental (last 14 days)
python update_data.py --full     # full 13-month history
python update_data.py --profiles # also refresh the PVGIS solar profiles
```

Tests: `pytest -q`

## ☁️ Deploy (Render)

The repo includes `Procfile`, `render.yaml` and `runtime.txt`. In Render: **New → Blueprint**
(or Web Service) → connect this repository → deploy. Gunicorn serves `app:server`.
Every push to `main` redeploys; the daily GitHub Action commits fresh data, which also redeploys.

## 🗂️ Project structure

```
app.py                  Dash layout and callbacks
api_client.py           example client for the REST API
update_data.py          daily update script (GitHub Actions / cron)
src/config.py           markets, sources, brand colours, model defaults
src/etl.py              downloaders for every source
src/store.py            storage, incremental updates, update log
src/model.py            capture prices, tracker economics, forecast
src/battery.py          battery arbitrage and curtailment
src/supply.py           door-to-door cost and timeline
src/designs.py          1P single-row / 1P dual-row / multi-row / 2P comparison
src/api.py              REST API (Flask-RESTful)
src/graphics.py         Plotly figures with the brand template
assets/style.css        styling
assets/anim/            animated scenes (tracker, four designs, door-to-door journey, battery), fed with live data
data/                   versioned data snapshot
tests/                  pytest (model + app smoke tests)
.github/workflows/      CI tests and daily data update
```

## ⚠️ Disclaimer

Academic project. Illustrative analysis based on public data; not investment advice.

---

<div align="center">

Made by **Alejandra Botín Lehm**

</div>
