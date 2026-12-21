# System workflow

1. GitHub Actions runs lint, tests, build, and security checks in Escalation Desk.
2. On completion, GitHub sends a signed webhook. The API validates HMAC and delivery ID, then acknowledges quickly and enqueues work.
3. A worker retrieves failed job logs, stores them in Loki, and records run metadata and references in PostgreSQL.
4. Error extraction produces structured events. Classification returns category, confidence, and evidence. Deterministic thresholds route low-confidence cases to general investigation or human triage.
5. LangGraph investigates relevant logs and repository files, then produces a root-cause hypothesis with evidence and uncertainty.
6. A minimal patch proposal is generated in an isolated branch/environment. Allowlisted validation commands run with resource limits.
7. Validation results are recorded. A human reviews and approves the proposal before a draft PR is created. Merge and deployment remain human-controlled.
