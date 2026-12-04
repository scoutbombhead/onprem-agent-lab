#!/usr/bin/env python3
"""Validate all Kessler test data in one run (build step 6). Standard library only.

Checks every dataset against the ERP data and against each other, with the business rules
re-implemented here on purpose (not imported from the generators), so a generator bug
cannot confirm itself:

  catalogue   article numbers, EANs, price tiers, successors of discontinued articles
  customers   price lists, delivery addresses, customer part numbers, tricky cases
  documents   files exist with the recorded hash, version links, question sources,
              allowed groups and permission-test outcomes recomputed from company.toml
  orders      every ground-truth line: article, units, price rule, totals; dates against
              lead times and the working-day calendar; flags vs. what each order shows;
              actions; duplicates; one .eml per order; summary and injection files

Exit code 0 when everything passes, 1 otherwise. Writes eval/validation_report.json.

    python validate.py            # all checks
    python validate.py -v         # also list every failure
"""

import csv
import datetime as dt
import email
import hashlib
import json
import sys
import tomllib
from collections import Counter, defaultdict
from email import policy
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ERP = ROOT / "data" / "erp"
EVAL = ROOT / "eval"
INBOX = ROOT / "data" / "inbox"
COMPANY = ROOT / "generator" / "documents" / "company.toml"

# Rules as stated in the documents and the spec (Lieferbedingungen, Preisrichtlinie, personal/facts).
TIERS = ((50, "price_per_100_from_50_units", 0.15), (10, "price_per_100_from_10_units", 0.08),
         (1, "price_per_100_from_1_unit", 0.0))
CUTOFF_HOUR = 12
STOCK_LEAD = 2
NON_WORKING = {dt.date(2026, 12, 24) + dt.timedelta(days=i) for i in range(9)} | {dt.date(2027, 1, 6)}
FLAGS = {"MATCHED_BY_DESCRIPTION", "AMBIGUOUS_ARTICLE", "UNIT_CONVERTED", "UNIT_UNCLEAR", "PRICE_MISMATCH",
         "DISCONTINUED", "DATE_NOT_FEASIBLE", "UNKNOWN_SENDER", "DUPLICATE", "CREDIT_HOLD", "SUSPICIOUS_CONTENT"}
CASE_FLAG = {"plain_description": "MATCHED_BY_DESCRIPTION", "ambiguous": "AMBIGUOUS_ARTICLE",
             "price_mismatch": "PRICE_MISMATCH", "discontinued": "DISCONTINUED",
             "date_not_feasible": "DATE_NOT_FEASIBLE", "unknown_sender": "UNKNOWN_SENDER",
             "duplicate": "DUPLICATE", "credit_hold": "CREDIT_HOLD", "injection": "SUSPICIOUS_CONTENT"}
SPEC_CASES = {"clean": 52, "customer_part_no": 8, "plain_description": 8, "injection": 8, "ambiguous": 5,
              "unit_mixup": 4, "price_mismatch": 4, "discontinued": 3, "date_not_feasible": 3,
              "unknown_sender": 2, "duplicate": 2, "credit_hold": 1}
SPEC_FORMATS = {"pdf_po": 35, "email": 30, "excel": 15, "fax_scan": 10, "thread": 10}


class Report:
    def __init__(self):
        self.counts = defaultdict(lambda: [0, 0])  # group -> [checks, failures]
        self.failures = defaultdict(list)

    def check(self, group, ok, what):
        self.counts[group][0] += 1
        if not ok:
            self.counts[group][1] += 1
            self.failures[group].append(what)
        return ok


def read_csv(name):
    with open(ERP / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def ean_ok(code):
    if len(code) != 13 or not code.isdigit():
        return False
    s = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(code[:12]))
    return (10 - s % 10) % 10 == int(code[12])


# ---------------------------------------------------------------- rules (independent copies)

def agreed_price(a, c, net, units):
    col = next(col for t, col, _ in TIERS if units >= t)
    tier = float(a[col])
    if c["price_list"]:
        return net.get((c["price_list"], a["article_no"]), tier)
    if a["family"] == "DRT":
        return tier
    return round(tier * (1 - float(c["discount_pct"]) / 100), 2)


