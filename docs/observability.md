# Local observability

PipelinePilot's local Compose stack includes Prometheus for metrics, Loki for logs, Grafana for querying and dashboards, and Grafana Alloy as the log collector.

## Data flow

- FastAPI exposes request metrics at `GET /metrics`; Prometheus scrapes `backend:8000/metrics` every 15 seconds.
- Prometheus also scrapes its own metrics and Loki's `/metrics` endpoint.
- Alloy discovers containers in the `pipelinepilot` Compose project, labels each stream with its Compose service name, and sends container stdout/stderr to Loki.
- Grafana provisions Prometheus and Loki as data sources on startup.

This setup collects PipelinePilot service logs and stores normalized, secret-redacted GitHub Actions failure job logs pushed by the backend (`{service="pipelinepilot-github"}`). Loki enforces a 14-day (`336h`) retention period via its compactor in `infrastructure/observability/loki/config.yaml`.

## Start and inspect

1. Copy `.env.example` to `.env`; set `POSTGRES_PASSWORD` and a private `GRAFANA_ADMIN_PASSWORD`.
2. Run `docker compose up --build` from the repository root.
3. Open Grafana at `http://localhost:3001`, Prometheus at `http://localhost:9090`, and the API metrics endpoint at `http://localhost:8000/metrics`.
4. In Grafana Explore, select Prometheus and query `http_requests_total`. Select Loki and query `{service="backend"}`.
5. Open `http://localhost:9090/targets` and confirm the `pipelinepilot-api`, `loki`, and `prometheus` targets are healthy.

## Structure

```text
infrastructure/observability/
├── alloy/config.alloy
├── grafana/provisioning/datasources/datasources.yaml
├── loki/config.yaml
└── prometheus/prometheus.yml
```

Alloy needs access to the Docker socket to discover and read container logs. Treat this Compose configuration as a local development setup; production deployments should use a restricted collector and protected metrics/log endpoints.
