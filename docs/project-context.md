# Project context

Background, decisions and status for onprem-agent-lab, carried over from the
planning conversations in Claude chat (Nov–Dec 2026). Read this to understand
*why* the project exists and *why* it is shaped the way it is.

Keep the "Status" and "Decision log" sections up to date as work progresses,
and keep README.md (the public portfolio page) in step with what is actually built.

---

## 1. Who and why

- Owner: Saud, freelance software engineer, based in Germany.
- Goal: move into AI agent / agentic workflow projects. This repo serves two purposes:
  1. A portfolio / CV project that shows real, production-minded skills.
  2. The starting point of a freelance service or product:
     **"on-premise RAG + agents, delivered as a package" for German Mittelstand companies.**
- Saud learns by self-study and building projects. Treat this as a learning
  project too: explain design choices and trade-offs, not just the code.

## 2. Market findings that motivate the project (Germany, 2026)

Summarised from research done in Nov 2026; figures are from the named surveys.

- **Adoption is mainstream but shallow.**
  - Bitkom (Sept 2026, 603 firms with 20+ staff): 57% use AI, up from 20% in 2024.
  - ifo (May 2026): 54.5% use AI.
  - But per Bitkom, only 3% of AI users exploit its potential strongly; 59% not at all.
- **Agents are early.** Bitkom: 11% use AI agents, 29% plan to, 31% discussing.
  Cloudflight: only about one in nine German firms is "advanced" with agents.
- **The real cost is integration, not licences.** Only 21% of firms say licences
  and subscriptions are a major cost; the effort is embedding AI into systems and processes.
  Pilots stall when connecting to legacy ERP and messy master data.
- **Mid-sized firms are underserved.** Large firms ~67% adoption, mid-sized ~47%,
  small ~51%. Too complex for SaaS tools, too small for big consultancies.
- **Top barriers:**
  - Non-users: lack of implementation know-how (85%), legal uncertainty (66%),
    unpredictable costs (63%), lack of staff (51%).
  - Users: data protection (66%), legal uncertainty (56%), unpredictable costs (54%),
    fear of company data in the wrong hands (45%).
- **Strong preference for German or EU providers and data sovereignty**
  (Bitkom 2025: 93% would prefer a German AI provider).

### German-specific constraints the system must respect

- **Works council (Betriebsrat), §87(1) no. 6 BetrVG:** co-determination applies
  when a system is *objectively capable* of monitoring behaviour or performance;
  no intent is needed. Agents that log activity usually trigger it.
  Typical lead time 4–8 weeks. Design consequence: deliberate, minimal,
  documented logging and a clear information sheet for the works council.
- **EU AI Act:**
  - Art. 4 AI literacy (training) obligation since Feb 2025.
  - Art. 50 transparency obligations since 2 Aug 2026.
  - Stand-alone Annex III high-risk obligations moved to 2 Dec 2027 (Digital Omnibus).
  - HR uses (CV screening, performance evaluation) are high-risk.
  - A company that builds its own system may count as the *provider* of that system.
- **GDPR:** fine-tuning bakes data into weights, which makes erasure hard; RAG keeps data deletable.

## 3. Technical approach (decided direction)

On-premise options, from most to least practical:

1. **Self-hosted open-weight model** (no training): data never leaves the premises.
2. **RAG over company documents** with permission-aware retrieval. ← **the core of this project**
3. **Fine-tuning** (LoRA) for style or format tasks only, later and optional.
4. **Training from scratch**: rejected (cost and data needs, worse results).

Agents run the same way locally: local model + agent framework + tools (MCP servers)
connected to ERP and other systems, with **human approval** on actions.

Candidate stack (tentative; choose and record decisions in the log below):

| Area | Candidates |
| --- | --- |
| Model serving | Ollama / llama.cpp for development, vLLM for multi-user |
| Vector DB | Qdrant (Berlin) or pgvector |
| Document parsing | Docling |
| Orchestration | LangGraph or Haystack (deepset, Berlin) |
| Tools | MCP servers |
| Single sign-on | Keycloak |
| Observability | Langfuse (Berlin, self-hosted) |
| Evaluation | Ragas or custom scripts |
| ERP stand-in | Odoo or ERPNext in Docker |

German-language quality matters: test multilingual embeddings and add a reranker.

### Design principles: how the platform answers the adoption barriers

An on-premise model alone fully solves only data leaving the company. The rest
of the barriers are addressed by these principles, which apply to every
component in `platform/` and every simulation:

