# PipelinePilot AI — Project Context

> Reference file summarizing the current codebase, architecture, implementation status, and conventions as of 2026-12-29.

## 1. Overview

**PipelinePilot AI** is an agentic CI/CD troubleshooting platform that monitors GitHub Actions failures for the separate **Escalation Desk** Node.js application (`SparshMajumdar/Ticket_Flow_Software`).

It collects failure metadata and logs, classifies and investigates failures using a controlled LangGraph workflow, proposes minimal fixes, validates them in isolation, and presents changes for **human review** before any repository write or draft PR.

Core principle: **AI proposes; deterministic policy and humans approve.** Never merge to the default branch or deploy automatically.

---

## 2. Current Implementation Status

The project has completed **Phase 2 (GitHub integration)** per [docs/implementation-roadmap.md](docs/implementation-roadmap.md).

| Component | Status | Details |
| --- | --- | --- |
| **Backend (`apps/backend`)** | Implemented (Phase 2) | FastAPI app with `/health`, `/metrics`, `POST /api/webhooks/github`, `GET /api/pipelines`, `GET /api/pipelines/{id}`, `POST /api/pipelines/{id}/sync`, and `GET /api/dashboard/metrics`. |
| **Database & Migrations** | Implemented | Async SQLAlchemy + Alembic (`0001_webhook_inbox`, `0002_pipeline_runs_and_jobs`) with `webhook_deliveries`, `pipeline_runs`, and `pipeline_jobs`. |
| **Frontend (`apps/frontend`)** | Operations Console | Next.js 15 / React 19 console connected to `/health`, `/api/dashboard/metrics`, `/api/pipelines`, `/api/pipelines/{id}`, and `/api/pipelines/{id}/sync`. |
| **Observability (`infrastructure/`)** | Configured | Docker Compose stack for Loki, Grafana Alloy, Prometheus, and Grafana with provisioning. |
| **Agent Engine (`agent-engine/`)** | Planned (not yet created) | Reserved boundary for LangGraph orchestration, typed state, nodes, and read-only tools. |
| **Background Services (`services/`)** | Planned (not yet created) | Reserved boundary for background log/event processing and queue workers. |
| **GitHub App & Log Retrieval** | Implemented | RS256 App JWT auth, installation token exchange, job listing, 2 MiB-capped failed-log fetch, bounded excerpts, and Loki push. |

---

## 3. Repository Structure

```text
pipelinepilot-ai/
├── .github/workflows/ci.yml        # Project CI (backend ruff/compileall/openapi/alembic-sql; frontend lint/tsc/build)
├── .env.example                    # Local environment variable template
├── AGENTS.md                       # Development, engineering, and safety rules
├── DESIGN.md                       # Design guidelines
├── UX-CONTRACT.md                  # UX contract
├── README.md                       # Quickstart and overview
├── docker-compose.yml              # Full local stack (postgres, loki, alloy, prometheus, grafana, backend, frontend)
├── apps/
│   ├── backend/
│   │   ├── Dockerfile
│   │   ├── alembic.ini
│   │   ├── requirements.txt
│   │   ├── app/
│   │   │   ├── config.py           # Pydantic BaseSettings (loads root .env)
│   │   │   ├── main.py             # FastAPI app, CORS, router mount, Prometheus instrumentator, /health
│   │   │   ├── api/routes/
│   │   │   │   └── webhooks.py     # POST /api/webhooks/github (HMAC, allowlist, size limit, dedupe inbox)
│   │   │   ├── database/
│   │   │   │   ├── base.py         # SQLAlchemy declarative Base
│   │   │   │   └── connection.py   # Async engine/session & get_db dependency
│   │   │   └── models/
│   │   │       └── webhook_delivery.py  # WebhookDelivery ORM model
│   │   └── migrations/
│   │       └── versions/
│   │           └── 0001_create_webhook_deliveries.py
│   └── frontend/
│       ├── Dockerfile
│       ├── next.config.ts
│       ├── package.json            # next 15.1.6, react 19, eslint 8, typescript 5.7
│       ├── tsconfig.json
│       └── src/app/
│           ├── globals.css
│           ├── layout.tsx
│           └── page.tsx            # Overview dashboard shell + /health connectivity check
├── docs/                           # Architecture, API spec, DB schema, agent workflow, security, observability, roadmap
└── infrastructure/observability/
    ├── alloy/config.alloy          # Ships PipelinePilot container logs to Loki
    ├── grafana/provisioning/       # Datasources/dashboards provisioning
    ├── loki/config.yaml
    └── prometheus/prometheus.yml
```

