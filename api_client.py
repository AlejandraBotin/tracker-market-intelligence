"""Example client for the REST API (like the course's test.py).

    python api_client.py                                   # local app on port 8050
    python api_client.py https://<your-app>.onrender.com   # deployed app
"""
import sys

import requests

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8050").rstrip("/")

print(requests.get(f"{BASE}/api/markets", timeout=60).json()[0])

prices = requests.get(f"{BASE}/api/prices/ES", params={"days": 1, "unit": "EUR"}, timeout=60).json()
print(f"Spain, last {prices['hours']} hours:", [p["price"] for p in prices["data"]][:6], "...", prices["unit"])

econ = requests.get(f"{BASE}/api/economics", params={"design": "2P", "capex": 4.5}, timeout=60).json()
for row in econ["data"]:
    print(f"{row['market']}: NPV {row['npv']:,.0f} USD/MWp, payback {row['payback']} yrs")

fc = requests.get(f"{BASE}/api/forecast/IT", timeout=60).json()
print("Italy 7-day forecast:", [(f["local_date"], f["value"]) for f in fc["forecast"]])

print(requests.get(f"{BASE}/api/battery/ES", params={"duration": 4}, timeout=60).json()["battery_per_mw"])