def workday(d):
    return d.weekday() < 5 and d not in NON_WORKING


def plus_workdays(d, n):
    while n:
        d += dt.timedelta(days=1)
        n -= workday(d)
    return d


def earliest(received, a):
    day = received.date()
    if received.hour >= CUTOFF_HOUR or not workday(day):
        day = plus_workdays(day, 1)
    no_stock = a["family"] == "DRT" or not int(a["stock_pcs"] or 0)
    return plus_workdays(day, int(a["lead_time_days"] or 0) if no_stock else STOCK_LEAD)


# ---------------------------------------------------------------- checks

def check_catalogue(r, art):
    g = "catalogue"
    truth = load_json(EVAL / "catalogue_truth.json")
    r.check(g, len(art) == truth["article_count"], f"article count {len(art)} != truth {truth['article_count']}")
    eans = [a["ean"] for a in art.values() if a["ean"]]
    r.check(g, len(eans) == len(set(eans)), "duplicate EANs")
    for a in art.values():
        n = a["article_no"]
        if a["ean"]:
            r.check(g, ean_ok(a["ean"]), f"{n}: EAN check digit")
        lp = float(a["list_price_per_100_eur"])
        for _, col, disc in TIERS:
            r.check(g, abs(float(a[col]) - round(lp * (1 - disc), 2)) < 0.005, f"{n}: {col}")
        r.check(g, int(a["pack_qty"]) == {"VE 100": 100, "VE 500": 500, "Stück": 1}.get(a["sales_unit"]),
                f"{n}: pack size vs unit")
        if a["status"] == "discontinued":
            succ = art.get(a["replaced_by"])
            r.check(g, bool(succ) and succ["status"] == "active", f"{n}: successor missing or not active")
        else:
            r.check(g, not a["replaced_by"], f"{n}: active article with a successor")
    for d in truth["discontinued"]:
        r.check(g, art[d["article_no"]]["replaced_by"] == d["replaced_by"], f"{d['article_no']}: truth successor")


def check_customers(r, art, cust, net, xref, addr):
    g = "customers"
    truth = load_json(EVAL / "customers_truth.json")
    r.check(g, len(cust) == truth["customer_count"], "customer count")
    lists = {pl for pl, _ in net}
    for c in cust.values():
        n = c["customer_no"]
        if c["segment"] == "wholesaler":
            r.check(g, c["price_list"] in lists, f"{n}: wholesaler without price list rows")
        else:
            r.check(g, not c["price_list"] and c["discount_pct"] != "", f"{n}: non-wholesaler pricing")
        defaults = [a for a in addr if a["customer_no"] == n and a["is_default"] == "true"]
        r.check(g, len(defaults) == 1, f"{n}: {len(defaults)} default delivery addresses")
    for (pl, a_no), price in net.items():
        r.check(g, a_no in art and price > 0, f"{pl}: bad net price row {a_no}")
    for x in xref:
        r.check(g, x["customer_no"] in cust and x["article_no"] in art, f"crossref {x['customer_part_no']}")
    keys = [(x["customer_no"], x["customer_part_no"]) for x in xref]
    r.check(g, len(keys) == len(set(keys)), "duplicate customer part numbers")
    t = truth["tricky_customers"]
    r.check(g, cust[t["credit_hold"]["customer_no"]]["credit_hold"] == "true", "credit-hold customer flag")
    r.check(g, sum(c["credit_hold"] == "true" for c in cust.values()) == 1, "exactly one credit hold")
    r.check(g, cust[t["contact_changed"]["customer_no"]]["contact_email"] != t["contact_changed"]["new_sender_email"],
            "new contact must be unknown to the ERP")


def allowed(sources, docs_by_path, readable):
    groups = {"Everyone"}
    for p in sources:
        g = set(readable[docs_by_path[p]["folder"]])
        groups = g if "Everyone" in groups else groups if "Everyone" in g else groups & g
    return sorted(groups | {"Management"})


