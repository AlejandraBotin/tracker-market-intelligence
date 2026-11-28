"""Machine learning on the live prices, with the scikit-learn tools seen in the course.

Course reference: 1_Introduccion_Python/6_modelos_machine_learning.ipynb

    datos -> limpieza (pandas) -> modelo (sklearn) -> predicción/score -> visualización / Dash

1. Regression (supervised): forecast tomorrow's daily average price from the previous
   days. X/y -> train_test_split -> fit -> regression metrics on train and test
   (RMSE, MAE, MAPE, R²), compared with a naive benchmark (same weekday last week).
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

SEED = 123  # random_state used in the course notebooks

# =========================================================================== regression
MODELS = {
    "linear": "Linear regression",
    "elasticnet": "ElasticNet",
    "forest": "Random forest",
}
FEATURES = ["lag1", "lag2", "lag7", "mean7", "weekday", "weekend", "month"]
FEATURE_LABELS = {
    "lag1": "price yesterday", "lag2": "price 2 days ago", "lag7": "price same weekday last week",
    "mean7": "average of the last 7 days", "weekday": "day of the week (0 = Monday)",
    "weekend": "weekend (1/0)", "month": "month",
}


def build_model(key: str):
    """The three regressors of the course notebooks, with the course's random_state."""
    if key == "linear":
        return LinearRegression()
    if key == "elasticnet":
        return ElasticNet(random_state=SEED)
    if key == "forest":
        return RandomForestRegressor(n_estimators=200, random_state=SEED)
    raise ValueError(f"unknown model {key}")


def regression_report(y_true, y_hat) -> dict:
    """Same four metrics as `regression_report` in the course notebook."""
    return {
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_hat))),
        "mae": float(mean_absolute_error(y_true, y_hat)),
        "mape": float(mean_absolute_percentage_error(y_true, y_hat)),
        "r2": float(r2_score(y_true, y_hat)),
    }


def add_features(s: pd.DataFrame) -> pd.DataFrame:
    """Columns the model can know the day before: past prices (shift) and the calendar."""
    df = s.copy()
    df["lag1"] = df["value"].shift(1)
    df["lag2"] = df["value"].shift(2)
    df["lag7"] = df["value"].shift(7)
    df["mean7"] = sum(df["value"].shift(i) for i in range(1, 8)) / 7
    df["weekday"] = df["local_date"].dt.dayofweek
    df["weekend"] = (df["weekday"] >= 5).astype(int)
    df["month"] = df["local_date"].dt.month
    return df


def market_series(daily: pd.DataFrame, market: str) -> pd.DataFrame:
    """Daily average price of one market, oldest first."""
    s = daily[daily["market"] == market][["local_date", "value"]]
    return s.sort_values("local_date").reset_index(drop=True)


def train_forecast(daily: pd.DataFrame, market: str, key: str = "linear", test_size: float = 0.2,
                   horizon: int = 7) -> dict:
    """Train one model, evaluate it on the most recent days and forecast the next `horizon` days.

    train_test_split with shuffle=False: the test set is the latest 20% of days, so the model
    never learns from the future it is evaluated on.
    """
    s = market_series(daily, market)
    df = add_features(s).dropna()
    X, y = df[FEATURES], df["value"]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=test_size, shuffle=False)

    reg = build_model(key)
    reg.fit(X_train, y_train)
    pred_train = reg.predict(X_train)
    pred_test = reg.predict(X_test)
    naive = df.loc[X_test.index, "lag7"]  # benchmark: same weekday last week

    test = pd.DataFrame({"local_date": df.loc[X_test.index, "local_date"], "actual": y_test,
                         "model": pred_test, "naive": naive})

    # refit on every day, then forecast day by day (each forecast becomes tomorrow's lag)
    reg.fit(X, y)
    hist = s.copy()
    for _ in range(horizon):
        nxt = hist["local_date"].iloc[-1] + timedelta(days=1)
        hist = pd.concat([hist, pd.DataFrame({"local_date": [nxt], "value": [np.nan]})], ignore_index=True)
        row = add_features(hist).iloc[[-1]][FEATURES]
        hist.loc[hist.index[-1], "value"] = float(reg.predict(row)[0])
    forecast = hist.tail(horizon).reset_index(drop=True)

    return {
        "market": market, "model": key, "model_name": MODELS[key],
        "train": regression_report(y_train, pred_train),
        "test": regression_report(y_test, pred_test),
        "naive": regression_report(y_test, naive),
        "n_train": len(X_train), "n_test": len(X_test),
        "test_frame": test, "forecast": forecast, "history": s,
    }


def compare_models(daily: pd.DataFrame, market: str) -> pd.DataFrame:
    """Train and test every model on the same split (plus the naive benchmark)."""
    rows = []
    res = None
    for key in MODELS:
        res = train_forecast(daily, market, key, horizon=1)
        rows.append({"model": MODELS[key], "set": "train", **res["train"]})
        rows.append({"model": MODELS[key], "set": "test", **res["test"]})
    rows.append({"model": "Naive: same day last week", "set": "test", **res["naive"]})
    return pd.DataFrame(rows)


# =========================================================================== clustering
def day_profiles(conv: pd.DataFrame) -> pd.DataFrame:
    """One row per market and day, 24 columns: price at each local hour minus that day's average.

    Subtracting the daily average keeps the *shape* of the day (cheap midday, evening peak),
    which is what matters for a tracker, and removes the general price level.
    """
    pv = conv.pivot_table(index=["market", "local_date"], columns="hour", values="value", aggfunc="mean")
    pv = pv.dropna()  # days with a missing hour (clock change, data gaps)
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

    order = centres.loc[:, 11:15].mean(axis=1).sort_values().index.tolist()  # deepest dip first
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
    # share of each type of day per market, in % (groupby + value_counts, as in the course)
    share = (days.groupby("market")["type"].value_counts(normalize=True) * 100).rename("share").reset_index()

    centre_long = centres.loc[order].copy()
    centre_long.index = [names[i] for i in order]
    return {"k": k, "days": days, "share": share, "centres": centre_long, "info": info,
            "silhouette": float(silhouette_score(X, labels))}