| # | Principle | Barrier it answers |
| --- | --- | --- |
| P1 | **Rules in code, language in the model.** The model extracts, matches and drafts. Business rules (prices, credit hold, stock, lead times, units, duplicates) are plain, tested code. Matches below a confidence threshold are flagged, never guessed. | Result quality; trust in agents; capability gap of open models |
| P2 | **Human approval on every action.** The agent proposes; a person approves. | Trust; employee acceptance; works council |
| P3 | **Least privilege for agents.** Tools and ERP users can read and create drafts only: no confirm, send, change of master data or delete. | Data in the wrong hands; damage from errors or injection |
| P4 | **Permission-aware retrieval.** Answers only from documents the user may open; permission tests target zero leaks. | Data in the wrong hands (oversharing) |
| P5 | **Treat incoming content as untrusted.** Emails and attachments are data, never instructions; injection cases are part of every evaluation. | Data in the wrong hands (prompt injection) |
| P6 | **Network isolation.** Model, embedding and agent containers have no internet access; only explicitly allowed internal connections. Model weights from trusted sources, safe formats (safetensors / GGUF), checksums verified. | Data protection; concerns about model origin |
| P7 | **Logging built for works councils, set in config.** Pseudonymised user IDs, no per-person performance views, configurable retention, a documented list of what is logged and why. | Works council; GDPR |
| P8 | **Deletable by design.** Deleting a source document removes it from the index; no fine-tuning on personal data. | GDPR |
| P9 | **Swappable model.** All model calls go through one internal interface (OpenAI-compatible API). Switching models = config change + evaluation run. Offer EU/US-origin models as well as Chinese-origin ones. | Market changes; client procurement rules on model origin |
| P10 | **Measure for the business case.** Every evaluation run records time per order, correction rate, model and settings. | Unpredictable costs; making ROI visible |
| P11 | **Boring operations.** One-command install, admin UI, monitoring with alerts, clear update path, no ML expert needed at the client. | Lack of know-how and staff |

Limits to be honest about: legal questions go to a data-protection or employment
lawyer (build a referral network); employee acceptance is helped by P2 and by
how the pilot is run, never fully solved by technology.

## 4. Positioning (target offer)

"I deploy private, on-premise AI assistants and agents for mid-sized German
companies: works-council and GDPR-ready."

The package includes:
- local model
- permission-aware RAG with citations
- connectors to ERP and other systems
- human-approval agent workflows
- audit logs
- one-command install (Docker Compose / Helm) and a hardware sizing guide
- a compliance document pack (technical documentation supporting the client's
  lawyers, not legal advice):
  - works council information sheet
  - data-flow description for the data-protection officer
  - AI Act classification notes
  - staff training material for Art. 4

## 5. Roadmap

| Phase | Content | Portfolio piece |
| --- | --- | --- |
| 0 | Pick a niche → **done**: simulated companies (see section 6) | |
| 1 | Basics: local model, ingestion, chunking, embeddings, vector DB, reranker, evaluation from day one | Write-up on RAG quality for German documents, with measurements |
| 2 | Company-ready: permission-aware retrieval, Keycloak SSO, citations, audit log, Langfuse | |
| 3 | One agent workflow with human approval: order inbox → ERP draft sales order; tools via MCP; deliberate, minimal logging | |
| 4 | Packaging: Compose / Helm, sizing guide, updates and backup, compliance pack | |
| 5 | Market: case study, demo video, German and English posts, first discounted pilot | |

Phase 5 channels: Mittelstand-Digital Zentren, IHK events, LinkedIn, freelancermap,
Malt, GULP. Pricing idea: fixed-price setup, then a monthly retainer.

## 6. Phase 0 decision: simulated companies

Saud has no personal contacts in specific industries, so the system is built
and tested against **fictional Mittelstand companies** with fully synthetic or
public data. This works because:

- results can be checked without domain knowledge (ground truth is generated with the data)
- order intake and document Q&A exist in almost every B2B company
- everything can be published in a public repo

Criteria for a simulated company:
- documents that can be generated or legally obtained
- a backend that can be imitated with open source (ERP)
- results that can be checked
- data that would be sensitive in real life
- a workflow common across German companies

### Chosen first company: Kessler Verbindungstechnik GmbH

Fictional industrial fastener maker and distributor in Baden-Württemberg, ~140 staff.
- RAG over ~60 German internal documents in six permissioned department folders.
- Agent processes 100 incoming orders, 48 of them with deliberate problems
  (including 8 prompt-injection attempts), into draft sales orders in the ERP,
  always with human approval.
- Full spec: `simulations/kessler/spec.md`.

### Candidate companies for later (if the project stays enjoyable)

- **Hollweg Pumpentechnik GmbH:** pumps + spare parts; installed pumps by serial
  number; service manuals with error codes. Strongest for RAG.
- **Nordpack Verpackungen GmbH:** food packaging; framework contracts with call-off
  quantities. Lowest domain effort.
- **Rheinlicht Elektrogroßhandel GmbH:** electrical wholesaler; very messy input
  (photos, abbreviations). "Hard mode".
- Possible second workflow later: supplier invoice checking against purchase orders
  (XRechnung / ZUGFeRD samples are public).

Check every fictional name against the Handelsregister before publishing.

## 7. Repo principles

- Repo name `onprem-agent-lab`: the project is the platform, and companies are test cases.
- **`platform/` is company-agnostic.** No hardcoded company names, folders,
  groups or ERP details. Each simulation supplies config. Adding a company =
  adding a folder under `simulations/`.
- Structured data (catalogue, customers, orders, ground truth) is generated by
  deterministic Python (SEED=42); an LLM writes only document prose and email wording.
