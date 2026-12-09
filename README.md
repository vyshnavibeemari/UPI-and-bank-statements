# 💸 Spend Lens — UPI & Bank Spending Dashboard

A private, local dashboard for your UPI and bank statements, built with **Python, Streamlit, Pandas and Plotly**.

**Your data never leaves your computer.** Files are read in memory by the Python process on your machine, the server
only listens on `127.0.0.1`, Streamlit telemetry is switched off, and the app makes no network calls and loads no
external fonts or scripts. (Budgets and custom rules you choose to save are written to small JSON files next to the app.)

## Features

| Tab | What you get |
|---|---|
| 📊 Overview | KPIs (spent, income, net savings, avg/day, largest expense), budget alerts, monthly spend vs income, category donut, daily trend with 7-day average, weekday × month heatmap |
| 📅 Monthly | Pick a month: MoM deltas, cumulative spend vs last month, category split, stacked category-by-month chart, month table with savings rate |
| 🗂️ Categories | Category totals and share, treemap (category → merchant), category × month heatmap, drill-down per category, **custom rules** to teach the categoriser |
| 💸 Biggest expenses | Top-N payments (with category/min-amount filters), top merchants by total and frequency, payment-size histogram, unusual-spend detector |
| 🔁 Recurring | Auto-detects subscriptions, rent, SIPs, bills (weekly → yearly), estimates monthly/yearly cost, next due date, flags lapsed ones |
| 🎯 Budgets | Overall + per-category monthly budgets, progress bars, warn threshold, month-end projection alerts, auto-suggest budgets, save locally |
| 🧾 Transactions | Search/filter all transactions, download the categorised CSV |

## Setup

You need **Python 3.9 or newer** (tested on Python 3.12 with Streamlit 1.68, pandas 3.0, Plotly 7.2).

### Option A — one click
- **macOS / Linux:** `./run.sh`
- **Windows:** double-click `run.bat`

### Option B — manual
```bash
cd spend-lens

# 1. create & activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2. install dependencies
pip install -r requirements.txt

# 3. run
streamlit run app.py
```
Your browser opens at <http://localhost:8501>. Click **Sample: bank** in the sidebar to explore with fictional data,
or upload your own CSV.

## Which CSV files work?

Any CSV with a **date**, a **description/narration**, and either:
- one **amount** column plus a Dr/Cr/Type column (or negative numbers for expenses), **or**
- separate **Debit/Withdrawal** and **Credit/Deposit** columns (typical bank statements).

Things handled automatically: lines above the header (account info), footer totals, `₹`/`Rs.`/commas in amounts,
`DD/MM/YY`, `DD-MM-YYYY`, `05 Mar 2026` and ISO dates, UPI narrations such as
`UPI-SWIGGY-swiggy@icici-ICIC0000001-4123…` or `UPI/DR/4123/SWIGGY/…`, `Paid to …` / `Received from …`, and failed or
cancelled transactions (ignored). You can upload several files at once (e.g. bank + UPI app).
If a column is guessed wrong, fix it under **Column mapping** at the top of the dashboard.

> XLS/XLSX or PDF statement? Open it and **Save As → CSV** first.

## Tips
- **Investments and self-transfers** are excluded from "spending" by default (sidebar → *Exclude from spend & income*), so a SIP or moving money between your own accounts doesn't inflate your expenses.
- Unhappy with a category? **Categories → Teach the categorizer**: e.g. contains `rahul` → *Gifts & Donations*.
- Recurring detection works best with 3+ months of data. Tune *minimum occurrences* and *allowed amount variation* on that tab.
- First and last months of a statement are often partial — keep that in mind when comparing months.

## Project layout
```
app.py                  Streamlit UI (tabs, filters, styling)
utils/parser.py         CSV reading, column detection, date/amount cleaning
utils/categorizer.py    Merchant extraction + keyword categories (edit DEBIT_RULES to add your own)
utils/analytics.py      KPIs, monthly/category summaries, recurring detection, budget alerts
utils/charts.py         Plotly figures (shared dark theme)
generate_sample_data.py Regenerates the fictional sample CSVs in sample_data/
tests/                  python tests/test_core.py · python tests/test_app_smoke.py
.streamlit/config.toml  Theme, localhost-only binding, telemetry off
```

## Troubleshooting
- **"Couldn't find a date column"** → open *Column mapping* and pick the right columns; check the *Dates are DD/MM/YYYY* option in the sidebar.
- **Everything is shown as an expense** → your file has only positive amounts and no Dr/Cr column; set *Amount sign* under *Parsing options*.
- **Port already in use** → `streamlit run app.py --server.port 8502`.
- **Customising categories permanently** → add keywords to `DEBIT_RULES` in `utils/categorizer.py` (first match wins, so order matters).
