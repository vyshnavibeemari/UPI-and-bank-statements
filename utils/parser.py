"""Robust CSV reader + column detection + normalisation for bank / UPI statements.

Everything runs in-process on the local machine; nothing is sent anywhere.
"""
from __future__ import annotations

import csv
import io
import re
import warnings

import numpy as np
import pandas as pd


class ParseError(Exception):
    """Raised when a file can't be turned into transactions."""


ROLES = ["date", "description", "debit", "credit", "amount", "type", "balance", "status"]

HINTS = {
    "date": ["date", "txn date", "transaction date", "value date", "value dt", "posting date",
             "booking date", "datetime", "date & time", "timestamp", "time stamp"],
    "type": ["dr/cr", "cr/dr", "debit/credit", "credit/debit", "transaction type", "txn type", "type"],
    "debit": ["withdrawal amt.", "withdrawal amount", "withdrawal", "withdrawals", "debit", "debit amount",
              "debit amt", "dr amount", "paid out", "amount debited", "money out"],
    "credit": ["deposit amt.", "deposit amount", "deposit", "deposits", "credit", "credit amount",
               "credit amt", "cr amount", "paid in", "amount credited", "money in"],
    "balance": ["closing balance", "balance", "running balance", "available balance", "bal"],
    "status": ["transaction status", "txn status", "status"],
    "amount": ["amount", "txn amount", "transaction amount", "amount (inr)", "amount (rs.)",
               "amount (₹)", "inr", "value"],
    "description": ["narration", "transaction details", "description", "particulars", "details",
                    "remarks", "transaction description", "merchant", "payee", "paid to",
                    "to/from", "beneficiary", "counterparty", "name"],
}
_DETECT_ORDER = ["date", "type", "debit", "credit", "balance", "status", "amount", "description"]
_HEADER_WORDS = ("narration", "description", "particulars", "details", "amount", "debit",
                 "withdrawal", "credit", "merchant", "payee", "remarks")


def _norm(c) -> str:
    return re.sub(r"\s+", " ", str(c).strip().lower())


# ----------------------------------------------------------------------------- reading
def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def read_raw(data: bytes) -> pd.DataFrame:
    """Read a CSV as all-strings. Skips preamble lines that banks put above the header."""
    text = _decode(data)
    lines = text.splitlines()
    if not lines:
        raise ParseError("The file is empty.")

    header_idx = 0
    for i, line in enumerate(lines[:60]):
        low = line.lower()
        if "date" in low and any(w in low for w in _HEADER_WORDS) and len(re.split(r"[,;\t|]", line)) >= 3:
            header_idx = i
            break

    body = "\n".join(lines[header_idx:])
    try:
        delim = csv.Sniffer().sniff(lines[header_idx], delimiters=",;\t|").delimiter
    except csv.Error:
        delim = ","
    try:
        raw = pd.read_csv(io.StringIO(body), sep=delim, dtype=str, skipinitialspace=True,
                          on_bad_lines="skip", engine="python")
    except Exception as exc:  # pragma: no cover - defensive
        raise ParseError(f"Could not read this file as CSV ({exc}).") from exc

    raw.columns = [str(c).strip() for c in raw.columns]
    empty_unnamed = [c for c in raw.columns if c.startswith("Unnamed") and raw[c].isna().all()]
    raw = raw.drop(columns=empty_unnamed)
    raw = raw.dropna(how="all").reset_index(drop=True)
    if raw.empty or raw.shape[1] < 2:
        raise ParseError("No transaction rows found in this file.")
    return raw


# ----------------------------------------------------------------------------- detection
def detect_columns(raw: pd.DataFrame) -> dict:
    """Guess which column plays which role. Returns {role: column_name | None}."""
    names = {c: _norm(c) for c in raw.columns}
    out: dict = {r: None for r in ROLES}
    used: set = set()

    # pass 1: exact matches (respecting hint priority)
    for role in _DETECT_ORDER:
        for hint in HINTS[role]:
            hit = next((c for c, n in names.items() if c not in used and n == hint), None)
            if hit:
                out[role] = hit
                used.add(hit)
                break
    # pass 2: "contains" matches for roles still missing
    for role in _DETECT_ORDER:
        if out[role]:
            continue
        for hint in HINTS[role]:
            if len(hint) < 4:
                continue
            hit = next((c for c, n in names.items()
                        if c not in used and hint in n and not (role in ("debit", "credit") and "/" in n)), None)
            if hit:
                out[role] = hit
                used.add(hit)
                break
    # fallback for description: the free-text-looking column
    if not out["description"]:
        best, best_len = None, 0.0
        for c in raw.columns:
            if c in used:
                continue
            avg = raw[c].dropna().astype(str).str.len().mean()
            if avg and avg > best_len and avg > 8:
                best, best_len = c, avg
        out["description"] = best
    return out


# ----------------------------------------------------------------------------- cleaning helpers
def _to_number(s: pd.Series) -> pd.Series:
    s = s.astype(str).str.strip()
    neg = s.str.match(r"^\s*[-−–(]") | s.str.endswith(")")
    cleaned = (s.str.replace(r"(?i)rs\.?|inr|₹", "", regex=True)
                .str.replace(r"[^\d.]", "", regex=True))
    num = pd.to_numeric(cleaned, errors="coerce")
    return num.where(~neg, -num)


