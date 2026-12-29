# API specification (initial contract)

Prefix: `/api`. IDs are opaque UUIDs. List endpoints should add cursor pagination and filters before production use.

| Method | Path | Purpose | Status |
|---|---|---|---|
| POST | `/webhooks/github` | Verify HMAC, allowlist repository, and persist completed workflow-run delivery idempotently | Implemented |
| GET | `/pipelines` | List stored pipeline runs | Implemented |
| GET | `/pipelines/{id}` | Run details, jobs, steps, and bounded log excerpts | Implemented |
| POST | `/pipelines/{id}/sync` | Re-trigger background GitHub App job/log fetch for a run | Implemented |
| GET | `/dashboard/metrics` | Dashboard aggregates and GitHub App readiness | Implemented |
| GET | `/investigations` | List investigations | Planned |
| GET | `/investigations/{id}` | Investigation, evidence and steps | Planned |
| POST | `/investigations/{id}/run` | Request investigation | Planned |
| GET | `/remediations` | List proposals | Planned |
| POST | `/remediations/{id}/validate` | Request sandbox validation | Planned |
| POST | `/remediations/{id}/approve` | Record human approval and request draft PR | Planned |
| POST | `/remediations/{id}/reject` | Record human rejection | Planned |

Webhook requirements: verify `X-Hub-Signature-256` over raw bytes, reject bodies larger than 1 MiB, deduplicate `X-GitHub-Delivery`, allowlist the configured repository, and return promptly. Only `workflow_run` events with action `completed` are persisted. The durable inbox stores normalized run metadata and a bounded selected payload; no agent work runs inside the webhook request. The inbox is prepared for asynchronous log retrieval in the next phase.
