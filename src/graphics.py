"""Plotly figures. One function per chart, all sharing the same brand template.

Rules followed everywhere: colour follows the market (never its rank), fixed-tilt is
always grey and the tracker always orange, one y-axis per chart, thin marks and a
recessive grid.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

from .config import (FIXED_COLOR, GRID, INK, MARKET_COLORS, MARKETS, MUTED, NAVY, ORANGE,
                     TRACKER_COLOR)

FONT = "Inter, 'Segoe UI', Helvetica, Arial, sans-serif"

pio.templates["brand"] = go.layout.Template(
    layout=go.Layout(
        font={"family": FONT, "size": 13, "color": INK},
        paper_bgcolor="white",
        plot_bgcolor="white",
        colorway=[MARKET_COLORS[c] for c in MARKETS],
        margin={"l": 56, "r": 24, "t": 80, "b": 44},
        title={"font": {"size": 15, "color": INK}, "x": 0, "xanchor": "left", "xref": "paper",
               "y": 1, "yanchor": "top", "yref": "container", "pad": {"t": 14}},
        xaxis={"gridcolor": GRID, "linecolor": GRID, "zeroline": False, "tickfont": {"color": MUTED}},
        yaxis={"gridcolor": GRID, "linecolor": GRID, "zeroline": False, "tickfont": {"color": MUTED},
               "title": {"font": {"color": MUTED, "size": 12}}},
        legend={"orientation": "h", "y": 1.01, "yanchor": "bottom", "x": 0, "xanchor": "left",
                "font": {"color": MUTED}},
        hoverlabel={"bgcolor": "white", "bordercolor": GRID, "font": {"family": FONT, "color": INK}},
        hovermode="closest",
    )
)
pio.templates.default = "brand"


def _name(code: str) -> str:
    return MARKETS[code]["name"]


def empty(msg: str = "No data available") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font={"color": MUTED, "size": 14})
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


# =========================================================================== overview
def fig_uplift(econ: pd.DataFrame) -> go.Figure:
    """Extra revenue of a tracker per MWp and year, split into its two sources, by market."""
    e = econ.sort_values("uplift")
    names = [_name(c) for c in e["market"]]
    k = 1000
    fig = go.Figure()
    fig.add_trace(go.Bar(y=names, x=e["volume_effect"] / k, name="More energy", orientation="h",
                         marker={"color": NAVY, "cornerradius": 4},
                         hovertemplate="%{y}<br>More energy: %{x:,.1f}k USD/MWp/yr<extra></extra>"))
    fig.add_trace(go.Bar(y=names, x=e["shape_effect"] / k, name="Better-priced hours", orientation="h",
                         marker={"color": ORANGE, "cornerradius": 4},
                         hovertemplate="%{y}<br>Better-priced hours: %{x:,.1f}k USD/MWp/yr<extra></extra>"))
    fig.add_trace(go.Bar(y=names, x=e["opex_effect"] / k, name="Extra O&M", orientation="h",
                         marker={"color": FIXED_COLOR, "cornerradius": 4},
                         hovertemplate="%{y}<br>Extra O&M: %{x:,.1f}k USD/MWp/yr<extra></extra>"))
    right = (e[["volume_effect", "shape_effect"]].clip(lower=0).sum(axis=1)) / k
    fig.add_trace(go.Scatter(
        y=names, x=right, mode="text", showlegend=False, hoverinfo="skip",
        text=[f"  <b>net +{u/k:,.0f}k</b> · payback {p:,.1f}y" if p == p else f"  net {u/k:,.0f}k"
              for u, p in zip(e["uplift"], e["payback"])],
        textposition="middle right", textfont={"color": INK, "size": 12}))
    fig.update_layout(barmode="relative", bargap=0.35, height=360, margin={"l": 120, "r": 30, "t": 40},
                      xaxis_title="kUSD per MWp per year")
    fig.update_xaxes(range=[min(e["opex_effect"].min() / k * 1.3, 0), right.max() * 1.55])
    return fig


def fig_spark(values: list[float], color: str) -> go.Figure:
    fig = go.Figure(go.Scatter(y=values, mode="lines", line={"color": color, "width": 2},
                               fill="tozeroy", fillcolor="rgba(15,55,125,0.06)", hoverinfo="skip"))
    fig.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0}, height=48, showlegend=False)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


# =========================================================================== live prices
def fig_daily(daily: pd.DataFrame, markets: list[str], unit: str, fc: dict | None = None) -> go.Figure:
    """Daily average price per market; optional 7-day forecast with an 80% band."""
    if daily.empty or not markets:
        return empty("Select at least one market")
    fig = go.Figure()
    for code in markets:
        d = daily[daily["market"] == code]
        fig.add_trace(go.Scatter(
            x=d["local_date"], y=d["value"], name=_name(code), mode="lines",
            line={"color": MARKET_COLORS[code], "width": 2},
            hovertemplate=f"<b>{_name(code)}</b> %{{x|%d %b %Y}}<br>%{{y:,.1f}} {unit}<extra></extra>"))
    if fc is not None:
        f, code = fc["forecast"], fc["market"]
        color = MARKET_COLORS[code]
        fig.add_trace(go.Scatter(x=list(f["local_date"]) + list(f["local_date"][::-1]),
                                 y=list(f["hi"]) + list(f["lo"][::-1]), fill="toself",
                                 fillcolor="rgba(255,130,0,0.15)", line={"width": 0},
                                 hoverinfo="skip", showlegend=False))
        fig.add_trace(go.Scatter(x=f["local_date"], y=f["value"], name=f"{_name(code)} forecast",
                                 mode="lines+markers", line={"color": color, "width": 2, "dash": "dot"},
                                 marker={"size": 8},
                                 hovertemplate=f"Forecast %{{x|%d %b}}<br>%{{y:,.1f}} {unit}<extra></extra>"))
        fig.add_vline(x=f["local_date"].min(), line={"color": MUTED, "width": 1, "dash": "dot"})
    fig.update_layout(title="Daily average wholesale price", hovermode="x unified", height=380,
                      yaxis_title=unit)
    fig.update_xaxes(rangeslider={"visible": False})
    return fig


def fig_shape(shape: pd.DataFrame, code: str, unit: str) -> go.Figure:
    """Why trackers win: price by hour (top) vs fixed and tracker output by hour (bottom)."""
    if shape.empty:
        return empty()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                        row_heights=[0.55, 0.45],
                        subplot_titles=(f"Average price by hour ({unit})",
                                        "Solar output by hour (W per kWp)"))
    fig.add_trace(go.Scatter(x=shape["hour"], y=shape["price"], name="Price", mode="lines+markers",
                             line={"color": MARKET_COLORS[code], "width": 2}, marker={"size": 8},
                             hovertemplate=f"%{{x}}:00 · %{{y:,.1f}} {unit}<extra></extra>"), 1, 1)
    fig.add_trace(go.Scatter(x=shape["hour"], y=shape.get("fixed", 0), name="Fixed-tilt",
                             mode="lines", line={"color": FIXED_COLOR, "width": 2},
                             fill="tozeroy", fillcolor="rgba(140,150,168,0.18)",
                             hovertemplate="%{x}:00 · fixed %{y:,.0f} W/kWp<extra></extra>"), 2, 1)
    fig.add_trace(go.Scatter(x=shape["hour"], y=shape.get("tracker", 0), name="Single-axis tracker",
                             mode="lines", line={"color": TRACKER_COLOR, "width": 2},
                             fill="tonexty", fillcolor="rgba(255,130,0,0.18)",
                             hovertemplate="%{x}:00 · tracker %{y:,.0f} W/kWp<extra></extra>"), 2, 1)
    fig.update_xaxes(tickmode="array", tickvals=list(range(0, 24, 3)),
                     ticktext=[f"{h:02d}:00" for h in range(0, 24, 3)], row=2, col=1)
    fig.update_layout(height=500, hovermode="x unified", margin={"t": 110},
                      legend={"y": 1.12},
                      title=f"{_name(code)}: when the sun shines vs when power is worth more")
    for a in fig.layout.annotations:
        a.update(x=0, xanchor="left", font={"size": 12, "color": MUTED})
    return fig


def fig_heatmap(conv: pd.DataFrame, code: str, unit: str) -> go.Figure:
    g = conv[conv["market"] == code]
    if g.empty:
        return empty()
    pv = g.pivot_table(index="hour", columns="local_date", values="value", aggfunc="mean")
    fig = go.Figure(go.Heatmap(
        z=pv.values, x=pv.columns, y=pv.index,
        colorscale=[[0, "#F3F6FB"], [0.5, "#7C9BCB"], [1, NAVY]],
        colorbar={"title": {"text": unit, "side": "right"}, "thickness": 12, "outlinewidth": 0},
        hovertemplate="%{x|%d %b %Y} %{y}:00<br>%{z:,.1f} " + unit + "<extra></extra>"))
    fig.update_yaxes(title="Hour of day (local)", autorange="reversed", dtick=3)
    fig.update_layout(title=f"{_name(code)}: every hour of the last 12 months", height=380)
    return fig


# =========================================================================== tracker value
def fig_capture(econ: pd.DataFrame, unit: str) -> go.Figure:
    """Dumbbell: fixed-tilt vs tracker capture price per market, baseload as a tick."""
    e = econ.sort_values("capture_premium")
    names = [_name(c) for c in e["market"]]
    fig = go.Figure()
    for (_, r), n in zip(e.iterrows(), names):
        fig.add_trace(go.Scatter(x=[r["capture_fixed"], r["capture_tracker"]], y=[n, n], mode="lines",
                                 line={"color": GRID, "width": 6}, showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=e["baseload"], y=names, mode="markers", name="Baseload (all hours)",
                             marker={"symbol": "line-ns", "size": 18, "line": {"width": 2, "color": INK}},
                             hovertemplate="%{y}: baseload %{x:,.1f} " + unit + "<extra></extra>"))
    fig.add_trace(go.Scatter(x=e["capture_fixed"], y=names, mode="markers", name="Fixed-tilt",
                             marker={"size": 14, "color": FIXED_COLOR, "line": {"color": "white", "width": 2}},
                             hovertemplate="%{y}: fixed %{x:,.1f} " + unit + "<extra></extra>"))
    fig.add_trace(go.Scatter(x=e["capture_tracker"], y=names, mode="markers+text", name="Tracker",
                             text=[f"  {v:+,.1f}" for v in e["capture_premium"]], textposition="middle right",
                             textfont={"color": INK, "size": 12}, cliponaxis=False,
                             marker={"size": 14, "color": TRACKER_COLOR, "line": {"color": "white", "width": 2}},
                             hovertemplate="%{y}: tracker %{x:,.1f} " + unit + "<extra></extra>"))
    fig.update_layout(title=f"Solar capture price ({unit})<br><sup>label = tracker premium over "
                            "fixed-tilt</sup>", height=380, xaxis_title=unit, margin={"l": 110, "t": 96})
    return fig


def fig_waterfall(r: pd.Series) -> go.Figure:
    """Bridge of the tracker's extra net revenue vs fixed-tilt, kUSD per MWp per year."""
    k = 1000
    steps = [("More energy", r["volume_effect"] / k, "relative"),
             ("Better-priced hours", r["shape_effect"] / k, "relative"),
             ("Extra O&M", r["opex_effect"] / k, "relative"),
             ("Net uplift", r["uplift"] / k, "total")]
    fig = go.Figure(go.Waterfall(
        x=[s[0] for s in steps], y=[s[1] for s in steps], measure=[s[2] for s in steps],
        text=[f"{s[1]:+,.1f}" for s in steps], textposition="outside", textfont={"color": INK},
        connector={"line": {"color": GRID, "width": 1}},
        increasing={"marker": {"color": ORANGE}}, decreasing={"marker": {"color": FIXED_COLOR}},
        totals={"marker": {"color": NAVY}},
        hovertemplate="%{x}: %{y:,.1f} kUSD/MWp/yr<extra></extra>"))
    hi = (max(r["volume_effect"], 0) + max(r["shape_effect"], 0)) / k
    lo = min(0, r["uplift"] / k, r["shape_effect"] / k)
    fig.update_yaxes(title="kUSD per MWp per year", range=[lo * 1.3 - 1, hi * 1.2 + 1])
    fig.update_layout(title=f"{_name(r['market'])}: extra revenue of a tracker vs fixed-tilt "
                            f"(fixed earns {r['rev_fixed']/k:,.0f}k/MWp/yr)",
                      height=380, showlegend=False)
    return fig


