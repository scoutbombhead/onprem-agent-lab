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
| Python base image | Docker `python:3.12.16-slim-bookworm` | PSF (Python); Debian packages under their own free licences | Base of the ingest image (`platform/ingest/`) | |
| Docling | `docling==2.150.1` | MIT | Document parsing (`platform/ingest/parse.py`) | Also docling-core 2.109.0, docling-parse 7.28.0, docling-ibm-models 4.0.5 (all MIT); full set in `platform/ingest/requirements.lock` |
| Docling layout model (Heron) | `docling-project/docling-layout-heron`, downloaded at image build | Apache-2.0 | Page layout detection | Licence read from the model card in the image; the ONNX variant is also downloaded |
| Docling TableFormer models | `docling-project/docling-models`, downloaded at image build | CDLA-Permissive-2.0 | Table structure recognition | Licence read from the model card in the image |
| PyTorch (CPU) | `torch==2.15.0+cpu` | BSD-3-Clause style (package metadata lists Apache-2.0, BSD, MIT and others for bundled parts) | Runs the Docling models | Also torchvision 0.29.2+cpu (BSD-3-Clause) |
| bge-m3 tokenizer | `BAAI/bge-m3` revision `5617a9f`, tokenizer files only, downloaded at image build | MIT | Counting chunk sizes in the embedding model's tokens (`platform/ingest/chunk.py`) | Licence from the Hugging Face model card; loaded with transformers 5.26.0 (Apache-2.0) |
| bge-m3 embedding model | `BAAI/bge-m3` revision `5617a9f`, ONNX export, fetched into the `models` volume with SHA-256 checks | MIT | Dense embeddings of chunks and queries | Licence from the Hugging Face model card |
| Text Embeddings Inference (TEI) | Docker `ghcr.io/huggingface/text-embeddings-inference:cpu-1.10.1` | Apache-2.0 | Serves bge-m3 over HTTP on the internal network (`platform/compose.yaml`) | CPU build runs the ONNX model with ONNX Runtime (MIT) |
| Qdrant | Docker `qdrant/qdrant:v1.20.3` | Apache-2.0 | Vector database: dense + sparse (BM25) vectors, payload filters for permissions | Telemetry disabled |
| Qwen3-30B-A3B-Instruct-2507 | `qwen/qwen3-30b-a3b-instruct-2507` via OpenRouter (development); weights `Qwen/Qwen3-30B-A3B-Instruct-2507` | Apache-2.0 | Answer generation (`platform/ingest/answer.py`) | Licence from the Hugging Face model card; only synthetic data is sent to the hosted API |
| Tesseract OCR + German data | Debian bookworm `tesseract-ocr` 5.3.0, `tesseract-ocr-deu` | Apache-2.0 | OCR of scanned pages | |

## Development infrastructure (not shipped)

Used only on the development VM (`infra/dev-vm/`); not part of the delivered system.

| Component | Licence | Notes |
| --- | --- | --- |
| Ubuntu 24.04 LTS | Mostly free software licences (GPL and others) | Dev VM operating system |
| Docker Engine (docker-ce) | Apache-2.0 | Installed from Docker's apt repository |
| Docker Compose plugin | Apache-2.0 | |
| fail2ban | GPL-2.0 | Blocks repeated failed SSH logins |
| OpenRouter (hosted API) | Commercial service, pay per token | Development LLM endpoint for synthetic data only; replaced by vLLM on-premise |

## Candidates (not yet used)

Listed so licence questions are visible before a choice is made. Move a row to
"In use" with its pinned version when it is adopted.

| Component | Licence (to verify on adoption) | Notes |
| --- | --- | --- |
| Qwen open-weight models (other sizes) | Apache-2.0 for most sizes | Check each model card; some releases differ |
| gpt-oss | Apache-2.0 | |
| Llama models | Custom Llama licence | Has use and attribution conditions; check before use |
| vLLM | Apache-2.0 | |
| Ollama | MIT | |
| pgvector | PostgreSQL Licence | |
| LangGraph | MIT | |
| Haystack | Apache-2.0 | |
| Keycloak | Apache-2.0 | |
| Langfuse | MIT (core) | Some enterprise features under a separate licence |
| Ragas | Apache-2.0 | |
| Faker | MIT | Synthetic data generation |
