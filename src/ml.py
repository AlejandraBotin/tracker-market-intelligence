"""Machine learning on the live prices, with the scikit-learn tools seen in the course.

Course reference: 1_Introduccion_Python/6_modelos_machine_learning.ipynb

    datos -> limpieza (pandas) -> modelo (sklearn) -> predicción/score -> visualización / Dash

1. Regression (supervised): forecast the next day's average price from past prices, yesterday's
   intraday shape, the calendar and the weather of that day. X/y -> train_test_split -> fit -> regression metrics
   on train and test (RMSE, MAE, MAPE, R²), compared with a naive benchmark (yesterday's price).
   Hyper-parameters are chosen on a validation set cut from the training days, so the test
   days are only used once, at the end.
2. Clustering (unsupervised): K-Means on the 24-hour price profile of every day, to find
   "types of day" (deep solar dip, flat day...). Number of groups chosen with the elbow
   method (inertia) and the silhouette score.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import ElasticNet, LinearRegression
from sklearn.metrics import (mean_absolute_error, mean_absolute_percentage_error, mean_squared_error,
                             r2_score, silhouette_score)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

SEED = 123

MODELS = {
    "linear": "Linear regression",
    "elasticnet": "ElasticNet",
    "forest": "Random forest",
}
GRID = {
    "linear": [None],
    "elasticnet": [0.01, 0.03, 0.1, 0.3, 1.0],
    "forest": [1, 3, 5, 10],
}
PARAM_NAME = {"linear": "none", "elasticnet": "alpha", "forest": "min_samples_leaf"}

TEST_DAYS = 75
HALF_LIVES = {"linear": [None, 180], "elasticnet": [None, 180], "forest": [None]}

PRICE_LAGS = [1, 2, 3, 4, 5, 6, 7, 14]
SHAPE_COLS = ["mid", "eve", "pmax", "pmin"]
WEATHER_VARS = ["wind", "windcf", "sun", "temp"]
PRICE_FEATURES = [f"lag{k}" for k in PRICE_LAGS] + ["mean7", "mean28"]
SHAPE_FEATURES = [f"{c}_l1" for c in SHAPE_COLS]
CALENDAR_FEATURES = [f"dow{i}" for i in range(7)] + ["month", "holiday", "after_holiday", "xmas"]
HOLIDAY_COUNTRY = {"ES": ("ES", None), "IT": ("IT", None), "US": ("US", "CA"), "BR": ("BR", None), "MX": ("MX", None)}
WEATHER_FEATURES = (WEATHER_VARS + [f"{c}_chg" for c in WEATHER_VARS] + [f"{c}_rel" for c in WEATHER_VARS]
                    + ["hdd", "cdd"])
FEATURE_GROUPS = {
    "Past prices": "price 1 to 7 days before and 14 days before, average of the last 7 and 28 days",
    "Yesterday's shape": "yesterday's price at midday (11-15h), in the evening (19-22h), its maximum and "
                         "its minimum",
    "Calendar": "day of the week (one 0/1 column per day), month, national holidays, the day after a holiday "
                "and the Christmas period",
    "Weather of the day": "wind at 100 m and a wind-power factor, solar radiation and temperature (averaged "
                          "over wind farms, solar plants and cities of each market), their change vs the day "
                          "before and vs last week's average, and heating / cooling degrees",
    "Market drivers": "gas price the day before (Europe TTF for Spain and Italy, Henry Hub for the US and Mexico), "
                      "Brazil's reservoirs, inflows and demand the day before (ONS), and California's load and "
                      "renewables forecast for the day (CAISO)",
}


def build_model(key: str, param=None):
    """The three regressors of the course notebooks, with the course's random_state.

    ElasticNet penalises the size of the coefficients, so the inputs are put on the same
    scale first (StandardScaler inside a Pipeline, as in the course).
    """
    if key == "linear":
        return LinearRegression()
    if key == "elasticnet":
        return Pipeline([("scaler", StandardScaler()),
                         ("model", ElasticNet(alpha=param or 0.1, l1_ratio=0.5, random_state=SEED,
                                              max_iter=10000))])
    if key == "forest":
        return RandomForestRegressor(n_estimators=100, min_samples_leaf=param or 3, max_features=0.33,
                                     random_state=SEED, n_jobs=-1)
    raise ValueError(f"unknown model {key}")


def regression_report(y_true, y_hat) -> dict:
    """Same four metrics as `regression_report` in the course notebook."""
    return {
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_hat))),
        "mae": float(mean_absolute_error(y_true, y_hat)),
        "mape": float(mean_absolute_percentage_error(y_true, y_hat)),
        "r2": float(r2_score(y_true, y_hat)),
    }


def day_table(conv: pd.DataFrame) -> pd.DataFrame:
    """One row per market and day: average price and its intraday shape (pivot_table by hour)."""
    pv = conv.pivot_table(index=["market", "local_date"], columns="hour", values="value", aggfunc="mean")
    out = pd.DataFrame({"value": pv.mean(axis=1), "mid": pv.loc[:, 11:15].mean(axis=1),
                        "eve": pv.loc[:, 19:22].mean(axis=1), "pmax": pv.max(axis=1), "pmin": pv.min(axis=1),
                        "hours": pv.notna().sum(axis=1)})
    out = out[out["hours"] >= 20].drop(columns="hours")
    return out.reset_index()


def model_days(conv: pd.DataFrame, history: pd.DataFrame | None = None) -> pd.DataFrame:
    """Live days plus, where downloaded, the older days kept only to train the forecast."""
    live = day_table(conv)
    if history is None or history.empty:
        return live
    first = live.groupby("market")["local_date"].min()
    old = history[history["local_date"] < history["market"].map(first)]
    return pd.concat([old, live], ignore_index=True).sort_values(["market", "local_date"]).reset_index(drop=True)


def _weather_features(df: pd.DataFrame, target: dict[str, pd.Series]) -> None:
    """Weather inputs for each day: `target` is that day's weather (observed or forecast); the
    comparison with the day before and with last week always uses observed weather, because those
    days have already happened when the forecast is made."""
    for c in WEATHER_VARS:
        obs = df[f"{c}_obs"]
        df[c] = target[c]
        df[f"{c}_chg"] = df[c] - obs.shift(1)
        df[f"{c}_rel"] = df[c] - sum(obs.shift(i) for i in range(1, 8)) / 7
    df["hdd"] = (16 - df["temp"]).clip(lower=0)
    df["cdd"] = (df["temp"] - 22).clip(lower=0)


def holiday_flags(dates: pd.Series, market: str | None) -> pd.Series:
    """1 on national holidays of the market (they lower demand and prices), else 0."""
    if market not in HOLIDAY_COUNTRY:
        return pd.Series(0, index=dates.index)
    import holidays

    country, subdiv = HOLIDAY_COUNTRY[market]
    years = range(int(dates.dt.year.min()), int(dates.dt.year.max()) + 2)
    days = holidays.country_holidays(country, subdiv=subdiv, years=years)
    return dates.dt.date.map(lambda d: int(d in days))


def driver_columns(drivers: pd.DataFrame | None) -> list[str]:
    """Names of the market's extra drivers (gas, reservoirs, demand forecasts...)."""
    if drivers is None or drivers.empty:
        return []
    return [c for c in drivers.columns if c not in ("date", "market") and drivers[c].notna().any()]


