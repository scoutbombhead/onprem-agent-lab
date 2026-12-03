#!/usr/bin/env python3
"""Import the Kessler ERP data (data/erp/*.csv) into Odoo 19 Community.

Runs on the dev VM next to the Odoo container and talks to Odoo's JSON-2 API
(http://127.0.0.1:8069/json/2/<model>/<method>) with the API key from
docker/erp/.env (see docker/erp/create_api_key.sh). Standard library only.

    python3 simulations/kessler/erp/import_odoo.py --sample   # small subset first
    python3 simulations/kessler/erp/import_odoo.py            # everything
    python3 simulations/kessler/erp/import_odoo.py --verify   # counts and price checks only

Idempotent: records are looked up by a unique key (article number, customer
number, price list name, ...) and only missing ones are created, so a full run
after a sample run completes the data instead of duplicating it.

Mapping (Odoo 19 has no UoM categories, no product.packaging, no customer
product codes in Community):
- prices are per piece (4 decimals); packs are relative UoMs "VE 100" / "VE 500"
- quantity tiers live in one pricelist "Listenpreis mit Staffel"
- customer discounts: one pricelist per discount level, based on the tier pricelist;
  turned parts (Drehteile) get no customer discount
- wholesalers: their own pricelist with fixed net prices, falling back to tier prices
- customer part numbers: custom model x_customer_part
- discontinued articles: sale_ok = False plus custom field x_replaced_by
- credit hold: custom fields x_credit_hold / x_credit_hold_reason plus a sales warning
"""

import argparse
import csv
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data" / "erp"
ENV_FILE = HERE.parents[2] / "docker" / "erp" / ".env"
URL = "http://127.0.0.1:8069"

COMPANY = {
    "name": "Kessler Verbindungstechnik GmbH",
    "street": "Gewerbestraße 7",
    "zip": "74599",
    "city": "Lindenau",  # fictional; same as generator/documents/company.toml
    "phone": "01234 9312-0",
    "email": "info@kessler-verbindungstechnik.example",
}
CHART_TEMPLATE = "de_skr03"
STAFFEL_NAME = "Listenpreis mit Staffel"
TIERS = [(10, 8.0), (50, 15.0)]  # (sales units, discount %), from catalogue.PRICE_TIERS
TURNED_FAMILY = "DRT"
CREDIT_HOLD_MSG = "Kreditsperre: überfällige Rechnungen. Aufträge nicht ausführen, an Buchhaltung melden."

# Representative subset for --sample
SAMPLE_CUSTOMERS = {"10001", "10003", "10004", "10013", "10029", "10034", "10040", "10048"}
SAMPLE_ARTICLES_PER_FAMILY = 2


# ---------------------------------------------------------------- API client

class OdooError(RuntimeError):
    pass


class Odoo:
    def __init__(self, url, db, key):
        self.url, self.db, self.key = url, db, key
        self.calls = 0

    def call(self, model, method, *, context=None, **params):
        ctx = {"lang": "de_DE", "tz": "Europe/Berlin"}
        ctx.update(context or {})
        params["context"] = ctx
        req = urllib.request.Request(
            f"{self.url}/json/2/{model}/{method}",
            data=json.dumps(params).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"bearer {self.key}",
                "X-Odoo-Database": self.db,
            },
        )
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                msg = json.loads(body).get("message", body)
            except ValueError:
                msg = body
            raise OdooError(f"{model}.{method}: HTTP {e.code}: {msg[:800]}") from None

    # small helpers
    def search_read(self, model, domain, fields, **kw):
        return self.call(model, "search_read", domain=domain, fields=fields, **kw)

    def create(self, model, vals_list, **kw):
        if not vals_list:
            return []
        return self.call(model, "create", vals_list=vals_list, **kw)

    def write(self, model, ids, vals, **kw):
        return self.call(model, "write", ids=ids, vals=vals, **kw)

    def ensure(self, model, domain, vals, **kw):
        """Return the id of the first record matching domain, creating it from vals if missing."""
        found = self.call(model, "search", domain=domain, limit=1, **kw)
        if found:
            return found[0]
        return self.create(model, [vals], **kw)[0]

    def ref(self, xmlid):
        module, name = xmlid.split(".")
        rows = self.search_read("ir.model.data", [["module", "=", module], ["name", "=", name]], ["res_id"])
        if not rows:
            raise OdooError(f"external id {xmlid} not found")
        return rows[0]["res_id"]


