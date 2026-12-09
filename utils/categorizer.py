"""Merchant extraction + keyword-based expense categorisation (all local, no network)."""
from __future__ import annotations

import re
import string

import pandas as pd

# Order matters: the first matching category wins (e.g. "Swiggy Instamart" -> Groceries before Food).
DEBIT_RULES: dict[str, list[str]] = {
    "Self Transfer": ["self", "own account", "to savings"],
    "Cash & ATM": ["atm", "atw", "nwd", "cash withdrawal", "cash wdl", "cash"],
    "Investments & Savings": ["zerodha", "groww", "upstox", "mutual fund", "sip", "indmoney", "kuvera",
                              "angel one", "smallcase", "paytm money", "digital gold", "ppf", "nps",
                              "icici prudential", "nippon", "parag parikh", "coin"],
    "Groceries": ["blinkit", "zepto", "bigbasket", "instamart", "dmart", "jiomart", "reliance fresh",
                  "more retail", "grocery", "groceries", "supermarket", "kirana", "vegetable", "fruits",
                  "milk", "licious", "freshtohome", "countrydelight", "nature's basket", "spencer"],
    "Food & Dining": ["swiggy", "zomato", "dominos", "domino's", "pizza", "mcdonald", "kfc", "burger",
                      "starbucks", "cafe", "coffee", "restaurant", "biryani", "dhaba", "bakery", "eatsure",
                      "faasos", "haldiram", "chai", "barbeque", "subway", "canteen", "mess", "food",
                      "dining", "ice cream", "juice", "uber eats", "behrouz", "box8", "tiffin"],
    "Entertainment & Subscriptions": ["netflix", "spotify", "hotstar", "disney", "prime video", "amazon prime",
                                      "youtube", "sonyliv", "zee5", "jiocinema", "bookmyshow", "pvr", "inox",
                                      "gaana", "apple music", "google play", "steam", "playstation", "xbox",
                                      "audible", "cinema", "movie", "icloud", "google one", "chatgpt", "openai"],
    "Travel": ["irctc", "makemytrip", "goibibo", "redbus", "indigo", "air india", "spicejet", "vistara",
               "akasa", "cleartrip", "yatra", "oyo", "airbnb", "ixigo", "easemytrip", "resort", "flight",
               "railway", "abhibus"],
    "Transport": ["uber", "ola", "olacabs", "rapido", "metro", "fuel", "petrol", "diesel", "hpcl", "bpcl",
                  "iocl", "indian oil", "shell", "fastag", "parking", "namma yatri", "bmtc", "tsrtc",
                  "auto", "cab", "taxi", "toll", "bharat petroleum", "hindustan petroleum", "yulu", "bluesmart"],
    "Shopping": ["amazon", "flipkart", "myntra", "ajio", "meesho", "nykaa", "tata cliq", "decathlon", "croma",
                 "reliance digital", "lenskart", "ikea", "pantaloons", "westside", "zudio", "h&m",
                 "max fashion", "lifestyle", "shoppers stop", "firstcry", "tanishq", "titan", "bata",
                 "puma", "nike", "adidas", "mobile store", "electronics", "vijay sales"],
    "Bills & Utilities": ["electricity", "bescom", "tsspdcl", "tpcodl", "msedcl", "adani electricity", "tneb",
                          "bses", "water board", "jio", "airtel", "vodafone", "bsnl", "recharge", "broadband",
                          "act fibernet", "fibernet", "tata play", "dth", "gas", "indane", "hp gas",
                          "bharat gas", "mahanagar gas", "insurance", "lic", "bill payment", "billdesk",
                          "credit card", "cred", "postpaid", "postpaid", "tata power", "electric"],
    "Rent & Housing": ["rent", "landlord", "maintenance", "society", "housing", "nobroker", "brokerage"],
    "Health & Fitness": ["apollo", "pharmacy", "pharmeasy", "1mg", "netmeds", "medplus", "hospital", "clinic",
                         "diagnostic", "lab", "doctor", "dental", "cult.fit", "cultfit", "cult fit", "gym",
                         "fitness", "practo", "medical", "healthkart", "tata 1mg", "yoga"],
    "Education": ["udemy", "coursera", "byju", "unacademy", "school", "college", "tuition", "university",
                  "upgrad", "vedantu", "stationery", "bookstore", "exam fee", "skillshare", "course"],
    "Personal Care": ["salon", "urban company", "urbanclap", "urbancompany", "parlour", "spa", "haircut",
                      "grooming", "lakme", "barber"],
    "Gifts & Donations": ["donation", "charity", "temple", "ngo", "gift", "ketto", "tirumala"],
}
CREDIT_RULES: dict[str, list[str]] = {
    "Self Transfer": ["self", "own account", "to savings"],
    "Income": ["salary", "stipend", "payroll", "freelance", "payout", "bonus", "interest", "dividend", "int.pd",
               "credit interest"],
    "Refunds & Cashback": ["refund", "cashback", "reversal", "reward", "cash back"],
}

SPEND_CATEGORIES = ["Food & Dining", "Groceries", "Transport", "Travel", "Shopping", "Bills & Utilities",
                    "Rent & Housing", "Entertainment & Subscriptions", "Health & Fitness", "Education",
                    "Personal Care", "Gifts & Donations", "Cash & ATM", "Others"]
