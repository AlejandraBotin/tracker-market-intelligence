"""Tests for the course machine-learning models (regression forecast and K-Means day types)."""
import numpy as np
import pandas as pd

from src import ml


def _daily(n=200):
    """Weekly cycle + noise: easy to forecast from lags, hard for the 'same day last week' rule."""
    days = pd.date_range("2026-01-01", periods=n, freq="D")
    rng = np.random.default_rng(123)
    value = 60 + 15 * np.sin(np.arange(n) / 7 * 2 * np.pi) + np.arange(n) * 0.1 + rng.normal(0, 2, n)
    return pd.DataFrame({"market": "ES", "local_date": days, "value": value})


def test_forecast_split_is_chronological():
    res = ml.train_forecast(_daily(), "ES", "linear")
    t = res["test_frame"]
    assert res["n_test"] == len(t) and res["n_train"] > res["n_test"]
    assert t["local_date"].min() > _daily()["local_date"].iloc[res["n_train"] + 6]  # after the training days
    assert len(res["forecast"]) == 7
    assert res["forecast"]["local_date"].min() == _daily()["local_date"].max() + pd.Timedelta(days=1)
    assert set(res["test"]) == {"rmse", "mae", "mape", "r2"}


def test_all_course_models_train():
    cmp = ml.compare_models(_daily(), "ES")
    assert set(cmp["model"]) == set(ml.MODELS.values()) | {"Naive: tomorrow = today"}
    assert (cmp["rmse"] >= 0).all()


def test_weather_is_used_when_it_helps():
    """A price driven by the wind: the validation step should pick the weather inputs."""
    d = _daily(300)
    rng = np.random.default_rng(7)
    wind = rng.uniform(0, 40, len(d))
    d["value"] = d["value"] - 2.0 * wind
    weather = pd.DataFrame({"date": d["local_date"], "market": "ES", "wind": wind,
                            "windcf": (wind / 43).clip(max=1) ** 3,
                            "sun": 150.0 + rng.normal(0, 5, len(d)), "temp": 15.0 + rng.normal(0, 1, len(d))})
    with_w = ml.train_forecast(d, "ES", "linear", weather)
    without = ml.train_forecast(d, "ES", "linear")
    assert with_w["uses_weather"] and not without["uses_weather"]
    assert with_w["test"]["rmse"] < 0.5 * without["test"]["rmse"]


def _conv(days=60):
    """Two kinds of day: half with a deep midday dip, half flat."""
    rows = []
    for d in range(days):
        for h in range(24):
            dip = -80 if (d % 2 == 0 and 10 <= h <= 15) else 0
            noise = (d * 7 + h * 3) % 5  # small hour-to-hour variation
            rows.append(("ES", pd.Timestamp("2026-03-01") + pd.Timedelta(days=d), h, 100 + dip + noise))
    return pd.DataFrame(rows, columns=["market", "local_date", "hour", "value"])


def test_kmeans_finds_the_two_types_of_day():
    res = ml.cluster_days(_conv(), k=2)
    share = res["share"].set_index("type")["share"]
    assert len(share) == 2 and np.allclose(share.values, 50)
    first = res["info"].iloc[0]
    assert first["midday"] < -25 and "dip" in first["name"]
    assert res["silhouette"] > 0.9


def test_elbow_and_silhouette():
    X = ml.day_profiles(_conv()).to_numpy()
    el, sil = ml.elbow(X, 4), ml.silhouettes(X, 4)
    assert el["inertia"].is_monotonic_decreasing
    assert sil["k"].tolist() == [2, 3, 4]


def _hourly_conv(days=10):
    rows = []
    for d in range(days):
        for h in range(24):
            price = 20.0 if 11 <= h <= 15 else (150.0 if 19 <= h <= 22 else 80.0)
            rows.append(("ES", pd.Timestamp("2026-05-01") + pd.Timedelta(days=d), h, price + d))
    return pd.DataFrame(rows, columns=["market", "local_date", "hour", "value"])


def test_day_table_keeps_the_intraday_shape():
    t = ml.day_table(_hourly_conv())
    first = t.iloc[0]
    assert first["mid"] == 20 and first["eve"] == 150 and first["pmax"] == 150 and first["pmin"] == 20
    assert len(t) == 10


def test_model_days_adds_only_older_history():
    conv = _hourly_conv()
    old = ml.day_table(conv.assign(local_date=conv["local_date"] - pd.Timedelta(days=5)))
    days = ml.model_days(conv, old)
    assert days["local_date"].is_unique and len(days) == 15  # 5 older days + 10 live days
    assert days["local_date"].min() == pd.Timestamp("2026-04-26")


def test_forecast_uses_yesterday_shape_when_available():
    d = _daily(200)
    d["mid"], d["eve"], d["pmax"], d["pmin"] = d["value"] - 30, d["value"] + 40, d["value"] + 60, d["value"] - 50
    res = ml.train_forecast(d, "ES", "linear")
    assert "mid_l1" in res["features"] and len(res["forecast"]) == 7


def test_test_set_uses_the_day_before_forecast():
    """With a perfect observed weather and a useless forecast, the test error must be the
    forecast's: the model cannot see the real weather of the days it predicts."""
    d = _daily(300)
    rng = np.random.default_rng(3)
    wind = rng.uniform(0, 40, len(d))
    d["value"] = d["value"] - 2.0 * wind
    weather = pd.DataFrame({"date": d["local_date"], "market": "ES", "wind": wind, "windcf": (wind / 43).clip(max=1) ** 3,
                            "sun": 150.0, "temp": 15.0})
    bad = weather.assign(wind=rng.uniform(0, 40, len(d)))      # forecast unrelated to the real wind
    bad["windcf"] = (bad["wind"] / 43).clip(upper=1) ** 3
    honest = ml.train_forecast(d, "ES", "linear", weather, bad)
    cheating = ml.train_forecast(d, "ES", "linear", weather, weather)  # forecast == reality
    assert honest["test_weather"] == "forecast published the day before"
    assert honest["test"]["rmse"] > 2 * cheating["test"]["rmse"]
