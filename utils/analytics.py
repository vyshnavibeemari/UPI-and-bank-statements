"""All the number-crunching: KPIs, monthly summaries, recurring-payment detection, budgets."""
from __future__ import annotations

import numpy as np
import pandas as pd


def add_time_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["month"] = df["date"].dt.to_period("M").astype(str)
    df["weekday"] = df["date"].dt.day_name()
    return df


def split_flows(df: pd.DataFrame, excluded: list[str]):
    """(spend, income) after removing excluded categories (e.g. investments, self-transfers)."""
    d = df[~df["category"].isin(set(excluded))]
    return d[d["direction"] == "Debit"].copy(), d[d["direction"] == "Credit"].copy()


def headline(spend: pd.DataFrame, income: pd.DataFrame, start, end) -> dict:
    days = max((pd.Timestamp(end) - pd.Timestamp(start)).days + 1, 1)
    total, inc = float(spend["amount"].sum()), float(income["amount"].sum())
    return {
        "spend": total, "income": inc, "net": inc - total,
        "savings_rate": (inc - total) / inc if inc > 0 else np.nan,
        "avg_daily": total / days, "txns": len(spend), "days": days,
        "largest": float(spend["amount"].max()) if len(spend) else 0.0,
    }


def month_label(m: str) -> str:
    return pd.Period(m).strftime("%b %y")


def monthly_summary(spend: pd.DataFrame, income: pd.DataFrame, start, end) -> pd.DataFrame:
    months = pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq="M").astype(str)
    out = pd.DataFrame({"month": months})
    out["label"] = out["month"].map(month_label)
    out["spend"] = out["month"].map(spend.groupby("month")["amount"].sum()).fillna(0.0)
    out["income"] = out["month"].map(income.groupby("month")["amount"].sum()).fillna(0.0)
    out["net"] = out["income"] - out["spend"]
    out["savings_rate"] = np.where(out["income"] > 0, out["net"] / out["income"], np.nan)
    out["txns"] = out["month"].map(spend.groupby("month").size()).fillna(0).astype(int)
    if len(spend):
        top = (spend.groupby(["month", "category"])["amount"].sum().reset_index()
               .sort_values("amount", ascending=False).drop_duplicates("month").set_index("month")["category"])
        out["top_category"] = out["month"].map(top).fillna("—")
    else:
        out["top_category"] = "—"
    prev = out["spend"].shift(1)
    out["mom_change"] = np.where(prev > 0, out["spend"] / prev - 1, np.nan)
    return out


def category_summary(spend: pd.DataFrame) -> pd.DataFrame:
    if spend.empty:
        return pd.DataFrame(columns=["category", "total", "txns", "avg", "share", "per_month"])
    g = spend.groupby("category")["amount"].agg(total="sum", txns="size", avg="mean").reset_index()
    n_months = max(spend["month"].nunique(), 1)
    g["share"] = g["total"] / g["total"].sum()
    g["per_month"] = g["total"] / n_months
    return g.sort_values("total", ascending=False).reset_index(drop=True)


def merchant_summary(spend: pd.DataFrame) -> pd.DataFrame:
    if spend.empty:
        return pd.DataFrame(columns=["merchant", "category", "total", "txns", "avg"])
    cat = spend.groupby("merchant")["category"].agg(lambda s: s.mode().iat[0])
    g = spend.groupby("merchant")["amount"].agg(total="sum", txns="size", avg="mean").reset_index()
    g["category"] = g["merchant"].map(cat)
    return g.sort_values("total", ascending=False).reset_index(drop=True)


def unusual_spends(spend: pd.DataFrame, min_amount: float = 500, min_n: int = 8) -> pd.DataFrame:
    """Spends far above what's typical for their category (Tukey fence)."""
    parts = []
    for cat, g in spend.groupby("category"):
        if len(g) < min_n:
            continue
        q1, q3 = g["amount"].quantile([0.25, 0.75])
        thr = q3 + 1.5 * (q3 - q1)
        o = g[(g["amount"] > thr) & (g["amount"] >= min_amount)].copy()
        if len(o):
            o["typical"] = g["amount"].median()
            parts.append(o)
    if not parts:
        return pd.DataFrame(columns=list(spend.columns) + ["typical"])
    return pd.concat(parts).sort_values("amount", ascending=False)


# ----------------------------------------------------------------------------- recurring payments
FREQS = [("Weekly", 7, 2), ("Fortnightly", 14, 3), ("Monthly", 30.4, 5),
         ("Quarterly", 91, 9), ("Half-yearly", 182, 14), ("Yearly", 365, 20)]


