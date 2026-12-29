# GitHub Actions integration

## Current slice

1. **Signed webhook inbox (`POST /api/webhooks/github`)**: verifies GitHub's HMAC SHA-256 signature against exact raw request bytes, rejects payloads over 1 MiB, enforces `GITHUB_ALLOWED_REPOSITORY` when configured, deduplicates `X-GitHub-Delivery` in `webhook_deliveries`, and persists a `pipeline_runs` record for completed `workflow_run` events.
2. **GitHub App job & log retrieval (`app/services/github_app.py`, `app/services/pipeline_ingestion.py`)**: when `GITHUB_APP_ID` and a private key PEM (`GITHUB_PRIVATE_KEY_PATH` or `GITHUB_PRIVATE_KEY`) are configured, a background task mints a short-lived RS256 App JWT, exchanges it for an installation token on the target repository, lists workflow jobs, downloads logs for failed jobs (capped at 2 MiB per job), extracts a bounded ANSI-stripped excerpt into `pipeline_jobs`, and pushes bounded log lines to Loki when reachable.
3. **Read API & dashboard (`GET /api/pipelines`, `GET /api/pipelines/{id}`, `GET /api/dashboard/metrics`, `POST /api/pipelines/{id}/sync`)**: exposes stored pipeline runs, job steps, and bounded untrusted log excerpts to the Next.js operations console.

## Configure a GitHub webhook via ngrok or HTTPS hosting

The webhook URL must be reachable from GitHub over HTTPS. `localhost` and local Docker addresses are not reachable by GitHub directly (use `ngrok` for local testing or deploy behind HTTPS).

1. Set `GITHUB_WEBHOOK_SECRET` to a unique random secret in `.env`. Keep the same value in GitHub's webhook / GitHub App webhook configuration; do not commit it.
2. Set `GITHUB_ALLOWED_REPOSITORY` to the monitored repository's `owner/name` (initially `SparshMajumdar/Ticket_Flow_Software`).
3. Set `GITHUB_APP_ID` and `GITHUB_PRIVATE_KEY_PATH` (e.g., `/app/secrets/pipelinepilot.pem` in Docker Compose, where `./apps/backend/secrets` is mounted read-only to `/app/secrets`). Ensure the GitHub App is installed on the monitored repository with `Actions: Read-only` permission.
4. In the GitHub App or repository webhook settings, set the Webhook URL to `https://<your-ngrok-or-host>/api/webhooks/github`, Content type to `application/json`, paste the shared webhook secret, and subscribe to **Workflow runs** events.
5. Use **Recent Deliveries** in GitHub to verify delivery responses (`202` accepted/ignored, `401` invalid signature, `403` repository outside allowlist, `503` storage/secret unavailable).