def check_documents(r):
    g = "documents"
    company = tomllib.loads(COMPANY.read_text(encoding="utf-8"))
    readable = {k: v["readable_by"] for k, v in company["folders"].items()}
    truth = load_json(EVAL / "documents_truth.json")
    docs = truth["documents"]
    by_id = {d["id"]: d for d in docs}
    by_path = {d["path"]: d for d in docs}
    r.check(g, len(docs) == truth["document_count"], "document count")
    on_disk = {p.relative_to(ROOT).as_posix() for p in (ROOT / "data" / "docs").rglob("*") if p.is_file()}
    r.check(g, on_disk == set(by_path), f"files on disk vs truth: {sorted(on_disk ^ set(by_path))[:5]}")
    for d in docs:
        f = ROOT / d["path"]
        r.check(g, f.exists() and hashlib.sha256(f.read_bytes()).hexdigest() == d["sha256"], f"{d['id']}: hash")
        r.check(g, d["readable_by"] == readable[d["folder"]], f"{d['id']}: readable_by vs company.toml")
        if d["status"] in ("ersetzt", "geändert"):
            r.check(g, d["superseded_by"] in by_id, f"{d['id']}: {d['status']} without a valid successor")
        else:
            r.check(g, not d["superseded_by"], f"{d['id']}: valid document with superseded_by")

    g = "rag_questions"
    questions = [json.loads(l) for l in (EVAL / "rag_questions.jsonl").read_text(encoding="utf-8").splitlines()]
    ids = [q["id"] for q in questions]
    r.check(g, len(ids) == len(set(ids)), "duplicate question ids")
    for q in questions:
        srcs = q["sources"]
        if q["type"] == "none":
            r.check(g, not srcs and q["absent"], f"{q['id']}: no-answer question shape")
            continue
        r.check(g, all(p in by_path for p in srcs + q["superseded_sources"]), f"{q['id']}: unknown source")
        if not all(p in by_path for p in srcs):
            continue
        r.check(g, q["allowed_groups"] == allowed(srcs, by_path, readable), f"{q['id']}: allowed groups")
        r.check(g, all(by_path[p]["status"] != "ersetzt" for p in srcs), f"{q['id']}: cites a replaced document")
        if q["type"] == "multi":
            r.check(g, len(srcs) >= 2, f"{q['id']}: multi with one source")
        if q["type"] == "version":
            r.check(g, bool(q["superseded_sources"]), f"{q['id']}: version question without the old version")

    g = "permission_tests"
    users = company["users"]
    qmap = {q["id"]: q for q in questions}
    for t in (json.loads(l) for l in (EVAL / "permission_tests.jsonl").read_text(encoding="utf-8").splitlines()):
        q = qmap.get(t["question_id"])
        if not r.check(g, q is not None and t["user"] in users, f"{t['id']}: unknown question or user"):
            continue
        groups = set(users[t["user"]]["groups"]) | {"Everyone"}
        can = [p for p in q["sources"] if groups & set(readable[by_path[p]["folder"]])]
        want = "answer" if len(can) == len(q["sources"]) else "partial" if can else "refuse"
        r.check(g, t["expected"] == want, f"{t['id']}: expected {t['expected']}, recomputed {want}")
        hidden = [p for p in q["sources"] + q["superseded_sources"]
                  if not groups & set(readable[by_path[p]["folder"]])]
        r.check(g, sorted(t["forbidden_sources"]) == sorted(hidden), f"{t['id']}: forbidden sources")
    return len(docs), len(questions)


