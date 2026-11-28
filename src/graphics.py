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
    cost = e["capex"] / 1e6 if "capex" in e else pd.Series(capex_premium, index=e.index)
    fig.add_trace(go.Scatter(x=[_name(c) for c in e["market"]], y=cost * 100, mode="markers",
                             name="Tracker cost premium", showlegend=False,
                             marker={"symbol": "line-ew", "size": 46, "line": {"width": 3, "color": INK}},
                             hovertemplate="%{x}<br>Cost premium: %{y:.1f} USc/Wp<extra></extra>"))
    top = max(e["value_per_wp"].max(), cost.max()) * 100
    fig.update_yaxes(title="US cents per Wp", range=[min(0, e["value_per_wp"].min() * 100) * 1.2, top * 1.25])
    fig.update_layout(title="Value a tracker creates over its life<br><sup>vs what it costs extra in each "
                            "market (black mark)</sup>", height=380, bargap=0.45, showlegend=False)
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


# =========================================================================== how it works
MATERIAL_COLORS = {"steel": "#5B6F8F", "aluminium": "#A9B4C4", "electronics": ORANGE}


def fig_materials(components: list[dict]) -> go.Figure:
    """Tonnes per MWp of every tracker component, coloured by material."""
    comp = [c for c in components if c["t_per_mwp"] > 0]
    comp = sorted(comp, key=lambda c: c["t_per_mwp"])
    fig = go.Figure()
    for kind, label in [("steel", "Steel"), ("aluminium", "Aluminium"), ("electronics", "Electronics")]:
        sub = [c for c in comp if c["kind"] == kind]
        if not sub:
            continue
        fig.add_trace(go.Bar(
            y=[c["name"] for c in sub], x=[c["t_per_mwp"] for c in sub], orientation="h", name=label,
            marker={"color": MATERIAL_COLORS[kind], "cornerradius": 4},
            text=[f"{c['t_per_mwp']:.1f} t" if c["t_per_mwp"] >= 0.1 else "<0.1 t" for c in sub],
            textposition="outside", textfont={"color": INK}, cliponaxis=False,
            customdata=[[c["material"], c["origin"]] for c in sub],
            hovertemplate="%{y}<br>%{customdata[0]} · %{x:.1f} t/MWp<br>Usually made in: %{customdata[1]}"
                          "<extra></extra>"))
    fig.update_layout(title="What a 1 MWp tracker is made of (tonnes)", height=360, barmode="stack",
                      margin={"l": 170, "r": 40}, xaxis_title="tonnes per MWp")
    fig.update_yaxes(categoryorder="array", categoryarray=[c["name"] for c in comp])
    return fig


# =========================================================================== batteries
def fig_battery_day(avg: pd.DataFrame, code: str, unit: str) -> go.Figure:
    """Average day: when the battery charges/discharges, and solar output lost to zero prices."""
    if avg.empty:
        return empty()
    colors = {"charge": NAVY, "discharge": ORANGE, "idle": "#D5DBE5"}
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1, row_heights=[0.55, 0.45],
                        subplot_titles=(f"Average price by hour ({unit}) · battery charges ■ navy, sells ■ orange",
                                        "Tracker output (W per kWp) · red = produced at zero or negative prices"))
    fig.add_trace(go.Bar(x=avg["hour"], y=avg["price"], marker={"color": avg["action"].map(colors),
                                                                 "cornerradius": 3},
                         customdata=avg["action"], showlegend=False,
                         hovertemplate="%{x}:00 · %{y:,.1f} " + unit + " · %{customdata}<extra></extra>"), 1, 1)
    lost = avg["tracker"] * avg["zero_share"]
    fig.add_trace(go.Bar(x=avg["hour"], y=avg["tracker"] - lost, name="Sold at a positive price",
                         marker={"color": "#F6C38A", "cornerradius": 3},
                         hovertemplate="%{x}:00 · sold %{y:,.0f} W/kWp<extra></extra>"), 2, 1)
    fig.add_trace(go.Bar(x=avg["hour"], y=lost, name="Produced at ≤ 0 price (curtailed)",
                         marker={"color": "#C0392B", "cornerradius": 3},
                         hovertemplate="%{x}:00 · at zero price %{y:,.0f} W/kWp<extra></extra>"), 2, 1)
    fig.update_layout(barmode="stack", height=500, margin={"t": 110}, legend={"y": 1.12}, bargap=0.15,
                      title=f"{_name(code)}: a battery's day")
    fig.update_xaxes(tickmode="array", tickvals=list(range(0, 24, 3)),
                     ticktext=[f"{h:02d}:00" for h in range(0, 24, 3)], row=2, col=1)
    for a in fig.layout.annotations:
        a.update(x=0, xanchor="left", font={"size": 12, "color": MUTED})
    return fig


