"""Generate the Kessler product catalogue (articles.csv) and its ground truth.

Articles are built from product families x sizes x lengths x finishes, not
invented one by one, so the data stays consistent. Weights come from simple
geometry, prices from weight and material, and everything random uses a fixed
seed, so the output is identical on every run.

Outputs:
    data/erp/articles.csv          the catalogue, for the ERP import
    eval/catalogue_truth.json      ground truth: aliases, discontinued articles
                                   and successors, out-of-stock articles,
                                   look-alike pairs, price rules

Usage:
    python catalogue.py --preview   print sample rows and counts, write nothing
    python catalogue.py             write both files

Standard library only; runs on Python 3.12+.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

SEED = 42
GENERATOR_VERSION = "1.0"

ROOT = Path(__file__).resolve().parent.parent
ARTICLES_CSV = ROOT / "data" / "erp" / "articles.csv"
TRUTH_JSON = ROOT / "eval" / "catalogue_truth.json"

# Densities in g/mm^3.
DENSITY = {"steel": 7.85e-3, "stainless": 7.95e-3, "nylon": 1.14e-3}

# ISO metric coarse thread pitch (mm) per nominal diameter.
PITCH = {4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 16: 2.0}

# Hex width across flats (mm), ISO values, used for bolt heads and nuts.
HEX_AF = {4: 7, 5: 8, 6: 10, 8: 13, 10: 16, 12: 18, 16: 24}
# Hex bolt head height (mm).
HEX_HEAD_H = {5: 3.5, 6: 4.0, 8: 5.3, 10: 6.4, 12: 7.5, 16: 10.0}
# Washer inner diameter, outer diameter, thickness (mm).
WASHER = {
    4: (4.3, 9, 0.8), 5: (5.3, 10, 1.0), 6: (6.4, 12, 1.6), 8: (8.4, 16, 1.6),
    10: (10.5, 20, 2.0), 12: (13.0, 24, 2.5), 16: (17.0, 30, 3.0),
}

# Finish codes used in article numbers: code -> (German finish name, material key,
# German material name).
FINISHES = {
    "VZ": ("galvanisch verzinkt", "steel", "Stahl"),
    "SW": ("schwarz", "steel", "Stahl"),
    "GV": ("gelb verzinkt (chromatiert)", "steel", "Stahl"),
    "A2": ("Edelstahl A2", "stainless", "Edelstahl A2"),
    "A4": ("Edelstahl A4", "stainless", "Edelstahl A4"),
    "PA": ("natur", "nylon", "Polyamid"),
    "ST": ("galvanisch verzinkt", "steel", "Stahl"),
    "BL": ("blank", "steel", "Automatenstahl 11SMnPb30"),
    "ES": ("blank", "stainless", "Edelstahl 1.4305"),
}

# Price per kg (EUR) by material/finish; a handling charge per 100 pieces is added.
PRICE_PER_KG = {
    ("VZ", "8.8"): 3.5, ("SW", "10.9"): 4.5, ("SW", "12.9"): 5.5,
    ("GV", "8.8"): 3.5, ("A2", "A2-70"): 11.0, ("A4", "A4-70"): 16.0,
    ("VZ", "8"): 4.5, ("VZ", ""): 4.0, ("A2", ""): 11.0,
    ("VZ", "4.8"): 2.8,
}

# Price tiers: discount on the list price by number of sales units ordered.
# This is a business rule: the agent's price check uses the same table.
PRICE_TIERS = {1: 0.00, 10: 0.08, 50: 0.15}

STANDARD_IN_STOCK_LEAD_DAYS = 2
OUT_OF_STOCK_COUNT = 6

# Article-number family codes and their standards.
FAMILY_INFO = {
    "933": ("Sechskantschraube", "DIN 933", "ISO 4017"),
    "934": ("Sechskantmutter", "DIN 934", "ISO 4032"),
    "912": ("Zylinderschraube mit Innensechskant", "DIN 912", "ISO 4762"),
    "125": ("Unterlegscheibe", "DIN 125", "ISO 7089"),
    "976": ("Gewindestange", "DIN 976", ""),
    "DUE": ("Dübel", "", ""),
    "DRT": ("Drehteil", "", ""),
}


@dataclass
class Article:
    article_no: str
    description: str
    family: str
    family_name: str
    din: str
    iso: str
    thread: str
    pitch_mm: float | None
    diameter_mm: float
    length_mm: int | None
    material: str
    strength_class: str
    finish_code: str
    finish: str
    sales_unit: str
    pack_qty: int
    weight_kg_per_100: float
    list_price_per_100_eur: float
    price_per_100_from_1_unit: float = 0.0
    price_per_100_from_10_units: float = 0.0
    price_per_100_from_50_units: float = 0.0
    ean: str = ""
    stock_pcs: int = 0
    lead_time_days: int | None = STANDARD_IN_STOCK_LEAD_DAYS
    make_to_order: bool = False
    status: str = "active"
    replaced_by: str = ""
    drawing_no: str = ""
    # Not written to the CSV: used only while generating.
    _material_key: str = field(default="steel", repr=False)


# --------------------------------------------------------------------------
# Geometry: approximate weight of one piece in grams.
# --------------------------------------------------------------------------

def hex_area(af: float) -> float:
    return math.sqrt(3) / 2 * af ** 2


def cylinder(d: float, length: float) -> float:
    return math.pi * (d / 2) ** 2 * length


def hex_bolt_volume(d: int, length: int) -> float:
    # Threaded shank counts at ~90% of the full cylinder.
    return hex_area(HEX_AF[d]) * HEX_HEAD_H[d] + 0.9 * cylinder(d, length)


def socket_screw_volume(d: int, length: int) -> float:
    # Cylinder head of diameter 1.5d and height d, ~85% solid because of the socket.
    return 0.85 * cylinder(1.5 * d, d) + 0.9 * cylinder(d, length)


def nut_volume(d: int) -> float:
    height = 0.8 * d
    return (hex_area(HEX_AF[d]) - math.pi * (d / 2) ** 2) * height


def washer_volume(d: int) -> float:
    inner, outer, thickness = WASHER[d]
    return math.pi / 4 * (outer ** 2 - inner ** 2) * thickness


def kg_per_100(volume_mm3: float, material_key: str) -> float:
    return round(volume_mm3 * DENSITY[material_key] * 100 / 1000, 3)


# --------------------------------------------------------------------------
# Family builders
# --------------------------------------------------------------------------

def size_code(d: int) -> str:
    return f"{d:02d}"


def number(family: str, d: int, length: int | None, finish: str) -> str:
    if length is None:
        return f"KV-{family}-{size_code(d)}-{finish}"
    return f"KV-{family}-{size_code(d)}{length:03d}-{finish}"


def base_article(family: str, d: int, length: int | None, finish: str,
                 strength: str, volume: float, description: str,
                 sales_unit: str, pack_qty: int) -> Article:
    family_name, din, iso = FAMILY_INFO[family]
    finish_name, material_key, material = FINISHES[finish]
    return Article(
        article_no=number(family, d, length, finish),
        description=description,
        family=family,
        family_name=family_name,
        din=din,
        iso=iso,
        thread=f"M{d}" if family in {"933", "934", "912", "976"} else "",
        pitch_mm=PITCH.get(d) if family in {"933", "934", "912", "976"} else None,
        diameter_mm=d,
        length_mm=length,
        material=material,
        strength_class=strength,
        finish_code=finish,
        finish=finish_name,
        sales_unit=sales_unit,
        pack_qty=pack_qty,
        weight_kg_per_100=kg_per_100(volume, material_key),
        list_price_per_100_eur=0.0,
        _material_key=material_key,
    )


HEX_BOLT_LENGTHS = {
    5: [10, 12, 16, 20, 25, 30, 40, 50],
    6: [10, 12, 16, 20, 25, 30, 35, 40, 50, 60],
    8: [16, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80],
    10: [20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 100],
    12: [25, 30, 35, 40, 50, 60, 70, 80, 100, 120],
    16: [30, 40, 50, 60, 70, 80, 100, 120],
}
# 10.9 black: M8-M16 up to 80 mm. A4: M6-M12 in common lengths.
HEX_BOLT_SW_MAX_LEN = 80
HEX_BOLT_A4_LENGTHS = {6: [20, 25, 30, 40, 50, 60], 8: [20, 25, 30, 40, 50, 60],
                       10: [25, 30, 40, 50, 60, 80], 12: [30, 40, 50, 60]}
# Legacy yellow-chromated bolts, discontinued (hexavalent chromium phased out).
LEGACY_GV = [(6, 20), (6, 30), (8, 20), (8, 30), (10, 30), (10, 40)]


def hex_bolt(d: int, length: int, finish: str, strength: str) -> Article:
    finish_word = {"VZ": "verzinkt", "SW": "schwarz", "GV": "gelb verzinkt",
                   "A2": "A2-70", "A4": "A4-70"}[finish]
    if finish in {"A2", "A4"}:
        desc = f"Sechskantschraube DIN 933 M{d}x{length} Edelstahl {finish_word}"
    else:
        desc = f"Sechskantschraube DIN 933 M{d}x{length} {strength} {finish_word}"
    return base_article("933", d, length, finish, strength,
                        hex_bolt_volume(d, length), desc, "VE 100", 100)


def hex_bolts() -> list[Article]:
    out = []
    for d, lengths in HEX_BOLT_LENGTHS.items():
        for length in lengths:
            out.append(hex_bolt(d, length, "VZ", "8.8"))
            out.append(hex_bolt(d, length, "A2", "A2-70"))
            if d >= 8 and length <= HEX_BOLT_SW_MAX_LEN:
                out.append(hex_bolt(d, length, "SW", "10.9"))
            if length in HEX_BOLT_A4_LENGTHS.get(d, []):
                out.append(hex_bolt(d, length, "A4", "A4-70"))
    return out


def legacy_bolts() -> list[Article]:
    out = []
    for d, length in LEGACY_GV:
        art = hex_bolt(d, length, "GV", "8.8")
        art.status = "discontinued"
        art.replaced_by = number("933", d, length, "VZ")
        art.stock_pcs = 0
        art.lead_time_days = None
        out.append(art)
    return out


def nuts() -> list[Article]:
    out = []
    for d in [5, 6, 8, 10, 12, 16]:
        pack = 500 if d <= 8 else 100
        unit = f"VE {pack}"
        out.append(base_article("934", d, None, "VZ", "8", nut_volume(d),
                                f"Sechskantmutter DIN 934 M{d} Festigkeitsklasse 8 verzinkt",
                                unit, pack))
        out.append(base_article("934", d, None, "A2", "A2-70", nut_volume(d),
                                f"Sechskantmutter DIN 934 M{d} Edelstahl A2",
                                unit, pack))
    return out


SOCKET_LENGTHS = {
    4: [10, 12, 16, 20, 25], 5: [10, 12, 16, 20, 25, 30],
    6: [10, 12, 16, 20, 25, 30, 40], 8: [16, 20, 25, 30, 40, 50],
    10: [20, 25, 30, 40, 50, 60], 12: [25, 30, 40, 50, 60],
}
SOCKET_A2_MAX_D = 8


def socket_screws() -> list[Article]:
    out = []
    for d, lengths in SOCKET_LENGTHS.items():
        for length in lengths:
            vol = socket_screw_volume(d, length)
            out.append(base_article("912", d, length, "SW", "12.9", vol,
                                    f"Zylinderschraube DIN 912 M{d}x{length} 12.9 schwarz",
                                    "VE 100", 100))
            if d <= SOCKET_A2_MAX_D:
                out.append(base_article("912", d, length, "A2", "A2-70", vol,
                                        f"Zylinderschraube DIN 912 M{d}x{length} Edelstahl A2-70",
                                        "VE 100", 100))
    return out


def washers() -> list[Article]:
    out = []
    for d in [4, 5, 6, 8, 10, 12, 16]:
        pack = 500 if d <= 8 else 100
        for finish, word in [("VZ", "verzinkt"), ("A2", "Edelstahl A2")]:
            out.append(base_article("125", d, None, finish, "", washer_volume(d),
                                    f"Unterlegscheibe DIN 125 für M{d} {word}",
                                    f"VE {pack}", pack))
    return out


def threaded_rods() -> list[Article]:
    out = []
    for d in [6, 8, 10, 12, 16]:
        vol = 0.85 * cylinder(d, 1000)
        out.append(base_article("976", d, None, "VZ", "4.8", vol,
                                f"Gewindestange DIN 976 M{d} x 1000 mm 4.8 verzinkt",
                                "Stück", 1))
        out.append(base_article("976", d, None, "A2", "A2-70", vol,
                                f"Gewindestange DIN 976 M{d} x 1000 mm Edelstahl A2",
                                "Stück", 1))
    for art in out:
        art.length_mm = 1000
    return out


ANCHOR_SIZES = [(6, 30), (8, 40), (10, 50), (12, 60), (14, 70)]
# Fixed price per 100 pieces for anchors (not weight-driven).
ANCHOR_PRICE = {"PA": {6: 4.9, 8: 7.4, 10: 11.9, 12: 18.5, 14: 27.0},
                "ST": {6: 38.0, 8: 52.0, 10: 74.0, 12: 105.0, 14: 142.0}}


def anchors() -> list[Article]:
    out = []
    for d, length in ANCHOR_SIZES:
        nylon = base_article("DUE", d, length, "PA", "",
                             0.55 * cylinder(d, length),
                             f"Spreizdübel Nylon {d}x{length}", "VE 100", 100)
        steel = base_article("DUE", d, length, "ST", "",
                             0.45 * cylinder(d, length),
                             f"Metallspreizdübel Stahl verzinkt {d}x{length}",
                             "VE 100", 100)
        out.extend([nylon, steel])
    return out


TURNED_PARTS = [
    ("Distanzbuchse", "BL"), ("Gewindebolzen", "BL"), ("Achse", "ES"),
    ("Lagerzapfen", "BL"), ("Hülse", "ES"), ("Abstandsbolzen", "BL"),
    ("Führungsstift", "ES"), ("Anschlagbolzen", "BL"),
]


def turned_parts(rng: random.Random) -> list[Article]:
    """Custom parts made to order; step 2 links each one to a customer."""
    out = []
    for i, (name, finish) in enumerate(TURNED_PARTS):
        drawing = f"Z-{10400 + i * 37}"
        d = rng.choice([8, 10, 12, 16, 20, 25])
        length = rng.choice([15, 20, 30, 40, 60, 80])
        finish_name, material_key, material = FINISHES[finish]
        art = Article(
            article_no=f"KV-DRT-{drawing.replace('-', '')}",
            description=f"{name} nach Zeichnung {drawing}, {material}",
            family="DRT",
            family_name=FAMILY_INFO["DRT"][0],
            din="", iso="", thread="", pitch_mm=None,
            diameter_mm=d, length_mm=length,
            material=material, strength_class="",
            finish_code=finish, finish=finish_name,
            sales_unit="Stück", pack_qty=1,
            weight_kg_per_100=kg_per_100(0.8 * cylinder(d, length), material_key),
            list_price_per_100_eur=round(rng.uniform(180, 1200), 2),
            stock_pcs=0,
            lead_time_days=rng.randint(15, 25),
            make_to_order=True,
            drawing_no=drawing,
            _material_key=material_key,
        )
        out.append(art)
    return out


# --------------------------------------------------------------------------
# Prices, stock, EAN
# --------------------------------------------------------------------------

def handling_per_100(d: float) -> float:
    return 1.5 + 0.25 * d


def apply_price(art: Article, rng: random.Random) -> None:
    if art.family == "DUE":
        art.list_price_per_100_eur = ANCHOR_PRICE[art.finish_code][int(art.diameter_mm)]
    elif art.family != "DRT":
        rate = PRICE_PER_KG[(art.finish_code, art.strength_class)]
        raw = handling_per_100(art.diameter_mm) + art.weight_kg_per_100 * rate
        art.list_price_per_100_eur = round(raw * rng.uniform(0.95, 1.05), 2)
    lp = art.list_price_per_100_eur
    art.price_per_100_from_1_unit = round(lp * (1 - PRICE_TIERS[1]), 2)
    art.price_per_100_from_10_units = round(lp * (1 - PRICE_TIERS[10]), 2)
    art.price_per_100_from_50_units = round(lp * (1 - PRICE_TIERS[50]), 2)


def apply_stock(art: Article, rng: random.Random) -> None:
    if art.status != "active" or art.make_to_order:
        return
    # Common sizes (M6-M10) are kept in larger quantities.
    units = rng.randint(20, 120) if 6 <= art.diameter_mm <= 10 else rng.randint(4, 40)
    art.stock_pcs = units * art.pack_qty


def ean13(serial: int) -> str:
    # GS1 prefix 200-299 is reserved for internal use, so these never collide
    # with real products.
    body = f"200{serial:09d}"
    total = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(body))
    return body + str((10 - total % 10) % 10)


# --------------------------------------------------------------------------
# Catalogue and ground truth
# --------------------------------------------------------------------------

def build_catalogue() -> tuple[list[Article], dict]:
    rng = random.Random(SEED)
    articles = (hex_bolts() + legacy_bolts() + nuts() + socket_screws()
                + washers() + threaded_rods() + anchors() + turned_parts(rng))

    for art in articles:
        apply_price(art, rng)
        apply_stock(art, rng)
    for serial, art in enumerate(articles, start=1):
        if art.family != "DRT":
            art.ean = ean13(serial)

    # A few active stock articles are out of stock with a stated lead time.
    candidates = [a for a in articles
                  if a.family in {"933", "912"} and a.status == "active"]
    out_of_stock = rng.sample(candidates, OUT_OF_STOCK_COUNT)
    for art in out_of_stock:
        art.stock_pcs = 0
        art.lead_time_days = rng.randint(20, 35)

    numbers = [a.article_no for a in articles]
    assert len(numbers) == len(set(numbers)), "duplicate article numbers"
    by_no = {a.article_no: a for a in articles}
    for art in articles:
        if art.replaced_by:
            assert by_no[art.replaced_by].status == "active", art.article_no

    truth = build_truth(articles, out_of_stock)
    return articles, truth


def lookalike_pairs(articles: list[Article]) -> list[list[str]]:
    """Same family, size and finish, lengths 5 mm apart (e.g. M8x30 vs M8x35)."""
    index = {(a.family, a.diameter_mm, a.finish_code, a.length_mm): a.article_no
             for a in articles if a.length_mm and a.family in {"933", "912"}}
    pairs = []
    for (family, d, finish, length), no in sorted(index.items(), key=str):
        other = index.get((family, d, finish, length + 5))
        if other:
            pairs.append([no, other])
    return pairs


def build_truth(articles: list[Article], out_of_stock: list[Article]) -> dict:
    counts: dict[str, int] = {}
    for a in articles:
        counts[a.family] = counts.get(a.family, 0) + 1
    return {
        "generator": "simulations/kessler/generator/catalogue.py",
        "generator_version": GENERATOR_VERSION,
        "seed": SEED,
        "article_count": len(articles),
        "counts_by_family": counts,
        "standard_aliases": {
            "DIN 933": "ISO 4017", "DIN 934": "ISO 4032",
            "DIN 912": "ISO 4762", "DIN 125": "ISO 7089",
        },
        "finish_aliases": {
            "VZ": ["verzinkt", "vz", "verz.", "galv.", "galv. verzinkt", "blau verzinkt"],
            "SW": ["schwarz", "brüniert", "sw"],
            "A2": ["A2", "V2A", "VA", "Edelstahl", "rostfrei"],
            "A4": ["A4", "V4A", "säurebeständig"],
            "GV": ["gelb verzinkt", "gelb chromatiert", "gv"],
        },
        "discontinued": [
            {"article_no": a.article_no, "replaced_by": a.replaced_by,
             "reason": "gelb chromatiert (Chrom VI) ausgelaufen"}
            for a in articles if a.status == "discontinued"
        ],
        "out_of_stock": [
            {"article_no": a.article_no, "lead_time_days": a.lead_time_days}
            for a in out_of_stock
        ],
        "make_to_order": [a.article_no for a in articles if a.make_to_order],
        "lookalike_pairs": lookalike_pairs(articles),
        "price_tiers_discount": {str(k): v for k, v in PRICE_TIERS.items()},
    }


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

CSV_FIELDS = [f.name for f in fields(Article) if not f.name.startswith("_")]


def row(art: Article) -> dict:
    data = asdict(art)
    data = {k: data[k] for k in CSV_FIELDS}
    data["make_to_order"] = "true" if art.make_to_order else "false"
    return {k: ("" if v is None else v) for k, v in data.items()}


def write_outputs(articles: list[Article], truth: dict) -> None:
    ARTICLES_CSV.parent.mkdir(parents=True, exist_ok=True)
    TRUTH_JSON.parent.mkdir(parents=True, exist_ok=True)
    with ARTICLES_CSV.open("w", newline="", encoding="utf-8") as fh:
        # Unix line endings, so the file is byte-identical on every OS.
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(row(a) for a in articles)
    with TRUTH_JSON.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def preview(articles: list[Article], truth: dict) -> None:
    by_no = {a.article_no: a for a in articles}
    picks = [
        "KV-933-08030-VZ", "KV-933-08035-VZ", "KV-933-10040-A2", "KV-933-08030-GV",
        "KV-934-08-VZ", "KV-912-06020-SW", "KV-125-10-A2", "KV-976-12-VZ",
        "KV-DUE-08040-PA",
    ]
    picks += [truth["out_of_stock"][0]["article_no"], truth["make_to_order"][0]]
    show = ["article_no", "description", "din", "iso", "sales_unit",
            "weight_kg_per_100", "list_price_per_100_eur",
            "price_per_100_from_50_units", "stock_pcs", "lead_time_days",
            "status", "replaced_by"]
    for no in picks:
        r = row(by_no[no])
        print(" | ".join(str(r[k]) for k in show))
    print()
    print("total:", truth["article_count"], "counts:", truth["counts_by_family"])
    print("discontinued:", len(truth["discontinued"]),
          "out of stock:", len(truth["out_of_stock"]),
          "look-alike pairs:", len(truth["lookalike_pairs"]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preview", action="store_true",
                        help="print sample rows and counts, write nothing")
    args = parser.parse_args()
    articles, truth = build_catalogue()
    if args.preview:
        preview(articles, truth)
    else:
        write_outputs(articles, truth)
        print(f"wrote {len(articles)} articles to {ARTICLES_CSV}")
        print(f"wrote ground truth to {TRUTH_JSON}")


if __name__ == "__main__":
    main()
