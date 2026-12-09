"""Small display helpers (Indian number grouping etc.)."""
from __future__ import annotations

import re


def inr(x, decimals: int = 0) -> str:
    """Format a number as Indian rupees with lakh/crore grouping: ₹1,23,456."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    if x != x:  # NaN
        return "—"
    neg = x < 0
    x = abs(x)
    whole, _, frac = f"{x:.{decimals}f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        whole = f"{head},{tail}"
    out = "₹" + whole + (("." + frac) if frac else "")
    return "-" + out if neg else out


def inr_compact(x) -> str:
    """₹1.2K / ₹3.40 L / ₹1.20 Cr."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    if x != x:
        return "—"
    a, sign = abs(x), ("-" if x < 0 else "")
    if a >= 1e7:
        return f"{sign}₹{a / 1e7:.2f} Cr"
    if a >= 1e5:
        return f"{sign}₹{a / 1e5:.2f} L"
    if a >= 1e3:
        return f"{sign}₹{a / 1e3:.1f}K"
    return f"{sign}₹{a:.0f}"