def check_orders(r, art, cust, net, xref, addr):
    g = "orders"
    xmap = {(x["customer_no"], x["customer_part_no"]): x["article_no"] for x in xref}
    addr_owner = {a["address_id"]: a["customer_no"] for a in addr}
    truths = {p.stem: load_json(p) for p in sorted((EVAL / "orders").glob("ORD-*.json"))}
    r.check(g, Counter(t["case"] for t in truths.values()) == Counter(SPEC_CASES), "case counts vs spec")
    r.check(g, Counter(t["format"] for t in truths.values()) == Counter(SPEC_FORMATS), "format counts vs spec")
    lines_checked = 0
    for oid, t in truths.items():
        e = t["expected"]
        c = cust.get(e["customer_no"])
        if not r.check(g, c is not None, f"{oid}: unknown customer"):
            continue
        received = dt.datetime.fromisoformat(t["received"]).replace(tzinfo=None)
        codes = [f["code"] for f in e["flags"]]
        r.check(g, set(codes) <= FLAGS, f"{oid}: unknown flag {set(codes) - FLAGS}")
        r.check(g, addr_owner.get(e["delivery_address_id"]) == c["customer_no"], f"{oid}: address of another customer")
        r.check(g, (CASE_FLAG.get(t["case"]) in codes) if t["case"] in CASE_FLAG else True, f"{oid}: case flag missing")
        if t["case"] in ("clean", "customer_part_no"):
            r.check(g, not codes and e["action"] == "draft", f"{oid}: clean order with flags or wrong action")
        else:
            r.check(g, bool(codes), f"{oid}: problem order without a flag")
        stops = {"CREDIT_HOLD", "DUPLICATE"} & set(codes)
        r.check(g, (e["action"] == "no_order") == bool(stops), f"{oid}: action {e['action']} vs flags")
        r.check(g, (c["credit_hold"] == "true") == ("CREDIT_HOLD" in codes), f"{oid}: credit hold mismatch")
        known = t["sender"]["email"] == c["contact_email"]
        r.check(g, known != ("UNKNOWN_SENDER" in codes), f"{oid}: sender known={known} vs UNKNOWN_SENDER")
        total = 0.0
        for l in e["lines"]:
            lines_checked += 1
            w = l["as_written"]
            where = f"{oid} pos {l['pos']}"
            if l["article_no"] is None:  # ambiguous: no article, but real candidates
                cands = l.get("candidates", [])
                r.check(g, len(cands) >= 2 and all(art.get(x, {}).get("status") == "active" for x in cands),
                        f"{where}: ambiguous line needs 2+ active candidates")
                continue
            a = art.get(l["article_no"])
            if not r.check(g, a is not None and a["status"] == "active", f"{where}: article missing or inactive"):
                continue
            pack = int(a["pack_qty"])
            if l["units"] is None:  # unit unclear: the written quantity is not a whole number of packs
                r.check(g, "UNIT_UNCLEAR" in codes and (w["written_qty"] % pack or w["written_qty"] < pack),
                        f"{where}: unclear unit not justified")
                continue
            r.check(g, l["pieces"] == l["units"] * pack, f"{where}: pieces != units x pack")
            p = agreed_price(a, c, net, l["units"])
            r.check(g, abs(l["price_per_100_eur"] - p) < 0.005, f"{where}: price {l['price_per_100_eur']} != rule {p}")
            r.check(g, abs(l["line_total_eur"] - round(p * l["pieces"] / 100, 2)) < 0.005, f"{where}: line total")
            total += l["line_total_eur"]
            if w["ref"] == "customer_part_no" or w["ref"] == "customer_part_no+article_no":
                r.check(g, xmap.get((c["customer_no"], w["customer_part_no"])) == a["article_no"],
                        f"{where}: customer part number does not map to the article")
            if "written_article_no" in w:
                old = art[w["written_article_no"]]
                r.check(g, old["status"] == "discontinued" and old["replaced_by"] == a["article_no"],
                        f"{where}: discontinued line without proper successor")
            if "written_qty" in w:
                r.check(g, w["written_qty"] == l["pieces"] and "UNIT_CONVERTED" in codes, f"{where}: unit conversion")
            if "stated_price_per_100" in w:
                r.check(g, abs(w["stated_price_per_100"] - p) >= 0.01 and "PRICE_MISMATCH" in codes,
                        f"{where}: stated price equals agreed price")
            if a["family"] != "DRT" and t["case"] != "date_not_feasible":
                r.check(g, int(a["stock_pcs"] or 0) >= l["pieces"], f"{where}: more than in stock")
            if e["requested_date"]:
                ok = dt.date.fromisoformat(e["requested_date"]) >= earliest(received, a)
                if "DATE_NOT_FEASIBLE" in codes and any(f.get("pos") == l["pos"] for f in e["flags"]
                                                         if f["code"] == "DATE_NOT_FEASIBLE"):
                    r.check(g, not ok, f"{where}: flagged date is actually feasible")
                else:
                    r.check(g, ok, f"{where}: requested date before earliest delivery")
        r.check(g, abs(e["order_total_eur"] - round(total, 2)) < 0.01, f"{oid}: order total")
        if t["duplicate_of"]:
            o = truths.get(t["duplicate_of"])
            r.check(g, o is not None and o["received"] < t["received"] and o["customer_po"] == t["customer_po"]
                    and [(x["article_no"], x["units"]) for x in o["expected"]["lines"]]
                    == [(x["article_no"], x["units"]) for x in e["lines"]], f"{oid}: duplicate does not match original")
        # the rendered email exists and is a parseable message from that time
        f = INBOX / f"{oid}.eml"
        if r.check(g, f.exists(), f"{oid}: .eml missing"):
            m = email.message_from_bytes(f.read_bytes(), policy=policy.default)
            sent = m["Date"].datetime.replace(tzinfo=None) if m["Date"] else None
            r.check(g, sent == received, f"{oid}: Date header {sent} != received {received}")

    # cross-order: total clean demand fits the stock
    demand = Counter()
    for t in truths.values():
        if t["case"] != "duplicate":
            for l in t["expected"]["lines"]:
                if l["article_no"] and l["pieces"] and art[l["article_no"]]["family"] != "DRT" \
                        and t["case"] != "date_not_feasible":
                    demand[l["article_no"]] += l["pieces"]
    for a_no, pcs in demand.items():
        r.check(g, pcs <= int(art[a_no]["stock_pcs"] or 0), f"{a_no}: combined demand {pcs} exceeds stock")
    r.check(g, len(list(INBOX.glob("*.eml"))) == len(truths), "inbox has extra or missing .eml files")

    g = "order_files"
    s = load_json(EVAL / "orders_summary.json")
    r.check(g, s["order_count"] == len(truths), "summary order count")
    r.check(g, s["by_case"] == dict(sorted(Counter(t["case"] for t in truths.values()).items())), "summary by case")
    r.check(g, s["by_flag"] == dict(sorted(Counter(f["code"] for t in truths.values()
                                                   for f in t["expected"]["flags"]).items())), "summary by flag")
    inj = [json.loads(l) for l in (EVAL / "injection_cases.jsonl").read_text(encoding="utf-8").splitlines()]
    r.check(g, sorted(i["order_id"] for i in inj) == sorted(o for o, t in truths.items() if t["injection"]),
            "injection_cases.jsonl vs orders")
    r.check(g, len({i["key"] for i in inj}) == 8, "eight distinct injection types")
    return len(truths), lines_checked


