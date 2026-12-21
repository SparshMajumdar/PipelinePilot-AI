# API specification (initial contract)

Prefix: `/api`. IDs are opaque UUIDs. List endpoints should add cursor pagination and filters before production use.

| Method | Path | Purpose |
|---|---|---|
| POST | `/webhooks/github` | Validate and enqueue GitHub delivery |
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

Webhook requirements: verify `X-Hub-Signature-256` over raw bytes, deduplicate `X-GitHub-Delivery`, validate event type, and return promptly. Never perform agent work in the webhook request. The initial implementation exposes only `/health`.
