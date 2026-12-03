#!/usr/bin/env python3
"""Generate the /vertrieb product data sheets and the 2026 price list from articles.csv.

Writes Markdown sources (with the render.py header) into generator/documents/vertrieb/,
so every number in a data sheet is the number in the ERP. Standard library only.
Do not edit the generated files by hand; change this script and re-run it.

    python generator/datasheets.py && python generator/render.py
"""

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from catalogue import ARTICLES_CSV, HEX_AF, PITCH, PRICE_TIERS  # noqa: E402

OUT = HERE / "documents" / "vertrieb"
DATE = "2026-01-05"
PRICE_DATE = "2026-01-01"

# family -> (file stem, format, title, intro). Intros are short fixed prose.
SHEETS = {
    "933": ("datenblatt_sechskantschrauben_din933", "pdf", "Produktdatenblatt Sechskantschrauben DIN 933 / ISO 4017",
            "Sechskantschrauben mit Gewinde annähernd bis Kopf. Die Bezeichnung nach DIN 933 ist in vielen "
            "Bestellungen noch üblich; die gleichwertige Norm ist ISO 4017. Beide Bezeichnungen meinen bei "
            "{{company.short}} denselben Artikel."),
    "934": ("datenblatt_sechskantmuttern_din934", "pdf", "Produktdatenblatt Sechskantmuttern DIN 934 / ISO 4032",
            "Sechskantmuttern mit Regelgewinde. DIN 934 und ISO 4032 werden bei {{company.short}} unter "
            "derselben Artikelnummer geführt."),
    "912": ("datenblatt_zylinderschrauben_din912", "xlsx", "Produktdatenblatt Zylinderschrauben DIN 912 / ISO 4762",
            "Zylinderschrauben mit Innensechskant, für hohe Vorspannkräfte und beengte Einbausituationen."),
    "125": ("datenblatt_unterlegscheiben_din125", "pdf", "Produktdatenblatt Unterlegscheiben DIN 125 / ISO 7089",
            "Flache Scheiben ohne Fase für Schrauben und Muttern. Die Größe bezieht sich auf das passende "
            "Gewinde (zum Beispiel M8)."),
    "976": ("datenblatt_gewindestangen_din976", "pdf", "Produktdatenblatt Gewindestangen DIN 976",
            "Gewindestangen in 1 Meter Länge, Verkauf je Stück. Zuschnitte auf Anfrage."),
    "DUE": ("datenblatt_duebel", "pdf", "Produktdatenblatt Dübel (Kessler-Eigenprogramm)",
            "Spreizdübel aus Polyamid und Metallspreizdübel aus verzinktem Stahl aus dem "
            "{{company.short}}-Eigenprogramm. Größenangabe: Dübeldurchmesser x Länge in mm."),
    "DRT": ("uebersicht_drehteile", "pdf", "Übersicht Drehteile nach Kundenzeichnung",
            "Drehteile werden ausschließlich nach Kundenzeichnung und auf Auftrag gefertigt. Sie werden je "
            "Stück verkauft; Kundenrabatte gelten für Drehteile nicht (siehe Preis- und Rabattrichtlinie)."),
}


def de(x, digits=None):
    if digits is not None:
        x = f"{float(x):.{digits}f}"
    return str(x).replace(".", ",")


def size(a):
    if a["family"] in ("933", "912"):
        return f"{a['thread']} x {a['length_mm']}"
    if a["family"] == "976":
        return f"{a['thread']} x 1000 mm"
    if a["family"] == "125":
        return f"für M{a['diameter_mm']}"
    if a["family"] == "DUE":
        return f"{a['diameter_mm']} x {a['length_mm']}"
    if a["family"] == "DRT":
        return f"Ø {a['diameter_mm']} x {a['length_mm']} mm"
    return a["thread"]


def unit(a):
    return "Stück" if a["pack_qty"] == "1" else f"{a['sales_unit']} ({a['pack_qty']} Stück)"


def status(a):
    if a["status"] == "discontinued":
        return f"Auslaufartikel, Nachfolger {a['replaced_by']}"
    if a["make_to_order"] == "true":
        return f"auf Auftrag, ca. {a['lead_time_days']} Arbeitstage"
    return "Lagerartikel"