def add_features(s: pd.DataFrame, weather: pd.DataFrame | None = None,
                 dayahead: pd.DataFrame | None = None, market: str | None = None,
                 drivers: pd.DataFrame | None = None) -> pd.DataFrame:
    """Columns known before the day starts: past prices (shift), yesterday's shape, calendar and
    holidays, that day's weather (observed; the forecast published the day before is kept
    alongside) and the market's drivers (already lagged or published the day before)."""
    df = s.copy()
    v = df["value"]
    for k in PRICE_LAGS:
        df[f"lag{k}"] = v.shift(k)
    df["mean7"] = sum(v.shift(i) for i in range(1, 8)) / 7
    df["mean28"] = sum(v.shift(i) for i in range(1, 29)) / 28
    if "mid" in df.columns:
        for c in SHAPE_COLS:
            df[f"{c}_l1"] = df[c].shift(1)
    for i in range(7):
        df[f"dow{i}"] = (df["local_date"].dt.dayofweek == i).astype(int)
    df["month"] = df["local_date"].dt.month
    df["holiday"] = holiday_flags(df["local_date"], market)
    df["after_holiday"] = df["holiday"].shift(1).fillna(0)
    md = df["local_date"].dt.month * 100 + df["local_date"].dt.day
    df["xmas"] = ((md >= 1224) | (md <= 106)).astype(int)
    for c in driver_columns(drivers):
        d = drivers.set_index("date")[c].dropna()
        df[f"drv_{c}"] = df["local_date"].map(d).ffill()
        df[f"drv_{c}_rel"] = df[f"drv_{c}"] - sum(df[f"drv_{c}"].shift(i) for i in range(1, 8)) / 7
    if weather is not None and not weather.empty:
        w = weather.set_index("date")
        for c in WEATHER_VARS:
            df[f"{c}_obs"] = df["local_date"].map(w[c])
            df[f"{c}_obs"] = df[f"{c}_obs"].fillna(df[f"{c}_obs"].mean())
        if dayahead is not None and not dayahead.empty:
            d1 = dayahead.set_index("date")
            for c in WEATHER_VARS:
                df[f"{c}_d1"] = df["local_date"].map(d1[c])
        _weather_features(df, {c: df[f"{c}_obs"] for c in WEATHER_VARS})
    return df