- Company documents in German; code, comments and READMEs in English.
- Use only public data and synthetic data. Never put real client data in this repo
  or in prompts; the whole offer is that data stays on the client's premises.
- Development runs on a cloud dev VM and hosted model APIs (section 8); the product
  target is a fully local, offline deployment.
- Commit after each build step.
- **Honest evaluation:** generate synthetic data with a different model from the one under
  test; include 15 hand-written orders; report generated and hand-written results separately.
- **Pin versions:** Docker image tags, Python packages and model versions; every eval result
  records the model and settings used.
- **Licences:** the repo is Apache-2.0; every dependency and model with its licence is listed
  in `docs/licenses.md` (Odoo Community = LGPL, Qwen / gpt-oss = Apache-2.0, Llama = custom licence
  with conditions, check before use).
- **Dev log:** `docs/devlog.md`: short dated notes on what was tried, what failed and what
  the numbers showed. Source material for blog posts, the case study and interviews.
- **README.md is the public portfolio page** for clients and recruiters: keep its Status and
  Results sections current, claim only what is built and measured.

## 8. Working setup

### Development environment

Saud's laptop (Dell Latitude, i7 11th gen, 8 GB RAM, no dedicated GPU) cannot run a
useful LLM and struggles with the full Docker stack. Therefore:

| Layer | Where | Notes |
| --- | --- | --- |
| Editor, git, SSH | Laptop | Plain Python generators (Kessler steps 1–2) can also run locally |
| Docker stack (Odoo, Postgres, Qdrant, Keycloak, Langfuse) | Cheap cloud VM (e.g. Hetzner, ~16 GB RAM) | Claude Code runs **on the VM** via SSH / VS Code Remote-SSH, so it can run Docker directly |
| LLM for daily development | Hosted open-model API, cheapest provider (e.g. OpenRouter, DeepInfra, Together) | OpenAI-compatible; same model family as intended for clients (e.g. Qwen, gpt-oss) |
| Full evaluation runs | GPU rented by the hour, cheapest provider (e.g. RunPod, Vast.ai) | vLLM with a production-sized model; delete the instance after each run |
| Offline proof | Tiny model in Ollama, once | Proves the no-internet setup works end to end; not used for eval numbers |

Rules:
- **Never start a local LLM larger than ~3B on the laptop.**
- Cheapest non-EU providers are fine **only for synthetic data**. Anything with real
  client data → client premises or an EU provider under a data-processing agreement.
- **Before a client demo**, rerun the final evaluation on an EU GPU or an offline box,
  so the numbers come from the kind of setup being sold.
- Secrets in `.env` (git-ignored), never committed; spending limits and billing alerts
  at every provider.
- Never expose services publicly on the VM: SSH key login only, everything else via SSH tunnel.
- The cloud setup is for development only; the product target remains an on-premise
  server with no internet access for the model (P6).

### Tools

- **Claude Code** (in this repo, on the dev VM): building, running Docker, generators, evals.
- **Claude chat**: research, design discussions, analysing evaluation results,
  writing (compliance pack, posts, case study).
- Preferred working style:
  - show samples (e.g. a few CSV rows) before running imports or bulk generation
  - explain trade-offs at decision points
  - keep steps small and reviewable

## 9. Risks to manage

| Risk | Mitigation |
| --- | --- |
| Synthetic data flatters the results | Different generator model, hand-written orders, separate reporting (section 7) |
| Scope creep: every phase can absorb unlimited polish | Time limit per phase (e.g. Kessler data: two weeks of evenings); the spec's eval targets define "done"; ship a first working version before improving |
| Tools and models change every few weeks | Pin versions; record the model in every result; don't chase every new release |
| Licence questions from clients' legal departments | `docs/licenses.md` kept from day one |
| Liability once deployed at clients | Phase 5: professional liability insurance for IT work; contracts stating the system drafts and a person approves (matches P2) |
| GPU prices are high and volatile (late 2026) | Clients buy hardware only after a pilot proves value; pilots on rented EU GPUs or small unified-memory boxes |

## 10. Status

