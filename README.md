# ☀️ Tracker Market Intelligence

**Live power prices that show investors why solar trackers are worth their extra cost** 🔆📈

🌐 **App:** https://tracker-market-intelligence.onrender.com
🔌 **API:** https://tracker-market-intelligence.onrender.com/api

🎓 Final project · Data Visualization · ICAI Comillas
👩‍💻 Alejandra Botín Lehm

---

## 🎯 The problem

A **solar tracker** is a steel structure with a small motor that turns the panels to follow the sun.
It costs more than a fixed structure, so every investor asks the same thing: *does it pay back, and where?*

The answer depends on the **price of every hour**:

- ☀️ At midday there is so much solar power that prices fall to zero (in Spain, 1 in 3 sunny hours).
- 🌇 In the evening prices jump.
- 🔄 A tracker produces more in the morning and evening, so it sells its energy at better prices.

Industry reports come once a year and miss this. Prices change every day.

## 💡 The solution

A dashboard that downloads power prices from **5 markets** 🇪🇸 🇮🇹 🇺🇸 🇧🇷 🇲🇽 every 3 hours and shows, with live data:

- 💶 how much more a tracker earns than a fixed plant, and how fast it pays back
- 🔮 a forecast of next week's prices
- 🧩 which "types of day" each market has
- 🎬 how a tracker works, for people outside the sector

---

## ✅ Objectives

- 📈 Prove with public, live data why trackers create value in each market
- 💶 Measure that value: capture price, extra revenue, NPV and payback
- 🧠 Apply the course's machine learning to a real business case
- 🎬 Explain a very technical sector to non-specialists
- ☁️ Keep everything up to date on its own, with a REST API and a public URL

## 🗓️ Work plan

| | Phase | What |
|---|---|---|
| 📝 | Proposal | Idea, proposal and repository |
| 🧪 | Prototype | First version of the dashboard, built locally |
| 🔁 | Iterations | Live prices, tracker value, animations and tests, improved over several versions |
| 🎓 | Course methods | Tabs built with the course methods and machine learning |
| ☁️ | Deployment | Public app on Render, REST API and daily automatic updates |
| 🔧 | Improvements | Better forecasts and a faster, lighter app |

---

## 🖥️ The app, tab by tab

The selectors at the top (currency, period, tracker design, market) change with the tab: each tab only shows the ones that affect it.

### ★ Investment case
The showcase. It comes from a work project and is there to make a complex sector easy to follow.

- 📌 The investment case in one line and a card per market (latest price, extra revenue, payback)
- 🎬 Animation of a fixed plant vs a tracker over a day, with real prices, and an **X-ray** of every part
- 🔧 The 4 tracker designs (1P single-row, 1P dual-row, multi-row, 2P) and which one fits each market
- 🚢 The journey of a tracker from a factory in China to the first kWh: freight, tariffs, live diesel
- 🔋 Batteries: how much midday energy they save and how fast they pay back
- 🎓 *Course models at work*: the forecast and the types of day applied to the case

### ⚡ Power prices
- 📈 Daily prices of the 5 markets
- 📦 How spread out hourly prices are (box plot)
- 🌗 Midday vs evening prices (two histograms)
- ☀️ Price by hour next to solar output by hour
- 🗓️ Heatmap by month and hour, and the share of solar hours at zero price

`Checklist + Show button + State` · `go.Box` · `go.Histogram` · `make_subplots` · `go.Heatmap` · `go.Pie` · `describe()`

### 💰 Tracker value
- 💵 Average price that a fixed plant and a tracker capture
- ➕ Where the extra revenue comes from (more energy, better hours)
- 📊 NPV and payback per market, with the assumptions in dropdowns and a **Calculate** button

`Dropdown + Calculate button + State` · grouped, stacked and horizontal `go.Bar`

### 🔮 Price forecast
Predicts each day's average price and compares 3 models with the simple rule "tomorrow = today".

- 🧮 **Inputs:** past prices, yesterday's price shape, calendar and holidays, the weather of the day
  (wind, sun, temperature) and what moves each market: gas, Brazil's reservoirs, California's load and renewables forecasts
- ✂️ **Split:** `train_test_split(shuffle=False)`, the last 75 days are the test set
- 🎯 **Validation:** the last 20% of training days choose the inputs and hyper-parameters
- 🌦️ **Honest test:** it uses the weather forecast published the day before, not the real weather
- 📏 **Metrics:** RMSE, MAE, MAPE and R² on train and test