def fig_battery_markets(bat: pd.DataFrame) -> go.Figure:
    """Annual arbitrage revenue per MW of battery, with payback as label."""
    e = bat.sort_values("revenue", ascending=False)
    fig = go.Figure(go.Bar(
        x=[_name(c) for c in e["market"]], y=e["revenue"] / 1000,
        marker={"color": [MARKET_COLORS[c] for c in e["market"]], "cornerradius": 4},
        text=[f"<b>{r/1000:,.0f}k</b><br>payback {p:,.0f}y" if p == p else f"<b>{r/1000:,.0f}k</b><br>no payback"
              for r, p in zip(e["revenue"], e["payback"])],
        textposition="outside", textfont={"color": INK}, cliponaxis=False,
        hovertemplate="%{x}<br>%{y:,.0f}k USD per MW per year<extra></extra>"))
    fig.update_layout(title="What a battery earns buying cheap and selling dear<br><sup>USD per MW of "
                            "battery per year, last 12 months</sup>", height=380, bargap=0.45,
                      yaxis_title="kUSD per MW per year")
    fig.update_yaxes(range=[0, e["revenue"].max() / 1000 * 1.3])
    return fig


def fig_curtailment(curt: pd.DataFrame) -> go.Figure:
    """Share of solar energy produced in zero-price hours: fixed-tilt vs tracker."""
    e = curt.sort_values("share_fixed")
    names = [_name(c) for c in e["market"]]
    fig = go.Figure()
    fig.add_trace(go.Bar(y=names, x=e["share_fixed"] * 100, name="Fixed-tilt", orientation="h",
                         marker={"color": FIXED_COLOR, "cornerradius": 4},
                         text=[f"{v:.1%}" for v in e["share_fixed"]], textposition="outside",
                         textfont={"color": INK}, cliponaxis=False,
                         hovertemplate="%{y}: %{x:.1f}% of fixed-tilt energy at ≤0 prices<extra></extra>"))
    fig.add_trace(go.Bar(y=names, x=e["share_tracker"] * 100, name="Tracker", orientation="h",
                         marker={"color": TRACKER_COLOR, "cornerradius": 4},
                         text=[f"{v:.1%}" for v in e["share_tracker"]], textposition="outside",
                         textfont={"color": INK}, cliponaxis=False,
                         hovertemplate="%{y}: %{x:.1f}% of tracker energy at ≤0 prices<extra></extra>"))
    fig.update_layout(title="Share of solar energy produced when the price is zero or negative",
                      barmode="group", height=380, margin={"l": 110}, xaxis_title="% of annual energy",
                      bargap=0.3)
    fig.update_xaxes(range=[0, max(e["share_fixed"].max(), 0.01) * 100 * 1.3])
    return fig


# =========================================================================== supply chain
COST_GROUPS = {
    "Factory in China": ("Materials (made in China)", NAVY),
    "Truck to Shanghai": ("Transport", "#56B4E9"),
    "Ocean freight": ("Transport", "#56B4E9"),
    "Port & customs": ("Transport", "#56B4E9"),
    "Truck to site": ("Transport", "#56B4E9"),
    "Import tariff": ("Import tariff", "#CC79A7"),
    "Site preparation": ("Site work & installation", ORANGE),
    "Installation": ("Site work & installation", ORANGE),
    "Commissioning": ("Site work & installation", ORANGE),
}


