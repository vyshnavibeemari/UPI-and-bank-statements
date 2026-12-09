"""Run with:  python -m pytest -q   (or just: python tests/test_core.py)"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from utils import analytics, categorizer, parser  # noqa: E402

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"


def load(name, **kw):
    raw = parser.read_raw((SAMPLES / name).read_bytes())
    df, warns = parser.standardize(raw, parser.detect_columns(raw), **kw)
    return categorizer.enrich(df), warns


def test_merchant_extraction():
    ex = categorizer.extract_merchant
    assert ex("UPI-SWIGGY-swiggy@icici-ICIC0000001-412345678901-UPI") == "Swiggy"
    assert ex("UPI/DR/412345678901/ZOMATO/ICIC/zomato@icici/Payment") == "Zomato"
    assert ex("Paid to Dominos Pizza") == "Dominos Pizza"
    assert ex("Received from Rahul Sharma") == "Rahul Sharma"
    assert ex("NEFT CR-HDFC0001234-ACME TECHNOLOGIES PVT LTD-SALARY-N123") == "Acme Technologies"
    assert ex("ATW-512345XXXXXX1234-ATM HYDERABAD-123") == "ATM Withdrawal"


def test_categories():
    c = categorizer.categorize
    assert c("swiggy instamart", "Debit") == "Groceries"
    assert c("swiggy", "Debit") == "Food & Dining"
    assert c("uber", "Debit") == "Transport"
    assert c("netflix", "Debit") == "Entertainment & Subscriptions"
    assert c("salary", "Credit") == "Income"
    assert c("random friend", "Credit") == "Money Received"
    assert c("zzz", "Debit", [{"keyword": "zzz", "category": "Gifts & Donations"}]) == "Gifts & Donations"


def test_bank_statement_with_preamble():
    df, _ = load("sample_bank_statement.csv")
    assert len(df) > 500 and df["date"].min().year == 2026
    assert df["date"].min().month == 1 and df["date"].min().day == 1  # DD/MM/YY read day-first
    assert set(df["direction"]) == {"Debit", "Credit"}
    assert (df["amount"] > 0).all()
    assert df["balance"].notna().all()


def test_upi_app_export_ignores_failed():
    df, warns = load("sample_upi_app_export.csv")
    assert any("failed" in w.lower() for w in warns)
    assert df["merchant"].str.len().min() > 1


def test_recurring_detection():
    df, _ = load("sample_bank_statement.csv")
    df = analytics.add_time_columns(df)
    rec = analytics.detect_recurring(df[(df.direction == "Debit") & ~df.category.isin(["Cash & ATM"])])
    found = set(rec["merchant"])
    assert {"Netflix", "Spotify", "Ramesh Kumar", "Groww"} <= found, found
    assert "Swiggy" not in found
    assert (rec[rec["merchant"] == "Netflix"]["frequency"] == "Monthly").all()


def test_budget_alerts():
    df, _ = load("sample_bank_statement.csv")
    df = analytics.add_time_columns(df)
    spend, income = analytics.split_flows(df, categorizer.DEFAULT_EXCLUDED)
    table, alerts, overall = analytics.budget_status(spend, "2026-10", {"Travel": 5000, "Food & Dining": 10**6},
                                                     0, 80, df["date"].max())
    assert table.set_index("category").loc["Travel", "status"] == "Exceeded"
    assert any(a["level"] == "danger" for a in alerts)


def test_generic_amount_formats():
    csv = b'Txn Date,Details,Amount (INR),Dr/Cr\n05-03-2026,Paid to Chai,"Rs. 1,200.50 ",DR\n06-03-2026,Salary,50000,CR\n'
    raw = parser.read_raw(csv)
    df, _ = parser.standardize(raw, parser.detect_columns(raw))
    assert list(df["direction"]) == ["Debit", "Credit"] and df["amount"].iloc[0] == 1200.5
    assert df["date"].iloc[0] == pd.Timestamp(2026, 3, 5)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("✓", n)
