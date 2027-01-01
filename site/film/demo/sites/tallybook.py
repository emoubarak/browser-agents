"""Tallybook: the bills of a small cafe. A bill is typed in, waits as a draft, and is booked by a person. One of the three papers is already in."""
import re

from kit import OK, esc, doc, top

HOSTS = ("tallybook.example",)
LOOK = "--c:#33508f;--ink:#1a2030;--soft:#5c667a;--bg:#fcfdff;--well:#eef1f8;--line:#e0e5ef"
CSS = """<style>table{width:100%;border-collapse:collapse;margin-top:16px;font-size:17px}th{font-weight:500;color:var(--soft);text-align:left;font-size:15px}td,th{padding:12px 14px;border-bottom:1px solid var(--line)}td:nth-child(5),th:nth-child(5){text-align:right;font-variant-numeric:tabular-nums}
.st{border-radius:99px;padding:4px 12px;font-size:15px;background:var(--well)}.st.d{background:#fdf0d8;color:#7a5200}.st.n{background:#e0f3e8;color:#146c3b}.bar{display:flex;justify-content:space-between;align-items:end;gap:20px}.bar .btn{width:auto;padding:0 24px;margin:0;line-height:54px}
.card{max-width:760px}.f{display:block;font-size:15px;color:var(--soft);margin-bottom:14px}.f .t{margin-top:5px}.r{display:grid;grid-template-columns:1fr 1fr;gap:16px}</style>"""
KEYS = ("vendor", "number", "billed", "due", "amount", "category")
OLD = [("Northgate Power", "88-20417", "12/18/2026", "01/08/2027", "212.60", "Utilities"), ("Rosa Linen Service", "RL-3307", "12/15/2026", "01/14/2027", "96.00", "Cleaning"),
       ("Hollow Oak Coffee Roasters", "HO-1182", "12/21/2026", "01/20/2027", "486.50", "Coffee and tea"), ("Bright Lane Print", "5521", "12/09/2026", "01/08/2027", "134.00", "Office")]
NEW = []   # the drafts; emptied when they are booked
BOOKED = []
head = lambda: top("Tallybook", "Cafe Marlow", [("Bills", "/", 0), ("New bill", "/bills/new", 1)])


def rows():
    line = lambda b, s, k: "<tr>" + "".join(f"<td>{esc(b[i])}</td>" for i in (0, 1, 2, 3)) + f'<td>${esc(b[4])}</td><td><span class="st {k}">{s}</span></td></tr>'
    return "".join([line(b, "Draft", "d") for b in NEW] + [line(b, "Booked", "n") for b in BOOKED] + [line(b, "Booked", "") for b in OLD])


def get(h, p, q):
    if p in ("/bills/new", "/new"):
        box = lambda k, t, v="": f'<label class="f">{t}<input class="t" name="{k}" autocomplete="off" placeholder="{v}"></label>'
        cat = '<label class="f">Category<select class="t" name="category"><option value="">Choose</option>' + "".join(f"<option>{c}</option>" for c in ("Coffee and tea", "Food", "Repairs", "Cleaning", "Utilities", "Office")) + "</select></label>"
        return doc("New bill, Tallybook", LOOK, CSS + head() + f'<main><h1>New bill</h1><form class="card" method="post" action="/bills" style="margin-top:18px">{box("vendor", "Vendor")}<div class="r">{box("number", "Invoice number")}{box("amount", "Amount, in dollars")}{box("billed", "Invoice date", "MM/DD/YYYY")}{box("due", "Due date", "MM/DD/YYYY")}</div>{cat}<button class="btn" type="submit">Save draft</button></form></main>', 1.2)
    return bills()


def bills(done=0):
    n = len(NEW)
    act = f'<form method="post" action="/book"><button class="btn" type="submit">Book {n} bill{"s" * (n > 1)}</button></form>' if n else '<a class="btn" href="/bills/new">New bill</a>'
    ok = f'<div class="ok" style="margin:0 0 14px">{OK}{done} bill{"s" * (done > 1)} booked</div>' if done else ""
    return doc("Bills, Tallybook", LOOK, CSS + head() + f'<main>{ok}<div class="bar"><div><h1>Bills</h1><p class="sub">{len(OLD) + len(BOOKED)} booked{f", {n} draft{chr(115) * (n > 1)}" if n else ""}</p></div>{act}</div>'
               f'<table><thead><tr><th>Vendor</th><th>Invoice</th><th>Date</th><th>Due</th><th>Amount</th><th></th></tr></thead><tbody>{rows()}</tbody></table></main>', 1.2)


def post(h, p, form):
    if p == "/book":
        n = len(NEW)
        BOOKED[:0] = NEW
        NEW.clear()
        return bills(n)
    NEW.insert(0, [re.sub(r"[$,]", "", form.get(k, "")) if k == "amount" else form.get(k, "") for k in KEYS])
    return bills()


def reset(): NEW.clear(), BOOKED.clear()