def fig_landed_cost(tab: pd.DataFrame) -> go.Figure:
    """Delivered-and-installed cost of a tracker per Wp, by cost group and market."""
    t = tab.assign(group=tab["step"].map(lambda s: COST_GROUPS[s][0]))
    g = t.groupby(["market", "group"], as_index=False)["cost"].sum()
    totals = g.groupby("market")["cost"].sum().sort_values()
    names = {c: _name(c) for c in totals.index}
    fig = go.Figure()
    seen = []
    for step, (grp, color) in COST_GROUPS.items():
        if grp in seen:
            continue
        seen.append(grp)
        sub = g[g["group"] == grp].set_index("market").reindex(totals.index).fillna(0)
        fig.add_trace(go.Bar(y=[names[c] for c in sub.index], x=sub["cost"] / 1e6 * 100, name=grp,
                             orientation="h", marker={"color": color, "cornerradius": 3},
                             hovertemplate="%{y} · " + grp + ": %{x:.2f} USc/Wp<extra></extra>"))
    fig.add_trace(go.Scatter(y=[names[c] for c in totals.index], x=totals / 1e6 * 100, mode="text",
                             text=[f"  <b>{v/1e4:.1f}¢/Wp</b>" for v in totals], textposition="middle right",
                             textfont={"color": INK}, showlegend=False, hoverinfo="skip", cliponaxis=False))
    fig.update_layout(barmode="stack", height=400, margin={"l": 110, "r": 60, "b": 100},
                      title="Made in China, delivered and installed<br><sup>US cents per Wp</sup>",
                      bargap=0.35,
                      legend={"y": -0.22, "yanchor": "top", "x": 0, "orientation": "h"})
    fig.update_xaxes(range=[0, totals.max() / 1e4 * 1.2])
    return fig


def fig_timeline(tab: pd.DataFrame, code: str) -> go.Figure:
    """Gantt chart of the door-to-door journey for one market."""
    t = tab[(tab["market"] == code) & (tab["days"] > 0)].copy()
    colors = [COST_GROUPS[s][1] for s in t["step"]]
    fig = go.Figure(go.Bar(
        y=t["step"], x=t["days"], base=t["start"], orientation="h",
        marker={"color": colors, "cornerradius": 4},
        text=[f"{d:.0f} d" for d in t["days"]], textposition="inside", insidetextanchor="middle",
        textfont={"color": "white"}, customdata=t[["detail", "cost"]],
        hovertemplate="%{y}<br>Day %{base:.0f} → %{x:.0f} days<br>%{customdata[0]}"
                      "<br>Cost: %{customdata[1]:,.0f} USD/MWp<extra></extra>"))
    total = int((t["start"] + t["days"]).max())
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(title=f"{_name(code)}: order to first kWh in ~{total} days", height=400,
                      xaxis_title="days since the order", margin={"l": 140}, showlegend=False)
    return fig


def fig_diesel(dz: pd.DataFrame) -> go.Figure:
    """Latest retail diesel price per market, USD per litre."""
    if dz.empty:
        return empty("Diesel data unavailable")
    e = dz.sort_values("usd", ascending=False)
    fig = go.Figure(go.Bar(
        x=[_name(c) for c in e["market"]], y=e["usd"],
        marker={"color": [MARKET_COLORS[c] for c in e["market"]], "cornerradius": 4},
        text=[f"<b>${u:.2f}</b><br>{p:,.2f} {MARKETS[c]['currency']}" for u, p, c in
              zip(e["usd"], e["price"], e["market"])],
        textposition="outside", textfont={"color": INK}, cliponaxis=False,
        customdata=[f"{d:%d %b %Y}" for d in pd.to_datetime(e["date"])],
        hovertemplate="%{x}: %{y:.2f} USD/L<br>price date %{customdata}<extra></extra>"))
    fig.update_layout(title="Diesel at the pump today (USD per litre)", height=360, bargap=0.45,
                      yaxis_title="USD per litre")
    fig.update_yaxes(range=[0, e["usd"].max() * 1.35])
    return fig


