# PipelinePilot AI

An agentic CI/CD troubleshooting platform for detecting GitHub Actions failures, investigating likely causes, and preparing validated fixes for human review. The initial monitored workload is the separate Escalation Desk ticket application.

## Architecture at a glance

```text
Escalation Desk → GitHub Actions → signed webhook → FastAPI/event queue
                                               ├→ PostgreSQL (metadata/history)
                                               ├→ Loki (pipeline logs)
                                               └→ LangGraph investigation
                                                      ↓
                         isolated patch → CI validation → human review → draft PR
```

The frontend is a separate Next.js application. The AI proposes work; deterministic policy and a human control repository writes, merges, and deployment.

## Repository map

- `apps/backend` — FastAPI API and health endpoint
- `apps/frontend` — Next.js dashboard shell
- `agent-engine` — reserved boundary for LangGraph graph/state/nodes/tools
- `services` — reserved background processors
- `infrastructure` — local observability configuration
- `docs` — architecture, workflow, data, API, security, roadmap

## Run locally

1. Copy `.env.example` to `.env` and set a local `POSTGRES_PASSWORD`.
2. Start Docker services: `docker compose up --build`.
3. API health: `http://localhost:8000/health`; API docs: `http://localhost:8000/docs`.
4. Dashboard: `http://localhost:3000`; Grafana: `http://localhost:3001`.

The dashboard currently shows an honest empty state and checks API connectivity. The API accepts signed GitHub Actions workflow completion events and stores them in a PostgreSQL inbox. GitHub workflow-log retrieval and investigation workflows remain on the roadmap; Alloy currently ships PipelinePilot container logs to Loki.

## Local observability

Prometheus, Loki, Grafana, and Alloy are configured in Compose. See [local observability setup](docs/observability.md) for the data flow, startup steps, and example queries.

## Local development

Backend: from `apps/backend`, create a virtual environment, install `requirements.txt`, run `alembic upgrade head`, then run `uvicorn app.main:app --reload`. Configure `DATABASE_URL`, `GITHUB_WEBHOOK_SECRET`, and `GITHUB_ALLOWED_REPOSITORY` in the root `.env` first.

Frontend: from `apps/frontend`, run `npm ci` then `npm run dev`.

## Delivery phases

See [implementation roadmap](docs/implementation-roadmap.md). Start with a deterministic CI pipeline for the monitored application, then add integrations and agent capabilities incrementally.

For the webhook setup requirements and current API responses, see [GitHub Actions integration](docs/github-integration.md). Do not configure a GitHub webhook until PipelinePilot is reachable over HTTPS.
