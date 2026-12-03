# Licences

Every dependency, service and model used by this project, with its licence.
Add a row whenever something new is introduced (see CLAUDE.md). Check the licence
at the source before adding; record the pinned version once it is in use.

## This repository

| Component | Licence |
| --- | --- |
| onprem-agent-lab (code, docs, synthetic data) | [Apache-2.0](../LICENSE) |

## In use

| Component | Version | Licence | Used for | Notes |
| --- | --- | --- | --- | --- |
| Odoo Community | Docker `odoo:19.0-20261123` | LGPL-3.0 | ERP stand-in (`docker/erp/`) | Enterprise edition is proprietary and not used |
| PostgreSQL | Docker `postgres:17.12` | PostgreSQL Licence | Odoo's database | |

## Development infrastructure (not shipped)

Used only on the development VM (`infra/dev-vm/`); not part of the delivered system.

| Component | Licence | Notes |
| --- | --- | --- |
| Ubuntu 24.04 LTS | Mostly free software licences (GPL and others) | Dev VM operating system |
| Docker Engine (docker-ce) | Apache-2.0 | Installed from Docker's apt repository |
| Docker Compose plugin | Apache-2.0 | |
| fail2ban | GPL-2.0 | Blocks repeated failed SSH logins |

## Candidates (not yet used)

Listed so licence questions are visible before a choice is made. Move a row to
"In use" with its pinned version when it is adopted.

| Component | Licence (to verify on adoption) | Notes |
| --- | --- | --- |
| Qwen open-weight models | Apache-2.0 for most sizes | Check each model card; some releases differ |
| gpt-oss | Apache-2.0 | |
| Llama models | Custom Llama licence | Has use and attribution conditions; check before use |
| vLLM | Apache-2.0 | |
| Ollama | MIT | |
| Qdrant | Apache-2.0 | |
| pgvector | PostgreSQL Licence | |
| Docling | MIT | |
| LangGraph | MIT | |
| Haystack | Apache-2.0 | |
| Keycloak | Apache-2.0 | |
| Langfuse | MIT (core) | Some enterprise features under a separate licence |
| Ragas | Apache-2.0 | |
| Faker | MIT | Synthetic data generation |