CREDIT_CATEGORIES = ["Income", "Refunds & Cashback", "Money Received"]
ALL_CATEGORIES = SPEND_CATEGORIES + ["Investments & Savings", "Self Transfer"] + CREDIT_CATEGORIES
DEFAULT_EXCLUDED = ["Investments & Savings", "Self Transfer"]


def _compile(rules: dict[str, list[str]]):
    compiled = []
    for cat, kws in rules.items():
        long_kw = sorted({k for k in kws if len(k) >= 5}, key=len, reverse=True)
        short_kw = sorted({k for k in kws if len(k) < 5}, key=len, reverse=True)
        long_re = re.compile("|".join(re.escape(k) for k in long_kw)) if long_kw else None
        short_re = (re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(k) for k in short_kw) + r")(?![a-z0-9])")
                    if short_kw else None)
        compiled.append((cat, long_re, short_re))
    return compiled


_DEBIT = _compile(DEBIT_RULES)
_CREDIT = _compile(CREDIT_RULES)


def categorize(text: str, direction: str, custom_rules: list[dict] | None = None) -> str:
    t = str(text).lower()
    for rule in custom_rules or []:
        kw = str(rule.get("keyword", "")).strip().lower()
        if kw and kw in t:
            return rule["category"]
    rules = _DEBIT if direction == "Debit" else _CREDIT
    for cat, long_re, short_re in rules:
        if (long_re and long_re.search(t)) or (short_re and short_re.search(t)):
            return cat
    return "Others" if direction == "Debit" else "Money Received"


# ----------------------------------------------------------------------------- merchants
_APP_PREFIX = re.compile(r"(?i)^(?:paid to|payment to|sent to|money sent to|received from|money received from|"
                         r"transfer to|transfer from|payment from)\s+(.+)$")
_IFSC = re.compile(r"^[A-Za-z]{4}0[A-Za-z0-9]{6}$")
_STOP = {"upi", "dr", "cr", "upiout", "upiin", "payment", "paym", "imps", "neft", "rtgs", "ach", "nach", "pos",
         "atm", "atw", "nwd", "debit", "credit", "ref", "txn", "trf", "to", "from", "by", "via", "mob", "ib",
         "paid", "sent", "received"}
_SUFFIX = {"pvt", "ltd", "limited", "private", "india", "llp", "inc", "com", "co"}
_BANKCODES = {"icic", "hdfc", "sbin", "utib", "kkbk", "punb", "barb", "ubin", "cnrb", "idib", "yesb", "fdrl",
              "airp", "ibkl", "paytm", "ybl", "axl", "ibl", "apl", "okaxis", "oksbi", "okicici", "okhdfcbank"}


def _clean_name(token: str) -> str:
    words = []
    for w in re.split(r"\s+", token):
        w2 = re.sub(r"[^A-Za-z&'.]", "", w)
        if not w2:
            continue
        wl = w2.lower().strip(".")
        if not wl or wl in _STOP or wl in _SUFFIX or re.fullmatch(r"x+", wl):
            continue
        words.append(w2)
    name = " ".join(words).strip(" .&'")
    if len(name) < 2:
        return ""
    return string.capwords(name)


def extract_merchant(desc) -> str:
    """Best-effort merchant/payee name from UPI strings like
    'UPI-SWIGGY-swiggy@icici-ICIC0000001-4123-UPI', 'UPI/DR/4123/SWIGGY/ICIC/..', 'Paid to Swiggy'."""
    d = re.sub(r"\s+", " ", str(desc or "")).strip()
    if not d:
        return "Unknown"
    if re.search(r"(?i)\b(atm|atw|nwd|cash wdl)\b", d):
        return "ATM Withdrawal"
    m = _APP_PREFIX.match(d)
    if m:
        cand = re.split(r"(?i)\s+[-|]\s+|\s*\(|\s+(?:ref|utr|txn)\b", m.group(1))[0]
        name = _clean_name(cand)
        if name:
            return name
    vpa = None
    for t in (x.strip() for x in re.split(r"[-/|*,]+", d)):
        if not t:
            continue
        if "@" in t:
            vpa = vpa or t.split("@")[0]
            continue
        tl = t.lower()
        if tl in _STOP or tl in _BANKCODES or _IFSC.match(t) or re.fullmatch(r"[\d\s.:]+", t):
            continue
        name = _clean_name(t)
        if name:
            return name
    if vpa:
        return _clean_name(re.sub(r"[._\d]+", " ", vpa)) or "Unknown"
    return _clean_name(d[:30]) or "Unknown"


def merchant_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


def enrich(df: pd.DataFrame, custom_rules: list[dict] | None = None) -> pd.DataFrame:
    """Add merchant, merchant_key and category columns."""
    df = df.copy()
    df["merchant"] = [extract_merchant(d) for d in df["description"]]
    df["merchant_key"] = [merchant_key(m) for m in df["merchant"]]
    df["category"] = [categorize(f"{d} {m}", dr, custom_rules)
                      for d, m, dr in zip(df["description"], df["merchant"], df["direction"])]
    return df
