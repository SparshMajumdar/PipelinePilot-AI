# API specification (initial contract)

Prefix: `/api`. IDs are opaque UUIDs. List endpoints should add cursor pagination and filters before production use.

| Method | Path | Purpose |
|---|---|---|
| POST | `/webhooks/github` | Verify HMAC, allowlist repository, and persist completed workflow-run delivery idempotently |
| GET | `/pipelines` | List runs |
| GET | `/pipelines/{id}` | Run details and errors |
| GET | `/investigations` | List investigations |
| GET | `/investigations/{id}` | Investigation, evidence and steps |
| POST | `/investigations/{id}/run` | Request investigation |
| GET | `/remediations` | List proposals |
| POST | `/remediations/{id}/validate` | Request sandbox validation |
| POST | `/remediations/{id}/approve` | Record human approval and request draft PR |
| POST | `/remediations/{id}/reject` | Record human rejection |
| GET | `/dashboard/metrics` | Dashboard aggregates |

Webhook requirements: verify `X-Hub-Signature-256` over raw bytes, reject bodies larger than 1 MiB, deduplicate `X-GitHub-Delivery`, allowlist the configured repository, and return promptly. Only `workflow_run` events with action `completed` are persisted. The durable inbox stores normalized run metadata and a bounded selected payload; no agent work runs inside the webhook request. The inbox is prepared for asynchronous log retrieval in the next phase.