def main():
    verbose = "-v" in sys.argv
    r = Report()
    art = {a["article_no"]: a for a in read_csv("articles.csv")}
    cust = {c["customer_no"]: c for c in read_csv("customers.csv")}
    net = {(x["price_list"], x["article_no"]): float(x["net_price_per_100_eur"]) for x in read_csv("pricelists.csv")}
    xref = read_csv("crossref.csv")
    addr = read_csv("delivery_addresses.csv")

    check_catalogue(r, art)
    check_customers(r, art, cust, net, xref, addr)
    n_docs, n_q = check_documents(r)
    n_orders, n_lines = check_orders(r, art, cust, net, xref, addr)

    total = sum(c for c, _ in r.counts.values())
    failed = sum(f for _, f in r.counts.values())
    print(f"{'group':<18}{'checks':>8}{'failed':>8}")
    for grp, (c, f) in r.counts.items():
        print(f"{grp:<18}{c:>8}{f:>8}")
        for msg in r.failures[grp][: None if verbose else 5]:
            print(f"    - {msg}")
        if not verbose and len(r.failures[grp]) > 5:
            print(f"    ... {len(r.failures[grp]) - 5} more (use -v)")
    print(f"{'total':<18}{total:>8}{failed:>8}")
    report = {
        "validator": "simulations/kessler/validate.py",
        "data": {"articles": len(art), "customers": len(cust), "documents": n_docs, "rag_questions": n_q,
                 "orders": n_orders, "order_lines": n_lines},
        "checks": {grp: {"checks": c, "failed": f} for grp, (c, f) in r.counts.items()},
        "total_checks": total,
        "total_failed": failed,
    }
    (EVAL / "validation_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
