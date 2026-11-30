"""Charts for the course tabs, built only with the Plotly tools seen in class.

Course reference: 2_app_visualizaciones/1_Visualizaciones_interactivas.ipynb
    go.Figure + add_trace + update_layout, go.Scatter (lines / markers), go.Bar (grouped,
    stacked, horizontal), go.Histogram (overlaid, opacity), go.Box (boxmean), go.Pie (donut),
    go.Heatmap and make_subplots.

Colours: each market keeps its own colour, fixed-tilt is grey and the tracker orange.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .config import FIXED_COLOR, INK, MARKET_COLORS, MARKETS, NAVY, ORANGE, TRACKER_COLOR

# ordered types of day: darkest orange = deepest midday dip (sequential, one hue)
DAY_TYPE_RAMP = ["#6B2D00", "#A34400", "#D45A00", "#FF8200", "#FFA552", "#FFC58F"]


def _name(code: str) -> str:
    return MARKETS[code]["name"]


def empty(msg: str = "No data available") -> go.Figure:
    fig = go.Figure()
    fig.update_layout(title=msg, xaxis={"visible": False}, yaxis={"visible": False}, height=300)
    return fig


def day_type_colors(names: list[str]) -> dict[str, str]:
    idx = np.linspace(0, len(DAY_TYPE_RAMP) - 1, len(names)).round().astype(int)
    return {n: DAY_TYPE_RAMP[i] for n, i in zip(names, idx)}


# =========================================================================== power prices
def daily_lines(daily: pd.DataFrame, markets: list[str], unit: str) -> go.Figure:
    """Line chart: daily average price, one line per market."""
    if daily.empty or not markets:
        return empty("Select at least one market and press 'Show'")
    fig = go.Figure()
    for code in markets:
        d = daily[daily["market"] == code]
        fig.add_trace(go.Scatter(x=d["local_date"], y=d["value"], mode="lines", name=_name(code),
                                 line={"color": MARKET_COLORS[code], "width": 2},
                                 hovertemplate=f"{_name(code)}<br>%{{x|%d %b %Y}}: %{{y:,.1f}} {unit}<extra></extra>"))
    fig.update_layout(title="Daily average wholesale price", xaxis_title="Day", yaxis_title=unit,
                      height=380, hovermode="x unified")
    return fig


def box_by_market(conv: pd.DataFrame, unit: str) -> go.Figure:
    """Box plot: distribution of hourly prices in every market (mean shown as a dashed line)."""
    fig = go.Figure()
    for code in MARKETS:
        g = conv[conv["market"] == code]["value"]
        if g.empty:
            continue
        fig.add_trace(go.Box(y=g, name=_name(code), marker_color=MARKET_COLORS[code],
                             boxmean=True, boxpoints=False))
    fig.update_layout(title="How spread out are hourly prices?", yaxis_title=unit, height=380,
                      showlegend=False)
    return fig


def hist_midday_evening(conv: pd.DataFrame, code: str, unit: str) -> go.Figure:
    """Two overlaid histograms: prices at midday (when fixed-tilt produces) vs early evening."""
    g = conv[conv["market"] == code]
    if g.empty:
        return empty()
    midday = g[(g["hour"] >= 11) & (g["hour"] <= 15)]["value"]
    evening = g[(g["hour"] >= 18) & (g["hour"] <= 21)]["value"]
    fig = go.Figure()
    fig.add_trace(go.Histogram(x=midday, name="Midday 11-15h", marker_color=FIXED_COLOR,
                               opacity=0.6, nbinsx=40))
    fig.add_trace(go.Histogram(x=evening, name="Evening 18-21h", marker_color=ORANGE,
                               opacity=0.6, nbinsx=40))
    fig.update_layout(title=f"{_name(code)}: midday vs evening prices", barmode="overlay", bargap=0.1,
                      xaxis_title=unit, yaxis_title="Number of hours", height=380)
    return fig


def hourly_profile(shape: pd.DataFrame, code: str, unit: str) -> go.Figure:
    """make_subplots: average price by hour (top) and solar output by hour (bottom)."""
    if shape.empty:
        return empty()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
                        subplot_titles=(f"Average price by hour ({unit})",
                                        "Solar output by hour (W per kWp)"))
    fig.add_trace(go.Scatter(x=shape["hour"], y=shape["price"], mode="lines+markers", name="Price",
                             line={"color": MARKET_COLORS[code], "width": 2}), row=1, col=1)
    fig.add_trace(go.Bar(x=shape["hour"], y=shape["fixed"], name="Fixed-tilt",
                         marker_color=FIXED_COLOR), row=2, col=1)
    fig.add_trace(go.Bar(x=shape["hour"], y=shape["tracker"], name="Tracker",
                         marker_color=TRACKER_COLOR), row=2, col=1)
    fig.update_xaxes(title_text="Hour of the day (local time)", row=2, col=1)
    fig.update_layout(title=f"{_name(code)}: when the sun shines vs when power is worth more",
                      barmode="group", bargap=0.15, height=500)
    return fig


def heatmap_month_hour(conv: pd.DataFrame, code: str, unit: str) -> go.Figure:
    """Heatmap from a pivot_table: average price by month (columns) and hour (rows)."""
    g = conv[conv["market"] == code]
    if g.empty:
        return empty()
    table = g.pivot_table(index="hour", columns="month", values="value", aggfunc="mean")
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    fig = go.Figure(go.Heatmap(z=table.values, x=[months[m - 1] for m in table.columns], y=table.index,
                               colorscale=[[0, "#F3F6FB"], [0.5, "#7C9BCB"], [1, NAVY]],
                               colorbar={"title": {"text": unit}},
                               hovertemplate="%{x}, %{y}:00<br>%{z:,.1f} " + unit + "<extra></extra>"))
    fig.update_layout(title=f"{_name(code)}: average price by month and hour", xaxis_title="Month",
                      yaxis_title="Hour of the day", yaxis={"autorange": "reversed"}, height=420)
    return fig


def price_band(v: float) -> str:
    if v <= 0.5:
        return "Zero or negative"
    if v < 50:
        return "Below 50"
    if v < 100:
        return "50 to 100"
    return "Above 100"


BANDS = ["Zero or negative", "Below 50", "50 to 100", "Above 100"]
BAND_COLORS = ["#C0392B", FIXED_COLOR, "#7C9BCB", NAVY]


def donut_price_bands(conv: pd.DataFrame, code: str, unit: str) -> go.Figure:
    """Donut (go.Pie with a hole): share of solar hours (9-17h) in each price band."""
    g = conv[(conv["market"] == code) & (conv["hour"] >= 9) & (conv["hour"] <= 17)]
    if g.empty:
        return empty()
    counts = g["value"].apply(price_band).value_counts()
    values = [counts.get(b, 0) for b in BANDS]
    fig = go.Figure(go.Pie(labels=[f"{b} {unit}" if b != BANDS[0] else b for b in BANDS], values=values,
                           hole=0.5, sort=False, direction="clockwise", marker_colors=BAND_COLORS,
                           textinfo="percent"))
    fig.update_layout(title=f"{_name(code)}: price of the solar hours (9-17h)", height=380)
    return fig


# =========================================================================== tracker value
def in_market_order(econ: pd.DataFrame) -> pd.DataFrame:
    """Same market order as everywhere else in the app (Spain, Italy, US, Brazil, Mexico)."""
    order = {c: i for i, c in enumerate(MARKETS)}
    return econ.assign(order=econ["market"].map(order)).sort_values("order")


def capture_bars(econ: pd.DataFrame) -> go.Figure:
    """Grouped bars: average price of all hours vs what fixed-tilt and tracker plants capture."""
    econ = in_market_order(econ)
    names = [_name(c) for c in econ["market"]]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=names, y=econ["baseload"], name="All hours (baseload)", marker_color="#C9D1DE"))
    fig.add_trace(go.Bar(x=names, y=econ["capture_fixed"], name="Fixed-tilt captures", marker_color=FIXED_COLOR))
    fig.add_trace(go.Bar(x=names, y=econ["capture_tracker"], name="Tracker captures", marker_color=TRACKER_COLOR))
    fig.update_layout(title="Average price earned per MWh", barmode="group", bargap=0.25,
                      yaxis_title="USD/MWh", height=400)
    return fig


def uplift_stacked(econ: pd.DataFrame) -> go.Figure:
    """Stacked bars: where the tracker's extra revenue comes from (kUSD per MWp and year)."""
    econ = in_market_order(econ)
    names = [_name(c) for c in econ["market"]]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=names, y=econ["volume_effect"] / 1000, name="More energy", marker_color=NAVY))
    fig.add_trace(go.Bar(x=names, y=econ["shape_effect"] / 1000, name="Better-priced hours",
                         marker_color=ORANGE))
    fig.add_trace(go.Bar(x=names, y=econ["opex_effect"] / 1000, name="Extra O&M", marker_color=FIXED_COLOR))
    fig.add_trace(go.Scatter(x=names, y=econ["uplift"] / 1000, mode="markers+text", name="Net extra revenue",
                             marker={"color": INK, "size": 10, "symbol": "diamond"},
                             text=[f"{v/1000:,.0f}k" for v in econ["uplift"]], textposition="top center"))
    fig.update_layout(title="Extra revenue of a tracker vs fixed-tilt", barmode="relative", bargap=0.35,
                      yaxis_title="kUSD per MWp per year", height=400)
    return fig


