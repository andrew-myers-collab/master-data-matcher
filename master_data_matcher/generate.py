"""Synthetic sample generator. All names, streets, cities, and numbers are invented."""
import os
import random

from .engine import COLUMNS, write_csv

PREFIXES = ["Acme", "Zenith", "Bluefin", "Cobalt", "Driftwood", "Elmstone", "Foxglove", "Granite",
            "Harborview", "Ironleaf", "Juniper", "Kestrel", "Lumenor", "Maplecrest", "Northwind",
            "Oakhollow", "Pinecone", "Quarrystone", "Redfern", "Silverline", "Tidewater", "Umberly",
            "Vantor", "Willowby", "Yarrowfield", "Ashgrove", "Brightwater", "Cedarline", "Dovetail",
            "Emberly", "Fernwood", "Goldcrest", "Hollowmere", "Indigo", "Jasperton", "Kingsbrook",
            "Larkspur", "Moonridge", "Nettlefield", "Orchardine"]
INDUSTRIES = ["Dental", "Optical", "Medical", "Surgical", "Orthodontic", "Veterinary",
              "Clinical", "Wellness", "Imaging", "Hearing"]
TYPES = ["Supply", "Distribution", "Services", "Associates", "Manufacturing", "International",
         "Partners", "Group", "Products", "Solutions", "and Sons", "Lab and Supply"]
SUFFIXES = ["", ", Inc.", " LLC", " Corp.", " Co.", " Ltd.", ", Incorporated", " Company"]
NAME_ABBR = [("International", "Intl"), ("Manufacturing", "Mfg"), ("Distribution", "Dist"),
             ("Services", "Svcs"), ("Associates", "Assoc"), (" and ", " & ")]
STREETS = ["Oak", "Maple", "Cedar", "Birch", "Aspen", "Willow", "Elm", "Spruce", "Hickory", "Laurel",
           "Chestnut", "Poplar", "Sycamore", "Magnolia", "Alder", "Linden", "Hawthorn", "Tamarack",
           "Market", "Mill", "Ridge", "Lake", "Harbor", "Summit", "Meadow", "Valley", "Orchard",
           "Prairie", "Quartz", "Beacon"]
STREET_TYPES = [("Street", "St"), ("Avenue", "Ave"), ("Road", "Rd"), ("Boulevard", "Blvd"),
                ("Drive", "Dr"), ("Lane", "Ln"), ("Court", "Ct"), ("Highway", "Hwy"), ("Parkway", "Pkwy")]
DIRECTIONS = [("North", "N"), ("South", "S"), ("East", "E"), ("West", "W")]
CITY_HEADS = ["Amber", "Birch", "Copper", "Dusk", "Ember", "Frost", "Glen", "Hazel", "Ivory", "Jade",
              "Kettle", "Lantern"]
CITY_TAILS = ["vale", "mont", "haven", "port", "brook", "ford"]
STATES = ["IL", "OH", "TX", "CA", "NY", "PA", "GA", "WA", "CO", "MN"]
PHONE_FORMATS = ["({a}) 555-{l}", "{a}-555-{l}", "{a}.555.{l}", "+1 {a} 555 {l}", "{a}555{l}"]


class Factory:
    """Make unique invented entities from one random.Random."""

    def __init__(self, rng):
        self.rng = rng
        combos = [(p, i, t) for p in PREFIXES for i in INDUSTRIES for t in TYPES]
        rng.shuffle(combos)
        self.combos = combos
        self.phones = set()
        self.taxes = set()

    def name_base(self, avoid_prefix=None):
        while True:
            p, i, t = self.combos.pop()
            if p != avoid_prefix:
                return "%s %s %s" % (p, i, t)

    def phone(self):
        while True:
            ph = (self.rng.randint(201, 989), "01%02d" % self.rng.randint(0, 99))
            if ph not in self.phones and str(ph[0])[1:] != "11":
                self.phones.add(ph)
                return ph

    def tax(self):
        while True:
            t = "%02d-%07d" % (self.rng.randint(10, 99), self.rng.randint(0, 9999999))
            if t not in self.taxes:
                self.taxes.add(t)
                return t

    def street(self):
        r = self.rng
        return {"house": str(r.randint(1, 9899)), "dir": r.choice([None, None] + DIRECTIONS),
                "street": r.choice(STREETS), "type": r.choice(STREET_TYPES),
                "suite": r.choice([None, None, None, str(r.randint(1, 40) * 10)])}

    def city(self):
        return self.rng.choice(CITY_HEADS) + self.rng.choice(CITY_TAILS)

    def date(self, y0, y1):
        r = self.rng
        return "%d-%02d-%02d" % (r.randint(y0, y1), r.randint(1, 12), r.randint(1, 28))

    def entity(self):
        r = self.rng
        base = self.name_base()
        return {"base": base, "suffix": r.choice(SUFFIXES), "addr": self.street(),
                "city": self.city(), "state": r.choice(STATES), "postal5": "%05d" % r.randint(10000, 99999),
                "plus4": r.choice(["", "-%04d" % r.randint(1, 9999)]), "phone": self.phone(),
                "email": r.choice(["", "orders@%s.example" % base.split()[0].lower()]),
                "tax": self.tax() if r.random() < 0.5 else "", "abbr": r.random() < 0.5}


