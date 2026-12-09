"""Plotly figure builders with one consistent dark theme."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .categorizer import ALL_CATEGORIES

PALETTE = ["#7C5CFF", "#22D3EE", "#F472B6", "#34D399", "#FBBF24", "#60A5FA", "#F87171", "#A78BFA",
           "#2DD4BF", "#FB923C", "#C084FC", "#4ADE80", "#38BDF8", "#E879F9", "#FACC15", "#94A3B8"]
CATEGORY_COLORS = {c: PALETTE[i % len(PALETTE)] for i, c in enumerate(ALL_CATEGORIES)}
BG, FG, GRID = "rgba(0,0,0,0)", "#E8ECF8", "rgba(255,255,255,0.07)"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def style(fig: go.Figure, height: int = 380, title: str | None = None, legend: bool = True) -> go.Figure:
    fig.update_layout(
        template="plotly_dark", height=height, paper_bgcolor=BG, plot_bgcolor=BG,
        font=dict(color=FG, family="Inter, Segoe UI, system-ui, -apple-system, sans-serif"),
        margin=dict(l=10, r=10, t=50 if title else 20, b=10),
        legend=dict(orientation="h", y=-0.2, x=0, bgcolor=BG), showlegend=legend,
        hoverlabel=dict(bgcolor="#1B2342", font_color=FG, bordercolor="#7C5CFF"),
    )
    if title:
        fig.update_layout(title=dict(text=title, x=0, font=dict(size=16)))
    fig.update_xaxes(gridcolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def _empty(msg: str = "No data for this selection") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(size=14, color="#94A3B8"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return style(fig, 260, legend=False)


def monthly_chart(summary: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=summary["label"], y=summary["spend"], name="Spent", marker_color="#7C5CFF",
                hovertemplate="%{x}<br>Spent ₹%{y:,.0f}<extra></extra>")
    fig.add_bar(x=summary["label"], y=summary["income"], name="Income", marker_color="#34D399",
                hovertemplate="%{x}<br>Income ₹%{y:,.0f}<extra></extra>")
    fig.add_scatter(x=summary["label"], y=summary["net"], name="Net savings", mode="lines+markers",
                    line=dict(color="#FBBF24", width=3), marker=dict(size=8),
                    hovertemplate="%{x}<br>Net ₹%{y:,.0f}<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.25)
    fig.update_yaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, 380, "Monthly spending vs income")


def category_donut(cat_df: pd.DataFrame) -> go.Figure:
    if cat_df.empty:
        return _empty()
    fig = go.Figure(go.Pie(
        labels=cat_df["category"], values=cat_df["total"], hole=0.62, sort=False,
        marker=dict(colors=[CATEGORY_COLORS.get(c, "#94A3B8") for c in cat_df["category"]],
                    line=dict(color="#0B1020", width=2)),
        textinfo="percent", hovertemplate="%{label}<br>₹%{value:,.0f} (%{percent})<extra></extra>"))
    fig.add_annotation(text=f"<b>₹{cat_df['total'].sum():,.0f}</b><br><span style='font-size:11px'>total spent</span>",
                       showarrow=False, font=dict(size=16))
    return style(fig, 400, "Where the money goes")


def daily_trend(spend: pd.DataFrame, start, end) -> go.Figure:
    days = pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize(), freq="D")
    s = spend.groupby(spend["date"].dt.normalize())["amount"].sum().reindex(days, fill_value=0.0)
    fig = go.Figure()
    fig.add_bar(x=s.index, y=s.values, name="Daily spend", marker_color="rgba(124,92,255,0.45)",
                hovertemplate="%{x|%d %b %Y}<br>₹%{y:,.0f}<extra></extra>")
    fig.add_scatter(x=s.index, y=s.rolling(7, min_periods=1).mean(), name="7-day average",
                    line=dict(color="#22D3EE", width=3), hovertemplate="7-day avg ₹%{y:,.0f}<extra></extra>")
    fig.update_yaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, 340, "Daily spending")


def weekday_heatmap(spend: pd.DataFrame) -> go.Figure:
    if spend.empty:
        return _empty()
    p = spend.pivot_table(index="weekday", columns="month", values="amount", aggfunc="sum", fill_value=0)
    p = p.reindex([d for d in WEEKDAYS if d in p.index])
    fig = go.Figure(go.Heatmap(
        z=p.values, x=[pd.Period(m).strftime("%b %y") for m in p.columns], y=p.index,
        colorscale=[[0, "#141B33"], [0.5, "#5B3FD1"], [1, "#F472B6"]],
        hovertemplate="%{y}, %{x}<br>₹%{z:,.0f}<extra></extra>", colorbar=dict(title="₹")))
    return style(fig, 340, "When you spend (weekday × month)", legend=False)


def stacked_category_by_month(spend: pd.DataFrame) -> go.Figure:
    if spend.empty:
        return _empty()
    p = spend.pivot_table(index="month", columns="category", values="amount", aggfunc="sum", fill_value=0)
    fig = go.Figure()
    for cat in p.sum().sort_values(ascending=False).index:
        fig.add_bar(x=[pd.Period(m).strftime("%b %y") for m in p.index], y=p[cat], name=cat,
                    marker_color=CATEGORY_COLORS.get(cat, "#94A3B8"),
                    hovertemplate=f"{cat}<br>%{{x}}: ₹%{{y:,.0f}}<extra></extra>")
    fig.update_layout(barmode="stack")
    fig.update_yaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, 420, "Spending by category, month by month")


def cumulative_compare(spend: pd.DataFrame, month: str, prev: str | None) -> go.Figure:
    fig = go.Figure()
    for m, color, dash in ((month, "#7C5CFF", "solid"), (prev, "#94A3B8", "dot")):
        if not m:
            continue
        g = spend[spend["month"] == m]
        dim = pd.Period(m).days_in_month
        daily = g.groupby(g["date"].dt.day)["amount"].sum().reindex(range(1, dim + 1), fill_value=0).cumsum()
        if m == month and len(g):  # don't draw a flat line past the last day of data
            daily = daily[daily.index <= g["date"].dt.day.max()]
        fig.add_scatter(x=daily.index, y=daily.values, name=pd.Period(m).strftime("%b %Y"), mode="lines",
                        line=dict(color=color, width=3, dash=dash),
                        hovertemplate="Day %{x}<br>₹%{y:,.0f}<extra></extra>")
    fig.update_xaxes(title="Day of month")
    fig.update_yaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, 340, "Cumulative spend: this month vs last")


def category_bar(cat_df: pd.DataFrame) -> go.Figure:
    if cat_df.empty:
        return _empty()
    d = cat_df.sort_values("total")
    fig = go.Figure(go.Bar(
        x=d["total"], y=d["category"], orientation="h",
        marker_color=[CATEGORY_COLORS.get(c, "#94A3B8") for c in d["category"]],
        text=[f"₹{v:,.0f}" for v in d["total"]], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}<br>₹%{x:,.0f}<extra></extra>"))
    fig.update_xaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, 420, "Total by category", legend=False)


def treemap(spend: pd.DataFrame) -> go.Figure:
    if spend.empty:
        return _empty()
    g = spend.groupby(["category", "merchant"])["amount"].sum().reset_index()
    labels, parents, values, colors = [], [], [], []
    for cat, sub in g.groupby("category"):
        labels.append(cat); parents.append(""); values.append(sub["amount"].sum())
        colors.append(CATEGORY_COLORS.get(cat, "#94A3B8"))
        for _, r in sub.iterrows():
            labels.append(f"{r['merchant']} ")  # trailing space keeps ids unique vs category names
            parents.append(cat); values.append(r["amount"]); colors.append(CATEGORY_COLORS.get(cat, "#94A3B8"))
    fig = go.Figure(go.Treemap(labels=labels, parents=parents, values=values, branchvalues="total",
                               marker=dict(colors=colors, line=dict(color="#0B1020", width=2)),
                               hovertemplate="%{label}<br>₹%{value:,.0f}<extra></extra>", textinfo="label+value"))
    return style(fig, 440, "Category → merchant treemap", legend=False)


def category_month_heatmap(spend: pd.DataFrame) -> go.Figure:
    if spend.empty:
        return _empty()
    p = spend.pivot_table(index="category", columns="month", values="amount", aggfunc="sum", fill_value=0)
    p = p.loc[p.sum(axis=1).sort_values(ascending=True).index]
    fig = go.Figure(go.Heatmap(
        z=p.values, x=[pd.Period(m).strftime("%b %y") for m in p.columns], y=p.index,
        colorscale=[[0, "#141B33"], [0.5, "#5B3FD1"], [1, "#22D3EE"]],
        hovertemplate="%{y} · %{x}<br>₹%{z:,.0f}<extra></extra>", colorbar=dict(title="₹")))
    return style(fig, 420, "Category × month heatmap", legend=False)


def top_expenses_bar(top: pd.DataFrame) -> go.Figure:
    if top.empty:
        return _empty()
    d = top.iloc[::-1]
    labels = [f"{r.date:%d %b} · {r.merchant}" for r in d.itertuples()]
    fig = go.Figure(go.Bar(
        x=d["amount"], y=labels, orientation="h",
        marker_color=[CATEGORY_COLORS.get(c, "#94A3B8") for c in d["category"]],
        text=[f"₹{v:,.0f}" for v in d["amount"]], textposition="outside", cliponaxis=False,
        customdata=d["category"], hovertemplate="%{y}<br>%{customdata}<br>₹%{x:,.0f}<extra></extra>"))
    fig.update_xaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, max(320, 26 * len(d) + 80), "Biggest single expenses", legend=False)


def merchants_bar(m: pd.DataFrame, by: str = "total", title: str = "Top merchants") -> go.Figure:
    if m.empty:
        return _empty()
    d = m.sort_values(by).tail(len(m))
    fig = go.Figure(go.Bar(
        x=d[by], y=d["merchant"], orientation="h",
        marker_color=[CATEGORY_COLORS.get(c, "#94A3B8") for c in d["category"]],
        text=[f"₹{v:,.0f}" if by == "total" else f"{v:,.0f}×" for v in d[by]], textposition="outside",
        cliponaxis=False, hovertemplate="%{y}<br>%{x:,.0f}<extra></extra>"))
    if by == "total":
        fig.update_xaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, max(320, 26 * len(d) + 80), title, legend=False)


def amount_hist(spend: pd.DataFrame) -> go.Figure:
    if spend.empty:
        return _empty()
    fig = go.Figure(go.Histogram(x=spend["amount"], nbinsx=40, marker_color="#7C5CFF",
                                 hovertemplate="₹%{x}<br>%{y} transactions<extra></extra>"))
    fig.update_xaxes(title="Transaction amount", tickprefix="₹")
    fig.update_yaxes(title="Count")
    return style(fig, 320, "How big are your payments?", legend=False)


def recurring_bar(rec: pd.DataFrame) -> go.Figure:
    if rec.empty:
        return _empty("No recurring payments detected")
    d = rec.sort_values("est_monthly")
    fig = go.Figure(go.Bar(
        x=d["est_monthly"], y=d["merchant"], orientation="h",
        marker_color=[CATEGORY_COLORS.get(c, "#94A3B8") for c in d["category"]],
        text=[f"₹{v:,.0f}/mo" for v in d["est_monthly"]], textposition="outside", cliponaxis=False,
        customdata=d["frequency"], hovertemplate="%{y} (%{customdata})<br>≈ ₹%{x:,.0f} per month<extra></extra>"))
    fig.update_xaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, max(300, 34 * len(d) + 90), "Estimated monthly cost of recurring payments", legend=False)


def recurring_timeline(debits: pd.DataFrame, merchants: list[str]) -> go.Figure:
    d = debits[debits["merchant"].isin(merchants)]
    if d.empty:
        return _empty()
    fig = go.Figure()
    for mer, g in d.groupby("merchant"):
        cat = g["category"].mode().iat[0]
        fig.add_scatter(x=g["date"], y=[mer] * len(g), mode="markers", name=mer, showlegend=False,
                        marker=dict(size=np.clip(g["amount"] ** 0.5 / 2.2, 8, 26), color=CATEGORY_COLORS.get(cat, "#94A3B8"),
                                    line=dict(color="#0B1020", width=1)),
                        customdata=g["amount"], hovertemplate=f"{mer}<br>%{{x|%d %b %Y}}<br>₹%{{customdata:,.0f}}<extra></extra>")
    return style(fig, max(300, 40 * d["merchant"].nunique() + 90), "Payment timeline (bubble size = amount)", legend=False)


def budget_bars(table: pd.DataFrame) -> go.Figure:
    if table.empty:
        return _empty("Set a budget to see it here")
    d = table.sort_values("pct")
    colors = d["status"].map({"Exceeded": "#F87171", "Warning": "#FBBF24", "On track": "#34D399"})
    fig = go.Figure()
    fig.add_bar(x=d["budget"], y=d["category"], orientation="h", name="Budget", marker_color="rgba(148,163,184,0.25)")
    fig.add_bar(x=d["spent"], y=d["category"], orientation="h", name="Spent", marker_color=colors,
                text=[f"{p:.0f}%" for p in d["pct"]], textposition="inside")
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(tickprefix="₹", tickformat=",.0f")
    return style(fig, max(300, 38 * len(d) + 90), "Budget vs actual")