def npv_bars(econ: pd.DataFrame) -> go.Figure:
    """Bars coloured by sign: net present value of choosing a tracker, per MWp."""
    e = econ.sort_values("npv", ascending=False)
    fig = go.Figure(go.Bar(x=[_name(c) for c in e["market"]], y=e["npv"] / 1000,
                           marker_color=["#1E8E5A" if v > 0 else "#C0392B" for v in e["npv"]],
                           text=[f"{v/1000:+,.0f}k" for v in e["npv"]], textposition="outside"))
    fig.update_layout(title="Net present value of the tracker over fixed-tilt", yaxis_title="kUSD per MWp",
                      bargap=0.45, height=380)
    return fig


def payback_bars(econ: pd.DataFrame) -> go.Figure:
    """Horizontal bars (orientation='h'), sorted: years to pay back the tracker's extra cost."""
    e = econ.dropna(subset=["payback"]).sort_values("payback", ascending=False)
    fig = go.Figure(go.Bar(y=[_name(c) for c in e["market"]], x=e["payback"], orientation="h",
                           marker_color=[MARKET_COLORS[c] for c in e["market"]],
                           text=[f"{v:.1f} yrs" for v in e["payback"]], textposition="outside", cliponaxis=False))
    fig.update_layout(title="Payback of the tracker's extra cost", xaxis_title="Years", bargap=0.4, height=380,
                      margin={"l": 120, "r": 60}, xaxis={"range": [0, float(e["payback"].max()) * 1.2]})
    return fig


