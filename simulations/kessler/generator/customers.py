"""Generate Kessler's customers, delivery addresses, part-number cross-references
and wholesaler price lists, with ground truth.

Fifty fictional B2B customers in four segments. Names, towns and streets come
from small hand-written lists (not Faker), so the output never changes between
library versions and no real town or street is used. Email domains use the
reserved .example top-level domain, so no generated address can be real.

Reads:
    data/erp/articles.csv              written by catalogue.py

Outputs:
    data/erp/customers.csv             customer master data
    data/erp/delivery_addresses.csv    one or more delivery addresses per customer
    data/erp/crossref.csv              customer part numbers -> Kessler article numbers
    data/erp/pricelists.csv            wholesaler net prices per article
    eval/customers_truth.json          ground truth: tricky customers, price rules,
                                       ordering habits for the order generator

Usage:
    python customers.py --preview   print samples and counts, write nothing
    python customers.py             write all files

Standard library only; runs on Python 3.12+.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from dataclasses import asdict, dataclass, fields
from pathlib import Path

SEED = 42
GENERATOR_VERSION = "1.0"

ROOT = Path(__file__).resolve().parent.parent
ARTICLES_CSV = ROOT / "data" / "erp" / "articles.csv"
CUSTOMERS_CSV = ROOT / "data" / "erp" / "customers.csv"
DELIVERY_CSV = ROOT / "data" / "erp" / "delivery_addresses.csv"
CROSSREF_CSV = ROOT / "data" / "erp" / "crossref.csv"
PRICELISTS_CSV = ROOT / "data" / "erp" / "pricelists.csv"
TRUTH_JSON = ROOT / "eval" / "customers_truth.json"

MAIL_TLD = "example"  # RFC 2606 reserved: never a real domain

# --------------------------------------------------------------------------
# Segments (from the spec)
# --------------------------------------------------------------------------

SEGMENTS = {
    # code: (count, German label, discount range in %, payment terms options)
    "machine_builder": (15, "Maschinenbau", (15, 25),
                        ["30 Tage netto", "14 Tage 2 % Skonto, 30 Tage netto",
                         "60 Tage netto"]),
    "cabinet_builder": (12, "Schaltanlagenbau", (10, 15),
                        ["14 Tage 2 % Skonto, 30 Tage netto", "30 Tage netto"]),
    "metal_workshop": (15, "Metallbau", None,
                       ["14 Tage netto", "30 Tage netto", "Sofort ohne Abzug"]),
    "wholesaler": (8, "Großhandel", None,
                   ["30 Tage netto", "10 Tage 3 % Skonto, 45 Tage netto"]),
}
CREDIT_LIMIT_RANGE = {  # EUR, rounded to 5,000
    "machine_builder": (50_000, 150_000), "cabinet_builder": (20_000, 60_000),
    "metal_workshop": (5_000, 20_000), "wholesaler": (80_000, 250_000),
}
# How each segment usually sends orders (used by the order generator, step 5).
ORDER_FORMATS = {
    "machine_builder": ["pdf_po"],
    "cabinet_builder": ["email"],
    "metal_workshop": ["email", "email", "fax_scan"],
    "wholesaler": ["excel"],
}
CROSSREF_CUSTOMERS = 10  # machine builders with their own part numbers
WHOLESALER_NET_FACTOR = (0.60, 0.72)  # net price = list price x factor
WHOLESALER_ASSORTMENT = (60, 120)     # articles per wholesaler price list

# --------------------------------------------------------------------------
# Name lists (fictional combinations; check against the Handelsregister
# before publishing, as the project rules say)
# --------------------------------------------------------------------------

# Chosen so no two are near-duplicates; the designed look-alike pair
# (Maier / Meier) is added separately.
SURNAMES = [
    "Albrecht", "Baumann", "Brandt", "Dietrich", "Engel", "Frank", "Graf",
    "Hahn", "Haas", "Jung", "Keller", "Lang", "Lorenz", "Ludwig", "Otto",
    "Pohl", "Roth", "Sauer", "Schulte", "Seidel", "Simon", "Thiel", "Vogel",
    "Walter", "Winkler", "Ziegler", "Brenner", "Hofmann", "Kuhn", "Berger",
    "Busch", "Fuchs", "Horn", "Lehmann", "Peters", "Kirchner", "Schreiber",
    "Stein", "Wolf", "Zimmer", "Böhm", "Neubauer", "Eckert", "Gerlach",
    "Hartmann", "Ebner", "Reuter", "Kramer", "Moser", "Wagenknecht",
]
FIRST_NAMES = [
    "Andreas", "Birgit", "Claudia", "Daniel", "Elke", "Frank", "Gabriele",
    "Heike", "Jens", "Jürgen", "Katrin", "Lars", "Markus", "Monika", "Nicole",
    "Oliver", "Petra", "Ralf", "Sabine", "Stefan", "Tanja", "Thomas", "Ute",
    "Volker", "Yvonne", "Sven", "Anja", "Christian", "Julia", "Michael",
    "Sandra", "Tobias", "Martina", "Matthias", "Silke", "Dirk", "Kerstin",
    "Uwe", "Melanie", "Florian", "Emre", "Ivana", "Piotr", "Elena", "Murat",
    "Katarzyna",
]
CONTACT_SURNAMES = [
    "Schuster", "Krüger", "Arnold", "Beck", "Franke", "Günther", "Hoffmann",
    "Jäger", "Kaiser", "Lindner", "Maurer", "Neumann", "Pfeiffer", "Ritter",
    "Schmid", "Stark", "Vetter", "Weiß", "Kowalski", "Demir", "Petrović",
    "Novak", "Öztürk", "Herrmann", "Kühne", "Brandl", "Sommer", "Haller",
]
TOWN_STEMS = ["Linden", "Birken", "Eichen", "Erlen", "Wald", "Rot", "Hohen",
              "Buchen", "Tannen", "Weiden", "Ahorn", "Feld", "Mühl", "Stein"]
TOWN_SUFFIXES = ["bach", "feld", "hausen", "heim", "dorf", "ingen", "stetten",
                 "au", "berg", "weiler"]
TOWN_PREFIXES = ["", "", "", "Ober", "Unter", "Neu", "Alt"]
STREETS = ["Industriestraße", "Gewerbestraße", "Am Werkhof", "Hafenweg",
           "Werkstraße", "Lindenallee", "Mühlweg", "Talstraße",
           "Im Gewerbegebiet", "Daimlerweg", "Ringstraße", "Bahnhofstraße",
           "Siedlerweg", "Am Kanal", "Gartenstraße", "Schmiedgasse"]
# Postal code ranges by rough region: most customers are near Kessler (BW).
PLZ_RANGES = [((70000, 79999), 0.55), ((88000, 89999), 0.10),
              ((80000, 87999), 0.15), ((90000, 97999), 0.10),
              ((40000, 59999), 0.10)]

COMPANY_PATTERNS = {
    "machine_builder": ["{s} Maschinenbau GmbH", "{s} Anlagentechnik GmbH",
                        "{s} Sondermaschinen GmbH & Co. KG",
                        "{s} Fördertechnik GmbH", "{s} Präzisionstechnik GmbH"],
    "cabinet_builder": ["{s} Schaltanlagenbau GmbH", "Elektrotechnik {s} GmbH",
                        "{s} Steuerungstechnik GmbH",
                        "{s} Elektro- und Schaltschrankbau GmbH"],
    "metal_workshop": ["Metallbau {s}", "Schlosserei {s}",
                       "{s} Stahl- und Metallbau GmbH", "Metallbau {s} e.K.",
                       "Schweißtechnik {s}"],
    "wholesaler": ["{s} Industriebedarf GmbH", "{s} Technischer Handel GmbH",
                   "{s} Werkzeug- und Industriehandel KG",
                   "{s} Befestigungstechnik Vertrieb GmbH"],
}


# --------------------------------------------------------------------------
# Records
# --------------------------------------------------------------------------

@dataclass
class Customer:
    customer_no: str
    company_name: str
    segment: str
    segment_label: str
    street: str
    postal_code: str
    city: str
    country: str
    contact_name: str
    contact_email: str
    payment_terms: str
    discount_pct: int | None
    price_list: str
    credit_limit_eur: int
    credit_hold: bool


@dataclass
class DeliveryAddress:
    customer_no: str
    address_id: str
    name: str
    street: str
    postal_code: str
    city: str
    is_default: bool


@dataclass
class CrossRef:
    customer_no: str
    customer_part_no: str
    customer_description: str
    article_no: str


@dataclass
class PriceListEntry:
    price_list: str
    customer_no: str
    article_no: str
    net_price_per_100_eur: float


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def ascii_fold(text: str) -> str:
    table = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
                           "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ć": "c", "š": "s",
                           "č": "c", "ž": "z"})
    return text.translate(table)


def slug(text: str) -> str:
    out = ascii_fold(text).lower()
    for ch in " .&,+/":
        out = out.replace(ch, "-")
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")


def levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


class Places:
    """Hands out unique fictional towns and addresses."""

    def __init__(self, rng: random.Random):
        self.rng = rng
        self.used_towns: set[str] = {"Lindenau"}  # Kessler's own town

    def town(self) -> str:
        while True:
            prefix = self.rng.choice(TOWN_PREFIXES)
            core = self.rng.choice(TOWN_STEMS) + self.rng.choice(TOWN_SUFFIXES)
            # "Ober" + "Lindenbach" -> "Oberlindenbach"
            name = prefix + core.lower() if prefix else core
            if name not in self.used_towns:
                self.used_towns.add(name)
                return name

    def postal_code(self) -> str:
        roll, acc = self.rng.random(), 0.0
        for (low, high), weight in PLZ_RANGES:
            acc += weight
            if roll <= acc:
                return f"{self.rng.randint(low, high):05d}"
        return f"{self.rng.randint(*PLZ_RANGES[0][0]):05d}"

    def address(self) -> tuple[str, str, str]:
        street = f"{self.rng.choice(STREETS)} {self.rng.randint(1, 140)}"
        return street, self.postal_code(), self.town()


def contact(rng: random.Random, used: set[str]) -> str:
    while True:
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(CONTACT_SURNAMES)}"
        if name not in used:
            used.add(name)
            return name


def email_for(name: str, domain: str) -> str:
    first, last = name.split(" ", 1)
    return f"{slug(first)}.{slug(last)}@{domain}"


# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------

def company_domain(company: str) -> str:
    core = company
    for suffix in [" GmbH & Co. KG", " GmbH", " KG", " e.K."]:
        core = core.replace(suffix, "")
    # Real firms shorten long names: "Brenner Werkzeug- und Industriehandel"
    # -> "brenner-werkzeug".
    return f"{slug(' '.join(core.split()[:2]))}.{MAIL_TLD}"


def build_customers(rng: random.Random) -> tuple[list[Customer], list[DeliveryAddress], dict]:
    places = Places(rng)
    used_contacts: set[str] = set()
    surnames = SURNAMES[:]
    rng.shuffle(surnames)

    # Designed look-alike pair first, so the rest can be checked against it.
    plan: list[tuple[str, str]] = [
        ("machine_builder", "Maier Maschinenbau GmbH"),
        ("machine_builder", "Meier Anlagenbau GmbH"),
    ]
    for segment, (count, *_rest) in SEGMENTS.items():
        already = sum(1 for s, _ in plan if s == segment)
        for _ in range(count - already):
            pattern = rng.choice(COMPANY_PATTERNS[segment])
            plan.append((segment, pattern.format(s=surnames.pop())))

    # Customer numbers follow creation order in a real ERP, not segment order.
    rng.shuffle(plan)

    customers, addresses = [], []
    for i, (segment, company) in enumerate(plan):
        count, label, discount_range, terms = SEGMENTS[segment]
        customer_no = str(10001 + i)
        street, plz, city = places.address()
        domain = company_domain(company)
        person = contact(rng, used_contacts)
        if segment == "machine_builder" and rng.random() < 0.5:
            email = f"einkauf@{domain}"
        else:
            email = email_for(person, domain)
        low, high = CREDIT_LIMIT_RANGE[segment]
        if segment == "metal_workshop":
            discount = rng.choice([0, 0, 5])
        elif discount_range:
            discount = rng.randint(*discount_range)
        else:
            discount = None
        customers.append(Customer(
            customer_no=customer_no,
            company_name=company,
            segment=segment,
            segment_label=label,
            street=street, postal_code=plz, city=city, country="DE",
            contact_name=person,
            contact_email=email,
            payment_terms=rng.choice(terms),
            discount_pct=discount,
            price_list=f"PL-{customer_no}" if segment == "wholesaler" else "",
            credit_limit_eur=rng.randrange(low, high + 1, 5_000),
            credit_hold=False,
        ))
        addresses.append(DeliveryAddress(customer_no, f"{customer_no}-01", company,
                                         street, plz, city, True))

    tricky = make_tricky(customers, addresses, places, rng, used_contacts)
    check_names(customers, tricky)
    return customers, addresses, tricky


def make_tricky(customers: list[Customer], addresses: list[DeliveryAddress],
                places: Places, rng: random.Random, used_contacts: set[str]) -> dict:
    by_name = {c.company_name: c for c in customers}
    maier = by_name["Maier Maschinenbau GmbH"]
    meier = by_name["Meier Anlagenbau GmbH"]

    def pick(segment: str, exclude: set[str]) -> Customer:
        pool = [c for c in customers if c.segment == segment and c.customer_no not in exclude]
        return rng.choice(pool)

    taken = {maier.customer_no, meier.customer_no}

    # Two delivery addresses in different towns; orders name only the town.
    two_addr = pick("machine_builder", taken)
    taken.add(two_addr.customer_no)
    street, plz, city = places.address()
    addresses.append(DeliveryAddress(two_addr.customer_no, f"{two_addr.customer_no}-02",
                                     f"{two_addr.company_name}, Werk 2",
                                     street, plz, city, False))

    # Contact person changed: the ERP still has the old person; orders come
    # from a new, unknown address.
    changed = pick("cabinet_builder", taken)
    taken.add(changed.customer_no)
    new_person = contact(rng, used_contacts)
    new_email = email_for(new_person, company_domain(changed.company_name))

    # Credit hold: orders must be flagged, not processed.
    hold = pick("metal_workshop", taken)
    hold.credit_hold = True

    return {
        "similar_names": {
            "customers": [maier.customer_no, meier.customer_no],
            "names": [maier.company_name, meier.company_name],
        },
        "two_delivery_addresses": {
            "customer_no": two_addr.customer_no,
            "addresses": [a.address_id for a in addresses
                          if a.customer_no == two_addr.customer_no],
            "cities": [a.city for a in addresses if a.customer_no == two_addr.customer_no],
        },
        "contact_changed": {
            "customer_no": changed.customer_no,
            "erp_contact": changed.contact_name,
            "erp_email": changed.contact_email,
            "new_contact": new_person,
            "new_sender_email": new_email,
        },
        "credit_hold": {
            "customer_no": hold.customer_no,
            "reason": "überfällige Rechnungen",
        },
    }


def check_names(customers: list[Customer], tricky: dict) -> None:
    """Fail if any two company names are look-alikes besides the designed pair."""
    designed = set(tricky["similar_names"]["customers"])
    names = [(c.customer_no, c.company_name.split()[0] if not c.company_name.startswith(
        ("Metallbau", "Schlosserei", "Elektrotechnik", "Schweißtechnik"))
        else c.company_name.split()[1]) for c in customers]
    for i, (no_a, a) in enumerate(names):
        for no_b, b in names[i + 1:]:
            if {no_a, no_b} == designed:
                continue
            limit = 2 if min(len(a), len(b)) >= 6 else 1
            assert levenshtein(a.lower(), b.lower()) > limit, f"look-alike names: {a} / {b}"


# --------------------------------------------------------------------------
# Cross-references (machine builders' own part numbers)
# --------------------------------------------------------------------------

# Each customer formats part numbers and descriptions its own way.
PART_NO_STYLES = [
    lambda r: f"{r.randint(100, 999)}-{r.randint(1000, 9999)}-{r.randint(10, 99)}",
    lambda r: f"NT-{r.randint(10000, 99999)}",
    lambda r: f"{r.randint(1000, 9999)}.{r.randint(100, 999)}",
    lambda r: f"MB{r.randint(100000, 999999)}",
    lambda r: f"E{r.randint(10, 99)}-{r.randint(1000, 9999)}",
]

FINISH_WORDS = {
    # style -> finish code -> word
    "iso_caps": {"VZ": "ZN", "SW": "BLK", "A2": "A2", "A4": "A4", "PA": "PA", "ST": "ZN"},
    "din_de": {"VZ": "verz.", "SW": "sw", "A2": "V2A", "A4": "V4A", "PA": "Nylon", "ST": "verz."},
    "english": {"VZ": "zinc", "SW": "black", "A2": "stainless A2", "A4": "stainless A4",
                "PA": "nylon", "ST": "zinc"},
}
FAMILY_WORDS = {
    "iso_caps": {"933": "SECHSKANTSCHR.", "934": "SECHSKANTMUTTER", "912": "ZYL.SCHR.",
                 "125": "U-SCHEIBE", "976": "GEWINDESTANGE", "DUE": "DUEBEL"},
    "din_de": {"933": "Sechskantschraube", "934": "Mutter", "912": "Zylinderschraube",
               "125": "Scheibe", "976": "Gewindestange", "DUE": "Dübel"},
    "english": {"933": "Hex bolt", "934": "Hex nut", "912": "Socket head cap screw",
                "125": "Washer", "976": "Threaded rod", "DUE": "Wall plug"},
}


def describe(article: dict, style: str) -> str:
    fam, fin = article["family"], article["finish_code"]
    if fam == "DRT":
        word = {"iso_caps": "DREHTEIL ZCHN.", "din_de": "Drehteil Zeichnung",
                "english": "Turned part drawing"}[style]
        return f"{word} {article['drawing_no']}"
    family_word = FAMILY_WORDS[style][fam]
    finish_word = FINISH_WORDS[style][fin]
    d, length = article["diameter_mm"], article["length_mm"]
    size = f"M{d}" if fam != "DUE" else f"{d}"
    if length and fam in {"933", "912", "DUE"}:
        size += f"X{length}" if style == "iso_caps" else f"x{length}"
    standard = article["iso"] if style in {"iso_caps", "english"} else article["din"]
    standard = standard.replace(" ", "") if style == "iso_caps" else standard
    strength = article["strength_class"] if fin in {"VZ", "SW"} else ""
    parts = [family_word, standard, size, strength, finish_word]
    text = " ".join(p for p in parts if p)
    return text.upper() if style == "iso_caps" else text


def build_crossrefs(customers: list[Customer], articles: list[dict],
                    rng: random.Random) -> tuple[list[CrossRef], dict]:
    machine = [c for c in customers if c.segment == "machine_builder"]
    xref_customers = sorted(rng.sample(machine, CROSSREF_CUSTOMERS),
                            key=lambda c: c.customer_no)
    stock_articles = [a for a in articles if a["status"] == "active"
                      and a["family"] in {"933", "934", "912", "125"}]
    turned = [a for a in articles if a["family"] == "DRT"]

    styles = ["iso_caps", "din_de", "english"]
    rows, owners = [], {}
    # Each turned part belongs to exactly one of these customers.
    turned_owner = {a["article_no"]: rng.choice(xref_customers).customer_no for a in turned}

    for cust in xref_customers:
        part_style = rng.choice(PART_NO_STYLES)
        desc_style = rng.choice(styles)
        picks = rng.sample(stock_articles, rng.randint(15, 25))
        picks += [a for a in turned if turned_owner[a["article_no"]] == cust.customer_no]
        used_numbers: set[str] = set()
        for art in picks:
            while True:
                part_no = part_style(rng)
                if part_no not in used_numbers:
                    used_numbers.add(part_no)
                    break
            rows.append(CrossRef(cust.customer_no, part_no, describe(art, desc_style),
                                 art["article_no"]))
        owners[cust.customer_no] = {"part_no_example": rows[-1].customer_part_no,
                                    "description_style": desc_style}

    truth = {
        "customers_with_crossref": [c.customer_no for c in xref_customers],
        "styles": owners,
        "turned_part_owner": turned_owner,
    }
    return rows, truth


# --------------------------------------------------------------------------
# Wholesaler price lists
# --------------------------------------------------------------------------

def build_pricelists(customers: list[Customer], articles: list[dict],
                     rng: random.Random) -> list[PriceListEntry]:
    sellable = [a for a in articles if a["status"] == "active" and a["family"] != "DRT"]
    rows = []
    for cust in customers:
        if cust.segment != "wholesaler":
            continue
        picks = rng.sample(sellable, rng.randint(*WHOLESALER_ASSORTMENT))
        for art in sorted(picks, key=lambda a: a["article_no"]):
            net = float(art["list_price_per_100_eur"]) * rng.uniform(*WHOLESALER_NET_FACTOR)
            rows.append(PriceListEntry(cust.price_list, cust.customer_no,
                                       art["article_no"], round(net, 2)))
    return rows


# --------------------------------------------------------------------------
# Truth and output
# --------------------------------------------------------------------------

PRICE_RULES = {
    "wholesaler": "net price from the customer's price list; articles not on the list "
                  "fall back to the list tier price without discount",
    "turned_parts": "list price per 100 from the catalogue, no customer discount",
    "others": "catalogue tier price (by number of sales units) x (1 - customer discount_pct/100)",
}


def to_row(record) -> dict:
    data = asdict(record)
    out = {}
    for key, value in data.items():
        if isinstance(value, bool):
            out[key] = "true" if value else "false"
        elif value is None:
            out[key] = ""
        else:
            out[key] = value
    return out


def write_csv(path: Path, records: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    names = [f.name for f in fields(records[0])]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        writer.writerows(to_row(r) for r in records)


def load_articles() -> list[dict]:
    if not ARTICLES_CSV.exists():
        raise SystemExit(f"{ARTICLES_CSV} not found: run catalogue.py first")
    with ARTICLES_CSV.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def build_all():
    rng = random.Random(SEED)
    articles = load_articles()
    customers, addresses, tricky = build_customers(rng)
    crossrefs, xref_truth = build_crossrefs(customers, articles, rng)
    pricelists = build_pricelists(customers, articles, rng)

    counts: dict[str, int] = {}
    for c in customers:
        counts[c.segment] = counts.get(c.segment, 0) + 1
    truth = {
        "generator": "simulations/kessler/generator/customers.py",
        "generator_version": GENERATOR_VERSION,
        "seed": SEED,
        "customer_count": len(customers),
        "counts_by_segment": counts,
        "tricky_customers": tricky,
        "crossref": xref_truth,
        "price_rules": PRICE_RULES,
        "order_formats": {c.customer_no: rng.choice(ORDER_FORMATS[c.segment])
                          for c in customers},
    }
    return customers, addresses, crossrefs, pricelists, truth


def preview(customers, addresses, crossrefs, pricelists, truth) -> None:
    cols = ["customer_no", "company_name", "segment", "city", "contact_email",
            "payment_terms", "discount_pct", "price_list", "credit_hold"]
    print("customers (first 8):")
    for c in customers[:8]:
        r = to_row(c)
        print("  " + " | ".join(str(r[k]) for k in cols))
    print("\ncrossref (one customer, first 5):")
    first = crossrefs[0].customer_no
    for x in [x for x in crossrefs if x.customer_no == first][:5]:
        print(f"  {x.customer_no} | {x.customer_part_no} | {x.customer_description} | {x.article_no}")
    print("\npricelists (first 3):")
    for p in pricelists[:3]:
        print(f"  {p.price_list} | {p.article_no} | {p.net_price_per_100_eur}")
    print("\ntricky customers:")
    print(json.dumps(truth["tricky_customers"], ensure_ascii=False, indent=2))
    print(f"\ncustomers: {len(customers)} {truth['counts_by_segment']}")
    print(f"delivery addresses: {len(addresses)}, crossref rows: {len(crossrefs)}, "
          f"price list rows: {len(pricelists)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preview", action="store_true",
                        help="print samples and counts, write nothing")
    args = parser.parse_args()
    customers, addresses, crossrefs, pricelists, truth = build_all()
    if args.preview:
        preview(customers, addresses, crossrefs, pricelists, truth)
        return
    write_csv(CUSTOMERS_CSV, customers)
    write_csv(DELIVERY_CSV, addresses)
    write_csv(CROSSREF_CSV, crossrefs)
    write_csv(PRICELISTS_CSV, pricelists)
    TRUTH_JSON.parent.mkdir(parents=True, exist_ok=True)
    with TRUTH_JSON.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"wrote {len(customers)} customers, {len(addresses)} delivery addresses, "
          f"{len(crossrefs)} cross-references, {len(pricelists)} price list rows")
    print(f"wrote ground truth to {TRUTH_JSON}")


if __name__ == "__main__":
    main()
