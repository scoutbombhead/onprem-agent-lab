# Dev log

Short dated notes: what was done, what failed, what the numbers showed.
Newest entries at the top. Source material for blog posts, the case study and interviews.

---

## 2026-12-03 · Kessler step 3b: ERP import

- `simulations/kessler/erp/import_odoo.py` (stdlib only) talks to Odoo's JSON-2 API with an API key
  that `docker/erp/create_api_key.sh` writes straight into `.env` (never printed).
- Sets up the company (EUR, German SKR03 chart, 19%/7% VAT), 4-decimal prices, 5-decimal weights,
  pack units VE 100/VE 500, six German payment terms with Skonto, custom fields and the custom model
  `x_customer_part`.
- Full run: 292 products, 1,435,927 pieces of stock, 584 tier rules, 8 wholesaler pricelists with
  732 net prices, 6 discount pricelists, 50 customers with contacts, 2 delivery addresses,
  224 customer part numbers. 22 s, 436 API calls.
- Checks: all counts match the CSVs; prices on real draft quotations (1/10/50 sales units, deleted
  afterwards) match the generator's rules 798/798. A second run creates nothing (idempotent).
- Sample run first (37 articles, 8 customers, 126/126 prices) worked on the first try; the field probe
  beforehand found that "Stock Weight" also needs more decimals (0.00291 kg per piece).

## 2026-12-03 · Kessler step 3a: Odoo running

- `docker/erp/compose.yaml`: Odoo 19.0-20261123 + Postgres 17.12; DB name and secrets from `.env`
  (generated on the VM, never printed); `--no-database-list`; port `127.0.0.1:8069` only.
- Database `kessler` created in 43 s with sale_management + stock (+ sale_stock), German loaded,
  no demo data (Odoo 19 default). Admin password set from `.env`.
- Verified: login page reachable from the laptop through the SSH tunnel (HTTP 200); port 8069
  not reachable on the public IP.
- Learned: the Odoo image's entrypoint adds the DB connection arguments, so one-off commands need
  `docker compose run`, not `exec`; and it waits for the DB even for `--help`.
- Odoo 19 findings for the import mapping: no UoM categories (packs are relative UoMs),
  no `product.packaging`, no customer product codes in Community, price precision 2 digits,
  `credit_limit` exists but no blocking sales warning.

## 2026-12-03 · Dev VM running

- `aws.ps1 up` launched the m7i-flex.large in eu-central-1 (Canonical Ubuntu 24.04 image dated
  2026-12-03). SSH answered within ~15 s of "running"; cloud-init finished cleanly a few minutes later.
- The cloud-init key copy works on AWS: `dev` logs in with the laptop key on the first try.
- `check.sh`: 15/15 ok. Refused as intended: root with key, `ubuntu` with key, `dev` with password.
- Versions: Ubuntu 24.04.5 LTS, Docker 29.10.1, Docker Compose v5.8.1, Python 3.12.3.

## 2026-12-03 · AWS VM script

- Wrote `infra/dev-vm/aws.ps1` (Windows PowerShell 5.1 compatible): plan, up, start, stop,
  status, destroy. Launches with IMDSv2 required, 30 GB gp3, tags `project=onprem-agent-lab`,
  latest Canonical Ubuntu 24.04 AMI from the public SSM parameter.
- Manages a marked `onprem-dev` block in `~/.ssh/config` and updates the IP on every start;
  `HostKeyAlias` avoids host-key warnings when the IP changes. Written without a byte-order
  mark (OpenSSH on Windows rejects one).
- PowerShell 5.1 mangles embedded double quotes when passing JSON to native programs, so all
  complex CLI arguments use the AWS shorthand syntax instead of JSON.
- Tested: `status` and `plan` against the real account (dry run confirms the free plan allows
  m7i-flex.large); SSH config add/update/remove against a temp file. `up` not yet run.

## 2026-12-03 · AWS CLI user

- Created IAM user `onprem-dev` (EC2 full access, `aws login` access, read-only Ubuntu AMI
  parameters; no IAM rights). CLI profile `onprem-dev`, region eu-central-1.
- What failed: the first two `aws login` attempts stored **root** credentials in the profile,
  because the sign-in page was completed as root (an existing root browser session the first
  time). Fix: `aws logout --profile onprem-dev`, then `aws login --remote` in a private window,
  choosing "IAM user" with the account ID.
- Verified: profile reports `user/onprem-dev`; EC2 and SSM reads work; IAM calls are denied.

## 2026-12-03 · Dev VM: price research and AWS free plan

- Compared dev VM options (Dec 2026, incl. 19% VAT): Hetzner CX43 (8 vCPU/16 GB) ≈ €19.60/mo
  hourly, no contract; Hetzner CPX42 €70.20/mo (also shared, newer CPUs); Contabo Cloud VPS 8
  (24 GB) €13.55/mo on a 24-month term; Netcup VPS 2000 (16 GB) €30.96/mo on a 12-month term;
  Oracle free tier reportedly cut to 2 OCPU/12 GB Arm. All providers raised prices in 2026.
- Decision: use the remaining AWS free-plan credits (EC2 m7i-flex.large, 8 GB, Frankfurt) for
  step 3, then move to Hetzner CX43.
- Adapted cloud-init for AWS: the key lands with user `ubuntu`, and root's copy has a
  "Please login as ubuntu" command prefix that would have locked out `dev`. The key copy now
  takes the first non-empty key file and strips option prefixes (tested on both line formats
  locally; not yet on a real instance).
- Added AWS steps to `docs/dev-vm.md`: imported key pair, SSH-only security group, user data,
  budget alert, stop after each session (new public IP on every start).

## 2026-12-03 · Dev VM setup prepared

- Wrote `infra/dev-vm/cloud-init.yaml`: user `dev`, key-only SSH, no root login, ufw (SSH only),
  Docker Engine + Compose from Docker's repo, fail2ban, 4 GB swap, Docker log rotation.
- Wrote `infra/dev-vm/check.sh` (15 checks, prints versions) and the guide `docs/dev-vm.md`.
- Learned/documented: Docker bypasses ufw for published ports, so Compose ports bind to
  127.0.0.1 and the provider firewall allows only SSH. `check.sh` fails on any `0.0.0.0` port.
- Found the repo had no `.gitignore` despite the "`.env` is git-ignored" rule; added one.
- Not yet tested: the cloud-init file has not run on a real server (no YAML validator on
  the laptop). First boot is the test; results go here.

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