def chunks(items, size=100):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def read_env(path):
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k] = v
    return env


def read_csv(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- data

def load_data(sample):
    articles = read_csv("articles.csv")
    customers = read_csv("customers.csv")
    addresses = read_csv("delivery_addresses.csv")
    crossref = read_csv("crossref.csv")
    netprices = read_csv("pricelists.csv")
    if sample:
        keep, seen = set(), {}
        for a in articles:
            if seen.get(a["family"], 0) < SAMPLE_ARTICLES_PER_FAMILY:
                keep.add(a["article_no"])
                seen[a["family"]] = seen.get(a["family"], 0) + 1
        for a in articles:  # discontinued articles and their successors
            if a["status"] == "discontinued":
                keep.update({a["article_no"], a["replaced_by"]})
        # a few cross-referenced and net-priced articles of the sample customers
        for rows, n in ((crossref, 4), (netprices, 4)):
            per = {}
            for r in rows:
                if r["customer_no"] in SAMPLE_CUSTOMERS and per.get(r["customer_no"], 0) < n:
                    keep.add(r["article_no"])
                    per[r["customer_no"]] = per.get(r["customer_no"], 0) + 1
        articles = [a for a in articles if a["article_no"] in keep]
        customers = [c for c in customers if c["customer_no"] in SAMPLE_CUSTOMERS]
    arts = {a["article_no"] for a in articles}
    custs = {c["customer_no"] for c in customers}
    addresses = [a for a in addresses if a["customer_no"] in custs]
    crossref = [r for r in crossref if r["customer_no"] in custs and r["article_no"] in arts]
    netprices = [r for r in netprices if r["customer_no"] in custs and r["article_no"] in arts]
    return articles, customers, addresses, crossref, netprices


def per_piece(per100):
    return round(float(per100) / 100, 4)


def sale_description(a):
    lines = []
    norms = " / ".join(x for x in (a["din"], a["iso"]) if x)
    if norms:
        lines.append(f"Norm: {norms}")
    if a["drawing_no"]:
        lines.append(f"Zeichnung: {a['drawing_no']}")
    mat = a["material"] + (f", Festigkeitsklasse {a['strength_class']}" if a["strength_class"] else "")
    lines.append(f"Werkstoff: {mat}")
    lines.append(f"Oberfläche: {a['finish']}")
    unit = "Stück" if a["sales_unit"] in ("Stück", "blank") else f"{a['sales_unit']} ({a['pack_qty']} Stück)"
    lines.append(f"Verkaufseinheit: {unit}")
    if a["make_to_order"] == "true":
        lines.append(f"Fertigung auf Auftrag, Lieferzeit ca. {a['lead_time_days']} Arbeitstage")
    if a["status"] == "discontinued":
        lines.append(f"Auslaufartikel, ersetzt durch {a['replaced_by']}")
    return "\n".join(lines)


def payment_term_vals(text):
    """'14 Tage 2 % Skonto, 30 Tage netto' -> account.payment.term values."""
    net = re.search(r"(\d+) Tage netto", text)
    days = int(net.group(1)) if net else 0
    vals = {
        "name": text,
        "line_ids": [[0, 0, {"value": "percent", "value_amount": 100.0,
                             "delay_type": "days_after", "nb_days": days}]],
    }
    skonto = re.search(r"(\d+) Tage (\d+(?:,\d+)?) % Skonto", text)
    if skonto:
        vals.update(early_discount=True, discount_days=int(skonto.group(1)),
                    discount_percentage=float(skonto.group(2).replace(",", ".")))
    if not net and not text.startswith("Sofort"):
        raise ValueError(f"unknown payment terms: {text}")
    return vals


# ---------------------------------------------------------------- configuration

def setup_company(o):
    log("== company, currency, chart of accounts")
    eur = o.search_read("res.currency", [["name", "=", "EUR"]], ["active"], context={"active_test": False})[0]
    if not eur["active"]:
        o.write("res.currency", [eur["id"]], {"active": True})
    de = o.search_read("res.country", [["code", "=", "DE"]], ["id"])[0]["id"]
    company = o.search_read("res.company", [["id", "=", 1]], ["currency_id", "chart_template"])[0]
    vals = dict(COMPANY, country_id=de)
    if company["currency_id"][0] != eur["id"]:
        vals["currency_id"] = eur["id"]
    o.write("res.company", [1], vals)

    mod = o.search_read("ir.module.module", [["name", "=", "l10n_de"]], ["state"])[0]
    if mod["state"] != "installed":
        log("   installing l10n_de (German chart of accounts and taxes) ...")
        o.call("ir.module.module", "button_immediate_install", ids=[mod["id"]])
    if company["chart_template"] != CHART_TEMPLATE:
        log(f"   loading chart template {CHART_TEMPLATE} ...")
        o.call("account.chart.template", "try_loading", template_code=CHART_TEMPLATE,
               company=1, install_demo=False)
    company = o.search_read("res.company", [["id", "=", 1]], ["name", "currency_id", "chart_template"])[0]
    log(f"   {company['name']}, {company['currency_id'][1]}, chart {company['chart_template']}")


def setup_settings(o):
    log("== precision and settings")
    # prices per piece need 4 decimals (EUR 3.68 per 100 -> 0.0368), weights 5 (0.291 kg per 100)
    for name, digits in (("Product Price", 4), ("Stock Weight", 5)):
        rec = o.search_read("decimal.precision", [["name", "=", name]], ["digits"])[0]
        if rec["digits"] < digits:
            o.write("decimal.precision", [rec["id"]], {"digits": digits})
    sid = o.create("res.config.settings", [{
        "group_product_pricelist": True,
        "group_uom": True,
        "account_use_credit_limit": True,
    }])[0]
    o.call("res.config.settings", "execute", ids=[sid])


def model_id(o, model):
    return o.search_read("ir.model", [["model", "=", model]], ["id"])[0]["id"]


def ensure_field(o, model, name, vals):
    mid = model_id(o, model)
    if not o.call("ir.model.fields", "search", domain=[["model_id", "=", mid], ["name", "=", name]]):
        o.create("ir.model.fields", [dict(vals, model_id=mid, name=name, state="manual")])


def ensure_view(o, name, model, inherit_xmlid, arch):
    if o.call("ir.ui.view", "search", domain=[["name", "=", name]]):
        return
    try:
        o.create("ir.ui.view", [{"name": name, "model": model, "type": "form",
                                 "inherit_id": o.ref(inherit_xmlid), "arch": arch}])
    except OdooError as e:  # cosmetic only; the data import does not depend on it
        log(f"   warning: view {name} not created: {e}")


def setup_custom_fields(o):
    log("== custom fields and the customer part number model")
    ensure_field(o, "product.template", "x_replaced_by", {
        "ttype": "many2one", "relation": "product.template", "on_delete": "set null",
        "field_description": "Ersetzt durch"})
    ensure_field(o, "res.partner", "x_credit_hold", {"ttype": "boolean", "field_description": "Kreditsperre"})
    ensure_field(o, "res.partner", "x_credit_hold_reason", {"ttype": "char", "field_description": "Grund der Kreditsperre"})

    if not o.call("ir.model", "search", domain=[["model", "=", "x_customer_part"]]):
        o.create("ir.model", [{
            "name": "Kundenartikelnummer", "model": "x_customer_part", "state": "manual",
            "field_id": [
                [0, 0, {"name": "x_name", "ttype": "char", "field_description": "Kundenartikelnummer",
                        "required": True, "state": "manual"}],
                [0, 0, {"name": "x_partner_id", "ttype": "many2one", "relation": "res.partner",
                        "field_description": "Kunde", "required": True, "on_delete": "cascade",
                        "state": "manual"}],
                [0, 0, {"name": "x_product_tmpl_id", "ttype": "many2one", "relation": "product.template",
                        "field_description": "Artikel", "required": True, "on_delete": "cascade",
                        "state": "manual"}],
                [0, 0, {"name": "x_customer_description", "ttype": "char",
                        "field_description": "Bezeichnung beim Kunden", "state": "manual"}],
            ],
        }])
    mid = model_id(o, "x_customer_part")
    o.ensure("ir.model.access", [["model_id", "=", mid]], {
        "name": "x_customer_part internal users", "model_id": mid, "group_id": o.ref("base.group_user"),
        "perm_read": True, "perm_write": True, "perm_create": True, "perm_unlink": True})

    # show the custom fields on the standard forms
    ensure_view(o, "kessler.product.template.replaced_by", "product.template",
                "product.product_template_only_form_view",
                '<field name="barcode" position="after"><field name="x_replaced_by"/></field>')
    ensure_view(o, "kessler.res.partner.credit_hold", "res.partner", "base.view_partner_form",
                '<field name="vat" position="after">'
                '<field name="x_credit_hold"/><field name="x_credit_hold_reason" invisible="not x_credit_hold"/>'
                '</field>')


def setup_master_data(o, articles, customers):
    """UoMs, categories, payment terms, partner tags. Returns lookup dicts."""
    log("== units, categories, payment terms, tags")
    unit = o.ref("uom.product_uom_unit")
    uoms = {"Stück": unit, "blank": unit}
    for a in articles:
        if a["sales_unit"].startswith("VE ") and a["sales_unit"] not in uoms:
            uoms[a["sales_unit"]] = o.ensure("uom.uom", [["name", "=", a["sales_unit"]]], {
                "name": a["sales_unit"], "relative_factor": float(a["pack_qty"]),
                "relative_uom_id": unit, "rounding": 1.0})

    parent = o.ensure("product.category", [["name", "=", "Verbindungstechnik"], ["parent_id", "=", False]],
                      {"name": "Verbindungstechnik"})
    categs = {}
    for a in articles:
        if a["family"] not in categs:
            categs[a["family"]] = o.ensure(
                "product.category", [["name", "=", a["family_name"]], ["parent_id", "=", parent]],
                {"name": a["family_name"], "parent_id": parent})

    terms = {}
    for c in customers:
        t = c["payment_terms"]
        if t not in terms:
            terms[t] = o.ensure("account.payment.term", [["name", "=", t]], payment_term_vals(t))

    tags = {}
    for c in customers:
        if c["segment_label"] not in tags:
            tags[c["segment_label"]] = o.ensure("res.partner.category", [["name", "=", c["segment_label"]]],
                                                {"name": c["segment_label"]})
    return uoms, categs, terms, tags


# ---------------------------------------------------------------- products and stock

def import_products(o, articles, uoms, categs):
    log("== products")
    ctx = {"active_test": False}
    existing = {r["default_code"]: r["id"] for r in o.search_read(
        "product.template", [["default_code", "!=", False]], ["default_code"], context=ctx)}
    new = []
    for a in articles:
        if a["article_no"] in existing:
            continue
        uom = uoms[a["sales_unit"]]
        new.append({
            "name": a["description"],
            "default_code": a["article_no"],
            "barcode": a["ean"] or False,
            "type": "consu",
            "is_storable": True,
            "categ_id": categs[a["family"]],
            "uom_id": uoms["Stück"],
            "uom_ids": [[6, 0, [uom] if uom != uoms["Stück"] else []]],
            "list_price": per_piece(a["list_price_per_100_eur"]),
            "weight": round(float(a["weight_kg_per_100"]) / 100, 5),
            "sale_delay": int(a["lead_time_days"] or 0),
            "sale_ok": a["status"] == "active",
            "purchase_ok": False,
            "invoice_policy": "delivery",
            "description_sale": sale_description(a),
        })
    for batch in chunks(new):
        ids = o.create("product.template", batch)
        existing.update({v["default_code"]: i for v, i in zip(batch, ids)})
    log(f"   created {len(new)}, total in this run {len(articles)}")

    # successors of discontinued articles
    for a in articles:
        if a["replaced_by"] and a["replaced_by"] in existing:
            o.write("product.template", [existing[a["article_no"]]], {"x_replaced_by": existing[a["replaced_by"]]})
    return existing


def import_stock(o, articles, products):
    log("== stock")
    location = o.search_read("stock.warehouse", [], ["lot_stock_id"], limit=1)[0]["lot_stock_id"][0]
    tmpl = o.search_read("product.template", [["id", "in", list(products.values())]],
                         ["default_code", "product_variant_id", "qty_available"], context={"active_test": False})
    by_code = {t["default_code"]: t for t in tmpl}
    vals = []
    for a in articles:
        t = by_code[a["article_no"]]
        target = float(a["stock_pcs"] or 0)
        if target and abs(t["qty_available"] - target) > 1e-6:
            vals.append({"product_id": t["product_variant_id"][0], "location_id": location,
                         "inventory_quantity": target})
    ctx = {"inventory_mode": True}
    for batch in chunks(vals):
        ids = o.create("stock.quant", batch, context=ctx)
        o.call("stock.quant", "action_apply_inventory", ids=ids, context=ctx)
    log(f"   set stock for {len(vals)} products")


# ---------------------------------------------------------------- pricelists

def ensure_pricelist(o, name):
    return o.ensure("product.pricelist", [["name", "=", name]], {"name": name})


def existing_items(o, pricelist_id):
    return o.search_read("product.pricelist.item", [["pricelist_id", "=", pricelist_id]],
                         ["applied_on", "product_tmpl_id", "categ_id", "min_quantity"])


def import_pricelists(o, articles, customers, netprices, products, categs):
    log("== pricelists")
    staffel = ensure_pricelist(o, STAFFEL_NAME)
    have = {(i["product_tmpl_id"][0], i["min_quantity"]) for i in existing_items(o, staffel) if i["product_tmpl_id"]}
    items = []
    for a in articles:
        pid, pack = products[a["article_no"]], int(a["pack_qty"])
        for units, pct in TIERS:
            if (pid, float(units * pack)) not in have:
                items.append({"pricelist_id": staffel, "applied_on": "1_product", "product_tmpl_id": pid,
                              "min_quantity": units * pack, "compute_price": "percentage",
                              "percent_price": pct})
    for batch in chunks(items, 200):
        o.create("product.pricelist.item", batch)
    log(f"   {STAFFEL_NAME}: {len(items)} tier rules created")

    def based_on_staffel(pl, discount):
        """Global rule: tier price minus discount; turned parts always without discount."""
        have = existing_items(o, pl)
        rules = []
        if discount and TURNED_FAMILY in categs and not any(i["applied_on"] == "2_product_category" for i in have):
            rules.append({"pricelist_id": pl, "applied_on": "2_product_category", "categ_id": categs[TURNED_FAMILY],
                          "compute_price": "formula", "base": "pricelist", "base_pricelist_id": staffel,
                          "price_discount": 0.0})
        if not any(i["applied_on"] == "3_global" for i in have):
            rules.append({"pricelist_id": pl, "applied_on": "3_global", "compute_price": "formula",
                          "base": "pricelist", "base_pricelist_id": staffel, "price_discount": discount})
        o.create("product.pricelist.item", rules)

    assign = {}
    for c in customers:
        if c["price_list"]:
            continue
        d = float(c["discount_pct"])
        if d == 0:
            assign[c["customer_no"]] = staffel
            continue
        pl = ensure_pricelist(o, f"Kundenrabatt {d:g} %")
        based_on_staffel(pl, d)
        assign[c["customer_no"]] = pl

    by_list = {}
    for r in netprices:
        by_list.setdefault(r["price_list"], []).append(r)
    for c in customers:
        code = c["price_list"]
        if not code:
            continue
        pl = ensure_pricelist(o, f"Nettopreisliste {code}")
        based_on_staffel(pl, 0.0)
        have = {i["product_tmpl_id"][0] for i in existing_items(o, pl) if i["product_tmpl_id"]}
        fixed = [{"pricelist_id": pl, "applied_on": "1_product", "product_tmpl_id": products[r["article_no"]],
                  "compute_price": "fixed", "fixed_price": per_piece(r["net_price_per_100_eur"])}
                 for r in by_list.get(code, []) if products[r["article_no"]] not in have]
        for batch in chunks(fixed, 200):
            o.create("product.pricelist.item", batch)
        assign[c["customer_no"]] = pl
        log(f"   Nettopreisliste {code}: {len(fixed)} net prices created")
    return assign


# ---------------------------------------------------------------- customers

def import_customers(o, customers, addresses, terms, tags, pricelists):
    log("== customers")
    de = o.search_read("res.country", [["code", "=", "DE"]], ["id"])[0]["id"]
    existing = {r["ref"]: r["id"] for r in o.search_read(
        "res.partner", [["is_company", "=", True], ["ref", "!=", False]], ["ref"])}
    created = 0
    for c in customers:
        hold = c["credit_hold"] == "true"
        vals = {
            "is_company": True,
            "name": c["company_name"],
            "ref": c["customer_no"],
            "street": c["street"], "zip": c["postal_code"], "city": c["city"],
            "country_id": de,
            "customer_rank": 1,
            "category_id": [[6, 0, [tags[c["segment_label"]]]]],
            "property_payment_term_id": terms[c["payment_terms"]],
            "property_product_pricelist": pricelists[c["customer_no"]],
            "credit_limit": float(c["credit_limit_eur"]),
            "use_partner_credit_limit": True,
            "x_credit_hold": hold,
            "x_credit_hold_reason": "Überfällige Rechnungen" if hold else False,
            "sale_warn_msg": CREDIT_HOLD_MSG if hold else False,
        }
        if c["customer_no"] in existing:
            continue
        pid = o.create("res.partner", [vals])[0]
        existing[c["customer_no"]] = pid
        created += 1
        o.create("res.partner", [{"parent_id": pid, "type": "contact", "name": c["contact_name"],
                                  "email": c["contact_email"]}])
    log(f"   created {created} customers with contacts")

    per_customer = {}
    for a in addresses:
        per_customer.setdefault(a["customer_no"], []).append(a)
    n = 0
    for cust, rows in per_customer.items():
        if len(rows) < 2:  # single address = company address
            continue
        parent = next(c for c in customers if c["customer_no"] == cust)
        for a in rows:
            prefix = parent["company_name"] + ", "
            name = a["name"][len(prefix):] if a["name"].startswith(prefix) else "Hauptsitz"
            if not o.call("res.partner", "search", domain=[["ref", "=", a["address_id"]]]):
                o.create("res.partner", [{"parent_id": existing[cust], "type": "delivery", "name": name,
                                          "ref": a["address_id"], "street": a["street"],
                                          "zip": a["postal_code"], "city": a["city"], "country_id": de}])
                n += 1
    log(f"   created {n} delivery addresses")
    return existing


def import_crossref(o, crossref, partners, products):
    log("== customer part numbers")
    have = {(r["x_partner_id"][0], r["x_name"]) for r in o.search_read(
        "x_customer_part", [], ["x_partner_id", "x_name"])}
    new = [{"x_name": r["customer_part_no"], "x_partner_id": partners[r["customer_no"]],
            "x_product_tmpl_id": products[r["article_no"]], "x_customer_description": r["customer_description"]}
           for r in crossref if (partners[r["customer_no"]], r["customer_part_no"]) not in have]
    for batch in chunks(new, 200):
        o.create("x_customer_part", batch)
    log(f"   created {len(new)}")


# ---------------------------------------------------------------- verification

def expected_price_per100(a, c, netprices, units):
    """Price per 100 pieces from the generator's rules (customers_truth.json: price_rules)."""
    tier_col = {1: "price_per_100_from_1_unit", 10: "price_per_100_from_10_units",
                50: "price_per_100_from_50_units"}[units]
    tier = float(a[tier_col])
    if c["price_list"]:
        net = netprices.get((c["price_list"], a["article_no"]))
        return float(net) if net is not None else tier
    if a["family"] == TURNED_FAMILY:
        return tier
    return round(tier * (1 - float(c["discount_pct"]) / 100), 2)


def verify(o, articles, customers, addresses, crossref, netprices_rows):
    log("== verify")
    ok = True
    ctx = {"active_test": False}
    codes = [a["article_no"] for a in articles]
    prods = o.search_read("product.template", [["default_code", "in", codes]],
                          ["default_code", "sale_ok", "x_replaced_by", "qty_available", "list_price",
                           "product_variant_id"], context=ctx)
    refs = [c["customer_no"] for c in customers]
    partners = o.search_read("res.partner", [["ref", "in", refs], ["is_company", "=", True]],
                             ["ref", "x_credit_hold", "property_product_pricelist", "child_ids"])
    multi = {a["customer_no"] for a in addresses if not a["address_id"].endswith("-01")}
    n_delivery = o.call("res.partner", "search_count", domain=[["type", "=", "delivery"],
                                                               ["parent_id.ref", "in", refs]])
    n_xref = o.call("x_customer_part", "search_count", domain=[["x_partner_id.ref", "in", refs]])
    by_code = {p["default_code"]: p for p in prods}
    checks = [
        ("products", len(prods), len(articles)),
        ("not for sale (discontinued)", sum(not p["sale_ok"] for p in prods),
         sum(a["status"] != "active" for a in articles)),
        ("with successor", sum(bool(p["x_replaced_by"]) for p in prods),
         sum(bool(a["replaced_by"]) for a in articles)),
        ("stock pieces", round(sum(p["qty_available"] for p in prods)),
         sum(int(a["stock_pcs"] or 0) for a in articles)),
        ("list prices", sum(abs(by_code[a["article_no"]]["list_price"] - per_piece(a["list_price_per_100_eur"]))
                            < 1e-6 for a in articles if a["article_no"] in by_code), len(articles)),
        ("customers", len(partners), len(customers)),
        ("credit hold", sum(p["x_credit_hold"] for p in partners), sum(c["credit_hold"] == "true" for c in customers)),
        ("delivery addresses", n_delivery,
         sum(1 for a in addresses if a["customer_no"] in multi)),
        ("customer part numbers", n_xref, len(crossref)),
    ]
    for name, got, want in checks:
        flag = "ok " if got == want else "BAD"
        ok &= got == want
        log(f"   {flag} {name}: {got} (expected {want})")

    # price check through real draft quotations: one per customer, tiers 1/10/50 sales units
    netprices = {(r["price_list"], r["article_no"]): r["net_price_per_100_eur"] for r in netprices_rows}
    pids = {p["ref"]: p["id"] for p in partners}
    art_by_code = {a["article_no"]: a for a in articles}
    test_articles = [a for a in articles if a["status"] == "active"]
    mismatches, total = [], 0
    for i, c in enumerate(customers):
        if c["customer_no"] not in pids:
            continue
        # deterministic pick: a few articles per customer, incl. net-priced ones and a turned part
        picks = test_articles[i % 7::max(1, len(test_articles) // 4)][:4]
        picks += [art_by_code[r["article_no"]] for r in netprices_rows
                  if r["customer_no"] == c["customer_no"] and r["article_no"] in art_by_code][:2]
        picks += [a for a in test_articles if a["family"] == TURNED_FAMILY][:1]
        lines, want = [], []
        for a in picks:
            for units in (1, 10, 50):
                qty = units * int(a["pack_qty"])
                lines.append([0, 0, {"product_id": by_code[a["article_no"]]["product_variant_id"][0],
                                     "product_uom_qty": qty}])
                want.append((a["article_no"], units, expected_price_per100(a, c, netprices, units)))
        so = o.create("sale.order", [{"partner_id": pids[c["customer_no"]], "order_line": lines}])[0]
        got = o.search_read("sale.order.line", [["order_id", "=", so]], ["price_unit"], order="id")
        o.call("sale.order", "unlink", ids=[so])
        for (code, units, w), g in zip(want, got):
            total += 1
            if abs(g["price_unit"] * 100 - w) > 0.011:
                mismatches.append((c["customer_no"], code, units, w, round(g["price_unit"] * 100, 4)))
    flag = "ok " if not mismatches else "BAD"
    ok &= not mismatches
    log(f"   {flag} prices on draft quotations: {total - len(mismatches)}/{total} match the generator rules")
    for m in mismatches[:15]:
        log(f"       customer {m[0]} {m[1]} x{m[2]} units: expected {m[3]}/100, Odoo {m[4]}/100")
    return ok


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sample", action="store_true", help="import a small representative subset")
    ap.add_argument("--verify", action="store_true", help="only run the checks")
    args = ap.parse_args()

    env = read_env(ENV_FILE)
    if not env.get("ODOO_API_KEY"):
        sys.exit(f"ODOO_API_KEY missing in {ENV_FILE}; run docker/erp/create_api_key.sh")
    o = Odoo(URL, env["ODOO_DB"], env["ODOO_API_KEY"])
    articles, customers, addresses, crossref, netprices = load_data(args.sample)
    log(f"{'sample' if args.sample else 'full'} data: {len(articles)} articles, {len(customers)} customers, "
        f"{len(crossref)} part numbers, {len(netprices)} net prices")
    start = time.time()

    if not args.verify:
        setup_company(o)
        setup_settings(o)
        setup_custom_fields(o)
        uoms, categs, terms, tags = setup_master_data(o, articles, customers)
        products = import_products(o, articles, uoms, categs)
        import_stock(o, articles, products)
        pricelists = import_pricelists(o, articles, customers, netprices, products, categs)
        partners = import_customers(o, customers, addresses, terms, tags, pricelists)
        import_crossref(o, crossref, partners, products)

    ok = verify(o, articles, customers, addresses, crossref, netprices)
    log(f"done in {time.time() - start:.0f} s, {o.calls} API calls, {'all checks ok' if ok else 'CHECKS FAILED'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