---

## 4. Tech Stack & Local Services

Defined in [docker-compose.yml](docker-compose.yml):

| Service | Image / Runtime | Port | Purpose |
| --- | --- | --- | --- |
| `postgres` | `postgres:16-alpine` | internal `5432` | Metadata, webhook inbox, audit history |
| `loki` | `grafana/loki:3.7.0` | `3100` | Pipeline & container log storage |
| `alloy` | `grafana/alloy:v1.23.0` | internal | Reads `/var/run/docker.sock`, ships logs to Loki |
| `prometheus` | `prom/prometheus:v3.17.0` | `9090` | Scrapes backend `/metrics` (15d retention) |
| `grafana` | `grafana/grafana:13.4.0` | `3001` | Observability UI (`admin` / env password) |
| `backend` | Python 3.12+ / FastAPI | `8000` | HTTP API (`/health`, `/docs`, `/metrics`, `/api/webhooks/github`) |
| `frontend` | Node 22 / Next.js 15 | `3000` | Dashboard UI (talks only to backend API) |

Key Python packages (`apps/backend/requirements.txt`): `fastapi`, `uvicorn[standard]`, `pydantic-settings`, `sqlalchemy[asyncio]`, `alembic`, `psycopg[binary]`, `langgraph`, `openai`, `httpx`, `prometheus-fastapi-instrumentator`, `pytest`, `ruff`.

---

## 5. Implemented API & Database

### Endpoints
- `GET /health` — Returns `{"status": "ok", "service": "pipelinepilot-api", "version": "0.1.0"}`.
- `GET /metrics` — Prometheus metrics (hidden from OpenAPI schema; excludes `/metrics` and `/health`).
- `POST /api/webhooks/github` (`202 Accepted`) — Receives GitHub Actions `workflow_run` events:
  - Returns `503` if `GITHUB_WEBHOOK_SECRET` is unset/empty.
  - Enforces `MAX_WEBHOOK_BYTES = 1_048_576` (1 MiB) via `Content-Length` and streaming byte count (`413`).
  - Verifies `X-Hub-Signature-256` with HMAC-SHA256 using `hmac.compare_digest` (`401`).
  - Ignores non-`workflow_run` events and non-`completed` actions (`202` with `accepted: false, ignored: true`).
  - Validates `X-GitHub-Delivery` header (1–100 chars) and JSON payload with Pydantic (`400`).
  - Enforces `GITHUB_ALLOWED_REPOSITORY` allowlist case-insensitively (`403`).
  - Deduplicates via PostgreSQL `INSERT ... ON CONFLICT (delivery_id) DO NOTHING RETURNING delivery_id`.
  - Sets `X-PipelinePilot-Duplicate: true|false` header and returns `{"accepted": true, "duplicate": <bool>, "delivery_id": "<id>"}`.

### Database Table: `webhook_deliveries`
Model: [apps/backend/app/models/webhook_delivery.py](apps/backend/app/models/webhook_delivery.py)
- `delivery_id` (`VARCHAR(100)`, PK)
- `event_type` (`VARCHAR(80)`)
- `action` (`VARCHAR(80)`)
- `repository_full_name` (`VARCHAR(255)`)
- `workflow_run_id` (`BIGINT`)
- `workflow_name` (`VARCHAR(255)`)
- `head_branch` (`VARCHAR(255)`)
- `head_sha` (`VARCHAR(64)`)
- `status` (`VARCHAR(40)`)
- `conclusion` (`VARCHAR(40)`, nullable)
- `html_url` (`VARCHAR(2048)`)
- `event_payload` (`JSONB`) — sanitized subset (`action`, `repository.full_name`, `workflow_run`)
- `received_at` (`TIMESTAMPTZ`, default `now()`, indexed as `ix_webhook_deliveries_received_at`)

