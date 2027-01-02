# Implementation roadmap

0. **Foundation (current):** monorepo, docs, minimal API/UI, local service configuration, baseline CI.
1. **CI foundation:** Escalation Desk already has lint, unit/API/PostgreSQL integration, Docker validation, and release jobs. A separate manual-only workflow now provides reproducible synthetic failures without affecting ordinary CI.
2. **GitHub integration (implemented):** signed `workflow_run` webhook, repository allowlist, PostgreSQL delivery deduplication, `pipeline_runs`/`pipeline_jobs` persistence, GitHub App RS256 authentication, workflow job and failed-log retrieval (with Loki push), and dashboard read endpoints (`/api/pipelines`, `/api/dashboard/metrics`) are implemented.
3. **Logs and events (implemented):** Loki 14-day retention (`compactor` + `retention_period`), ANSI/timestamp normalization, secret redaction, deterministic `error_events` extraction and fingerprinting (`0003_error_events`), Loki stream query fallback, PostgreSQL retention purge policy, and replayable Escalation Desk failure fixtures (`/api/fixtures`, `/api/error-events`).
4. **Classification and routing (implemented):** JEV classifier provider interface (`DeterministicJEVClassifier` + optional `OpenAIJEVClassifier`), 8-case labeled Escalation Desk benchmark (`/api/classification/benchmark`), deterministic confidence threshold & security-gate router, and persisted `classification_decisions` + `investigations` (`0004_classification_routing`).
5. **Investigation (implemented):** centralized Ollama (`qwen2.5-coder:7b`) LLM provider via `langchain-ollama`, backend-controlled versioned prompts (`apps/backend/app/agents/prompts/`), read-only Loki and GitHub App repository/commit tools, stateful LangGraph workflow (Log, Code, Dependency, Infrastructure, Root Cause agents), checkpoint resume/retry, and Phase 5 investigation report APIs/UI (`0005_investigation_engine`).
6. **Remediation (next):** minimal patch proposals and isolated validation with allowlisted commands.
7. **Human review and UI:** investigation detail, approvals, audit history, draft PR integration.
8. **Hardening:** auth/RBAC, observability, deployment, retention, and end-to-end evaluation.

Deliver one vertical slice at a time. Do not begin autonomous remediation until webhook, evidence, permissions, isolation, and audit paths are validated.
