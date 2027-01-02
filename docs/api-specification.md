# API specification (initial contract)

Prefix: `/api`. IDs are opaque UUIDs. List endpoints should add cursor pagination and filters before production use.

| Method | Path | Purpose | Status |
|---|---|---|---|
| POST | `/webhooks/github` | Verify HMAC, allowlist repository, and persist completed workflow-run delivery idempotently | Implemented |
| GET | `/pipelines` | List stored pipeline runs | Implemented |
| GET | `/pipelines/{id}` | Run details, jobs, steps, extracted error events, and bounded log excerpts | Implemented |
| GET | `/pipelines/{id}/logs/{job_id}` | Query normalized job log stream from Loki (with PostgreSQL excerpt fallback) | Implemented |
| POST | `/pipelines/{id}/sync` | Re-trigger background GitHub App job/log fetch for a run | Implemented |
| GET | `/dashboard/metrics` | Dashboard aggregates and GitHub App readiness | Implemented |
| GET | `/error-events` | List normalized, redacted error events with category/fingerprint/run filters | Implemented |
| GET | `/fixtures` | List built-in replayable workflow failure fixtures | Implemented |
| POST | `/fixtures/{fixture_name}/replay` | Replay a failure fixture through normalization, Loki push, and extraction | Implemented |
| POST | `/retention/purge` | Preview (`dry_run=true`) or execute PostgreSQL log/event retention purge | Implemented |
| GET | `/investigations` | List routed investigations with optional route/state filters | Implemented |
| GET | `/investigations/{id}` | Investigation detail, steps, and linked classification decision | Implemented |
| GET | `/investigations/{id}/report` | Structured Phase 5 root cause report, affected files, and fix proposals | Implemented |
| GET | `/investigations/{id}/agents` | Per-agent execution timeline and findings | Implemented |
| GET | `/investigations/{id}/evidence` | Correlated error events, jobs, and Loki/GitHub evidence references | Implemented |
| POST | `/investigations/{id}/retry` | Retry/resume eligible investigation (blocks `human_triage` and enforces retry limits) | Implemented |
| GET | `/llm/status` | Live Ollama connectivity and `qwen2.5-coder:7b` availability check | Implemented |
| GET | `/agents/status` | Prompt version, registered read-only agents, and state counts | Implemented |
| POST | `/pipelines/{id}/classify` | Re-run JEV classification and deterministic routing for a failed run | Implemented |
| GET | `/classification/benchmark` | Evaluate JEV classifier + router against labeled benchmark cases | Implemented |
| POST | `/investigations/{id}/run` | Request investigation | Planned |
| GET | `/remediations` | List proposals | Planned |
| POST | `/remediations/{id}/validate` | Request sandbox validation | Planned |
| POST | `/remediations/{id}/approve` | Record human approval and request draft PR | Planned |
| POST | `/remediations/{id}/reject` | Record human rejection | Planned |

Webhook requirements: verify `X-Hub-Signature-256` over raw bytes, reject bodies larger than 1 MiB, deduplicate `X-GitHub-Delivery`, allowlist the configured repository, and return promptly. Only `workflow_run` events with action `completed` are persisted. The durable inbox stores normalized run metadata and a bounded selected payload; no agent work runs inside the webhook request. The inbox is prepared for asynchronous log retrieval in the next phase.
