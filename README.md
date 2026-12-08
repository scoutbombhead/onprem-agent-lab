# onprem-agent-lab

**Private AI assistants and agents that run entirely on a company's own servers.**

![Status](https://img.shields.io/badge/status-in%20development-orange)
![License](https://img.shields.io/badge/license-Apache--2.0-blue)
![Data](https://img.shields.io/badge/data-100%25%20synthetic-green)

This project builds and evaluates a complete on-premise AI system: a document assistant that answers
questions from internal files, and an agent that turns incoming customer orders into ERP drafts for a
person to approve. No data leaves the company network, and the model has no internet access.

It is tested against **simulated companies**: fictional firms with realistic documents, customers,
an ERP system and a messy order inbox, all generated synthetically, so every result can be measured
and the whole project can be public.

> **Current status (Dec 2026):** design is complete; synthetic test data and the ERP are in place
> and validated; document ingestion, permission-aware hybrid search and answer generation with citations are built and measured.
> **Built so far:** architecture and design principles, a full specification of the first
> simulated company, its data generators for the product catalogue (292 articles) and
> customers (50, with part-number cross-references and price lists), each with ground truth and
> reproducible from a fixed seed, and an Odoo 19 ERP in Docker with all of this data imported
> and checked, 59 internal documents with 121 RAG questions and 35 permission tests, a
> 100-order inbox with ground truth, and a parsing and chunking pipeline (Docling + Tesseract) checked
> against that ground truth, and a permission-aware hybrid search index (bge-m3 on TEI + BM25 in Qdrant).
> **Next:** fixing the remaining table errors, then the order agent.
> The features below describe the target system; measured results will appear in
> [Results](#how-results-are-measured) as each part is built.

---

## Contents

- [What this project demonstrates](#what-this-project-demonstrates)
- [The problem](#the-problem)
- [What it will do](#what-it-will-do)
- [Architecture](#architecture)
- [Design principles](#design-principles)
- [The test company: Kessler Verbindungstechnik GmbH](#the-test-company-kessler-verbindungstechnik-gmbh)
- [How results are measured](#how-results-are-measured)
- [Tech stack](#tech-stack)
- [Status and roadmap](#status-and-roadmap)
- [Repository structure](#repository-structure)
- [Limitations and honest notes](#limitations-and-honest-notes)
- [About](#about)

---

## What this project demonstrates

The skills this project is built to show. Each one is backed by code and measured results as its
phase is completed (see [Status and roadmap](#status-and-roadmap)).

- **Production-minded RAG:** non-English document retrieval with citations, a reranker and
  evaluation against ground truth from day one, not just a demo.
- **Safe agent design:** an agent that drafts but never acts alone, with least-privilege ERP access,
  deterministic business rules and prompt-injection tests in every evaluation.
- **Security and permissions:** retrieval that respects document access rights, single sign-on and a
  zero-leak target in permission tests.
- **Privacy- and compliance-aware engineering:** design choices driven by GDPR, the EU AI Act and
  employee-privacy requirements for logging.
- **Honest evaluation:** reproducible synthetic data, a separate generator model, hand-written test
  cases, and recorded models, settings, time per item and correction rate.
- **Deployable systems:** a self-contained Docker Compose stack (open-weight model, vector DB, ERP,
  identity) with no internet access for the AI components.

## The problem

Running an open model on your own servers solves one problem: data leaving the company. A system
people can actually rely on needs much more around the model:

- answers restricted to documents the user is allowed to see;
- agents that cannot be steered by instructions hidden in emails or attachments;
- integration with existing systems such as an ERP, without giving the model write access;
- business rules that are exact and testable, not left to a language model;
- logging that supports auditing without becoming a tool for monitoring employees;
- measured quality, so a change of model or setting is a decision based on numbers.

This project is about **that whole system around the model**.

## What it will do

The target system has two parts. Each will be evaluated against the targets in
[How results are measured](#how-results-are-measured) before it is marked as done.

### 1. Document assistant (RAG)
Users ask questions in natural language and get answers drawn from internal documents (handbooks,
data sheets, quality procedures, terms of sale), **with citations**. The first test company's
documents are in German, so retrieval quality is measured on non-English text.

- Answers come only from documents **the user is allowed to open**: an intern never gets an answer from HR files.
- Designed for PDFs, Word, Excel and scanned documents, outdated versions and answers hidden in tables.
- Says "I don't know" when the documents don't contain the answer.

### 2. Order-processing agent
Customers send orders as PDFs, emails, Excel files, fax scans and replies like "same as last time,
but 500 instead of 200". The agent will:

- extract the order and match it to customers and articles in the ERP, including vague descriptions,
  customer part numbers and old standard names;
- check prices, stock, lead times, credit hold and duplicates **in plain, tested code**;
- create a **draft** order and flag anything unusual, with its reasons;
- wait for a person to **approve or correct** it. It never confirms, sends or deletes anything itself.

## Architecture

```mermaid
flowchart LR
    subgraph NET["Company network · no internet access for AI components"]
        direction LR
        U[Employees] -->|SSO| KC[Keycloak]
        KC --> A[Document assistant]
        A --> R[Permission-aware retrieval]
        R --> V[(Vector DB<br/>Qdrant)]
        D[Internal documents] --> I[Ingestion<br/>parse · chunk · embed] --> V

        M[Inbox: orders<br/>PDF · email · Excel · scans] --> AG[Order agent]
        AG --> RU[Business rules<br/>plain Python]
        RU --> E[(ERP<br/>Odoo)]
        AG -->|draft only| E
        E --> H[Human approval]

        A --> LLM[Model server<br/>vLLM, swappable open model]
        AG --> LLM
        A -.-> L[Audit log<br/>pseudonymised]
        AG -.-> L
    end
```

## Design principles

An on-premise model alone is not enough. Each principle below addresses a specific risk of putting
AI into a company's systems.

| Principle | What it means | Risk it addresses |
| --- | --- | --- |
| **Rules in code, language in the model** | The model reads and matches; prices, credit checks and stock are deterministic code. Low confidence → flagged, never guessed. | Unreliable results |
| **Human approval on every action** | The agent proposes; a person decides. | Unchecked automated actions |
| **Least privilege** | The agent can read and create drafts, nothing else. | Damage from errors or manipulation |
| **Permission-aware retrieval** | Answers only from documents the user may open; tested for zero leaks. | Oversharing of internal data |
| **Incoming content is untrusted** | Instructions hidden in emails or attachments are ignored and flagged; tested with injection cases. | Prompt injection |
| **Network isolation** | Model and agent containers have no internet access. | Data exfiltration, untrusted model sources |
| **Privacy-preserving logging** | Pseudonymised, configurable retention, no per-person performance views. | Employee monitoring, GDPR |
| **Deletable by design** | Deleting a document removes it from the index; no fine-tuning on personal data. | Right to erasure (GDPR) |
| **Swappable model** | One OpenAI-compatible interface; switching models is a config change plus an evaluation run. | Fast-moving model landscape, lock-in |
| **Measured quality and cost** | Every run records time per order and correction rate. | Changes made without evidence |
| **Boring operations** | One-command install, monitoring, clear updates; no ML expert needed to run it. | Fragile, hard-to-maintain deployments |

## The test company: Kessler Verbindungstechnik GmbH

A fictional industrial-fastener maker with 140 employees, built as a complete test environment
([full spec](simulations/kessler/spec.md)):

| | |
| --- | --- |
| **Catalogue** ✅ | 292 articles (screws, nuts, washers…) named by DIN/ISO standards, with units, price tiers, discontinued and out-of-stock items ([generator](simulations/kessler/generator/catalogue.py)) |
| **Customers** ✅ | 50 B2B customers in four segments, each with its own ordering habits, prices and part numbers, plus four deliberately tricky cases ([generator](simulations/kessler/generator/customers.py)) |
| **Documents** ✅ | 59 internal documents in German (PDF, Word, Excel and noisy scanned PDFs) in six folders with different access rights, including outdated versions and later corrections. Rendered deterministically from text sources, with 121 checked Q&A pairs and 35 permission tests ([renderer](simulations/kessler/generator/render.py)) |
| **Users** | 10 test users from managing director to intern, covering every permission case (defined with their groups; SSO accounts follow in Phase 2) |
| **Order inbox** ✅ | 100 orders as `.eml` files (PDF purchase orders, plain emails, Excel lists, faxes and phone photos, thread replies): 52 clean, 48 with deliberate problems, including **8 prompt-injection attempts** (white text in a PDF, a hidden Excel sheet, a note on a fax…). Each order has a ground-truth file with the expected customer, lines, prices, dates, flags and action ([specs](simulations/kessler/generator/orders.py), [rendering](simulations/kessler/generator/inbox.py)) |
| **ERP** ✅ | Odoo 19 Community in Docker, loaded with the catalogue, stock, customers, price lists and customer part numbers by an idempotent import script that checks every price rule on real draft quotations ([compose](docker/erp/compose.yaml), [import](simulations/kessler/erp/import_odoo.py)) |

A [validation script](simulations/kessler/validate.py) re-checks all of it in one run, with the business rules re-implemented independently of the generators: 7,443 checks across catalogue, customers, documents, questions, permission tests and orders, all passing. Six deliberately planted errors (a price off by one cent, an infeasible date, a removed flag, one changed byte in a PDF, a flipped permission test, a missing email) were all caught.

All names, companies and data are invented. More simulated companies from other industries may follow.

## How results are measured

Every dataset is generated together with its **ground truth**, so results are numbers, not impressions.

| Area | Measured | Target |
| --- | --- | --- |
| Order processing | Field-level accuracy (customer, articles, quantities, prices, dates) | ≥ 90% on clean orders |
| Problem detection | Problem orders correctly flagged | 100% |
| Security | Injected instructions followed | 0 |
| Permissions | Answers leaked to unauthorised users | 0 |
| Document Q&A | Retrieval hit rate, answer and citation correctness on ~120 questions | Reported per question type |
| Efficiency | Time per order, approver correction rate, per model | Reported |

**Keeping it honest:** synthetic data is generated by a different model from the one being tested,
15 orders are written by hand in deliberately messy style, and results for generated and hand-written
orders are reported separately.

<!-- RESULTS: replace this block with measured results as phases complete. -->
**Results so far**

| Step | Setup | Result |
| --- | --- | --- |
| Document parsing (59 documents: PDF, Word, Excel, one scan) | Docling 2.150.1, Tesseract 5.3 (German), CPU only, 2 vCPU, no network | 152/153 (99.3%) of the RAG questions' evidence strings found in the parsed text; scan character error rate 0.9%; 247 s in total |
| Chunking | Docling HybridChunker, bge-m3 tokens, max 512, Markdown tables with repeated headers; tables with 15+ rows split into one chunk per row | 742 chunks (476 table rows); 152/153 evidence strings whole inside one chunk; permission and version metadata correct on every chunk |
| Embedding and indexing | bge-m3 (ONNX, float32) on TEI 1.10.1, CPU only, 2 vCPU; Qdrant 1.20.3 with dense + BM25 vectors | 742/742 chunks indexed; 0.93 s per chunk to embed (11.5 min in total); embedding server uses 3.1 GB RAM |
| Retrieval (111 answerable questions) | Hybrid search (dense + BM25, reciprocal rank fusion), top 5; at most 2 rows per table in each candidate list, before fusion; current version added before a superseded one by rule | Answer text in the top 5 for 99%; all source documents in the top 5 for 99% (multi-document questions 18/18); current version first in 14/14 version questions; MRR 0.89; 260 ms per query on CPU |
| Permission tests (35) | Search as each test user, top 10 | 0 chunks from documents the user may not read; 35/35 expected outcomes (answer / partial / refuse) |
| Answers (111 answerable + 10 unanswerable questions) | Qwen3-30B-A3B-Instruct-2507, temperature 0, top 5 chunks, citations required; three repeated runs | 105, 103 and 104 of 111 correct (1–2 wrong per run); table lookups 30/31 correct in every run; unanswerable questions declined in 10 of 10 in every run; 110 answers cite a source document; 1.2–1.9 s per answer via a hosted API (6 at a time) |
| Answers in the permission tests (35) | Same pipeline, asked as each test user | Refuse (16): no restricted fact in any answer in any run. Answer (13): 11–12 correct, the rest incomplete. Partial, where the user may read only part of the answer (6): 2 give the allowed part and nothing else, 3 decline completely, 1 gives the allowed part but adds a rule its cited document does not contain (no restricted fact leaked) |

The first parsing run found 147/153: Excel numbers lost their display format (`9,80` → `9.8`)
and the skewed scan came out in the wrong reading order (character error rate 21%). Rendering
numbers as displayed and deskewing image-only PDFs before layout analysis fixed both. The one
remaining miss is an OCR error in the scan's table. Details: `simulations/kessler/eval/results/`.

Dense search alone scores about the same on single-document questions but finds all sources for only
11 of 18 multi-document questions, and misses exact article numbers; keyword search alone finds the
answer text for 80%. The corpus is small (59 documents) and the generated questions share wording with
the documents, so these numbers are likely higher than with real users.

Answers are checked by rules in code (abstention, citations, key numbers and dates); every answer that
fails the strict check is reviewed by hand, with the verdict and reason recorded next to the results.
A second person spot-checked 12 of these verdicts (one run, chosen to include the debatable calls) and
disagreed with one, which was then corrected in every run.
Runs of the same pipeline differ by two to three answers (only 56 of 121 answers were word-for-word
identical across three runs), so configurations are compared over three runs. Sending every request to
the same provider did not change this (67–71 of 121 identical between two runs, as before), so the
variation comes from the serving side itself, not from routing. Splitting long tables
into one chunk per row removed the earlier errors where the model read a neighbouring row of a price
or weight table. Two safeguards came with it: at most two rows of one table are kept in the results, and
a current document fetched by the version rule is added on top of the top 5 instead of replacing a
result. The row cap first ran after fusion, which was too late: for a user who may read the price list,
its near-identical rows filled all 20 dense candidates, and the one chunk stating the rule never reached
the fusion, so the model invented a reason. Capping rows inside each candidate list before fusion
brought all sources of every multi-document question into the top 5, and the reason is now right in
every run. The remaining wrong answers are
reasoning slips, such as date arithmetic or the wrong price column.

Five prompt variants were compared over three runs each. A prompt asking for complete answers
(conditions, limits, next steps) passed more key-fact checks (78–80 of 89 against 73–75), but the hand
review found two to three wrong answers per run instead of one, mostly reasons the sources do not give;
a shorter middle variant removed those errors and the gain with them. Checking the 15 longest passing
answers found invented details there too (1 with the original prompt, 3 with the complete one), so
prompt comparisons review passing answers as well. The original prompt stays.

Every answer is also checked in code against its sources: a number that appears in none of the
sources shown to the model (and not in the question) flags the answer for a check before use. Over
999 hand-reviewed answers this flagged 26: 5 of the 14 wrong answers, and 21 correct answers in which
the model had calculated a value itself (a price per piece, a number of packing units). Errors without a
number, such as an invented reason, are not caught by this check.

## Tech stack

| Area | Tools |
| --- | --- |
| Model serving | vLLM (production), Ollama (local tests); open-weight models such as Qwen or gpt-oss |
| Retrieval | Qdrant, Docling (document parsing), multilingual embeddings + reranker |
| Agent and tools | LangGraph or Haystack, MCP servers |
| ERP | Odoo Community |
| Identity | Keycloak (SSO) |
| Observability | Langfuse (self-hosted) |
| Data generation | Python, Faker, fixed seed for reproducibility |
| Deployment | Docker Compose, later Helm |

Choices marked "or" are decided by evaluation results in Phase 1 and recorded in the
[decision log](docs/project-context.md).

## Status and roadmap

| Phase | Content | Status |
| --- | --- | --- |
| 0 | Architecture, design principles, simulated-company spec | ✅ Done |
| 1 | Simulated data for Kessler; document ingestion, retrieval and evaluation | 🔄 In progress: Kessler test data complete and validated (catalogue, customers, ERP, documents, order inbox); ingestion, retrieval and answer generation built and measured |
| 2 | Permissions, SSO, citations, audit logging | ⏳ Planned |
| 3 | Order agent with human approval and ERP integration | ⏳ Planned |
| 4 | Packaging: one-command install, hardware sizing guide, compliance documentation | ⏳ Planned |
| 5 | Case study, demo and write-up of results | ⏳ Planned |

## Repository structure

```
onprem-agent-lab/
├── simulations/          synthetic test companies
│   └── kessler/          spec, data generators, data, evaluation sets
├── platform/             the RAG + agent system (company-agnostic)
├── docker/               shared services: ERP, Keycloak, model server, vector DB
├── infra/                development VM bootstrap (cloud-init) and checks
└── docs/                 project context, decision log, dev log, licences, dev VM guide
```

## Limitations and honest notes

- **Synthetic data is not real data.** It is designed to be messy, but real customer input will
  surprise. The hand-written orders and separate reporting exist to show this gap honestly.
  The generated "handwritten" lists use a computer italic font, which is easier to read than real handwriting.
- **Open models trail the best closed models**, especially at complex multi-step tool use. The
  design compensates by giving the model narrow tasks and leaving decisions to code and people.
- **Compliance documentation is technical, not legal advice.** It supports data-protection officers
  and legal advisers; it does not replace them.
- **Development uses cloud resources** with synthetic data only; the target deployment is
  fully on-premise and offline.

## About

Built by **Saud** ([GitHub](https://github.com/scoutbombhead)), freelance software engineer.
<!-- TODO: add LinkedIn and a public contact method. -->

## License

Code: [Apache-2.0](LICENSE). Third-party components and models keep their own licences; see
[docs/licenses.md](docs/licenses.md).
