# Implementation roadmap

0. **Foundation (current):** monorepo, docs, minimal API/UI, local service configuration, baseline CI.
1. **CI foundation:** Escalation Desk already has lint, unit/API/PostgreSQL integration, Docker validation, and release jobs. A separate manual-only workflow now provides reproducible synthetic failures without affecting ordinary CI.
2. **GitHub integration (next):** GitHub App, signed webhook, delivery deduplication, run/job log retrieval. The failure fixture creates source events; PipelinePilot still needs an HTTPS endpoint and webhook secret before GitHub can deliver events to it.
3. **Logs and events:** Loki ingestion, normalization, extraction, persistence, and replayable fixtures.
4. **Classification and routing:** JEV interface, labeled fixture benchmark, confidence thresholds, deterministic routing.
5. **Investigation:** typed LangGraph state, read-only tools, evidence tracking, bounded retries.
6. **Remediation:** minimal patch proposals and isolated validation with allowlisted commands.
7. **Human review and UI:** investigation detail, approvals, audit history, draft PR integration.
8. **Hardening:** auth/RBAC, observability, deployment, retention, and end-to-end evaluation.

Deliver one vertical slice at a time. Do not begin autonomous remediation until webhook, evidence, permissions, isolation, and audit paths are validated.
