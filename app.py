"""Spend Lens — a private UPI & bank spending dashboard.

Run with:  streamlit run app.py
All processing happens locally in this Python process. Nothing is uploaded anywhere.
"""
from __future__ import annotations

import html
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from utils import analytics, categorizer, charts, parser
from utils.formatting import inr, inr_compact

APP_DIR = Path(__file__).parent
SAMPLE_DIR = APP_DIR / "sample_data"
BUDGET_FILE = APP_DIR / "budgets.json"
RULES_FILE = APP_DIR / "custom_rules.json"
SAMPLES = {"bank": SAMPLE_DIR / "sample_bank_statement.csv", "app": SAMPLE_DIR / "sample_upi_app_export.csv"}

st.set_page_config(page_title="Spend Lens · UPI & Bank Dashboard", page_icon="💸", layout="wide",
                   initial_sidebar_state="expanded")

CSS = """
<style>
.block-container {padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1400px;}
header[data-testid="stHeader"] {background: transparent;}
[data-testid="stSidebar"] {background: linear-gradient(180deg,#141B33 0%,#0E1428 100%); border-right: 1px solid rgba(255,255,255,.06);}
.hero {padding: 1.4rem 1.6rem; border-radius: 20px; margin-bottom: 1.1rem;
  background: radial-gradient(1200px 300px at 0% 0%, rgba(124,92,255,.35), transparent 60%),
              radial-gradient(900px 300px at 100% 0%, rgba(34,211,238,.22), transparent 60%), #141B33;
  border: 1px solid rgba(255,255,255,.08);}
.hero h1 {margin: 0; font-size: 2rem; letter-spacing: -.02em;}
.hero p {margin: .35rem 0 0 0; color: #AAB4D4; font-size: .98rem;}
.pill {display:inline-block; padding: .18rem .65rem; border-radius: 999px; font-size: .75rem; margin-right:.4rem;
  background: rgba(52,211,153,.12); color:#34D399; border:1px solid rgba(52,211,153,.35);}
.kpi {position: relative; padding: 1rem 1.1rem; border-radius: 16px; background: #141B33; overflow: hidden;
  border: 1px solid rgba(255,255,255,.07); height: 100%;}
.kpi:before {content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background: var(--accent);}
.kpi-label {color:#94A3B8; font-size:.78rem; text-transform: uppercase; letter-spacing:.06em;}
.kpi-value {font-size: 1.65rem; font-weight: 700; margin: .15rem 0; letter-spacing:-.02em;}
.kpi-sub {color:#94A3B8; font-size:.8rem; min-height: 1.1rem;}
.delta {font-weight:600; margin-right:.3rem;} .delta.good{color:#34D399;} .delta.bad{color:#F87171;}
.alert {padding:.7rem 1rem; border-radius:12px; margin-bottom:.5rem; border:1px solid; display:flex; gap:.6rem; flex-wrap:wrap; align-items:baseline;}
.alert b {margin-right:.3rem;}
.alert.danger {background: rgba(248,113,113,.10); border-color: rgba(248,113,113,.45);}
.alert.warning {background: rgba(251,191,36,.10); border-color: rgba(251,191,36,.45);}
.alert.info {background: rgba(96,165,250,.10); border-color: rgba(96,165,250,.45);}
.alert.ok {background: rgba(52,211,153,.10); border-color: rgba(52,211,153,.45);}
.bbar {margin-bottom: .85rem;} .bhead {display:flex; justify-content:space-between; font-size:.88rem; margin-bottom:.3rem;}
.bhead span:last-child {color:#AAB4D4;}
.btrack {height: 10px; border-radius: 999px; background: rgba(255,255,255,.08); overflow:hidden;}
.bfill {height: 100%; border-radius: 999px;}
.card {padding: 1rem 1.2rem; border-radius: 16px; background:#141B33; border:1px solid rgba(255,255,255,.07);}
.stTabs [data-baseweb="tab-list"] {gap: .25rem; flex-wrap: wrap;}
.stTabs [data-baseweb="tab"] {border-radius: 10px 10px 0 0; padding: .55rem 1rem;}
h2, h3 {letter-spacing: -.01em;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ----------------------------------------------------------------------------- helpers
def esc(x) -> str:
    return html.escape(str(x))


def kpi(label, value, sub="", accent="#7C5CFF", delta=None, inverse=False) -> str:
    d = ""
    if delta is not None and delta == delta and np.isfinite(delta):
        up = delta > 0
        good = (not up) if inverse else up
        d = f'<span class="delta {"good" if good else "bad"}">{"▲" if up else "▼"} {abs(delta) * 100:.0f}%</span>'
    return (f'<div class="kpi" style="--accent:{accent}"><div class="kpi-label">{esc(label)}</div>'
            f'<div class="kpi-value">{esc(value)}</div><div class="kpi-sub">{d}{esc(sub)}</div></div>')


def render_alert(a: dict):
    vals = {k: inr(v) for k, v in a.get("vals", {}).items()}
    text = a["text"].format(**vals)
    icon = {"danger": "🚨", "warning": "⚠️", "info": "📈", "ok": "✅"}[a["level"]]
    st.markdown(f'<div class="alert {a["level"]}"><span>{icon}</span><b>{esc(a["title"])}</b><span>{esc(text)}</span></div>',
                unsafe_allow_html=True)


def show_df(df, **kw):
    """st.dataframe stretched to full width on both old and new Streamlit versions."""
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, hide_index=True, **kw)


def chart(fig, key):
    st.plotly_chart(fig, key=key)


def load_json(path: Path) -> dict | list | None:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except (OSError, ValueError):
        return None


# ----------------------------------------------------------------------------- state
def init_state():
    ss = st.session_state
    if ss.get("_init"):
        return
    ss["_init"] = True
    ss.setdefault("sample", None)
    saved = load_json(BUDGET_FILE) or {}
    ss["budget_total"] = int(saved.get("total", 0))
    ss["warn_pct"] = int(saved.get("warn_pct", 80))
    for cat in categorizer.SPEND_CATEGORIES:
        ss[f"budget_{cat}"] = int(saved.get("categories", {}).get(cat, 0))
    rules = load_json(RULES_FILE)
    ss["custom_rules"] = rules if isinstance(rules, list) else []


def set_sample(kind):
    st.session_state["sample"] = kind


def save_budgets():
    ss = st.session_state
    data = {"total": ss["budget_total"], "warn_pct": ss["warn_pct"],
            "categories": {c: ss[f"budget_{c}"] for c in categorizer.SPEND_CATEGORIES if ss[f"budget_{c}"] > 0}}
    BUDGET_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    st.toast("Budgets saved to budgets.json (on this computer)", icon="💾")


def suggest_budgets():
    ss = st.session_state
    avg = ss.get("_avg_by_cat", {})
    for cat in categorizer.SPEND_CATEGORIES:
        v = avg.get(cat, 0.0)
        ss[f"budget_{cat}"] = int(math.ceil(v * 1.10 / 100.0) * 100) if v > 0 else 0
    ss["budget_total"] = int(math.ceil(ss.get("_avg_total", 0.0) * 1.10 / 500.0) * 500)


def clear_budgets():
    ss = st.session_state
    for cat in categorizer.SPEND_CATEGORIES:
        ss[f"budget_{cat}"] = 0
    ss["budget_total"] = 0


def add_rule():
    ss = st.session_state
    kw = ss.get("rule_kw", "").strip()
    if not kw:
        return
    ss["custom_rules"] = [r for r in ss["custom_rules"] if r["keyword"].lower() != kw.lower()]
    ss["custom_rules"].append({"keyword": kw, "category": ss["rule_cat"]})
    RULES_FILE.write_text(json.dumps(ss["custom_rules"], indent=2), encoding="utf-8")
    ss["rule_kw"] = ""


def remove_rules():
    ss = st.session_state
    gone = set(ss.get("rules_to_remove", []))
    ss["custom_rules"] = [r for r in ss["custom_rules"] if r["keyword"] not in gone]
    RULES_FILE.write_text(json.dumps(ss["custom_rules"], indent=2), encoding="utf-8")
    ss["rules_to_remove"] = []


init_state()
ss = st.session_state


@st.cache_data(show_spinner=False)
def cached_read(data: bytes) -> pd.DataFrame:
    return parser.read_raw(data)


# ----------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("## 💸 Spend Lens")
    st.markdown('<span class="pill">🔒 100% local</span><span class="pill">No cloud</span>', unsafe_allow_html=True)
    st.caption("Your statements are processed in memory on this computer and never leave it.")
    uploaded = st.file_uploader("Upload bank / UPI statement(s)", type=["csv", "txt"], accept_multiple_files=True,
                                help="Any CSV with a date, a description and an amount (or debit/credit columns). "
                                     "You can upload several files (e.g. bank + UPI app).")
    c1, c2 = st.columns(2)
    c1.button("Sample: bank", on_click=set_sample, args=("bank",), key="sb_bank")
    c2.button("Sample: UPI app", on_click=set_sample, args=("app",), key="sb_app")
    with st.expander("Parsing options"):
        dayfirst = st.checkbox("Dates are DD/MM/YYYY", value=True,
                               help="Indian statements are day-first. Untick for MM/DD/YYYY files.")
        amount_mode = st.selectbox("Amount sign (single-column files)",
                                   ["auto", "positive_is_expense", "positive_is_income"],
                                   format_func={"auto": "Auto-detect",
                                                "positive_is_expense": "Positive = money out",
                                                "positive_is_income": "Positive = money in"}.get)
        dedupe = st.checkbox("Drop duplicate rows across files", value=False,
                             help="Removes rows with identical date, amount, direction and description.")


def get_sources():
    srcs = [(f.name, f.getvalue()) for f in (uploaded or [])]
    if not srcs and ss.get("sample") in SAMPLES:
        p = SAMPLES[ss["sample"]]
        if p.exists():
            srcs = [(p.name, p.read_bytes())]
    return srcs


def landing():
    st.markdown('<div class="hero"><h1>Spend Lens</h1><p>A private dashboard for your UPI &amp; bank spending. '
                'Upload a statement CSV to see categories, monthly trends, biggest expenses, recurring payments '
                'and budget alerts — all computed locally.</p></div>', unsafe_allow_html=True)
    cols = st.columns(3)
    feats = [("📂", "Drop in any CSV", "Bank statements (HDFC, SBI, ICICI, Axis…) and UPI-app exports. Columns are auto-detected."),
             ("🧠", "Smart categories", "UPI narrations are parsed into merchants and categorised. Teach it your own rules."),
             ("🎯", "Budgets & alerts", "Set monthly limits per category and get warned before you overshoot.")]
    for col, (ic, t, d) in zip(cols, feats):
        col.markdown(f'<div class="card"><div style="font-size:1.6rem">{ic}</div><b>{t}</b><br>'
                     f'<span style="color:#94A3B8;font-size:.9rem">{d}</span></div>', unsafe_allow_html=True)
    st.write("")
    a, b, _ = st.columns([1, 1, 2])
    a.button("▶ Try sample bank statement", on_click=set_sample, args=("bank",), key="lp_bank")
    b.button("▶ Try sample UPI-app export", on_click=set_sample, args=("app",), key="lp_app")
    with st.expander("What CSV format works?"):
        st.markdown("""