def render_address(addr, abbr):
    parts = [addr["house"]]
    if addr["dir"]:
        parts.append(addr["dir"][1] if abbr else addr["dir"][0])
    parts += [addr["street"], addr["type"][1] if abbr else addr["type"][0]]
    if addr["suite"]:
        parts += ["Ste" if abbr else "Suite", addr["suite"]]
    return " ".join(parts)


def render_phone(phone, rng):
    return rng.choice(PHONE_FORMATS).format(a=phone[0], l=phone[1])


def abbreviate_name(name):
    for full, short in NAME_ABBR:
        name = name.replace(full, short)
    return name


def row(e, rng, name=None, abbr=None, phone=None, tax=None, created=None, blank_address=False):
    """Render one CSV row (id is set later)."""
    abbr = e["abbr"] if abbr is None else abbr
    return {"name": name if name is not None else e["base"] + e["suffix"],
            "address1": "" if blank_address else render_address(e["addr"], abbr),
            "city": "" if blank_address else e["city"],
            "state": e["state"],
            "postal": "" if blank_address else e["postal5"] + e["plus4"],
            "phone": phone if phone is not None else render_phone(e["phone"], rng),
            "email": e["email"], "tax_id": e["tax"] if tax is None else tax,
            "created": created or ""}


def typo(text, rng):
    """Apply 1 or 2 character edits inside one long word, never at its first letter."""
    words = text.split(" ")
    idx = rng.choice([i for i, w in enumerate(words) if len(w) >= 5])
    w = list(words[idx])
    for _ in range(rng.choice([1, 2])):
        pos = rng.randint(1, len(w) - 2)
        op = rng.choice(["sub", "del", "swap"])
        if op == "sub":
            w[pos] = rng.choice([c for c in "aeiourstln" if c != w[pos]])
        elif op == "del":
            del w[pos]
        else:
            w[pos], w[pos + 1] = w[pos + 1], w[pos]
    words[idx] = "".join(w)
    return " ".join(words)


def new_suffix(e, rng):
    return rng.choice([s for s in SUFFIXES if s != e["suffix"]])