def with_dayahead_weather(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """The same days, but with the weather *forecast published the day before* instead of the
    observed weather: what a trader actually knows when tomorrow's price is set.

    Returns the new table and a mask of the days with no such forecast (they keep the observed
    weather; it only happens before February 2024)."""
    out = df.copy()
    if f"{WEATHER_VARS[0]}_d1" not in out.columns:
        return out, pd.Series(True, index=out.index)
    missing = out[[f"{c}_d1" for c in WEATHER_VARS]].isna().any(axis=1)
    _weather_features(out, {c: out[f"{c}_d1"].fillna(out[f"{c}_obs"]) for c in WEATHER_VARS})
    return out, missing


def to_xy(df: pd.DataFrame, features: list[str]):
    """X and y relative to the average of the last 7 days.

    The model learns how much a day differs from last week (wind, weekend, a cold spell) rather
    than the price level itself, which moves with gas prices and seasons. This matters most for
    the random forest, which cannot predict outside the range of prices it was trained on.
    """
    base = df["mean7"]
    X = df[features].copy()
    for c in features:
        if c.startswith("lag") or c == "mean28" or c in SHAPE_FEATURES:
            X[c] = X[c] - base
    return X, df["value"] - base, base


def market_series(daily: pd.DataFrame, market: str) -> pd.DataFrame:
    """Daily average price of one market (and its intraday shape when available), oldest first."""
    cols = ["local_date", "value"] + [c for c in SHAPE_COLS if c in daily.columns]
    s = daily[daily["market"] == market][cols]
    return s.sort_values("local_date").reset_index(drop=True)


def market_weather(weather: pd.DataFrame | None, market: str) -> pd.DataFrame | None:
    if weather is None or weather.empty:
        return None
    w = weather[weather["market"] == market]
    return w if not w.empty else None


def recency_weights(n: int, half_life: float | None) -> np.ndarray | None:
    """Weight of each training day, oldest first: 1 for the newest, 0.5 `half_life` days earlier."""
    if not half_life:
        return None
    age = np.arange(n)[::-1]
    return 0.5 ** (age / half_life)


def fit(key: str, param, X: pd.DataFrame, y: pd.Series, half_life: float | None = None):
    """Fit a model; with `half_life`, recent days weigh more (sample_weight)."""
    m = build_model(key, param)
    wts = recency_weights(len(X), half_life)
    if wts is None:
        return m.fit(X, y)
    if key == "elasticnet":
        return m.fit(X, y, model__sample_weight=wts)
    return m.fit(X, y, sample_weight=wts)


def tune(key: str, X_obs: pd.DataFrame, X_eval: pd.DataFrame, y_train: pd.Series,
         feature_sets: dict[str, list[str]]):
    """Pick the inputs and the hyper-parameter with the lowest RMSE on a validation set.

    The validation set is the last 20% of the *training* days (train_test_split again, without
    shuffling), so the test days are not touched until the final evaluation. The model learns
    from the observed weather (X_obs) and is judged with the day-before forecast (X_eval).
    """
    idx_fit, idx_val = train_test_split(X_obs.index, test_size=0.2, shuffle=False)
    y_fit, y_val = y_train.loc[idx_fit], y_train.loc[idx_val]
    scores = {}
    for set_name, cols in feature_sets.items():
        for p in GRID[key]:
            for hl in HALF_LIVES[key]:
                m = fit(key, p, X_obs.loc[idx_fit, cols], y_fit, hl)
                scores[(set_name, p, hl)] = float(np.sqrt(mean_squared_error(y_val,
                                                                             m.predict(X_eval.loc[idx_val, cols]))))
    best = min(scores, key=scores.get)
    return best, scores


def train_forecast(daily: pd.DataFrame, market: str, key: str = "linear", weather: pd.DataFrame | None = None,
                   dayahead: pd.DataFrame | None = None, test_days: int = TEST_DAYS, horizon: int = 7,
                   drivers: pd.DataFrame | None = None) -> dict:
    """Train one model, evaluate it on the most recent days and forecast the next `horizon` days.

    train_test_split with shuffle=False: the test set is the latest `test_days` days, so the model
    never learns from the future it is evaluated on. Training uses the observed weather; validation
    and test use the weather forecast published the day before, as in real use.
    """
    s = market_series(daily, market)
    w = market_weather(weather, market)
    d1 = market_weather(dayahead, market) if w is not None else None
    drv = market_weather(drivers, market)
    drv_feats = [f for c in driver_columns(drv) for f in (f"drv_{c}", f"drv_{c}_rel")]
    prices = PRICE_FEATURES + (SHAPE_FEATURES if "mid" in s.columns else [])
    feature_sets = {"Prices + calendar": prices + CALENDAR_FEATURES}
    if w is not None:
        feature_sets["Prices + calendar + weather"] = prices + CALENDAR_FEATURES + WEATHER_FEATURES
    if drv_feats:
        for name in list(feature_sets):
            feature_sets[name.replace("Prices", "Prices + drivers", 1)] = feature_sets[name] + drv_feats
    all_features = sorted({f for cols in feature_sets.values() for f in cols})
    df = add_features(s, w, d1, market, drv).dropna(subset=["value"] + all_features).reset_index(drop=True)
    test_days = min(test_days, len(df) // 4)
    df_eval, no_forecast = with_dayahead_weather(df) if w is not None else (df, pd.Series(True, index=df.index))
    X_obs, y, base = to_xy(df, all_features)
    X_eval, _, _ = to_xy(df_eval, all_features)
    idx_train, idx_test = train_test_split(df.index, test_size=test_days, shuffle=False)

    (set_name, param, half_life), val_scores = tune(key, X_obs.loc[idx_train], X_eval.loc[idx_train],
                                                    y.loc[idx_train], feature_sets)
    features = feature_sets[set_name]
    X_train, X_test = X_obs.loc[idx_train, features], X_eval.loc[idx_test, features]
    reg = fit(key, param, X_train, y.loc[idx_train], half_life)
    actual_train, actual_test = df.loc[idx_train, "value"], df.loc[idx_test, "value"]
    pred_train = reg.predict(X_train) + base.loc[idx_train]
    pred_test = reg.predict(X_test) + base.loc[idx_test]
    naive = df.loc[idx_test, "lag1"]
    X = X_obs[features]

    test = pd.DataFrame({"local_date": df.loc[idx_test, "local_date"], "actual": actual_test,
                         "model": pred_test, "naive": naive})

    reg = fit(key, param, X, y, half_life)
    hist = s.copy()
    spread = {c: float(s[c].iloc[-1] - s["value"].iloc[-1]) for c in SHAPE_COLS if c in s.columns}
    for _ in range(horizon):
        nxt = hist["local_date"].iloc[-1] + timedelta(days=1)
        hist = pd.concat([hist, pd.DataFrame({"local_date": [nxt], "value": [np.nan]})], ignore_index=True)
        row = add_features(hist, w, None, market, drv).iloc[[-1]]
        Xr, _, b = to_xy(row, features)
        val = float(reg.predict(Xr)[0] + b.iloc[0])
        hist.loc[hist.index[-1], "value"] = val
        for c, d in spread.items():
            hist.loc[hist.index[-1], c] = val + d
    forecast = hist.tail(horizon)[["local_date", "value"]].reset_index(drop=True)

    return {
        "market": market, "model": key, "model_name": MODELS[key],
        "param_name": PARAM_NAME[key], "param": param, "half_life": half_life, "val_scores": val_scores,
        "features": features, "feature_set": set_name, "uses_weather": "weather" in set_name,
        "uses_drivers": "drivers" in set_name,
        "test_weather": ("forecast published the day before" if w is not None and not no_forecast.loc[idx_test].any()
                         else "observed" if w is not None else "none"),
        "train": regression_report(actual_train, pred_train),
        "test": regression_report(actual_test, pred_test),
        "naive": regression_report(actual_test, naive),
        "n_train": len(idx_train), "n_test": len(idx_test),
        "train_start": df.loc[idx_train[0], "local_date"], "test_start": df.loc[idx_test[0], "local_date"],
        "test_frame": test, "forecast": forecast, "history": s[["local_date", "value"]],
    }


def compare_models(daily: pd.DataFrame, market: str, weather: pd.DataFrame | None = None,
                   dayahead: pd.DataFrame | None = None, drivers: pd.DataFrame | None = None) -> pd.DataFrame:
    """Train and test every model on the same split (plus the naive benchmark)."""
    rows = []
    res = None
    for key in MODELS:
        res = train_forecast(daily, market, key, weather, dayahead, horizon=1, drivers=drivers)
        rows.append({"model": MODELS[key], "set": "train", **res["train"]})
        rows.append({"model": MODELS[key], "set": "test", **res["test"]})
    rows.append({"model": "Naive: tomorrow = today", "set": "test", **res["naive"]})
    return pd.DataFrame(rows)


def day_profiles(conv: pd.DataFrame) -> pd.DataFrame:
    """One row per market and day, 24 columns: price at each local hour minus that day's average.

    Subtracting the daily average keeps the *shape* of the day (cheap midday, evening peak),
    which is what matters for a tracker, and removes the general price level.
    """
    pv = conv.pivot_table(index=["market", "local_date"], columns="hour", values="value", aggfunc="mean")
    pv = pv.dropna()
    return (pv.T - pv.mean(axis=1)).T


def elbow(X: np.ndarray, k_max: int = 8) -> pd.DataFrame:
    """Elbow method: K-Means inertia for k = 1..k_max (course notebook, section 6.3)."""
    rows = []
    for k in range(1, k_max + 1):
        model = KMeans(n_clusters=k, random_state=SEED, n_init=10)
        model.fit(X)
        rows.append({"k": k, "inertia": model.inertia_})
    return pd.DataFrame(rows)


def silhouettes(X: np.ndarray, k_max: int = 8) -> pd.DataFrame:
    """Silhouette score for k = 2..k_max (course notebook, section 6.4)."""
    rows = []
    for k in range(2, k_max + 1):
        labels = KMeans(n_clusters=k, random_state=SEED, n_init=10).fit_predict(X)
        rows.append({"k": k, "silhouette": silhouette_score(X, labels)})
    return pd.DataFrame(rows)


def describe_profile(c: pd.Series) -> tuple[str, float, float]:
    """Plain-language name of a cluster centre (USD/MWh relative to the day's average)."""
    midday = c.loc[11:15].mean()
    evening = c.loc[18:21].mean()
    if midday < -60:
        name = "Very deep solar dip"
    elif midday < -25:
        name = "Solar dip + evening spike" if evening > 100 else "Deep solar dip"
    elif midday < -8:
        name = "Mild solar dip"
    elif c.max() - c.min() < 20:
        name = "Flat day"
    else:
        name = "Evening peak"
    return name, midday, evening


def cluster_days(conv: pd.DataFrame, k: int = 4) -> dict:
    """Group every day of every market into k types of day with K-Means.

    Clusters are sorted from the deepest midday dip to the flattest, and named A, B, C...
    """
    prof = day_profiles(conv)
    X = prof.to_numpy()
    kmeans = KMeans(n_clusters=k, random_state=SEED, n_init=10)
    labels = kmeans.fit_predict(X)
    centres = pd.DataFrame(kmeans.cluster_centers_, columns=prof.columns)

    order = centres.loc[:, 11:15].mean(axis=1).sort_values().index.tolist()
    letters = "ABCDEFGH"
    info = []
    for rank, idx in enumerate(order):
        name, midday, evening = describe_profile(centres.loc[idx])
        info.append({"cluster": idx, "letter": letters[rank], "name": f"{letters[rank]} · {name}",
                     "midday": midday, "evening": evening, "rank": rank})
    info = pd.DataFrame(info)
    names = dict(zip(info["cluster"], info["name"]))

    days = prof.reset_index()[["market", "local_date"]]
    days["type"] = [names[c] for c in labels]
    share = (days.groupby("market")["type"].value_counts(normalize=True) * 100).rename("share").reset_index()

    centre_long = centres.loc[order].copy()
    centre_long.index = [names[i] for i in order]
    return {"k": k, "days": days, "share": share, "centres": centre_long, "info": info,
            "silhouette": float(silhouette_score(X, labels))}