def fig_china_share(trade: pd.DataFrame, labels: dict[str, str]) -> go.Figure:
    """Heatmap: share of each market's imports that come from China, by product (latest year)."""
    if trade.empty:
        return empty("Trade data unavailable")
    year = int(trade["year"].max())
    t = trade[trade["year"] == year].pivot_table(index=["market", "hs"], columns="partner",
                                                 values="value_usd", aggfunc="sum").reset_index()
    t["share"] = t["China"] / t["World"]
    z = t.pivot(index="hs", columns="market", values="share").reindex(index=list(labels))
    v = t.pivot(index="hs", columns="market", values="China").reindex(index=list(labels))
    cols = [c for c in MARKETS if c in z.columns]
    z, v = z[cols], v[cols]
    text = [[f"<b>{z.iat[i, j]:.0%}</b><br>${v.iat[i, j]/1e6:,.0f}M" if z.iat[i, j] == z.iat[i, j] else ""
             for j in range(len(cols))] for i in range(len(z))]
    fig = go.Figure(go.Heatmap(
        z=z.values * 100, x=[_name(c) for c in cols], y=[labels[h] for h in z.index], text=text,
        texttemplate="%{text}", textfont={"size": 12},
        colorscale=[[0, "#F3F6FB"], [0.5, "#7C9BCB"], [1, NAVY]], zmin=0, zmax=100,
        colorbar={"title": {"text": "% from China", "side": "right"}, "thickness": 12, "outlinewidth": 0},
        hovertemplate="%{y} → %{x}<br>%{z:.0f}% of imports come from China<extra></extra>"))
    fig.update_layout(title=f"How much of what each market imports comes from China ({year}, UN Comtrade)",
                      height=320, margin={"l": 300})
    return fig


# =========================================================================== tracker designs
def fig_design_specs(types: dict, selected: str) -> go.Figure:
    """Small multiples: motors, posts, steel and maximum slope for every design."""
    metrics = [("drives", "Motors per MWp"), ("piles", "Posts per MWp"), ("steel", "Steel, t per MWp"),
               ("max_slope", "Max slope (%)")]
    codes = list(types)
    names = [types[c]["short"] for c in codes]
    fig = make_subplots(rows=1, cols=4, shared_yaxes=True, horizontal_spacing=0.04,
                        subplot_titles=[m[1] for m in metrics])
    for j, (key, label) in enumerate(metrics, start=1):
        vals = [types[c][key] for c in codes]
        fig.add_trace(go.Bar(y=names, x=vals, orientation="h", showlegend=False,
                             marker={"color": [ORANGE if c == selected else NAVY for c in codes],
                                     "cornerradius": 4},
                             text=[f"{v:g}" for v in vals], textposition="outside", cliponaxis=False,
                             textfont={"color": INK}, hovertemplate="%{y}: %{x:g} " + label + "<extra></extra>"),
                      1, j)
        fig.update_xaxes(range=[0, max(vals) * 1.35], showticklabels=False, row=1, col=j)
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(height=300, margin={"l": 110, "t": 60, "r": 20, "b": 20}, bargap=0.35,
                      title="The four designs side by side (selected design in orange)")
    for a in fig.layout.annotations:
        a.update(font={"size": 12, "color": MUTED})
    return fig


def fig_design_fit(cmp: pd.DataFrame, types: dict) -> go.Figure:
    """Value of each design vs 1P single-row in every market (kUSD per MWp, NPV), best marked."""
    base = cmp[cmp["design"] == "1P-SR"].set_index("market")["npv"]
    c = cmp.assign(delta=cmp["npv"] - cmp["market"].map(base))
    codes = list(types)
    markets = [m for m in MARKETS if m in set(c["market"])]
    z, text = [], []
    for d in codes:
        row, trow = [], []
        for m in markets:
            r = c[(c["design"] == d) & (c["market"] == m)].iloc[0]
            if not r["feasible"]:
                row.append(None); trow.append("✕ too steep")
            else:
                row.append(r["delta"] / 1000)
                trow.append(("★ " if r["best"] else "") + ("base" if d == "1P-SR" else f"{r['delta']/1000:+,.1f}k"))
        z.append(row); text.append(trow)
    lim = max(abs(v) for row in z for v in row if v is not None) or 1
    fig = go.Figure(go.Heatmap(
        z=z, x=[_name(m) for m in markets], y=[types[d]["short"] for d in codes], text=text,
        texttemplate="%{text}", textfont={"size": 13}, zmid=0, zmin=-lim, zmax=lim,
        colorscale=[[0, NAVY], [0.5, "#EEF0F4"], [1, ORANGE]], xgap=3, ygap=3,
        colorbar={"title": {"text": "kUSD/MWp", "side": "right"}, "thickness": 12, "outlinewidth": 0},
        hovertemplate="%{y} in %{x}<br>%{z:+,.1f}k USD per MWp vs 1P single-row (NPV)<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(title="Which design creates most value in each market?<br><sup>NPV vs 1P single-row, "
                            "kUSD per MWp · ★ best feasible design · ✕ land too steep for linked rows</sup>",
                      height=330, margin={"l": 120, "t": 80})
    return fig
