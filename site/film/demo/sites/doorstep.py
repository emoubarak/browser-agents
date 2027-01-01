"""Doorstep: apartments to rent. The rent in the title is not what you pay: fees, pets and the trip to work are in the text."""
from kit import PIN, esc, doc, grid, one, top, write

HOSTS = ("doorstep.example",)
LOOK = "--c:#2f6b57;--ink:#1b2421;--soft:#5c6964;--bg:#fcfdfc;--well:#eef4f1;--line:#e0e9e5"
# picture, title, rent, place, minutes to Union Station, text
FLATS = [("a06", "Skyline one bedroom, 21st floor", 1790, "Downtown", 6, "Floor to ceiling windows. Plus a 165 dollar amenity fee and 90 dollars of utilities each month. Pets are welcome, 50 dollars a month each."),
         ("a02", "Brick loft, one bedroom", 1695, "Platte Street", 12, "Exposed brick, big windows, 680 sq ft. Water and heating included, electricity about 45 dollars. Cats are fine, no deposit."),
         ("a08", "Just painted, blue door", 1450, "Baker", 18, "One bedroom, 560 sq ft, hardwood floors. Utilities about 110 dollars. No pets, no exceptions."),
         ("a04", "Corner one bedroom with balcony", 1820, "Capitol Hill", 16, "Balcony over the trees, 640 sq ft. All utilities included. One cat is fine. Third floor, no elevator."),
         ("a03", "Garden level one bedroom", 1190, "Washington Park", 24, "Quiet lower level, one window at street height. Utilities included. Cats are fine."),
         ("a07", "Top floor studio under the roof", 1380, "Highlands", 19, "Skylight over the desk, wooden beams, 450 sq ft. Utilities included. Cat friendly, the owner has two."),
         ("a05", "Retro one bedroom, yellow kitchen", 1340, "Lakewood", 41, "Checkered floor, lots of charm, 600 sq ft. Utilities included. Pets are fine."),
         ("a09", "Two bedroom with dining room", 2450, "Five Points", 9, "Room for a table of six. Utilities not included. Pets on request."),
         ("a10", "One bedroom with a window seat", 1620, "City Park", 21, "Bay window, 590 sq ft. Flat 75 dollars a month for all utilities. Cats are fine, 25 dollars a month."),
         ("a11", "Ground floor with a private patio", 1740, "Berkeley", 22, "Fenced patio, 610 sq ft. Utilities about 95 dollars, parking 120 dollars and not optional. Dogs and cats are fine."),
         ("a01", "Sunny studio, arched window", 1410, "Uptown", 11, "Morning light, 420 sq ft. All utilities included. Sorry, no pets."),
         ("a12", "Renovated one bedroom, green tiles", 1680, "Sloan’s Lake", 34, "New bathroom, 620 sq ft. Utilities included. Cats are fine.")]
head = lambda q=None: top("Doorstep", "Lea Moreau", [("Saved", "/saved", 0), ("Messages", "/messages", 0)], q, "City or neighborhood")


def get(host, p, q):
    if p.startswith("/rent/"): return flat(p[6:])
    return doc("Apartments for rent in Denver, Doorstep", LOOK, head("Denver") + f'<main><h1>Apartments for rent in Denver</h1><p class="sub">{len(FLATS)} apartments, latest first</p>'
               + grid((f"/rent/{n}", n, f"${r:,}", t, w) for n, t, r, w, *_ in FLATS) + "</main>")


def flat(n, sent=None):
    x = next((f for f in FLATS if f[0] == n), None)
    if not x: return None
    _, t, r, w, m, s = x
    return doc(f"{t}, Doorstep", LOOK, head() + one(n, t, f"${r:,} a month", esc(s), [PIN + w, f"{m} min to Union Station by bus or train"], write("the owner", f"/rent/{n}", sent)))


def post(host, p, form): return flat(p[6:], form.get("message") or " ")
