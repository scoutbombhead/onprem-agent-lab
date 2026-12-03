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
| ReportLab | `reportlab==5.1.3` | BSD | PDF rendering of synthetic documents (`generator/render.py`) | Open-source toolkit only, not ReportLab PLUS |
| python-docx | `python-docx==1.2.0` | MIT | Word rendering of synthetic documents | |
| openpyxl | `openpyxl==3.1.5` | MIT | Excel rendering of synthetic documents | |
| Pillow | `pillow==13.0.0` | MIT-CMU | Images for fake scans; ReportLab dependency | |
| Bitstream Vera fonts | shipped inside `reportlab==5.1.3` | Bitstream Vera Fonts licence (permissive) | Text in fake scans (`render.py`) | Not redistributed separately; only rendered into images |
| pypdf | `pypdf==7.2.0` | BSD-3-Clause | Text extraction from rendered PDFs for checks | |
| lxml | `lxml==6.2.1` | BSD-3-Clause | python-docx dependency | Also charset-normalizer (MIT), et_xmlfile (MIT), typing_extensions (PSF) |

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