def detect_recurring(debits: pd.DataFrame, min_occ: int = 3, amount_tol: float = 0.30, as_of=None) -> pd.DataFrame:
    """Find merchants paid at a regular cadence with a roughly stable amount."""
    cols = ["merchant", "category", "frequency", "typical", "avg_amount", "occurrences", "first", "last",
            "next_expected", "est_monthly", "confidence", "status"]
    if debits.empty:
        return pd.DataFrame(columns=cols)
    as_of = pd.Timestamp(as_of) if as_of is not None else debits["date"].max()
    rows = []
    for key, g in debits.groupby("merchant_key"):
        if not key or key == "unknown":
            continue
        daily = g.groupby(g["date"].dt.normalize())["amount"].sum().sort_index()
        if len(daily) < min_occ:
            continue
        gaps = daily.index.to_series().diff().dt.days.dropna().to_numpy(dtype=float)
        med = float(np.median(gaps))
        match = next(((n, nom, tol) for n, nom, tol in FREQS if abs(med - nom) <= tol), None)
        if match is None:
            continue
        name, nom, tol = match
        share = float((np.abs(gaps - nom) <= tol * 1.5).mean())
        if share < 0.6:
            continue
        amts = daily.to_numpy(dtype=float)
        cv = float(amts.std() / amts.mean()) if amts.mean() > 0 else 9.0
        if cv > amount_tol:
            continue
        conf = share * (1 - 0.5 * min(cv / max(amount_tol, 1e-9), 1.0))
        last = daily.index.max()
        rows.append({
            "merchant": g["merchant"].mode().iat[0],
            "category": g["category"].mode().iat[0],
            "frequency": name,
            "typical": float(np.median(amts)),
            "avg_amount": float(amts.mean()),
            "occurrences": int(len(daily)),
            "first": daily.index.min(),
            "last": last,
            "next_expected": last + pd.Timedelta(days=int(round(med))),
            "est_monthly": float(amts.mean() * 30.44 / nom),
            "confidence": conf,
            "status": "Active" if (as_of - last).days <= nom * 1.5 else "Lapsed?",
        })
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(rows).sort_values("est_monthly", ascending=False).reset_index(drop=True)[cols]


# ----------------------------------------------------------------------------- budgets
def budget_status(spend: pd.DataFrame, month: str, budgets: dict, total_budget: float,
                  warn_pct: float, data_end) -> tuple[pd.DataFrame, list[dict], dict]:
    """Compare a month's spend with budgets. Returns (per-category table, alerts, overall)."""
    per = pd.Period(month)
    m_start, m_end = per.start_time.normalize(), per.end_time.normalize()
    data_end = pd.Timestamp(data_end).normalize()
    factor = 1.0
    if m_start <= data_end < m_end:
        elapsed = (data_end - m_start).days + 1
        if elapsed >= 7:
            factor = per.days_in_month / elapsed
    in_progress = factor != 1.0

    m = spend[spend["month"] == month]
    spent_by_cat = m.groupby("category")["amount"].sum()
    rows, alerts = [], []
    for cat, b in budgets.items():
        if not b or b <= 0:
            continue
        s = float(spent_by_cat.get(cat, 0.0))
        pct = s / b * 100
        proj = s * factor
        status = "Exceeded" if pct > 100 else "Warning" if pct >= warn_pct else "On track"
        rows.append({"category": cat, "budget": float(b), "spent": s, "remaining": float(b) - s, "pct": pct,
                     "projected": proj, "status": status})
        if status == "Exceeded":
            alerts.append({"level": "danger", "title": f"{cat} budget exceeded",
                           "text": f"Spent {{s}} of {{b}} ({pct:.0f}%) — over by {{o}}.",
                           "vals": {"s": s, "b": float(b), "o": s - float(b)}})
        elif status == "Warning":
            alerts.append({"level": "warning", "title": f"{cat} nearing its limit",
                           "text": f"{pct:.0f}% used — {{s}} of {{b}}, {{r}} left.",
                           "vals": {"s": s, "b": float(b), "r": float(b) - s}})
        elif in_progress and proj > b:
            alerts.append({"level": "info", "title": f"{cat} on pace to overshoot",
                           "text": "At this rate you'll reach about {p} by month end (budget {b}).",
                           "vals": {"p": proj, "b": float(b)}})
    table = pd.DataFrame(rows, columns=["category", "budget", "spent", "remaining", "pct", "projected", "status"])

    total_spent = float(m["amount"].sum())
    overall = {"budget": float(total_budget or 0), "spent": total_spent, "pct": np.nan, "status": None,
               "projected": total_spent * factor}
    if total_budget and total_budget > 0:
        pct = total_spent / total_budget * 100
        overall["pct"] = pct
        overall["status"] = "Exceeded" if pct > 100 else "Warning" if pct >= warn_pct else "On track"
        if overall["status"] == "Exceeded":
            alerts.insert(0, {"level": "danger", "title": "Overall monthly budget exceeded",
                              "text": "Spent {s} of {b} ({pct:.0f}%) — over by {o}.".replace("{pct:.0f}", f"{pct:.0f}"),
                              "vals": {"s": total_spent, "b": float(total_budget), "o": total_spent - float(total_budget)}})
        elif overall["status"] == "Warning":
            alerts.insert(0, {"level": "warning", "title": "Overall budget nearly used",
                              "text": f"{pct:.0f}% used — " + "{s} of {b}, {r} left.",
                              "vals": {"s": total_spent, "b": float(total_budget), "r": float(total_budget) - total_spent}})
        elif in_progress and overall["projected"] > total_budget:
            alerts.insert(0, {"level": "info", "title": "On pace to overshoot the monthly budget",
                              "text": "Projected {p} by month end vs a budget of {b}.",
                              "vals": {"p": overall["projected"], "b": float(total_budget)}})
    return table, alerts, overall