def generate_customers(seed=11):
    """Return (rows_a, rows_b, truth, truth_dedupe)."""
    rng = random.Random(seed)
    f = Factory(rng)
    a_rows, b_rows, links, dup_groups = [], [], [], []

    def add_a(e, **kw):
        r = row(e, rng, created=f.date(2018, 2022), **kw)
        a_rows.append(r)
        return r

    def add_b(e, **kw):
        r = row(e, rng, created=f.date(2023, 2025), **kw)
        b_rows.append(r)
        return r

    # 150 true matches.
    plan = ["C1"] * 40 + ["C2"] * 40 + ["C3"] * 30 + ["C4"] * 20 + ["C5"] * 20
    counters = {}
    for cat in plan:
        k = counters[cat] = counters.get(cat, 0) + 1
        e = f.entity()
        equal_tax = cat in ("C4", "C5") or (cat in ("C1", "C3") and k <= 10)
        if equal_tax:
            e["tax"] = f.tax()
        b_tax = e["tax"] if equal_tax else ""
        if cat == "C1":
            ra = add_a(e, blank_address=k <= 8)
            name = e["base"] + new_suffix(e, rng)
            name = rng.choice([name.upper(), name.lower(), name.replace(" ", "  ")])
            name = name.replace(",", "") if rng.random() < 0.5 else name
            rb = add_b(e, name=name, tax=b_tax)
        elif cat == "C2":
            ra = add_a(e, name=e["base"] + e["suffix"], abbr=False)
            phone = rng.choice(["555-0000", "(000) 000-0000"]) if k <= 10 else None
            rb = add_b(e, name=abbreviate_name(e["base"]) + e["suffix"], abbr=True, phone=phone, tax=b_tax)
        elif cat == "C3":
            ra = add_a(e)
            rb = add_b(e, name=typo(e["base"], rng) + e["suffix"], tax=b_tax)
        elif cat == "C4":
            ra = add_a(e)
            moved = dict(e, addr=f.street(), city=f.city(), postal5="%05d" % rng.randint(10000, 99999))
            while moved["addr"]["house"] == e["addr"]["house"] or moved["addr"]["street"] == e["addr"]["street"]:
                moved["addr"] = f.street()
            rb = add_b(moved, tax=b_tax)
        else:
            ra = add_a(e)
            rb = add_b(e, name=f.name_base(avoid_prefix=e["base"].split()[0]) + e["suffix"], tax=b_tax)
        links.append((ra, rb, "match", cat))

    # 30 hard negatives.
    for cat in ["H1"] * 10 + ["H2"] * 10 + ["H3"] * 10:
        e = f.entity()
        if cat == "H1":
            e["tax"] = e["tax"] or f.tax()
            ra = add_a(e)
            rb = add_b(e, tax=f.tax())
        elif cat == "H2":
            ra = add_a(e)
            other = dict(e, phone=f.phone(), addr=dict(e["addr"], suite=str(rng.randint(41, 90) * 10)))
            rb = add_b(other, name=f.name_base(avoid_prefix=e["base"].split()[0]) + new_suffix(e, rng), tax="")
        else:
            ra = add_a(e)
            other = dict(e, addr=f.street(), city=f.city(), phone=f.phone(),
                         state=rng.choice([s for s in STATES if s != e["state"]]),
                         postal5="%05d" % rng.randint(10000, 99999))
            rb = add_b(other, tax="")
        links.append((ra, rb, "nonmatch", cat))

    # 70 A-only entities; 12 get one duplicate row and 2 get two duplicate rows.
    for k in range(70):
        e = f.entity()
        ra = add_a(e)
        copies = 1 if k < 12 else 2 if k < 14 else 0
        group = [ra]
        for _ in range(copies):
            name = rng.choice([str.upper, str.lower, str.title])(e["base"]) + rng.choice(["", e["suffix"]])
            group.append(add_a(e, name=name, abbr=not e["abbr"]))
        if copies:
            dup_groups.append(group)

    # 50 B-only entities.
    for _ in range(50):
        add_b(f.entity())

    rng.shuffle(a_rows)
    rng.shuffle(b_rows)
    for i, r in enumerate(a_rows, 1):
        r["id"] = "A-%04d" % i
    for i, r in enumerate(b_rows, 1):
        r["id"] = "B-%04d" % i
    truth = sorted([ra["id"], rb["id"], label, cat] for ra, rb, label, cat in links)
    truth_dedupe = sorted([r["id"], "D%02d" % g]
                          for g, group in enumerate(sorted(dup_groups, key=lambda grp: min(x["id"] for x in grp)), 1)
                          for r in group)
    return a_rows, b_rows, truth, truth_dedupe


ITEM_NOUNS = ["Spatula", "Mirror", "Explorer", "Scaler", "Tweezer", "Probe", "Forceps", "Retractor",
              "Burnisher", "Carver", "Plugger", "Syringe", "Tray", "Cassette", "Bracket"]
ITEM_ADJ = ["Stainless", "Double End", "Single End", "Autoclavable", "Lightweight", "Heavy Duty",
            "Mini", "Wide", "Curved", "Straight"]
UOMS = ["EA", "BX", "PK", "CS"]


