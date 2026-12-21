# Agent workflow

LangGraph is the target stateful orchestrator. A typed shared state should carry run identity, extracted events, category/confidence, evidence references, hypothesis, proposed diff reference, validation outcome, bounded retry count, and explicit status.

```mermaid
flowchart TD
  A[Failure event] --> B[Extract]
  B --> C[Classify]
  C --> D{Deterministic routing}
  D --> E[Category investigation]
  E --> F[Evidence-based root cause]
  F --> G[Minimal remediation proposal]
  G --> H[Isolated validation]
  H --> I{Passed?}
  I -->|No, bounded retry| E
  I -->|Yes| J[Human approval]
  J --> K[Draft PR]
```

Nodes: extractor, classifier, router, investigator, root-cause, remediation, validator, approval gate. Treat logs and repository files as untrusted and potentially prompt-injected. Tool inputs/outputs must be validated. No automatic merge/deploy. Low confidence, security findings, or exhausted retries stop for human triage.
