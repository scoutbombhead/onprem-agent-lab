# Dev log

Short dated notes: what was done, what failed, what the numbers showed.
Newest entries at the top. Source material for blog posts, the case study and interviews.

---

## 2026-12-03 · Kessler step 2: customers

- Wrote `simulations/kessler/generator/customers.py` (stdlib only, SEED=42); reads `articles.csv`.
- Output: 50 customers (15 machine builders, 12 cabinet builders, 15 metal workshops,
  8 wholesalers), 51 delivery addresses, 224 cross-reference rows (10 machine builders, each
  with its own part-number format and description style: German shorthand, DIN names or
  English), 732 wholesaler price-list rows, and `eval/customers_truth.json`.
- Tricky cases: Maier/Meier look-alike names, one customer with two delivery towns, one with a
  changed contact (unknown sender), one on credit hold. All 8 turned parts are assigned an owner.
- Dropped Faker (version drift, real towns). The look-alike name check caught Horn/Dorn and
  Ziegler/Rieger in my own name list; a first threshold was too strict for short names
  (Jung/Lang), so it now allows 1 edit for short names and 2 for names of 6+ letters.
- Two runs give identical checksums for all files.

## 2026-12-03 · Kessler step 1: product catalogue

- Wrote `simulations/kessler/generator/catalogue.py` (stdlib only, SEED=42).
- Output: 292 articles in `data/erp/articles.csv` (179 hex bolts, 12 nuts, 59 socket screws,
  14 washers, 10 threaded rods, 10 anchors, 8 custom turned parts) and
  `eval/catalogue_truth.json`.
- Built-in cases: 6 discontinued articles with successors, 6 out of stock with lead times,
  8 make-to-order parts, 79 look-alike pairs (lengths 5 mm apart), DIN/ISO and finish aliases.
- Sanity check: geometry-based weights land close to real values (M8x30 hex bolt 1.67 kg/100,
  M12 rod 0.75 kg/m); M8x30 8.8 zinc list price €9.80/100.
- Two runs give identical checksums. Found that Python's CSV writer and git's `autocrlf`
  would both introduce CRLF on Windows; fixed with `lineterminator="\n"` and `.gitattributes`.
- Laptop has Python 3.14, not 3.12; the code avoids 3.13+ features.

## 2026-12-03 · README made technical-only

- Removed target-market framing from the README: no "German mid-sized companies",
  no German summary, no market statistics, no pilot invitation.
- "Why this project" became "The problem": the technical gaps around an on-premise model.
- Design principles now name the technical risk each one addresses.
- Kept "German" only where it describes the test data (German-language documents).

## 2026-12-03 · README review and repo housekeeping

- Reviewed the public README as a recruiter or client would read it.
- Fixed two broken links: added the Apache-2.0 `LICENSE` file and `docs/licenses.md`
  (Odoo Community in use; other candidates listed with licences to verify on adoption).
- Reworded "What it does" to describe *planned* features and added a "built so far" note,
  so the page claims only what exists.
- Added a "What this project demonstrates" section for quick scanning.
- Contact links still pending (LinkedIn URL / public contact method).

## 2026-12-02 · Planning and spec

- Market research, positioning and roadmap (see `project-context.md`).
- Chose simulated companies; wrote the Kessler spec with design principles P1–P11
  and 8 prompt-injection orders.
- Set up the repo, CLAUDE.md and the portfolio README. No code yet.