`LinearRegression` · `ElasticNet` + `StandardScaler` in a `Pipeline` · `RandomForestRegressor`

### 🧩 Types of day
Each day becomes 24 numbers (price at each hour minus the day's average) and **K-Means** groups days with the same shape.

- 📉 Elbow method and silhouette score to choose k
- 🌞 The typical shape of each type ("very deep solar dip", "mild dip"...)
- 🌍 How often each market has each type: in Spain, about half the days have a very deep midday dip

`KMeans` · `inertia_` · `silhouette_score` · `value_counts(normalize=True)`

### 🔌 Data & API
- 📡 Status of every data source and when it last updated
- 📚 Which course method is used in each tab
- 🔗 Links to the REST API

---

## 📊 Forecast results

Test set: the last 75 days. Best of the three models in each market.

| Market | Best model | R² | RMSE ($/MWh) | "Tomorrow = today" RMSE |
|---|---|---|---|---|
| 🇪🇸 Spain | Linear regression | **0.71** | 29.6 | 51.5 |
| 🇮🇹 Italy | Linear regression | **0.74** | 17.9 | 25.8 |
| 🇺🇸 United States | Random forest | **0.75** | 5.1 | 8.2 |
| 🇧🇷 Brazil | Random forest | 0.28 | 10.1 | 12.1 |
| 🇲🇽 Mexico | ElasticNet | 0.38 | 20.7 | 25.1 |

💬 Brazil and Mexico stay lower: a handful of price spikes (outages, grid congestion) explain most of their error,
and no public daily data can see them coming.

---

## 📡 Data

| What | Source | How often |
|---|---|---|
| ⚡ Power prices | REE (Spain) · Energy-Charts (Italy) · CAISO (US) · ONS (Brazil) · CENACE (Mexico) | every 3 h |
| 💱 Exchange rates | European Central Bank | daily |
| 🌦️ Weather | Open-Meteo: observed, forecast and day-before forecast | every 3 h |
| 🔥 Gas | TTF and Henry Hub futures (Yahoo Finance) | daily |
| 💧 Brazil's reservoirs | ONS | daily |
| 🔌 California's load and renewables forecast | CAISO | daily |
| ⛽ Diesel | Ministries of Spain, Italy, US (EIA), Brazil (ANP) and Mexico (CRE) | daily / weekly |
| ☀️ Solar output fixed vs tracker | EU PVGIS | once |
| 🇨🇳 Imports from China | UN Comtrade | yearly |

All public, no API keys. If one source fails, the others keep updating.

---

## ⚙️ How it runs

```
public sources ──► update_data.py ──► data/ (CSV + trained models)
                     ▲                         │
     GitHub Actions (daily)                    ▼
     Render (every 3 h)              Dash app + REST API on Render
```

- 🔄 **GitHub Actions** runs the tests on every push, and every day downloads the data, trains the models and saves them
- ☁️ **Render** serves the app with gunicorn and redeploys on every push
- ⚡ The models are trained ahead of time, so every tab opens in under a second

---

## 🔌 REST API

| Route | Returns |
|---|---|
| `/api` | list of endpoints |
| `/api/markets` | markets, zones and sources |
| `/api/prices/ES?days=2&unit=EUR` | hourly prices |
| `/api/prices/BR/daily?days=30` | daily prices |
| `/api/forecast/IT?model=linear` | 7-day forecast and test metrics |
| `/api/economics?design=2P&capex=4` | tracker value per market |
| `/api/battery/ES?duration=4` | battery and curtailment |
| `/api/status` | last update of every source |

Built with `Flask-RESTful` on the same server as the app. `python api_client.py` shows an example.

---

## 🚀 Run it

```bash
pip install -r requirements.txt
python app.py
```

👉 http://127.0.0.1:8050

| | |
|---|---|
| 🔄 Update the data and retrain | `python update_data.py` |
| 🧪 Tests | `pytest -q` |

## 🗂️ Structure

```
app.py               app and the Investment case tab
src/course_tabs.py   the course tabs
src/course_charts.py their charts
src/ml.py            forecast and K-Means
src/etl.py           downloads
src/store.py         storage and updates
src/api.py           REST API
assets/              styles and animations
data/                data and trained models
tests/               pytest
```

---

⚠️ Academic project with public data, not investment advice.
