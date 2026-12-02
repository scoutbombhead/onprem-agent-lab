# onprem-agent-lab

A lab for building an on-premise RAG + agent system for German Mittelstand
companies, tested against simulated companies.

## Structure
- simulations/<company>/ : synthetic test companies (data, ERP import, evals).
  Each has a spec.md; read it before working on that company.
- platform/ : the RAG + agent system. Company-agnostic: never hardcode a
  company's names, folders, groups or ERP details; read them from config.
- docker/ : shared services (ERP, Keycloak, models, vector DB).
- docs/ : roadmap and design decisions.

## Current simulations
- kessler: Kessler Verbindungstechnik GmbH, fictional fastener company.

## Conventions
- Python 3.12, deterministic generation with a fixed seed (SEED=42)
- Structured data (catalogue, customers, orders, ground truth) from code, never from an LLM
- Company documents and orders in German; code, comments, README in English
- All names, addresses and companies fictional; no copied DIN/ISO text
- Every generator writes its ground truth alongside its data
- Docker Compose for all services; commit after each build step