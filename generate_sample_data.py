"""Generate realistic *fake* sample statements (no real data) into sample_data/.

    python generate_sample_data.py
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)
OUT = Path(__file__).parent / "sample_data"
OUT.mkdir(exist_ok=True)
START, END = date(2026, 1, 1), date(2026, 12, 7)

FOOD = [("Swiggy", "swiggy@icici"), ("Zomato", "zomato@hdfcbank"), ("Dominos Pizza", "dominos@ybl"),
        ("Starbucks", "starbucks@axisbank"), ("Chai Point", "chaipoint@paytm")]
GROCERY = [("Blinkit", "blinkit@ybl"), ("BigBasket", "bigbasket@icici"), ("DMart", "dmart@okhdfcbank"), ("Zepto", "zepto@axl")]
RIDES = [("Uber", "uber@axisbank"), ("Ola Cabs", "olacabs@icici"), ("Rapido", "rapido@ybl")]
SHOP = [("Amazon", "amazon@apl"), ("Flipkart", "flipkart@axb"), ("Myntra", "myntra@icici"), ("Decathlon", "decathlon@hdfcbank")]
HEALTH = [("Apollo Pharmacy", "apollo@icici"), ("PharmEasy", "pharmeasy@ybl")]
PEOPLE = [("Rahul Sharma", "rahul.sharma@oksbi"), ("Priya Reddy", "priya99@okhdfcbank"), ("Karthik Rao", "karthikrao@ybl"),
          ("Ananya Iyer", "ananya.iyer@okicici")]
rows = []  # (date, merchant, vpa, amount, direction, kind)


def add(d, merchant, vpa, amount, direction="Debit", kind="upi"):
    if START <= d <= END:
        rows.append((d, merchant, vpa, round(amount, 2), direction, kind))


d = START
while d <= END:
    r = random.random
    if r() < 0.55: add(d, *random.choice(FOOD), random.randint(120, 650))
    if r() < 0.20: add(d, *random.choice(GROCERY), random.randint(250, 1800))
    if r() < 0.45: add(d, *random.choice(RIDES), random.randint(60, 420))
    if r() < 0.07: add(d, *random.choice(SHOP), random.randint(400, 4500))
    if r() < 0.15: add(d, *random.choice(PEOPLE), random.randint(100, 2500))
    if r() < 0.03: add(d, *random.choice(HEALTH), random.randint(150, 1400))
    if r() < 0.04: add(d, "BookMyShow", "bookmyshow@icici", random.randint(250, 900))
    if r() < 0.04: add(d, "Indian Oil", "iocl@sbi", random.randint(500, 1500))
    if r() < 0.05: add(d, *random.choice(PEOPLE), random.randint(200, 1500), "Credit")  # friends paying back
    d += timedelta(days=1)

m = START.replace(day=1)
while m <= END:
    def on(day): return m.replace(day=min(day, 28))
    add(on(1), "Ramesh Kumar", "ramesh.k@oksbi", 18000, kind="upi")                      # rent
    add(on(3), "Cult Fit", "cultfit@icici", 1500)
    add(on(5), "Netflix", "netflix@hdfcbank", 649)
    add(on(8), "TSSPDCL", "tsspdcl@icici", random.randint(1100, 2600))                   # electricity (varies)
    add(on(10), "Groww", "groww@icici", 5000)                                            # SIP
    add(on(12), "Spotify", "spotify@ybl", 119)
    add(on(15), "ACT Fibernet", "actfibernet@icici", 1049)
    add(on(20), "Jio Prepaid", "jio@paytm", 299)
    add(on(28), "ACME TECHNOLOGIES PVT LTD", "", 65000, "Credit", "salary")
    if random.random() < 0.6: add(on(random.randint(2, 25)), "ATM", "", random.choice([2000, 3000, 4000]), "Debit", "atm")
    if random.random() < 0.15: add(on(random.randint(2, 25)), "Cashback", "", random.randint(20, 150), "Credit", "cashback")
    if m.month in (3, 6, 9, 12): add(on(25), "Interest", "", random.randint(180, 320), "Credit", "interest")
    m = (m.replace(day=28) + timedelta(days=4)).replace(day=1)

add(date(2026, 3, 14), "Amazon", "amazon@apl", 1499, kind="upi")          # Prime
add(date(2026, 7, 14), "Croma Electronics", "croma@icici", 62499)            # laptop
add(date(2026, 10, 2), "MakeMyTrip", "makemytrip@icici", 14850)              # flights
add(date(2026, 10, 3), "IRCTC", "irctc@sbi", 1240)
add(date(2026, 11, 2), "Tanishq", "tanishq@hdfcbank", 24000)                 # jewellery
add(date(2026, 12, 1), "Zepto", "zepto@axl", 3900)                           # big December grocery run
add(date(2026, 12, 4), "Amazon", "amazon@apl", 8999)

rows.sort(key=lambda x: x[0])
IFSC = ["ICIC0000001", "HDFC0000123", "SBIN0000456", "UTIB0000789"]


def narration(d, merchant, vpa, kind, direction):
    ref = random.randint(10**11, 10**12 - 1)
    if kind == "upi":
        if direction == "Credit":
            return f"UPI-{merchant.upper()}-{vpa}-{random.choice(IFSC)}-{ref}-UPI"
        return f"UPI-{merchant.upper()}-{vpa}-{random.choice(IFSC)}-{ref}-UPI"
    if kind == "salary": return f"NEFT CR-HDFC0001234-{merchant}-SALARY-N{ref}"
    if kind == "atm": return f"ATW-512345XXXXXX1234-ATM HYDERABAD-{ref % 10**6}"
    if kind == "cashback": return f"UPI-CASHBACK REWARD-gpaycashback@okaxis-{random.choice(IFSC)}-{ref}-CASHBACK"
    return "CREDIT INTEREST CAPITALISED"


# ---- 1) bank statement (HDFC-style, DD/MM/YY, with preamble lines) ----------------------
bal = 85000.0
with open(OUT / "sample_bank_statement.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Account Statement - SAMPLE DATA (fictional)", "", "", "", "", "", ""])
    w.writerow(["Account No: XXXXXX1234", "", "", "", "", "", ""])
    w.writerow(["", "", "", "", "", "", ""])
    w.writerow(["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"])
    for d, merchant, vpa, amt, direction, kind in rows:
        bal += amt if direction == "Credit" else -amt
        ds = d.strftime("%d/%m/%y")
        ref = random.randint(10**11, 10**12 - 1)
        w.writerow([ds, narration(d, merchant, vpa, kind, direction), ref, ds,
                    f"{amt:.2f}" if direction == "Debit" else "", f"{amt:.2f}" if direction == "Credit" else "", f"{bal:.2f}"])

# ---- 2) UPI app export (PhonePe-style: newest first, 'Paid to ...', Dr/Cr column, some FAILED rows) ----
upi = [r for r in rows if r[5] in ("upi", "cashback")]
out = []
for d, merchant, vpa, amt, direction, kind in upi:
    name = "Cashback" if kind == "cashback" else merchant
    detail = f"Received from {name}" if direction == "Credit" else f"Paid to {name}"
    out.append([d.strftime("%d %b %Y"), f"{random.randint(1, 12):02d}:{random.randint(0, 59):02d} {random.choice(['AM', 'PM'])}",
                detail, "CREDIT" if direction == "Credit" else "DEBIT", f"{amt:.2f}", "SUCCESS"])
for _ in range(6):  # failed payments should be ignored by the app
    d = START + timedelta(days=random.randint(0, 300))
    out.append([d.strftime("%d %b %Y"), "10:15 AM", f"Paid to {random.choice(FOOD)[0]}", "DEBIT", f"{random.randint(100, 900)}.00", "FAILED"])
out.sort(key=lambda r: __import__("datetime").datetime.strptime(r[0], "%d %b %Y"), reverse=True)
with open(OUT / "sample_upi_app_export.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Date", "Time", "Transaction Details", "Type", "Amount", "Status"])
    w.writerows(out)

print(f"bank rows: {len(rows)}, upi-app rows: {len(out)}")