- **Required:** a *date* column, a *description/narration* column, and either one *amount* column
  (with a Dr/Cr/Type column or negative numbers for expenses) **or** separate *Debit/Withdrawal* and *Credit/Deposit* columns.
- Optional: balance and status columns (failed transactions are ignored automatically).
- Lines above the header (account details) and footer totals are skipped. If a column is guessed wrong you can fix it in **Column mapping**.
- Spreadsheet (XLS/XLSX) or PDF statement? Open it and *Save As → CSV* first.
""")


sources = get_sources()
if not sources:
    landing()
    st.stop()

# ----------------------------------------------------------------------------- load + normalise
frames, all_warnings = [], []
for name, data in sources:
    try:
        raw = cached_read(data)
    except parser.ParseError as e:
        st.error(f"**{name}**: {e}")
        continue
    detected = parser.detect_columns(raw)
    with st.expander(f"🧩 Column mapping — {name}  ({len(raw):,} rows)", expanded=False):
        st.caption("Auto-detected. Change a selection if something looks wrong.")
        mapping, opts = {}, ["— none —"] + list(raw.columns)
        grid = st.columns(4)
        for i, (role, label) in enumerate([("date", "Date"), ("description", "Description"), ("debit", "Debit / Withdrawal"),
                                           ("credit", "Credit / Deposit"), ("amount", "Amount (single column)"),
                                           ("type", "Dr/Cr / Type"), ("balance", "Balance"), ("status", "Status")]):
            default = opts.index(detected[role]) if detected.get(role) in opts else 0
            pick = grid[i % 4].selectbox(label, opts, index=default, key=f"map_{name}_{role}")
            mapping[role] = None if pick == "— none —" else pick
        st.dataframe(raw.head(8), hide_index=True)
    try:
        part, w = parser.standardize(raw, mapping, dayfirst=dayfirst, amount_mode=amount_mode, source=name)
    except parser.ParseError as e:
        st.error(f"**{name}**: {e}")
        continue
    frames.append(part)
    all_warnings += [f"{name}: {x}" for x in w]

if not frames:
    st.stop()

df = pd.concat(frames, ignore_index=True)
if dedupe and len(frames) > 1:
    before = len(df)
    df = df.drop_duplicates(subset=["date", "amount", "direction", "description"])
    if before - len(df):
        all_warnings.append(f"Removed {before - len(df)} duplicate row(s) across files.")
df = df.sort_values("date", kind="stable").reset_index(drop=True)
df = categorizer.enrich(df, ss["custom_rules"])
df = analytics.add_time_columns(df)

# ----------------------------------------------------------------------------- sidebar filters
with st.sidebar:
    st.divider()
    st.markdown("### Filters")
    dmin, dmax = df["date"].min().date(), df["date"].max().date()
    rng = st.date_input("Date range", value=(dmin, dmax), min_value=dmin, max_value=dmax)
    if isinstance(rng, (tuple, list)):
        start_d = rng[0]
        end_d = rng[1] if len(rng) > 1 else rng[0]
    else:
        start_d = end_d = rng
    excluded = st.multiselect("Exclude from spend & income", categorizer.ALL_CATEGORIES,
                              default=categorizer.DEFAULT_EXCLUDED,
                              help="Investments and transfers between your own accounts aren't really “spending”.")
    st.caption(f"{len(df):,} transactions loaded · {dmin:%d %b %Y} → {dmax:%d %b %Y}")

start, end = pd.Timestamp(start_d), pd.Timestamp(end_d)
view = df[(df["date"] >= start) & (df["date"] < end + pd.Timedelta(days=1))]
spend, income = analytics.split_flows(view, excluded)

st.markdown(f'<div class="hero"><h1>Spend Lens</h1><p>{start:%d %b %Y} → {end:%d %b %Y} · '
            f'{len(view):,} transactions · {esc(", ".join(n for n, _ in sources))}</p></div>', unsafe_allow_html=True)
for w in all_warnings:
    st.warning(w, icon="⚠️")

if spend.empty:
    st.info("No spending found in this date range (after exclusions). Adjust the filters in the sidebar.")
    st.stop()

# derived data shared by several tabs
head = analytics.headline(spend, income, start, end)
msum = analytics.monthly_summary(spend, income, start, end)
csum = analytics.category_summary(spend)
n_months = max(spend["month"].nunique(), 1)
ss["_avg_by_cat"] = (spend.groupby("category")["amount"].sum() / n_months).to_dict()
ss["_avg_total"] = head["spend"] / n_months
latest_month = spend["month"].max()
budgets = {c: ss[f"budget_{c}"] for c in categorizer.SPEND_CATEGORIES}

tabs = st.tabs(["📊 Overview", "📅 Monthly", "🗂️ Categories", "💸 Biggest expenses", "🔁 Recurring",
                "🎯 Budgets", "🧾 Transactions"])

# ============================================================================= OVERVIEW
with tabs[0]:
    table, alerts, overall = analytics.budget_status(spend, latest_month, budgets, ss["budget_total"],
                                                     ss["warn_pct"], view["date"].max())
    has_budget = ss["budget_total"] > 0 or any(v > 0 for v in budgets.values())
    if has_budget:
        st.markdown(f"##### 🔔 Budget alerts · {analytics.month_label(latest_month)}")
        if alerts:
            for a in alerts:
                render_alert(a)
        else:
            render_alert({"level": "ok", "title": "All good", "text": "You're within every budget this month."})
    else:
        st.info("💡 Set monthly budgets in the **🎯 Budgets** tab to get alerts here.")

    k = st.columns(5)
    sr = head["savings_rate"]
    k[0].markdown(kpi("Total spent", inr_compact(head["spend"]), f"{head['txns']:,} payments", "#7C5CFF"), unsafe_allow_html=True)
    k[1].markdown(kpi("Total income", inr_compact(head["income"]), "money received", "#34D399"), unsafe_allow_html=True)
    k[2].markdown(kpi("Net savings", inr_compact(head["net"]),
                      f"{sr * 100:.0f}% of income" if sr == sr else "no income found",
                      "#FBBF24" if head["net"] >= 0 else "#F87171"), unsafe_allow_html=True)
    k[3].markdown(kpi("Avg per day", inr_compact(head["avg_daily"]), f"over {head['days']} days", "#22D3EE"), unsafe_allow_html=True)
    k[4].markdown(kpi("Largest expense", inr_compact(head["largest"]), "single payment", "#F472B6"), unsafe_allow_html=True)
    st.write("")

    l, r = st.columns([3, 2])
    with l:
        chart(charts.monthly_chart(msum), "ov_monthly")
    with r:
        chart(charts.category_donut(csum), "ov_donut")
    l, r = st.columns([3, 2])
    with l:
        chart(charts.daily_trend(spend, start, end), "ov_daily")
    with r:
        chart(charts.weekday_heatmap(spend), "ov_weekday")

# ============================================================================= MONTHLY
with tabs[1]:
    months = list(msum["month"][::-1])
    sel = st.selectbox("Month", months, format_func=analytics.month_label, key="month_sel")
    prev = str(pd.Period(sel) - 1)
    cur = msum[msum["month"] == sel].iloc[0]
    pr = msum[msum["month"] == prev]
    d_sp = (cur["spend"] / pr.iloc[0]["spend"] - 1) if len(pr) and pr.iloc[0]["spend"] > 0 else None
    d_in = (cur["income"] / pr.iloc[0]["income"] - 1) if len(pr) and pr.iloc[0]["income"] > 0 else None
    sp_m = spend[spend["month"] == sel]
    k = st.columns(4)
    k[0].markdown(kpi("Spent", inr_compact(cur["spend"]), "vs last month" if d_sp is not None else f"{int(cur['txns'])} payments",
                      "#7C5CFF", delta=d_sp, inverse=True), unsafe_allow_html=True)
    k[1].markdown(kpi("Income", inr_compact(cur["income"]), "vs last month" if d_in is not None else "",
                      "#34D399", delta=d_in), unsafe_allow_html=True)
    k[2].markdown(kpi("Net", inr_compact(cur["net"]),
                      f"{cur['savings_rate'] * 100:.0f}% saved" if cur["savings_rate"] == cur["savings_rate"] else "",
                      "#FBBF24" if cur["net"] >= 0 else "#F87171"), unsafe_allow_html=True)
    k[3].markdown(kpi("Top category", cur["top_category"],
                      inr_compact(sp_m.groupby("category")["amount"].sum().max()) if len(sp_m) else "", "#22D3EE"),
                  unsafe_allow_html=True)
    st.write("")
    l, r = st.columns(2)
    with l:
        chart(charts.cumulative_compare(spend, sel, prev if len(pr) else None), "mo_cum")
    with r:
        chart(charts.category_donut(analytics.category_summary(sp_m)), "mo_donut")
    chart(charts.stacked_category_by_month(spend), "mo_stack")
    st.markdown("##### Month-by-month table")
    show_df(msum[["label", "spend", "income", "net", "savings_rate", "mom_change", "txns", "top_category"]]
            .assign(savings_rate=lambda d: d["savings_rate"] * 100, mom_change=lambda d: d["mom_change"] * 100)
            .iloc[::-1],
            column_config={"label": "Month", "spend": st.column_config.NumberColumn("Spent", format="₹%.0f"),
                           "income": st.column_config.NumberColumn("Income", format="₹%.0f"),
                           "net": st.column_config.NumberColumn("Net", format="₹%.0f"),
                           "savings_rate": st.column_config.NumberColumn("Savings rate", format="%.0f%%"),
                           "mom_change": st.column_config.NumberColumn("Spend vs prev. month", format="%+.0f%%"),
                           "txns": "Payments", "top_category": "Top category"})
    if len(msum) > 1:
        st.caption("The first and last month may be partial, which can make them look smaller than they really are.")

# ============================================================================= CATEGORIES
with tabs[2]:
    l, r = st.columns([3, 2])
    with l:
        chart(charts.category_bar(csum), "ca_bar")
    with r:
        show_df(csum.assign(share=csum["share"] * 100),
                column_config={"category": "Category", "total": st.column_config.NumberColumn("Total", format="₹%.0f"),
                               "txns": "Payments", "avg": st.column_config.NumberColumn("Avg", format="₹%.0f"),
                               "share": st.column_config.ProgressColumn("Share", format="%.0f%%", min_value=0, max_value=100),
                               "per_month": st.column_config.NumberColumn("Per month", format="₹%.0f")},
                height=420)
    l, r = st.columns(2)
    with l:
        chart(charts.treemap(spend), "ca_tree")
    with r:
        chart(charts.category_month_heatmap(spend), "ca_heat")

    st.markdown("##### 🔎 Drill into a category")
    cats_present = list(csum["category"])
    dcat = st.selectbox("Category", cats_present, key="drill_cat")
    dsub = spend[spend["category"] == dcat]
    l, r = st.columns([2, 3])
    with l:
        chart(charts.merchants_bar(analytics.merchant_summary(dsub).head(10), "total", f"Top merchants · {dcat}"), "ca_drill")
    with r:
        show_df(dsub.sort_values("date", ascending=False)[["date", "merchant", "amount", "description"]],
                column_config={"date": st.column_config.DateColumn("Date", format="DD MMM YYYY"),
                               "merchant": "Merchant", "amount": st.column_config.NumberColumn("Amount", format="₹%.0f"),
                               "description": "Original description"}, height=360)

    with st.expander("🧠 Teach the categorizer (custom rules)"):
        others = analytics.merchant_summary(spend[spend["category"] == "Others"]).head(10)
        if len(others):
            st.caption("Biggest merchants still in **Others** — create a rule for them:")
            show_df(others[["merchant", "total", "txns"]],
                    column_config={"merchant": "Merchant", "total": st.column_config.NumberColumn("Total", format="₹%.0f"), "txns": "Payments"})
        a, b, c = st.columns([2, 2, 1])
        a.text_input("If the description or merchant contains…", key="rule_kw", placeholder="e.g. rahul, sharma tea, gym")
        b.selectbox("…put it in", categorizer.ALL_CATEGORIES, key="rule_cat")
        c.write("")
        c.write("")
        c.button("Add rule", on_click=add_rule, key="rule_add")
        if ss["custom_rules"]:
            st.multiselect("Your rules (select to remove)", [r["keyword"] for r in ss["custom_rules"]], key="rules_to_remove",
                           format_func=lambda k: f"“{k}” → " + next(r["category"] for r in ss["custom_rules"] if r["keyword"] == k))
            st.button("Remove selected", on_click=remove_rules, key="rule_rm")
        st.caption("Rules apply instantly and are saved in custom_rules.json next to the app.")

# ============================================================================= BIGGEST EXPENSES
with tabs[3]:
    a, b, c = st.columns([1, 2, 1])
    topn = a.slider("How many?", 5, 50, 15, key="topn")
    fcats = b.multiselect("Only these categories", list(csum["category"]), key="big_cats", placeholder="All categories")
    minamt = c.number_input("Minimum ₹", min_value=0, value=0, step=500, key="big_min")
    pool = spend[(spend["amount"] >= minamt) & (spend["category"].isin(fcats) if fcats else True)]
    top = pool.nlargest(topn, "amount").reset_index(drop=True)
    l, r = st.columns([3, 2])
    with l:
        chart(charts.top_expenses_bar(top), "be_bar")
    with r:
        t = top.assign(rank=np.arange(1, len(top) + 1))[["rank", "date", "merchant", "category", "amount"]]
        show_df(t, column_config={"rank": "#", "date": st.column_config.DateColumn("Date", format="DD MMM YYYY"),
                                  "merchant": "Merchant", "category": "Category",
                                  "amount": st.column_config.NumberColumn("Amount", format="₹%.0f")},
                height=max(320, 35 * len(t) + 40))
    st.divider()
    ms = analytics.merchant_summary(pool)
    l, r = st.columns(2)
    with l:
        chart(charts.merchants_bar(ms.head(10), "total", "Top merchants by total spent"), "be_mtotal")
    with r:
        chart(charts.merchants_bar(ms.sort_values("txns", ascending=False).head(10), "txns", "Most frequent merchants"), "be_mcount")
    l, r = st.columns([3, 2])
    with l:
        chart(charts.amount_hist(pool), "be_hist")
    with r:
        st.markdown("##### 🕵️ Unusual spends")
        un = analytics.unusual_spends(spend)
        if un.empty:
            st.caption("Nothing stands out — no payment is far above what's normal for its category.")
        else:
            st.caption("Much larger than your typical payment in the same category.")
            show_df(un.head(10)[["date", "merchant", "category", "amount", "typical"]],
                    column_config={"date": st.column_config.DateColumn("Date", format="DD MMM YYYY"),
                                   "amount": st.column_config.NumberColumn("Amount", format="₹%.0f"),
                                   "typical": st.column_config.NumberColumn("Typical", format="₹%.0f")})

# ============================================================================= RECURRING
with tabs[4]:
    a, b, _ = st.columns([1, 1, 2])
    min_occ = a.slider("Minimum occurrences", 2, 6, 3, key="rec_occ")
    tol = b.slider("Allowed amount variation", 0, 60, 30, format="%d%%", key="rec_tol",
                   help="Bills like electricity vary month to month; subscriptions don't.") / 100
    rec_src = view[(view["direction"] == "Debit") & (~view["category"].isin(["Cash & ATM", "Self Transfer"]))]
    rec = analytics.detect_recurring(rec_src, min_occ=min_occ, amount_tol=tol, as_of=view["date"].max())
    if rec.empty:
        st.info("No recurring payments found. Try lowering the minimum occurrences, loosening the amount variation, "
                "or upload a longer statement (3+ months works best).")
    else:
        active = rec[rec["status"] == "Active"]
        k = st.columns(4)
        k[0].markdown(kpi("Recurring payments", str(len(active)), f"{len(rec) - len(active)} possibly lapsed", "#7C5CFF"), unsafe_allow_html=True)
        k[1].markdown(kpi("Est. monthly cost", inr_compact(active["est_monthly"].sum()), "active only", "#F472B6"), unsafe_allow_html=True)
        k[2].markdown(kpi("Est. yearly cost", inr_compact(active["est_monthly"].sum() * 12), "if nothing changes", "#FBBF24"), unsafe_allow_html=True)
        share = active["est_monthly"].sum() / (head["spend"] / n_months) if head["spend"] > 0 else np.nan
        k[3].markdown(kpi("Share of spending", f"{share * 100:.0f}%" if share == share else "—", "locked-in each month", "#22D3EE"), unsafe_allow_html=True)
        st.write("")
        last_day = view["date"].max().normalize()
        due = active[(active["next_expected"] > last_day) & (active["next_expected"] <= last_day + pd.Timedelta(days=30))]
        if len(due):
            st.markdown("##### ⏰ Likely due in the 30 days after your latest transaction")
            for r_ in due.sort_values("next_expected").itertuples():
                render_alert({"level": "info", "title": f"{r_.merchant} · {r_.next_expected:%d %b}",
                              "text": f"about {{a}} ({r_.frequency.lower()})", "vals": {"a": r_.typical}})
        l, r = st.columns([2, 3])
        with l:
            chart(charts.recurring_bar(rec), "rc_bar")
        with r:
            chart(charts.recurring_timeline(rec_src, list(rec["merchant"])), "rc_time")
        show_df(rec.assign(confidence=rec["confidence"] * 100),
                column_config={"merchant": "Merchant", "category": "Category", "frequency": "Frequency",
                               "typical": st.column_config.NumberColumn("Typical amount", format="₹%.0f"),
                               "avg_amount": st.column_config.NumberColumn("Average", format="₹%.0f"),
                               "occurrences": "Times paid",
                               "first": st.column_config.DateColumn("First", format="DD MMM YYYY"),
                               "last": st.column_config.DateColumn("Last paid", format="DD MMM YYYY"),
                               "next_expected": st.column_config.DateColumn("Next expected", format="DD MMM YYYY"),
                               "est_monthly": st.column_config.NumberColumn("≈ Per month", format="₹%.0f"),
                               "confidence": st.column_config.ProgressColumn("Confidence", format="%.0f%%", min_value=0, max_value=100),
                               "status": "Status"})
        st.caption("Detected from payment timing and amounts. Investments (SIPs) are included here even if excluded from spending.")

# ============================================================================= BUDGETS
with tabs[5]:
    bm = st.selectbox("Month to check", months if len(months) else [latest_month],
                      index=0, format_func=analytics.month_label, key="budget_month")
    left, right = st.columns([2, 3])
    with left:
        st.markdown("##### Set monthly limits")
        st.number_input("Overall monthly budget (₹)", min_value=0, step=1000, key="budget_total")
        st.slider("Warn me at … % of budget", 50, 100, step=5, key="warn_pct")
        with st.expander("Per-category budgets", expanded=True):
            g = st.columns(2)
            for i, cat in enumerate(categorizer.SPEND_CATEGORIES):
                g[i % 2].number_input(cat, min_value=0, step=500, key=f"budget_{cat}")
        b1, b2, b3 = st.columns(3)
        b1.button("💾 Save", on_click=save_budgets, key="b_save")
        b2.button("✨ Auto-suggest", on_click=suggest_budgets, key="b_sugg",
                  help="Sets each budget to your average monthly spend + 10%.")
        b3.button("Clear", on_click=clear_budgets, key="b_clear")
    budgets = {c: ss[f"budget_{c}"] for c in categorizer.SPEND_CATEGORIES}
    btable, balerts, boverall = analytics.budget_status(spend, bm, budgets, ss["budget_total"], ss["warn_pct"], view["date"].max())
    with right:
        st.markdown(f"##### Status · {analytics.month_label(bm)}")
        if not (ss["budget_total"] > 0 or len(btable)):
            st.info("Enter a budget on the left (or press **Auto-suggest**) to see progress and alerts.")
        for a in balerts:
            render_alert(a)
        if ss["budget_total"] > 0:
            col = {"Exceeded": "#F87171", "Warning": "#FBBF24", "On track": "#34D399"}[boverall["status"]]
            st.markdown(f'<div class="bbar"><div class="bhead"><b>Overall</b><span>{inr(boverall["spent"])} / {inr(boverall["budget"])} · {boverall["pct"]:.0f}%</span></div>'
                        f'<div class="btrack"><div class="bfill" style="width:{min(boverall["pct"], 100):.0f}%;background:{col}"></div></div></div>',
                        unsafe_allow_html=True)
        for r_ in btable.sort_values("pct", ascending=False).itertuples():
            col = {"Exceeded": "#F87171", "Warning": "#FBBF24", "On track": "#34D399"}[r_.status]
            st.markdown(f'<div class="bbar"><div class="bhead"><span>{esc(r_.category)}</span><span>{inr(r_.spent)} / {inr(r_.budget)} · {r_.pct:.0f}%</span></div>'
                        f'<div class="btrack"><div class="bfill" style="width:{min(r_.pct, 100):.0f}%;background:{col}"></div></div></div>',
                        unsafe_allow_html=True)
    if len(btable):
        chart(charts.budget_bars(btable), "bu_bars")
    unbudgeted = spend[(spend["month"] == bm) & (~spend["category"].isin([c for c, v in budgets.items() if v > 0]))]
    if len(unbudgeted) and len(btable):
        st.caption(f"Spending in categories without a budget this month: {inr(unbudgeted['amount'].sum())}.")

# ============================================================================= TRANSACTIONS
with tabs[6]:
    a, b, c, d = st.columns([2, 2, 1, 2])
    q = a.text_input("Search", placeholder="merchant or description…", key="tx_q")
    cats = b.multiselect("Category", sorted(view["category"].unique()), key="tx_cats")
    dirn = c.radio("Type", ["All", "Debit", "Credit"], horizontal=False, key="tx_dir")
    lo, hi = float(view["amount"].min()), float(view["amount"].max())
    amt_rng = d.slider("Amount (₹)", lo, hi, (lo, hi), key="tx_amt") if hi > lo else (lo, hi)
    t = view
    if q:
        t = t[t["description"].str.contains(q, case=False, regex=False) | t["merchant"].str.contains(q, case=False, regex=False)]
    if cats:
        t = t[t["category"].isin(cats)]
    if dirn != "All":
        t = t[t["direction"] == dirn]
    t = t[(t["amount"] >= amt_rng[0]) & (t["amount"] <= amt_rng[1])]
    st.caption(f"{len(t):,} transactions · debits {inr(t.loc[t['direction'] == 'Debit', 'amount'].sum())} · "
               f"credits {inr(t.loc[t['direction'] == 'Credit', 'amount'].sum())}")
    cols = ["date", "merchant", "category", "direction", "amount", "description"] + (["balance"] if t["balance"].notna().any() else [])
    show_df(t.sort_values("date", ascending=False)[cols],
            column_config={"date": st.column_config.DateColumn("Date", format="DD MMM YYYY"),
                           "amount": st.column_config.NumberColumn("Amount", format="₹%.2f"),
                           "balance": st.column_config.NumberColumn("Balance", format="₹%.2f"),
                           "merchant": "Merchant", "category": "Category", "direction": "Type", "description": "Original description"},
            height=520)
    st.download_button("⬇️ Download categorised CSV", t.drop(columns=["merchant_key", "weekday"]).to_csv(index=False).encode("utf-8"),
                       file_name="categorised_transactions.csv", mime="text/csv", key="tx_dl")

st.markdown('<p style="text-align:center;color:#64708F;font-size:.8rem;margin-top:2rem">🔒 Everything shown here was computed locally. '
            'No data was uploaded, stored remotely or sent to any service.</p>', unsafe_allow_html=True)