# =========================================================================== forecast
def forecast_line(res: dict, unit: str = "USD/MWh", days: int = 60, height: int = 380) -> go.Figure:
    """Last `days` of actual prices and the next 7 days forecast by the model (dashed)."""
    hist = res["history"].tail(days)
    fc = res["forecast"]
    code = res["market"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=hist["local_date"], y=hist["value"], mode="lines", name="Actual",
                             line={"color": MARKET_COLORS[code], "width": 2}))
    fig.add_trace(go.Scatter(x=[hist["local_date"].iloc[-1]] + list(fc["local_date"]),
                             y=[hist["value"].iloc[-1]] + list(fc["value"]), mode="lines+markers",
                             name=f"Forecast ({res['model_name']})",
                             line={"color": INK, "width": 2, "dash": "dash"}))
    fig.update_layout(title=f"{_name(code)}: next 7 days", xaxis_title="Day", yaxis_title=unit,
                      height=height, hovermode="x unified")
    return fig


def test_period(res: dict, unit: str = "USD/MWh") -> go.Figure:
    """Test set: actual vs model vs naive benchmark, day by day."""
    t = res["test_frame"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=t["local_date"], y=t["actual"], mode="lines", name="Actual",
                             line={"color": MARKET_COLORS[res["market"]], "width": 2}))
    fig.add_trace(go.Scatter(x=t["local_date"], y=t["model"], mode="lines", name=res["model_name"],
                             line={"color": INK, "width": 2, "dash": "dash"}))
    fig.add_trace(go.Scatter(x=t["local_date"], y=t["naive"], mode="lines", name="Naive: tomorrow = today",
                             line={"color": FIXED_COLOR, "width": 1.5, "dash": "dot"}))
    fig.update_layout(title=f"Test set: the last {len(t)} days, never seen in training",
                      xaxis_title="Day", yaxis_title=unit, height=380, hovermode="x unified")
    return fig


def predicted_vs_actual(res: dict, unit: str = "USD/MWh") -> go.Figure:
    """Scatter of predicted vs actual on the test set; points on the diagonal are perfect."""
    t = res["test_frame"]
    lo, hi = float(min(t["actual"].min(), t["model"].min())), float(max(t["actual"].max(), t["model"].max()))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[lo, hi], y=[lo, hi], mode="lines", name="Perfect forecast",
                             line={"color": FIXED_COLOR, "dash": "dash"}))
    fig.add_trace(go.Scatter(x=t["actual"], y=t["model"], mode="markers", name="Test days",
                             marker={"color": MARKET_COLORS[res["market"]], "size": 9},
                             hovertemplate="Actual %{x:,.1f}<br>Predicted %{y:,.1f}<extra></extra>"))
    fig.update_layout(title="Predicted vs actual (test set)", xaxis_title=f"Actual ({unit})",
                      yaxis_title=f"Predicted ({unit})", height=380)
    return fig


