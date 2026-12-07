# ☀️ Tracker Market Intelligence

**Live power prices for the solar tracker investment case** 🔆📈

🌐 **App:** https://tracker-market-intelligence.onrender.com
🔌 **API:** https://tracker-market-intelligence.onrender.com/api

🎓 Final project · Data Visualization · ICAI Comillas · Alejandra Botín Lehm

---

## 🎯 The problem

A solar tracker costs more than a fixed structure. Investors want to know if it pays back, and where.
The answer depends on the price of every hour: at midday solar pushes prices to zero, in the evening
they jump. Industry reports come once a year. This app shows it with **live data**.

---

## ✅ Objectives

- 📈 Show why trackers create value in 🇪🇸 🇮🇹 🇺🇸 🇧🇷 🇲🇽
- 💶 Value per market: capture price, extra revenue, NPV, payback
- 🔮 Forecast next week's price and group days by their price shape
- 🎬 Explain a very technical sector to non-specialists
- ☁️ Update itself, serve a REST API and live at a public URL

---

## 🗓️ Work plan

| | When | What |
|---|---|---|
| 📝 | Oct 2026 | Proposal and repository |
| 🧪 | Oct 2026 | First prototype, built locally |
| 🔁 | Nov 2026 | Investor version: live prices, tracker value, tests (local iterations) |
| 🎓 | 28 Nov 2026 | Course-method tabs, machine learning, deploy on Render |
| 🎤 | 30 Nov 2026 | Presentation |
| 🔧 | Dec 2026 | Better forecasts: holidays, gas, hydro and grid forecasts |

---

## 🖥️ Tabs

| Tab | What you see |
|---|---|
| ★ **Investment case** | The thesis, animations, tracker designs, supply chain, batteries *(from a work project)* |
| ⚡ **Power prices** | Daily and hourly prices, distributions, heatmap |
| 💰 **Tracker value** | Capture price, extra revenue, NPV, payback |
| 🔮 **Price forecast** | Linear regression, ElasticNet, random forest vs "tomorrow = today" |
| 🧩 **Types of day** | K-Means on the daily price shape |
| 🔌 **Data & API** | Sources, methods and REST API |

---

## 🧰 Built with

`pandas` · `Plotly` · `Dash` · `scikit-learn` · `Flask-RESTful` · `Render` · `GitHub Actions`

📡 Data: REE · Energy-Charts · CAISO · ONS · CENACE · ECB · Open-Meteo · PVGIS · Yahoo Finance · diesel from 5 ministries

---

## 🚀 Run it

```bash
pip install -r requirements.txt
python app.py
```

👉 http://127.0.0.1:8050 · 🧪 `pytest -q` · 🔄 `python update_data.py`

---

⚠️ Academic project with public data, not investment advice. AI tools were used to help implement it.