def generate_items(seed=11):
    """Small item profile: 30 matches (I1 exact part, I2 part typo, I3 no part in B), 30 A-only, 20 B-only."""
    rng = random.Random(seed)
    combos = [(a, n, s) for a in ITEM_ADJ for n in ITEM_NOUNS for s in range(4, 13)]
    rng.shuffle(combos)
    parts = set()

    def entity():
        adj, noun, size = combos.pop()
        while True:
            part = "DM%s-%07d" % (rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ"), rng.randint(0, 9999999))
            if part not in parts:
                parts.add(part)
                break
        return {"description": "%s %s %d in" % (adj, noun, size), "mfr_part": part,
                "uom": rng.choice(UOMS), "created": "%d-%02d-%02d" % (rng.randint(2018, 2025),
                                                                     rng.randint(1, 12), rng.randint(1, 28))}

    a_rows, b_rows, links = [], [], []
    for cat in ["I1"] * 10 + ["I2"] * 10 + ["I3"] * 10:
        e = entity()
        b = dict(e)
        if cat == "I1":
            b["description"] = e["description"].upper()
            b["mfr_part"] = e["mfr_part"].replace("-", "")
        elif cat == "I2":
            digits = list(e["mfr_part"])
            pos = rng.randint(len(digits) - 4, len(digits) - 1)
            digits[pos] = str((int(digits[pos]) + 1) % 10)
            b["mfr_part"] = "".join(digits)
        else:
            b["mfr_part"] = ""
            b["description"] = e["description"].lower()
        a_rows.append(e)
        b_rows.append(b)
        links.append((e, b, "match", cat))
    a_rows += [entity() for _ in range(30)]
    b_rows += [entity() for _ in range(20)]
    rng.shuffle(a_rows)
    rng.shuffle(b_rows)
    for i, r in enumerate(a_rows, 1):
        r["id"] = "IA-%04d" % i
    for i, r in enumerate(b_rows, 1):
        r["id"] = "IB-%04d" % i
    truth = sorted([ea["id"], eb["id"], label, cat] for ea, eb, label, cat in links)
    return a_rows, b_rows, truth


ROUND1_SEED = 21
PROVINCES = ["ON", "QC", "BC", "AB", "MB", "NS"]
PCODE_FIRST, PCODE_NEXT = "ABCEGHJKLMNPRSTVXY", "ABCEGHJKLMNPRSTVWXYZ"


def generate_round1(seed=ROUND1_SEED):
    """Canadian customers for the Round 1 options: 12 dotted suffixes, 10 blank cities, 8 plain matches.

    Both lists use the ids K-0001 and up, so the match needs --allow-shared-ids.
    """
    rng = random.Random(seed)
    f = Factory(rng)

    def entity():
        e = f.entity()
        e["state"] = rng.choice(PROVINCES)
        e["tax"] = ""
        e["plus4"] = ""
        e["postal5"] = "%s%d%s %d%s%d" % (rng.choice(PCODE_FIRST), rng.randint(0, 9), rng.choice(PCODE_NEXT),
                                         rng.randint(0, 9), rng.choice(PCODE_NEXT), rng.randint(0, 9))
        e["suffix"] = ""
        return e

    a_rows, b_rows, links = [], [], []
    for cat in ["R1"] * 12 + ["R2"] * 10 + ["R3"] * 8:
        e = entity()
        if cat == "R1":
            ra = row(e, rng, name=e["base"] + ", L.L.C.", abbr=False)
            rb = row(e, rng, name=e["base"] + " LLC", abbr=True)
        elif cat == "R2":
            # Both cities are blank, the phone is on one side only, the street type and direction differ.
            ra = row(e, rng, name=e["base"], abbr=False)
            other_type = rng.choice([t for t in STREET_TYPES if t != e["addr"]["type"]])
            other_dir = rng.choice([d for d in DIRECTIONS if d != e["addr"]["dir"]])
            moved = dict(e, addr=dict(e["addr"], type=other_type, dir=other_dir))
            rb = row(moved, rng, name=e["base"].upper(), abbr=False, phone="")
            ra["city"] = rb["city"] = ""
        else:
            ra = row(e, rng, name=e["base"] + " Inc.", abbr=False)
            rb = row(e, rng, name=e["base"].lower(), abbr=True)
        a_rows.append(ra)
        b_rows.append(rb)
        links.append((ra, rb, "match", cat))
    for _ in range(10):
        a_rows.append(row(entity(), rng))
    for _ in range(10):
        b_rows.append(row(entity(), rng))
    rng.shuffle(a_rows)
    rng.shuffle(b_rows)
    for i, r in enumerate(a_rows, 1):
        r["id"] = "K-%04d" % i
        r["created"] = f.date(2018, 2022)
    for i, r in enumerate(b_rows, 1):
        r["id"] = "K-%04d" % i
        r["created"] = f.date(2023, 2025)
    truth = sorted([ra["id"], rb["id"], label, cat] for ra, rb, label, cat in links)
    return a_rows, b_rows, truth


def write_sample(out, seed=11, kind="customer"):
    """Write the sample files; return the list of written paths."""
    os.makedirs(out, exist_ok=True)
    if kind == "round1":
        a_rows, b_rows, truth = generate_round1(seed)
        cols = COLUMNS["customer"]
        files = {"round1_a.csv": (cols, [[r[c] for c in cols] for r in a_rows]),
                 "round1_b.csv": (cols, [[r[c] for c in cols] for r in b_rows]),
                 "round1_truth.csv": (["id_a", "id_b", "label", "category"], truth)}
    elif kind == "customer":
        a_rows, b_rows, truth, truth_dedupe = generate_customers(seed)
        cols = COLUMNS["customer"]
        files = {"customers_a.csv": (cols, [[r[c] for c in cols] for r in a_rows]),
                 "customers_b.csv": (cols, [[r[c] for c in cols] for r in b_rows]),
                 "truth.csv": (["id_a", "id_b", "label", "category"], truth),
                 "truth_dedupe.csv": (["id", "cluster"], truth_dedupe)}
    else:
        a_rows, b_rows, truth = generate_items(seed)
        cols = COLUMNS["item"]
        files = {"items_a.csv": (cols, [[r[c] for c in cols] for r in a_rows]),
                 "items_b.csv": (cols, [[r[c] for c in cols] for r in b_rows]),
                 "truth.csv": (["id_a", "id_b", "label", "category"], truth)}
    paths = []
    for name, (header, rows) in files.items():
        path = os.path.join(out, name)
        write_csv(path, header, rows)
        paths.append(path)
    return paths