def _parse_dates(s: pd.Series, dayfirst: bool) -> pd.Series:
    s = s.astype(str).str.strip().replace({"": np.nan, "nan": np.nan, "None": np.nan})

    def attempt(df_first: bool) -> pd.Series:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            d = pd.to_datetime(s, errors="coerce", format="ISO8601")
            mask = d.isna() & s.notna()
            if mask.any():
                d2 = pd.to_datetime(s[mask], errors="coerce", dayfirst=df_first, format="mixed")
                d = d.fillna(d2)
        if getattr(d.dt, "tz", None) is not None:
            d = d.dt.tz_localize(None)
        return d

    d = attempt(dayfirst)
    if s.notna().any() and d.isna().sum() / max(s.notna().sum(), 1) > 0.3:
        alt = attempt(not dayfirst)
        if alt.isna().sum() < d.isna().sum():
            d = alt
    return d


def _dir_from_type(v) -> object:
    t = str(v).lower()
    has_c = re.search(r"\b(cr|credit|credited|received|deposit\w*|income|refund)\b", t)
    has_d = re.search(r"\b(dr|debit|debited|sent|paid|withdraw\w*|expense|purchase)\b", t)
    if has_c and not has_d:
        return "Credit"
    if has_d and not has_c:
        return "Debit"
    if has_c and has_d:
        return "Credit" if has_c.start() < has_d.start() else "Debit"
    return np.nan


# ----------------------------------------------------------------------------- main entry
def standardize(raw: pd.DataFrame, mapping: dict, dayfirst: bool = True,
                amount_mode: str = "auto", source: str = "") -> tuple[pd.DataFrame, list[str]]:
    """Return (clean transactions, warnings).

    Output columns: date, description, amount (always positive), direction (Debit/Credit),
    balance (may be NaN), source.
    amount_mode: 'auto' | 'positive_is_expense' | 'positive_is_income' (only used when the file
    has a single signed amount column and no Dr/Cr column).
    """
    warns: list[str] = []
    m = {k: (v if v in raw.columns else None) for k, v in mapping.items()}

    if not m.get("date"):
        raise ParseError("Couldn't find a date column — choose it under “Column mapping”.")
    if not (m.get("amount") or m.get("debit") or m.get("credit")):
        raise ParseError("Couldn't find an amount (or debit/credit) column — choose it under “Column mapping”.")

    idx = raw.index
    out = pd.DataFrame(index=idx)
    out["date"] = _parse_dates(raw[m["date"]], dayfirst)
    if m.get("description"):
        out["description"] = raw[m["description"]].fillna("").astype(str).str.strip()
    else:
        out["description"] = "Transaction"
        warns.append("No description column found; merchants/categories will be generic.")

    # ---- amount + direction
    if m.get("debit") and m.get("credit"):
        deb = _to_number(raw[m["debit"]]).abs().fillna(0)
        cre = _to_number(raw[m["credit"]]).abs().fillna(0)
        out["direction"] = np.where(deb > 0, "Debit", np.where(cre > 0, "Credit", None))
        out["amount"] = np.where(deb > 0, deb, cre)
    elif m.get("amount"):
        amt = _to_number(raw[m["amount"]])
        direction = pd.Series(np.nan, index=idx, dtype=object)
        if m.get("type"):
            direction = raw[m["type"]].map(_dir_from_type).astype(object)
        sfx = (raw[m["amount"]].astype(str).str.extract(r"(?i)\b(dr|cr)\b\.?\s*$")[0]
               .str.lower().map({"dr": "Debit", "cr": "Credit"}))
        direction = direction.fillna(sfx)
        if direction.isna().any():
            if amount_mode == "positive_is_income":
                sign_dir = np.where(amt > 0, "Credit", "Debit")
            elif amount_mode == "positive_is_expense":
                sign_dir = np.where(amt > 0, "Debit", "Credit")
            elif (amt < 0).any():
                sign_dir = np.where(amt < 0, "Debit", "Credit")
            else:
                sign_dir = np.full(len(amt), "Debit", dtype=object)
                warns.append("All amounts are positive and there is no Dr/Cr column, so every row is "
                             "treated as an expense. Change “Amount sign” in the sidebar if that's wrong.")
            direction = direction.fillna(pd.Series(sign_dir, index=idx))
        out["direction"] = direction
        out["amount"] = amt.abs()
    elif m.get("debit"):
        out["direction"] = "Debit"
        out["amount"] = _to_number(raw[m["debit"]]).abs()
    else:
        out["direction"] = "Credit"
        out["amount"] = _to_number(raw[m["credit"]]).abs()

    out["balance"] = _to_number(raw[m["balance"]]) if m.get("balance") else np.nan

    # ---- drop junk / failed rows
    if m.get("status"):
        failed = raw[m["status"]].astype(str).str.contains(
            r"fail|declin|reject|cancel|expire|revers", case=False, regex=True)
        if failed.any():
            warns.append(f"Ignored {int(failed.sum())} failed/cancelled transaction(s).")
        out = out[~failed]
    bad_date = out["date"].isna()
    bad_amt = out["amount"].isna() | (out["amount"] <= 0) | out["direction"].isna()
    footer = int((bad_date | bad_amt).sum())
    if footer:
        warns.append(f"Skipped {footer} row(s) without a valid date/amount (headers, totals or footers).")
    out = out[~(bad_date | bad_amt)]
    if out.empty:
        raise ParseError("No valid transactions found. Check the date format and column mapping.")

    out = out.assign(source=source or "upload").reset_index(drop=True)
    out["amount"] = out["amount"].astype(float).round(2)
    return out[["date", "description", "amount", "direction", "balance", "source"]], warns