def header(doc_id, title, fmt, version, date, file):
    return (f'+++\nid = "{doc_id}"\ntitle = "{title}"\nformat = "{fmt}"\nversion = "{version}"\n'
            f'date = "{date}"\nowner = "Vertrieb"\nstatus = "gültig"\nfile = "{file}"\n'
            f'generated = "generator/datasheets.py"\n+++\n')


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def datasheet(fam, arts, n):
    stem, fmt, title, intro = SHEETS[fam]
    md = [header(f"vert-{20 + n:02d}", title, fmt, "2026.1", DATE, stem), f"# {title}", "", intro, ""]
    threads = sorted({int(a["diameter_mm"]) for a in arts if a["thread"]})
    if threads and fmt != "xlsx":
        md += ["## Technische Angaben", ""]
        head = ["Gewinde", "Steigung (mm)"] + (["Schlüsselweite (mm)"] if fam in ("933", "934") else [])
        rows = [[f"M{d}", de(PITCH[d])] + ([str(HEX_AF[d])] if fam in ("933", "934") else []) for d in threads]
        md += [table(head, rows), ""]
    md += ["## Lieferprogramm", ""]
    if fam == "DRT":
        rows = [[a["article_no"], a["drawing_no"], a["description"].split(",")[0], a["material"], size(a),
                 de(a["weight_kg_per_100"], 3), status(a)] for a in arts]
        md += [table(["Artikel-Nr.", "Zeichnung", "Bezeichnung", "Werkstoff", "Abmessung",
                      "Gewicht kg/100 Stück", "Fertigung"], rows), ""]
    else:
        groups = {}
        for a in arts:
            mat = a["material"] + (f" {a['strength_class']}" if a["strength_class"] and a["material"] == "Stahl" else "")
            name = mat if a["finish"] == a["material"] else f"{mat}, {a['finish']}"
            groups.setdefault(name, []).append(a)
        for name, rows_a in groups.items():
            md += [f"### {name}", ""]
            rows = [[a["article_no"], size(a), unit(a), de(a["weight_kg_per_100"], 3), a["ean"], status(a)]
                    for a in rows_a]
            md += [table(["Artikel-Nr.", "Abmessung", "Verkaufseinheit", "Gewicht kg/100 Stück", "EAN", "Status"],
                         rows), ""]
    md += ["Alle Angaben ohne Gewähr; maßgeblich ist die jeweilige Norm. Gewichte sind rechnerische Richtwerte.",
           "Lieferzeit für Lagerartikel: in der Regel 2 Arbeitstage (Lead Time ab Auftragseingang)."]
    (OUT / f"{20 + n:02d}_{stem}.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")


def pricelist(articles, families):
    tiers = sorted(PRICE_TIERS.items())
    md = [header("vert-30", "Preisliste 2026", "xlsx", "2026.1", PRICE_DATE, "preisliste_2026"),
          "# Preisliste 2026", "",
          "## Hinweise", "",
          "Alle Preise in Euro je 100 Stück, netto zuzüglich Umsatzsteuer, gültig ab 01.01.2026.",
          "Staffelpreise gelten je Auftragsposition nach Anzahl der Verkaufseinheiten (VE): "
          + "; ".join(f"ab {u} VE {round(p * 100):d} % Nachlass" for u, p in tiers if p) + ".",
          "Kundenrabatte und Nettopreislisten regelt die Preis- und Rabattrichtlinie.",
          "Auslaufartikel sind nicht mehr bestellbar; angeboten wird der Nachfolgeartikel.", ""]
    for fam in families:
        arts = [a for a in articles if a["family"] == fam]
        md += [f"## {arts[0]['family_name'][:31]}", ""]
        rows = [[a["article_no"], a["description"], unit(a), de(a["price_per_100_from_1_unit"], 2),
                 de(a["price_per_100_from_10_units"], 2), de(a["price_per_100_from_50_units"], 2),
                 "Auslauf" if a["status"] == "discontinued" else ""] for a in arts]
        md += [table(["Artikel-Nr.", "Bezeichnung", "Verkaufseinheit", "ab 1 VE", "ab 10 VE", "ab 50 VE",
                      "Hinweis"], rows), ""]
    (OUT / "30_preisliste_2026.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")


def main():
    with open(ARTICLES_CSV, newline="", encoding="utf-8") as f:
        articles = list(csv.DictReader(f))
    OUT.mkdir(parents=True, exist_ok=True)
    families = list(dict.fromkeys(a["family"] for a in articles))
    for n, fam in enumerate(families):
        datasheet(fam, [a for a in articles if a["family"] == fam], n)
    pricelist(articles, families)
    print(f"{len(families)} data sheets and 1 price list written to {OUT.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