def model_errors(cmp: pd.DataFrame) -> go.Figure:
    """Grouped bars: RMSE on train vs test for each model. Train much better than test = overfitting."""
    fig = go.Figure()
    for split, color in [("train", "#9DB0CF"), ("test", NAVY)]:
        d = cmp[cmp["set"] == split]
        fig.add_trace(go.Bar(x=d["model"], y=d["rmse"], name=split.capitalize(), marker_color=color,
                             text=[f"{v:,.1f}" for v in d["rmse"]], textposition="outside"))
    fig.update_layout(title="Error of each model (RMSE, lower is better)", barmode="group", bargap=0.3,
                      yaxis_title="USD/MWh", height=380)
    return fig


# =========================================================================== types of day
def day_type_profiles(res: dict, unit: str = "USD/MWh") -> go.Figure:
    """One line per cluster centre: the typical 24-hour shape of each type of day."""
    centres = res["centres"]
    colors = day_type_colors(list(centres.index))
    fig = go.Figure()
    for name in centres.index:
        row = centres.loc[name]
        fig.add_trace(go.Scatter(x=list(row.index), y=row.values, mode="lines+markers", name=name,
                                 line={"color": colors[name], "width": 2.5}, marker={"size": 6}))
    fig.update_layout(title="The typical shape of each type of day (cluster centres)",
                      xaxis_title="Hour of the day (local time)",
                      yaxis_title=f"Price vs the day's average ({unit})", height=420)
    return fig


def day_type_share(res: dict) -> go.Figure:
    """Stacked bars in %: how often each market has each type of day (course 'en relativo' chart)."""
    share = res["share"]
    names = list(res["centres"].index)
    colors = day_type_colors(names)
    fig = go.Figure()
    for name in names:
        d = share[share["type"] == name]
        fig.add_trace(go.Bar(x=[_name(c) for c in d["market"]], y=d["share"], name=name,
                             marker_color=colors[name]))
    fig.update_layout(title="How often each market has each type of day", barmode="stack", bargap=0.35,
                      yaxis_title="% of days", height=420,
                      xaxis={"categoryorder": "array", "categoryarray": [_name(c) for c in MARKETS]})
    return fig


def day_type_donut(res: dict, code: str, height: int = 380) -> go.Figure:
    """Donut for one market: share of each type of day."""
    share = res["share"]
    d = share[share["market"] == code]
    names = list(res["centres"].index)
    colors = day_type_colors(names)
    by_type = dict(zip(d["type"], d["share"]))
    fig = go.Figure(go.Pie(labels=names, values=[by_type.get(n, 0) for n in names], hole=0.5, sort=False, direction="clockwise",
                           marker_colors=[colors[n] for n in names], textinfo="percent"))
    fig.update_layout(title=f"{_name(code)}: types of day", height=height)
    return fig


def elbow_chart(el: pd.DataFrame, k: int) -> go.Figure:
    """Elbow method: inertia for each k (course notebook, section 6.3)."""
    fig = go.Figure(go.Scatter(x=el["k"], y=el["inertia"], mode="lines+markers",
                               line={"color": NAVY, "width": 2}, marker={"size": 9}))
    sel = el[el["k"] == k]
    fig.add_trace(go.Scatter(x=sel["k"], y=sel["inertia"], mode="markers", name=f"k = {k}",
                             marker={"color": ORANGE, "size": 16}))
    fig.update_layout(title="Elbow method", xaxis_title="Number of types of day (k)",
                      yaxis_title="Inertia (distortion)", height=340, showlegend=False)
    return fig


def silhouette_chart(sil: pd.DataFrame, k: int) -> go.Figure:
    """Silhouette score for each k (higher = better separated groups)."""
    fig = go.Figure(go.Bar(x=sil["k"], y=sil["silhouette"],
                           marker_color=[ORANGE if v == k else "#9DB0CF" for v in sil["k"]],
                           text=[f"{v:.2f}" for v in sil["silhouette"]], textposition="outside"))
    fig.update_layout(title="Silhouette score", xaxis_title="Number of types of day (k)",
                      yaxis_title="Silhouette", height=340, bargap=0.3)
    return fig