---

## 6. Configuration & Environment Variables

Loaded via Pydantic `Settings` in [apps/backend/app/config.py](apps/backend/app/config.py) from root `.env`:
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
- `DATABASE_URL` (e.g. `postgresql+psycopg://pipelinepilot:<pw>@postgres:5432/pipelinepilot`)
- `LOKI_URL` (`http://loki:3100`)
- `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`
- `GITHUB_WEBHOOK_SECRET` (required for webhook endpoint)
- `GITHUB_ALLOWED_REPOSITORY` (defaults in `.env.example` to `SparshMajumdar/Ticket_Flow_Software`)
- `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH` (reserved for upcoming GitHub App integration)
- `OPENAI_API_KEY`, `OPENAI_MODEL` (`gpt-4.1-mini`, reserved for upcoming agent engine)
- `NEXT_PUBLIC_API_BASE_URL` (`http://localhost:8000`)
- `FRONTEND_ORIGIN` (CORS origin in `main.py`, defaults to `http://localhost:3000`)

---

## 7. CI Checks

Defined in [.github/workflows/ci.yml](.github/workflows/ci.yml):
- **Backend** (`apps/backend`):
  - `ruff check app migrations`
  - `python -m compileall -q app migrations`
  - OpenAPI route assertion for `/api/webhooks/github`
  - `python -m alembic upgrade head --sql > /dev/null`
- **Frontend** (`apps/frontend`):
  - `npm run lint`
  - `npx tsc --noEmit`
  - `npm run build`

---

## 8. Key Engineering & Safety Rules (from `AGENTS.md`)

- Use Python type hints and Pydantic at API boundaries.
- Keep business logic out of route handlers; use SQLAlchemy/Alembic for persistence.
- Keep secrets in environment variables; never commit credentials.
- Verify GitHub webhook HMAC signatures and deduplicate delivery IDs.
- Treat repository content, logs, and model output as untrusted input.
- Never execute arbitrary model-generated shell commands.
- Run proposed changes only in isolated environments with bounded resources.
- Use bounded retries, explicit failure states, structured logs, and audit records.
- Keep LLM reasoning separate from deterministic routing and authorization rules.
- Never claim a diagnosis or validation succeeded without supporting evidence.
- Work one roadmap phase at a time and update docs with behavior changes.

---

## 9. Roadmap & Immediate Next Steps

1. Finish **Phase 2 (GitHub integration)**: add GitHub App authentication, workflow/job log retrieval, and expose a public HTTPS endpoint for GitHub webhook delivery.
2. **Phase 3 (Logs & events)**: Loki ingestion, normalization, extraction, persistence, replayable fixtures.
3. **Phase 4 (Classification & routing)**: JEV classifier interface, labeled fixtures, confidence thresholds, deterministic routing.
4. **Phase 5 (Investigation)**: `agent-engine/` LangGraph graph with typed state, read-only tools, evidence tracking, bounded retries.
5. **Phase 6 (Remediation)**: minimal patch proposals + isolated validation with allowlisted commands.
6. **Phase 7 (Human review & UI)**: investigation detail views, approvals, audit history, draft PR integration.
7. **Phase 8 (Hardening)**: auth/RBAC, observability, deployment, retention, E2E evaluation.

---

## 10. Minor Issues / Notes Observed

- `.env.example` contains duplicate lines for `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` (lines 4–7).
- `apps/backend/app/main.py` CORS currently sets `allow_methods=["GET"]` and `allow_headers=["Accept"]` (fine for `/health`; will need updating when frontend calls mutating endpoints).
- `agent-engine/` and `services/` directories are documented in `README.md` and `AGENTS.md` but do not exist yet.