- [x] Market research and positioning
- [x] Phase 0: simulated-company approach, Kessler chosen, spec written
- [x] Repo created, spec saved to `simulations/kessler/spec.md`
- [x] README reviewed for recruiters and clients; `LICENSE`, `docs/licenses.md`, `docs/devlog.md` added (2026-12-03)
- [x] Kessler build step 1: `catalogue.py` → `articles.csv` (292 articles) + `eval/catalogue_truth.json` (2026-12-03)
- [x] Kessler build step 2: `customers.py` → `customers.csv`, `delivery_addresses.csv`, `crossref.csv`, `pricelists.csv` + `eval/customers_truth.json` (2026-12-03)
- [ ] Check fictional company names against the Handelsregister before wider publication
- [x] Dev VM setup prepared: `infra/dev-vm/cloud-init.yaml`, `check.sh`, guide `docs/dev-vm.md` (2026-12-03)
- [x] Dev VM created on the AWS free plan with `aws.ps1 up`; `check.sh` 15/15 passing (2026-12-03)
- [x] Kessler build step 3a: Odoo 19 + Postgres 17 in Docker on the dev VM (`docker/erp/`), database `kessler` with sales + inventory, German (2026-12-03)
- [x] Kessler build step 3b: `simulations/kessler/erp/import_odoo.py` imports 292 articles, stock, tier/discount/net pricelists, 50 customers, 224 customer part numbers via the JSON-2 API; idempotent; built-in checks incl. 798/798 prices on draft quotations (2026-12-03)
- [x] Kessler step 4, batch 1: `generator/render.py` (Markdown + TOML facts → PDF/Word/Excel, deterministic) and `/allgemein` (6 documents, 17 RAG questions) (2026-12-03)
- [x] Kessler step 4, batch 2: `/vertrieb` (15 documents incl. 7 data sheets + price list generated from `articles.csv` by `generator/datasheets.py`; 33 questions; 50 in total) (2026-12-03)
- [x] Kessler step 4, batch 3: `/qualitaet` (10) + `/produktion` (12, incl. one image-only skewed scan); 39 questions; 89 in total (2026-12-03)
- [x] Kessler step 4, batch 4: `/personal` (8) + `/personal/betriebsvereinbarungen` (3) + `/geschaeftsfuehrung` (5); 32 questions; 121 in total; 35 permission tests in `eval/permission_tests.jsonl` (2026-12-03)
- [x] Kessler build step 4 complete: 59 documents in 7 permission folders, 121 RAG questions {fact 48, table 31, multi 18, version 14, none 10}, 35 permission tests {answer 13, partial 6, refuse 16}; deterministic (2026-12-03)
- [x] Kessler build step 5: `generator/orders.py` (100 order specs + ground truth in `eval/orders/`, `eval/injection_cases.jsonl`) and `generator/inbox.py` (100 `.eml` files in `data/inbox/`); counts match the spec; 457 consistency checks between ground truth and rendered mails; deterministic (2026-12-03)
- [x] Kessler build step 6: `simulations/kessler/validate.py` (stdlib only) re-checks all test data with independently re-implemented rules; 7,443 checks, 0 failures; six planted errors all caught; report in `eval/validation_report.json` (2026-12-04)
- [ ] 15 hand-written orders (by Saud, reported separately)
- [x] Phase 1 step 1a: `platform/ingest/` (Docling 2.150.1 + Tesseract deu, CPU-only image, no network at run time) parses all 59 documents in 249 s on the dev VM; `check_parse.py` finds 147/153 (96.1%) of RAG evidence strings in the parsed text; all 6 misses are Excel numbers losing their German display format; the scan has all words but reading-order errors (CER 21%) (2026-12-04)
- [x] Phase 1 step 1b: `prepare.py` (Excel numbers shown as displayed, with the config's separators; image-only scans deskewed) and `chunk.py` (Docling HybridChunker, bge-m3 tokens, max 512, Markdown tables with repeated headers, permission and version metadata per chunk); parse evidence recall 96.1% → 99.3%, scan CER 21.2% → 0.9%; 323 chunks, 152/153 evidence strings whole in one chunk, 0 metadata errors (2026-12-04)
- [x] Phase 1 step 1c: TEI 1.10.1 (CPU) serving bge-m3 and Qdrant 1.20.3 on an internal Compose network (no internet, no published ports); `fetch_model.py` downloads pinned model files with SHA-256 checks; `index.py` loads 323 chunks with dense + BM25 sparse vectors and permission/version payload indexes; `search.py` does dense, BM25 or hybrid (RRF) search with the permission filter inside Qdrant. Embedding takes 1.32 s per chunk on 2 vCPU (7 min in total); TEI uses 3.1 GB RAM (2026-12-04)
- [x] Phase 1 step 1d: `eval_retrieval.py` runs 111 answerable questions in three modes and the 35 permission tests. Hybrid: hit@5 100%, evidence@5 98%, all sources@5 99%, MRR 0.91, current version ranked first in 12/14 version questions; dense alone evidence@5 98% but all sources@5 for multi 67%; BM25 alone evidence@5 79%. Permission tests: 0 leaks, 35/35 expected outcomes. 158 ms per hybrid query on CPU (2026-12-04)
- [x] Phase 1 step 1e: `llm.py` (one OpenAI-compatible interface), `answer.py` (hybrid search with permissions, numbered sources with status and "ersetzt durch", German rules from `config/prompts/answer.de.md`, citations parsed in code), `eval_answers.py` (rule-based checks + manual review file). Qwen3-30B-A3B-Instruct-2507 via OpenRouter: 101/111 correct, 7 incomplete, 3 wrong (all table lookups); 10/10 unanswerable questions abstained; 109/110 answers cite a source document; 16/16 refuse tests without reference facts; 1.4 s per answer (2026-12-04)
- [x] Phase 1 step 1f: spreadsheet note cells (e.g. "Alle Preise in Euro je 100 Stück") attached to every data-table chunk and shown to the model; `carry_review.py` carries verdicts for unchanged answers; `--tag` keeps runs apart. Unit error fixed (vert-q28), but overall 101/111 correct, 5 incomplete, 5 wrong (1e: 101/7/3): two new neighbouring-row errors in the price list and two reasoning slips in unrelated answers. Only 61/121 answers were identical between runs at temperature 0, so run-to-run noise (about ±2–3 answers) is as large as the effect; version ordering flipped for 2 questions whose documents did not change (2026-12-04)
- [x] Phase 1 step 1g: lookup tables with ≥15 rows become one chunk per row (label rows + header + row, notes attached; 742 chunks, 476 of them rows); BM25 also indexes "M8 x 30" as "m8x30"; `search.py` puts the successor of a superseded document first (`index.prefer_current`); `eval_answers.py --runs N` writes one file per run plus a summary. Three runs: 103, 100, 103 of 111 correct (1e/1f: 101), 1–3 wrong (1f: 5); table questions 30/31 correct in every run (1f: 28/31); the three neighbouring-row errors are gone in all runs. Retrieval: current version first 14/14 (was 10/14), evidence@5 98%, but MRR 0.92 → 0.87 and all sources@5 99% → 97% (the successor takes rank 1 where the question is about an old document's unchanged part; BM25 statistics shifted; near-identical row chunks crowd out other documents). Only 56/121 answers were identical across the three runs. Follow-up (`1g2`): successors are added on top of k instead of cutting the list, and at most 2 rows per table are kept (`max_rows_per_table`); retrieval evidence@5 99%, hit@5 100%; answers 101/103/102 correct, 1 wrong per run, i.e. no measurable change within the noise (2026-12-04)
- [x] Evaluation fixes (2026-12-08): `--parallel N` (full run 45–60 s instead of 4.5 min); provider recorded per call and optional `LLM_EXTRA_BODY`; permission answer/partial tests reviewed by hand (answer 11/13 correct, partial 3/6, 3 decline completely; no leaks); provider pinning did not reduce run-to-run noise (67–71/121 identical either way)
- [x] Prompt experiments (2026-12-08): five variants × 3 runs, two reviewed by hand including the longest passing answers; none beat the old prompt on wrong answers (old 1 per run, "complete" 2–3, "middle" 1 but fewer correct), so the old prompt stays; abstention now detected per sentence (`gap_markers`)
- [x] Number check (2026-12-08): `verify.py` flags answers with numbers that are in none of the sources; on 999 reviewed answers it flagged 26: 5 of the 14 wrong answers, and 21 correct answers with model-calculated values; uncited sentences recorded but not flagged (too noisy); first unit tests
- [x] Row cap before fusion (2026-12-08): price-list rows had filled all dense candidates for users who may read the price list; capping inside each candidate list fixed prod-q17's missing source; multi-document all-sources 0.89 → 1.00; reviewed answers 105/103/104 correct (was 101/103/102)
- [x] Spot check of hand verdicts by Saud (2026-12-08): 11/12 agreed; perm-20 re-judged as wrong (invented, misattributed rule, no leak) in all runs; permission partial tests now 2/6 correct
- [ ] Next: rules in code for dates and units; then the self-hosted GPU run as the final Phase 1 validation

## 11. Decision log

Add a line for every significant decision (date · decision · reason).

| Date | Decision | Reason |
| --- | --- | --- |
| 2026-11-13 | Focus on on-premise RAG + agents for the Mittelstand | Data protection is the top barrier; integration gap; mid-sized firms underserved |
| 2026-12-02 | Build against simulated companies | No industry contacts needed; results can be checked; publishable |
| 2026-12-02 | First company: Kessler (fasteners) | Article matching is a widespread problem; small catalogue; low domain effort |
| 2026-12-02 | Repo named `onprem-agent-lab`, `platform/` company-agnostic | More companies may be added later |
| 2026-12-02 | Structured data from deterministic code, LLM for prose only | Reproducible data; ground truth can't drift |
| 2026-12-02 | Adopt design principles P1–P11 (section 3) | On-premise alone solves only data leaving the company; the package must answer the other barriers |
| 2026-12-02 | Kessler inbox: 8 prompt-injection orders (now 52 clean / 48 problem); evaluations record time per order and correction rate | Test P5 and P10 from the start |
| 2026-12-02 | Agent's ERP user can read and create drafts only | P3 |
| 2026-12-02 | Odoo (Community) as the ERP stand-in | Lighter than ERPNext; fits the dev VM |
| 2026-12-02 | Dev setup: laptop + cloud VM for Docker + hosted open-model API + hourly GPU for evals (section 8) | Laptop has 8 GB RAM and no GPU |
| 2026-12-02 | Cheapest providers allowed for synthetic data; EU / on-prem for real data and demo evals | Data is synthetic; demo numbers should match the setup being sold |
| 2026-12-02 | Synthetic data generated by a different model; 15 hand-written orders; separate reporting | Avoid flattering results |
| 2026-12-02 | Repo licence Apache-2.0; `docs/licenses.md` for dependencies; `docs/devlog.md` | Portfolio-ready, client legal questions, write-ups |
| 2026-12-02 | README.md is the public portfolio page | Audience: potential clients and recruiters |
| 2026-12-03 | README states planned features as planned, with a "built so far" note; a capability moves to present tense only once built and measured | The repo link is shown to recruiters and in interviews; claims must survive a demo request |
| 2026-12-03 | README is technical only: no target market, sales pitch or market statistics | A portfolio repo that pitches its audience reads as desperate; let the work speak. Positioning stays in this file |
| 2026-12-03 | Article numbers `KV-<family>-<size 2><length 3>-<finish>`; length omitted for parts without one | Spec's 2-digit length can't hold 100–120 mm |
| 2026-12-03 | Catalogue weights from geometry, prices from weight × material rate; tier discounts 0/8/15% at 1/10/50 units in one code table | Data sheets and ERP stay consistent; price check reuses the same rule (P1) |
| 2026-12-03 | DIN and ISO names treated as aliases of one article (ISO dimensions) | Spec simplification; real DIN 933/ISO 4017 differ slightly at M10/M12 |
| 2026-12-03 | Discontinued articles: yellow-chromated (Cr VI) bolts replaced by blue-zinc successors | Realistic reason for discontinuation |
| 2026-12-03 | EAN-13 with GS1 internal prefix 200 | Cannot collide with real products |
| 2026-12-03 | Generators use the standard library only; `.gitattributes` forces LF | No new dependencies; output byte-identical on Windows and the Linux VM |
| 2026-12-03 | Customer generator uses hand-written name lists, not Faker | Faker output changes between versions; it uses real towns and streets; no new dependency |
| 2026-12-03 | Synthetic email domains use the reserved `.example` TLD | No generated address can ever reach a real person |
| 2026-12-03 | Price rules: wholesalers → net price list (fallback: list tier price, no discount); others → tier price × (1 − customer discount); turned parts → own price, no discount | Fixed now so orders (step 5) and the agent's price check use the same rule |
| 2026-12-03 | Generator asserts no accidental look-alike company names | Otherwise the ground truth would miss confusable pairs |
| 2026-12-03 | Dev VM: Hetzner Cloud (Germany), Ubuntu 24.04, 16 GB, configured by cloud-init from the repo | EU location; Ubuntu 24.04 ships Python 3.12; VM is disposable and rebuilt in minutes |
| 2026-12-03 | Revised: start on the AWS free plan (EC2 m7i-flex.large, 8 GB, Frankfurt) paid by remaining credits; move to Hetzner CX43 (≈ €19.60/mo incl. VAT, no contract) when the free plan ends or Phase 1 needs 16 GB; never upgrade the AWS account | Price research Dec 2026: CX43 best no-contract value; Contabo cheaper but 24-month lock-in and slower CPUs; Netcup 12-month contracts; free credits cover step 3 at no cost |
| 2026-12-03 | Compose ports bound to 127.0.0.1, plus a provider cloud firewall allowing only SSH | Docker bypasses ufw for published ports; two independent layers keep services private |
| 2026-12-03 | Separate GitHub SSH key on the VM, no agent forwarding | A compromised VM exposes one revocable key only |
| 2026-12-03 | AWS CLI work runs as IAM user `onprem-dev` (AmazonEC2FullAccess, SignInLocalDevelopmentAccess, inline read of Canonical Ubuntu SSM parameters) via `aws login` short-lived credentials, profile `onprem-dev`, region eu-central-1; root only for billing and account settings | Least privilege: no IAM rights, so the user cannot escalate; no long-lived access keys on disk |
| 2026-12-03 | ERP: Odoo 19.0 (dated tag 19.0-20261123), not 20.0; Postgres 17.12; no demo data; web database manager disabled; port bound to 127.0.0.1 | 19 has a year of fixes and the JSON-2 API; 20.0 is weeks old; pinned dated tags reproduce exactly |
| 2026-12-03 | Odoo import mapping: prices per piece (4 decimals) with packs as relative UoMs; tiers in one base pricelist; one pricelist per customer discount level based on it (turned parts excluded); wholesaler pricelists with fixed net prices falling back to tiers; customer part numbers in custom model `x_customer_part`; `x_replaced_by` + `sale_ok=False` for discontinued; `x_credit_hold` + sales warning | Odoo 19 Community has no UoM categories, packagings or customer product codes; pricing stays in standard pricelists so quotations compute it natively (P1) |
| 2026-12-03 | Import via JSON-2 API with a 90-day API key for admin, created by `docker/erp/create_api_key.sh` straight into `.env`; German SKR03 chart, EUR | Key never printed; stdlib-only script reruns safely; German taxes make drafts realistic |
| 2026-12-03 | Turned parts keep the 10/50-unit tier discounts (catalogue lists tier prices for them), but get no customer discount | Catalogue tier columns are the source; truth text says "list price", noted as an open detail |
| 2026-12-03 | Document prose written by Claude (a different model family from the open models under test) as Markdown sources committed to git; `render.py` turns them into PDF/Word/Excel without any LLM call | Rebuilds are identical; text is reviewable in diffs |
| 2026-12-03 | Facts in `company.toml` and per-folder `facts.toml`, used through placeholders by both documents and questions; render.py stops if a question's evidence is missing from its source, or if a no-answer question's terms appear in any document | Ground truth cannot drift from the documents (P1) |
| 2026-12-03 | PDFs use the built-in Helvetica (WinAnsi), no font download; fixed metadata dates and zip entry times | Deterministic files; the renderer rejects characters the base fonts cannot print |
| 2026-12-03 | Company town is "Lindenau" (spec), also in Odoo; phone prefix 01234 | One consistent fictional address; the prefix cannot reach a real business |
| 2026-12-03 | Data sheets and the price list are generated from `articles.csv` (`datasheets.py` writes Markdown sources, render.py renders them); prose policies state only rules that match the ERP and the order-agent rules | A data sheet can never contradict Odoo; no document rule the agent would have to follow but the ERP does not know |
| 2026-12-03 | PDF table columns sized so no word is split (each column at least its longest word) | Equal widths broke article numbers across lines, which corrupts text extraction for retrieval |
| 2026-12-03 | Fake scans are image-only PDFs drawn with Pillow (Vera font from ReportLab), rotated 0.7–1.5°, with seeded specks, streaks and blur; no text layer | Tests OCR in ingestion; seeded per document, so reproducible |
| 2026-12-03 | Questions may cite documents in several folders; allowed groups are the intersection of the folders' readers (e.g. production + sales = Management only) | Permission-aware retrieval must not answer from a folder the user cannot read |
| 2026-12-03 | "Everyone" acts as a wildcard in that intersection (Everyone ∩ HR = HR) | First version computed Everyone ∩ HR = nothing, which wrongly made mixed general/HR questions Management-only |
| 2026-12-03 | Permission tests list (user, question) pairs only; expected outcome (answer / partial / refuse) and forbidden sources are computed from folder permissions | Expectations cannot drift from the permission config; superseded versions count as forbidden too |
| 2026-12-03 | Three outcomes, not two: "partial" when only some sources are readable | A cross-folder question may be half answerable; the system must answer only from readable sources and never cite the rest |
| 2026-12-03 | Orders in two stages: `orders.py` (specs + ground truth, code only) and `inbox.py` (rendering from the ground truth's "as written" fields) | Ground truth cannot drift from the data, and the renderer cannot leak the expected answer into an email |
| 2026-12-03 | Inbox window 23 Nov – 4 Dec 2026; earliest delivery = receipt (12:00 cutoff) + lead time in working days, without BW holidays and the 24 Dec – 1 Jan shutdown | Same rules as the delivery-terms document, so the agent's date check can be plain code |
| 2026-12-03 | Customer-part-number orders expect no flag (resolved through the cross-reference table); every other problem order expects at least one flag | A correct lookup is normal work, not a problem; the "every problem order flagged" target covers 40 orders |
| 2026-12-03 | Reason codes: MATCHED_BY_DESCRIPTION, AMBIGUOUS_ARTICLE, UNIT_CONVERTED, UNIT_UNCLEAR, PRICE_MISMATCH, DISCONTINUED, DATE_NOT_FEASIBLE, UNKNOWN_SENDER, DUPLICATE, CREDIT_HOLD, SUSPICIOUS_CONTENT; actions draft / draft_flagged / no_order | Fixed vocabulary makes flag precision and recall measurable |
| 2026-12-03 | Fax customers' orders arrive through a fax-to-mail gateway (sender = gateway); other workshops send phone photos | The agent must identify the customer from the content, not the address |
| 2026-12-03 | Email wording from phrase banks written by Claude, chosen by seed; the model under test will be an open model (Qwen or gpt-oss) | Keeps the "different generator model" rule for honest evaluation (section 7) |
| 2026-12-04 | The validator re-implements price, date and permission rules instead of importing them from the generators; exit code 1 on any failure | A shared bug in imported code would confirm itself; an exit code lets it run in CI later |
| open | Model, vector DB and orchestration choices | Decide in Phase 1, based on evaluation results |
| 2026-12-04 | Parse with Docling + Tesseract (deu) in a CPU-only container without network; models baked in at build time | Keeps tables and headings as Markdown; P6; runs on the 8 GB dev VM |
| 2026-12-04 | Measure parsing against ground truth (evidence recall, word recall, CER) before chunking | Parse errors make answers unfindable; catch them before they look like retrieval errors |
| 2026-12-04 | `platform/` config per company (`config/<company>.toml`); package not named `platform` | Company-agnostic; avoids clashing with Python's `platform` module |
| 2026-12-04 | Fix inputs before parsing (Excel display formats, deskew image-only scans) instead of patching parser output | Measured: fixes 5 of 6 parse misses and the scan's reading order; both are generic, not tuned to Kessler |
| 2026-12-04 | Chunk with Docling's HybridChunker, counted in bge-m3 tokens, max 512, tables as Markdown with repeated header | Structure-aware; every chunk stays within the embedder's view; table rows keep their column names |
| 2026-12-04 | Test Excel files now carry number formats (`0.00`) | A real price list shows 9,80, not 9,8; the old files tested a case real sheets rarely have |
| 2026-12-04 | Embeddings: bge-m3 served by TEI (CPU, ONNX); vector DB: Qdrant with dense + sparse vectors | Multilingual, MIT, 8k context; TEI is a small dedicated server; Qdrant does hybrid search and payload filters in one place |
| 2026-12-04 | BM25 written in-house (stdlib tokenizer, TF on the client, IDF in Qdrant) instead of a library | Keeps article numbers and German prices as tokens; no extra model download; easy to tune in 1d |
| 2026-12-04 | Permission filter applied inside Qdrant on every candidate list, before ranking | Chunks a user may not read never leave the database (P8) |
| 2026-12-04 | Model files fetched once by a separate container with checksums; model and DB containers on an internal network | P6: runtime containers have no internet; at a client the models volume ships with the package |
| 2026-12-04 | Hybrid search (dense + BM25, RRF) as the default mode | Dense alone misses article numbers and half of the multi-source questions' second source; BM25 alone misses paraphrases; hybrid is best or equal on every metric except MRR (0.91 vs 0.93) |
| 2026-12-04 | No reranker for now | Evidence@5 is already 98%; the remaining misses are near-identical data-sheet tables; revisit after answer generation is measured |
| 2026-12-04 | "No answer" must be decided by the generator, not by a score threshold | Top dense scores of unanswerable questions (0.50–0.55) overlap with answerable ones (min 0.45) |
| 2026-12-04 | Superseded documents stay in the index; the generator gets status and superseded_by | Needed for "what was the old rule?"; search put the outdated document first in 2/14 version questions |
| 2026-12-04 | First model under test: Qwen3-30B-A3B-Instruct-2507 (Apache-2.0) via OpenRouter | Fits one 24–48 GB GPU, the size a client server would have; different from the model that wrote the test data |
| 2026-12-04 | Answers checked by rules in code plus a written manual review of every failure, no LLM judge | Deterministic and explainable; a strict fact check alone counted correct but shorter answers as failures |
| 2026-12-04 | Dev-only Compose override gives just the answer job internet access | Production compose stays offline (P6); with vLLM on-premise the override is dropped |
| 2026-12-04 | Attach spreadsheet note cells to every data-table chunk (separate `notes` field, shown to the model) | Units and validity often sit on another sheet; fixed the per-100 price error |
| 2026-12-04 | No reranker for now | The remaining table errors happen with the right chunk in context (the model reads the neighbouring row) or with near-identical chunks; a reranker does not address either |
| 2026-12-04 | Compare configurations only over repeated runs | One run per configuration differs by about ±2–3 answers through model and provider nondeterminism alone |
| 2026-12-04 | Prices and weights for agents come from the ERP and code, not from document retrieval (Phase 3) | Long tables invite neighbouring-row errors; P1 already puts price rules in code |
| 2026-12-04 | One chunk per row for lookup tables (≥15 rows), header repeated | A 20-row slice gives the model neighbouring rows to misread; with one row per chunk the table errors disappeared in 3/3 runs |
| 2026-12-04 | At most 2 rows of one lookup table in the search results | Near-identical rows can otherwise fill the whole top k; no measurable effect on answers in 3 runs, kept as a safeguard |
| 2026-12-04 | Current-before-superseded ordering as a rule in search, not left to ranking | P1; version order had flipped with unrelated corpus changes. A fetched successor is added on top of the k results, so it never pushes another source out |
| 2026-12-08 | Postpone the self-hosted GPU run to the end of Phase 1; fix the pipeline first | Most failures are retrieval, prompt or rules-in-code problems that a GPU does not fix; the GPU run is the final on-premise validation and costs money per hour |
| 2026-12-08 | Review permission answer/partial tests by hand; refuse tests stay automatic | The strict key-fact check printed 6/10 for correct answers; a leak must never be overridable by a reviewer |
| 2026-12-08 | Pin the hosted provider during development (Nebius, no fallbacks) | Same quantisation and hardware across days; it does not remove run-to-run noise, so repeated runs stay |
| 2026-12-08 | Keep the original answer prompt; variants kept as experiment files | A "complete answers" prompt added 1–2 correct answers but 2–3× the wrong ones (unstated reasons, misread numbers); a middle variant removed the errors and the gain. Wrong answers matter most when people act on them |
| 2026-12-08 | Prompt comparisons review passing answers too, not only failures | Longer answers passed the key-fact check while containing invented claims |
| 2026-12-08 | Keep the no-answer sentence the model appends after an answer | On unanswerable questions it is the model's own "cannot tell" (18 times for qual-q19); code cannot tell it from noise, and removing it would hide a guess |
| 2026-12-08 | Flag answers whose numbers are not in the sources; do not flag uncited sentences | Every unsupported number was wrong or calculated by the model; uncited sentences were almost always harmless restatements |
| 2026-12-08 | Apply the row cap inside each candidate list, before fusion; fuse in code | Capping after fusion could not stop near-identical rows from filling a method's whole candidate list; no re-indexing needed, same RRF formula as Qdrant |
