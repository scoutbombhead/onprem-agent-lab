# onprem-agent-lab

**Private AI assistants and agents for German mid-sized companies, running entirely on the company's own servers.**

![Status](https://img.shields.io/badge/status-in%20development-orange)
![License](https://img.shields.io/badge/license-Apache--2.0-blue)
![Data](https://img.shields.io/badge/data-100%25%20synthetic-green)

This project builds and evaluates a complete on-premise AI system: a document assistant that answers
questions from internal files, and an agent that turns incoming customer orders into ERP drafts for a
person to approve. No data leaves the company network, and the model has no internet access.

It is tested against **simulated companies**: fictional German *Mittelstand* firms with realistic
documents, customers, an ERP system and a messy order inbox, all generated synthetically, so every
result can be measured and the whole project can be public.

> 🇩🇪 **Kurzfassung:** Ein KI-Assistent und ein KI-Agent für den Mittelstand, die vollständig auf
> eigenen Servern laufen: datenschutzkonform, mit Freigabe durch Mitarbeitende, betriebsratstauglich
> protokolliert und an bestehende Systeme wie das ERP angebunden.

> **Current status (Dec 2026):** design and specification are complete; implementation is starting.
> **Built so far:** market research, architecture and design principles, and a full specification
> of the first simulated company, including its evaluation targets.
> **Next:** synthetic data generators for that company, then document ingestion and retrieval.
> The features below describe the target system; measured results will appear in
> [Results](#how-results-are-measured) as each part is built.

---

## Contents

- [What this project demonstrates](#what-this-project-demonstrates)
- [Why this project](#why-this-project)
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

- **Production-minded RAG:** German-language document retrieval with citations, a reranker and
  evaluation against ground truth from day one, not just a demo.
- **Safe agent design:** an agent that drafts but never acts alone, with least-privilege ERP access,
  deterministic business rules and prompt-injection tests in every evaluation.
- **Security and permissions:** retrieval that respects document access rights, single sign-on and a
  zero-leak target in permission tests.
- **Compliance-aware engineering:** design choices driven by GDPR, the EU AI Act and German works
  council co-determination (§87 BetrVG).
- **Honest evaluation:** reproducible synthetic data, a separate generator model, hand-written test
  cases, and recorded models, settings, time per item and correction rate.
- **Deployable systems:** a self-contained Docker Compose stack (open-weight model, vector DB, ERP,
  identity) with no internet access for the AI components.

## Why this project

AI use in German companies has crossed the halfway mark, but most of it is shallow:

- **57%** of German companies with 20+ employees now use AI, yet only **3%** say they get much out of
  its potential ([Bitkom, Sept 2026](https://www.bitkom.org/Presse/Presseinformation/Erstmals-nutzt-die-Mehrheit-der-Unternehmen-KI)).
- Only **11%** use AI agents ([Bitkom](https://www.bitkom.org/Presse/Presseinformation/Erstmals-nutzt-die-Mehrheit-der-Unternehmen-KI)),
  and only about one in nine companies is "advanced" with agents ([Cloudflight, 2026](https://www.cloudflight.io/en/blog/study-on-ai-agents-in-german-enterprises-implementation-lags-behind-hype/)).
- Among companies already using AI, **data protection** is the most-cited obstacle (66%); among those
  not using it, **missing implementation know-how** is (85%) ([Bitkom](https://www.bitkom.org/Presse/Presseinformation/Erstmals-nutzt-die-Mehrheit-der-Unternehmen-KI)).

Running an open model on your own servers solves only one of these problems: data leaving the
company. Works councils, the EU AI Act, legacy ERP systems, unpredictable costs and trust in the
results all remain. This project is about **the whole package around the model**, built so that a
mid-sized company can actually adopt it.

## What it will do

The target system has two parts. Each will be evaluated against the targets in
[How results are measured](#how-results-are-measured) before it is marked as done.

### 1. Document assistant (RAG)
Employees ask questions in German and get answers drawn from internal documents (handbooks, data
sheets, quality procedures, terms of sale), **with citations**.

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

An on-premise model alone is not enough. Each principle below answers a specific reason companies
hesitate to adopt AI.

| Principle | What it means | Concern it answers |
| --- | --- | --- |
| **Rules in code, language in the model** | The model reads and matches; prices, credit checks and stock are deterministic code. Low confidence → flagged, never guessed. | Reliability, trust |
| **Human approval on every action** | The agent proposes; a person decides. | Trust, employee acceptance, works council |
| **Least privilege** | The agent can read and create drafts, nothing else. | Damage from errors or manipulation |
| **Permission-aware retrieval** | Answers only from documents the user may open; tested for zero leaks. | Oversharing of internal data |
| **Incoming content is untrusted** | Instructions hidden in emails or attachments are ignored and flagged; tested with injection cases. | Prompt injection |
| **Network isolation** | Model and agent containers have no internet access. | Data protection, model-origin concerns |
| **Logging built for works councils** | Pseudonymised, configurable retention, no per-person performance views. | §87 BetrVG co-determination, GDPR |
| **Deletable by design** | Deleting a document removes it from the index; no fine-tuning on personal data. | GDPR |
| **Swappable model** | One OpenAI-compatible interface; switching models is a config change plus an evaluation run. | Fast-moving model market, procurement rules |
| **Measured business case** | Every run records time per order and correction rate. | Unpredictable costs |
| **Boring operations** | One-command install, monitoring, clear updates; no ML expert needed on site. | Missing know-how and staff |

## The test company: Kessler Verbindungstechnik GmbH

A fictional industrial-fastener maker in Baden-Württemberg with 140 employees, built as a complete
test environment ([full spec](simulations/kessler/spec.md)):

| | |
| --- | --- |
| **Catalogue** | ~300 articles (screws, nuts, washers…) named by DIN/ISO standards, with units, price tiers, discontinued and out-of-stock items |
| **Customers** | 50 B2B customers in four segments, each with its own ordering habits, prices and part numbers |
| **Documents** | ~60 German internal documents across six departments with different access rights |
| **Users** | 10 test users from managing director to intern, covering every permission case |
| **Order inbox** | 100 orders: 52 clean, 48 with deliberate problems, including **8 prompt-injection attempts** |
| **ERP** | Odoo, loaded with the catalogue, customers and prices |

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
| Business case | Time per order, approver correction rate, per model | Reported |

**Keeping it honest:** synthetic data is generated by a different model from the one being tested,
15 orders are written by hand in deliberately messy style, and results for generated and hand-written
orders are reported separately.

<!-- RESULTS: replace this block with measured results as phases complete. -->
**Results:** none yet. They will be published here as each phase is completed.

## Tech stack

| Area | Tools |
| --- | --- |
| Model serving | vLLM (production), Ollama (local tests); open-weight models such as Qwen or gpt-oss |
| Retrieval | Qdrant, Docling (document parsing), multilingual embeddings + reranker |
| Agent and tools | LangGraph or Haystack, MCP servers |
| ERP | Odoo Community |
| Identity | Keycloak (SSO) |
| Observability | Langfuse (self-hosted) |
| Data generation | Python, Faker (de_DE), fixed seed for reproducibility |
| Deployment | Docker Compose, later Helm |

Choices marked "or" are decided by evaluation results in Phase 1 and recorded in the
[decision log](docs/project-context.md).

## Status and roadmap

| Phase | Content | Status |
| --- | --- | --- |
| 0 | Market research, positioning, simulated-company spec | ✅ Done |
| 1 | Simulated data for Kessler; document ingestion, retrieval and evaluation | 🔄 Starting: data generators next |
| 2 | Company-ready: permissions, SSO, citations, audit logging | ⏳ Planned |
| 3 | Order agent with human approval and ERP integration | ⏳ Planned |
| 4 | Packaging: one-command install, hardware sizing guide, compliance documentation | ⏳ Planned |
| 5 | Case study and first pilot | ⏳ Planned |

## Repository structure

```
onprem-agent-lab/
├── simulations/          synthetic test companies
│   └── kessler/          spec, data generators, data, evaluation sets
├── platform/             the RAG + agent system (company-agnostic)
├── docker/               shared services: ERP, Keycloak, model server, vector DB
└── docs/                 project context, decision log, dev log, licences
```

## Limitations and honest notes

- **Synthetic data is not real data.** It is designed to be messy, but real customer input will
  surprise. The hand-written orders and separate reporting exist to show this gap honestly.
- **Open models trail the best closed models**, especially at complex multi-step tool use. The
  design compensates by giving the model narrow tasks and leaving decisions to code and people.
- **Compliance documentation is technical, not legal advice.** It supports a company's
  data-protection officer, lawyers and works council; it does not replace them.
- **Development uses cloud resources** with synthetic data only; the target deployment is
  fully on-premise and offline.

## About

Built by **Saud** ([GitHub](https://github.com/scoutbombhead)), a freelance software engineer based
in Germany, focused on deploying private AI assistants and agents for mid-sized companies.
<!-- TODO: add LinkedIn and a public contact method. -->

Interested in a pilot for your company, or in discussing the approach? Get in touch via GitHub.

## License

Code: [Apache-2.0](LICENSE). Third-party components and models keep their own licences; see
[docs/licenses.md](docs/licenses.md).
