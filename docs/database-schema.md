# Database schema (target)

Initial relational entities and relationships:

| Entity | Key information |
|---|---|
| users | Dashboard identity and role |
| repositories | GitHub installation and repository identity |
| pipelines | Workflow, run, commit, branch, status and timestamps |
| error_events | Category, confidence, summary, log reference |
| investigations | State, hypothesis, confidence and lifecycle |
| investigation_steps | Ordered node/action, evidence references and outcome |
| remediation_proposals | Base commit, branch, diff reference and status |
| validation_runs | Allowlisted checks, result, duration and output reference |
| approvals | Reviewer, decision, time and comment |
| audit_logs | Actor, action, target, time and correlation ID |

Foreign-key path: repository → pipeline → error event → investigation → steps/proposal → validation → approval. Audit records are append-only. Avoid storing full raw logs in PostgreSQL; retain Loki references and bounded summaries. Define SQLAlchemy models and Alembic migrations when persistence is implemented.