def fig_value(econ: pd.DataFrame, capex_premium: float) -> go.Figure:
    """Value created per Wp (PV of the uplift) vs what the tracker costs extra."""
    e = econ.sort_values("value_per_wp", ascending=False)
    fig = go.Figure(go.Bar(
        x=[_name(c) for c in e["market"]], y=e["value_per_wp"] * 100,
        marker={"color": [MARKET_COLORS[c] for c in e["market"]], "cornerradius": 4},
        text=[f"<b>{v*100:,.1f}¢</b>" for v in e["value_per_wp"]],
        textposition="outside", textfont={"color": INK, "size": 13}, cliponaxis=False,
        customdata=e["payback"],
        hovertemplate="%{x}<br>Value created: %{y:,.1f} USc/Wp<br>Payback: %{customdata:.1f} yrs"
                      "<extra></extra>"))
    fig.add_hline(y=capex_premium * 100, line={"color": INK, "width": 2, "dash": "dash"})
    top = max(e["value_per_wp"].max(), capex_premium) * 100
    fig.update_yaxes(title="US cents per Wp", range=[min(0, e["value_per_wp"].min() * 100) * 1.2, top * 1.25])
    fig.update_layout(title=f"Value a tracker creates over its life<br><sup>vs its cost premium of "
                            f"{capex_premium*100:.1f}¢/Wp (dashed line)</sup>", height=380, bargap=0.45)
    return fig


# =========================================================================== drivers
def fig_indexed(df: pd.DataFrame, labels: dict[str, str], title: str, colors: dict[str, str]) -> go.Figure:
    """Lines rebased to 100 at the first common date (one axis for different units)."""
    if df.empty:
        return empty("Source temporarily unavailable")
    wide = df.pivot_table(index="date", columns="ticker", values="value").sort_index().ffill().dropna()
    if wide.empty:
        return empty()
    idx = wide / wide.iloc[0] * 100
    fig = go.Figure()
    for t in idx.columns:
        fig.add_trace(go.Scatter(x=idx.index, y=idx[t], name=labels.get(t, t), mode="lines",
                                 line={"color": colors.get(t, MUTED), "width": 2},
                                 customdata=wide[t],
                                 hovertemplate=f"{labels.get(t, t)}<br>%{{x|%d %b %Y}}: %{{y:.0f}} "
                                               "(level %{customdata:,.2f})<extra></extra>"))
    fig.add_hline(y=100, line={"color": GRID, "width": 1})
    fig.update_layout(title=title, height=360, yaxis_title=f"Index, {idx.index[0]:%d %b %Y} = 100",
                      hovermode="x unified")
    return fig
