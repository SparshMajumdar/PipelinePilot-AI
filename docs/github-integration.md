# GitHub Actions integration

## Current slice

The API accepts signed `workflow_run` events at `POST /api/webhooks/github`. It checks GitHub's HMAC SHA-256 signature against the exact raw request bytes, rejects payloads over 1 MiB, enforces `GITHUB_ALLOWED_REPOSITORY` when configured, and stores completed workflow-run metadata in PostgreSQL. Repeated delivery IDs return `202` with `duplicate: true` and do not create another row.

This slice records event metadata only. It does not yet retrieve job logs, start an investigation, or show runs from PostgreSQL in the dashboard.

## Configure a GitHub webhook after hosting

The webhook URL must be reachable from GitHub over HTTPS. `localhost` and the local Docker address are not reachable by GitHub.

1. Set `GITHUB_WEBHOOK_SECRET` to a unique random secret in PipelinePilot's deployment environment. Keep the same value in GitHub's webhook configuration; do not commit it or send it in chat.
2. Set `GITHUB_ALLOWED_REPOSITORY` to the monitored repository's `owner/name` (initially `SparshMajumdar/Ticket_Flow_Software`).
3. In the monitored GitHub repository, open **Settings → Webhooks → Add webhook**.
4. Set the Payload URL to `https://<your-host>/api/webhooks/github`, Content type to `application/json`, and paste the shared webhook secret.
5. Choose **Let me select individual events**, select **Workflow runs**, and leave the webhook active.
6. Use **Recent Deliveries** to inspect GitHub's delivery response. PipelinePilot returns `202` when it accepts or ignores a valid delivery, `401` for a bad signature, `403` for a repository outside the allowlist, and `503` when storage is unavailable or the secret is unset.

Do not configure this until PipelinePilot is hosted behind HTTPS and PostgreSQL migrations have run. The API does not expose stored run records to the dashboard yet; that is the next integration slice.
