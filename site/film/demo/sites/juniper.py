"""Juniper County, which does not exist: the public property records of one street. Who lives there and since when is in the record, never in a list."""
from kit import PIN, esc, doc, grid, one, top

HOSTS = ("junipercounty.example",)
LOOK = "--c:#2c5a72;--ink:#182228;--soft:#58666e;--bg:#fcfdfd;--well:#edf3f5;--line:#dee7ea"
# picture, number on the street, size, year built, owner, where the tax bill goes, last sale, homestead exemption, taxes, value
LAND = [("h07", 14, "3 bed, 1,120 sq ft", 1948, "D. Ferrow", "Tucson, AZ", 1998, 0, "Paid", 268000), ("h02", 18, "3 bed, 1,410 sq ft", 1979, "M. and L. Haskin", "18 Larkspur Lane", 2003, 1, "Paid", 312000),
        ("h10", 22, "2 bed, 905 sq ft", 1941, "R. Ostrand", "Duluth, MN", 2001, 0, "2025 unpaid, $3,140", 241000), ("h05", 27, "3 bed, 1,455 sq ft", 1936, "P. Wendell", "27 Larkspur Lane", 1994, 1, "Paid", 356000),
        ("h14", 31, "3 bed, 1,880 sq ft", 2019, "Blue Gate Homes LLC", "Dallas, TX", 2007, 0, "Paid", 498000), ("h03", 35, "3 bed, 1,290 sq ft", 1962, "S. Albrecht", "Portland, OR", 2022, 0, "Paid", 287000),
        ("h15", 40, "3 bed, 1,340 sq ft", 1929, "E. Corliss", "Savannah, GA", 1989, 0, "Paid", 274000), ("h01", 44, "3 bed, 1,380 sq ft", 1957, "J. Tamsin", "P.O. Box 212, Juniper", 2005, 1, "Paid", 301000),
        ("h16", 49, "4 bed, 2,050 sq ft", 1984, "A. and C. Brill", "49 Larkspur Lane", 2016, 1, "Paid", 389000), ("h09", 53, "3 bed, 1,480 sq ft", 1964, "T. Maddern", "Boise, ID", 2006, 0, "Paid", 294000),
        ("h11", 58, "Duplex, 1,960 sq ft", 1991, "Larkspur Housing Trust", "Juniper", 1999, 0, "Exempt", 402000), ("h12", 62, "3 bed, 1,620 sq ft", 1920, "N. Quill", "62 Larkspur Lane", 1987, 1, "Paid", 333000)]
head = lambda q=None: top("Juniper County", "Public access", [("Property records", "/", 0), ("Help", "/help", 0)], q, "Street or parcel")


def get(host, p, q):
    if p.startswith("/record/"): return record(p[8:])
    return doc("Larkspur Lane, Juniper County property records", LOOK, head("Larkspur Lane") + f'<main><h1>Larkspur Lane</h1><p class="sub">{len(LAND)} property records, open to everyone</p>'
               + grid((f"/record/{x[0]}", x[0], f"{x[1]} Larkspur Lane", x[2], f"Built in {x[3]}") for x in LAND) + "</main>")


def record(n):
    x = next((f for f in LAND if f[0] == n), None)
    if not x: return None
    n, a, size, built, who, mail, sold, home, tax, value = x
    line = lambda k, v: f'<div style="display:flex;justify-content:space-between;gap:20px;padding:11px 0;border-bottom:1px solid var(--line)"><span style="color:var(--soft)">{k}</span><b style="font-weight:600;text-align:right">{v}</b></div>'
    box = "".join(line(*r) for r in (("Owner", esc(who)), ("Tax bill sent to", esc(mail)), ("Last sale", sold), ("Homestead exemption", "Yes, owner lives here" if home else "None"), ("Property taxes", tax)))
    return doc(f"{a} Larkspur Lane, Juniper County", LOOK, head() + one(n, f"{a} Larkspur Lane", f"${value:,}", "Value set by the county for 2026.", [PIN + size, f"Built in {built}"], f'<div style="margin-top:12px">{box}</div>'))


def post(host, p, form): return None
