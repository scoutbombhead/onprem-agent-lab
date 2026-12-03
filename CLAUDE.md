# onprem-agent-lab

A lab for building an on-premise RAG + agent system for German Mittelstand
companies, tested against simulated companies. It is both a portfolio project
and the basis of a freelance offer: "on-premise RAG + agents, delivered as a package".

## Read first

- `docs/project-context.md`: background, market reasoning, roadmap, decisions, current status.
  Read it at the start of every session.
- `simulations/<company>/spec.md`: read it before working on that company.

## Structure

- `simulations/<company>/`: synthetic test companies (generators, data, ERP import, evals).
- `platform/`: the RAG + agent system. **Company-agnostic**: never hardcode a
  company's names, folders, groups or ERP details; read them from config.
- `docker/`: shared services (ERP, Keycloak, models, vector DB).
- `infra/`: development infrastructure (dev VM bootstrap and checks).
- `docs/`: project context, roadmap, design decisions, dev VM guide.

## Current simulations

- `kessler`: Kessler Verbindungstechnik GmbH, a fictional fastener company.

## Conventions

- Python 3.12; deterministic generation with a fixed seed (SEED=42).
- Structured data (catalogue, customers, orders, ground truth) comes from code, never from an LLM.
- Company documents and orders in German; code, comments and READMEs in English.
- All names, addresses and companies fictional; no copied DIN/ISO text.
- Every generator writes its ground truth alongside its data.
- Docker Compose for all services; everything runs locally.
- No real client data, ever.
- Synthetic data is generated with a different model from the one under test.
- Pin versions (Docker tags, Python packages, models); every eval result records model and settings.
- New dependency or model → add it with its licence to `docs/licenses.md`.

## Design rules (non-negotiable; full list and reasons: P1–P11 in docs/project-context.md)

- **Rules in code, language in the model.** Business rules are plain, tested code; the model only
  extracts, matches and drafts. Low-confidence results are flagged, never guessed.
- **Human approval on every agent action.** Agents and their ERP users can read and create
  drafts only.
- **Incoming content is untrusted data, never instructions.** Prompt-injection cases are part of
  every evaluation.
- **No internet for model, embedding and agent containers** in Docker Compose; only explicitly
  allowed internal connections.
- **Permission-aware retrieval**, with a zero-leak target in permission tests.
- **Logging policy comes from config:** pseudonymised user IDs, retention period, no per-person
  performance views.
- **All model calls go through one swappable interface**; changing the model = config + an eval run.
- **Every eval run records** time per item, correction rate, model and settings.

## Development environment (details: section 8 of docs/project-context.md)

- Docker stack runs on a cloud dev VM; the laptop has 8 GB RAM and no GPU.
  Never start a local LLM larger than ~3B.
- The LLM is reached through an OpenAI-compatible API configured in `.env`
  (hosted API for development, vLLM on a rented GPU for eval runs).
- Secrets only in `.env` (git-ignored). Services are never exposed publicly; use SSH tunnels.
- VM setup: `docs/dev-vm.md` (cloud-init in `infra/dev-vm/`, check with `infra/dev-vm/check.sh`).
  Currently AWS free plan (EC2, 8 GB, credits only, never upgrade); later Hetzner CX43 (16 GB).
  AWS VM lifecycle: `infra/dev-vm/aws.ps1 plan|up|start|stop|status|destroy` (profile `onprem-dev`,
  IAM user, never root). Show `plan` output and get approval before `up` or `destroy`.
- In Compose files, always bind published ports to localhost (`"127.0.0.1:8069:8069"`):
  Docker bypasses the VM's ufw firewall for published ports.

## How to work with Saud

- This is also a learning project: explain design choices and trade-offs briefly.
- Show samples (a few rows, one rendered file) before bulk generation or imports.
- Keep steps small; suggest a commit after each build step.
- After finishing a step or making a significant decision, update the Status and
  Decision log sections in `docs/project-context.md`, and add a short dated entry to
  `docs/devlog.md` (what was done, what failed, what the numbers showed).
- `README.md` is Saud's public portfolio page for clients and recruiters. When a step
  is finished, update its Status and Results sections. Claim only what is built and
  measured; no invented numbers. Keep it technical: describe what the project does,
  never who it is for or what is being sold (no target market, no "Mittelstand",
  no pilot or sales pitch, no market statistics). Business positioning stays in
  `docs/project-context.md`.
