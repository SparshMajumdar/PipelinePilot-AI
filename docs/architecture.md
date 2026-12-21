# Architecture

PipelinePilot AI is a modular monorepo and a separate product from Escalation Desk. Escalation Desk runs its own GitHub Actions checks. PipelinePilot receives run events, obtains logs, persists normalized metadata, and starts a controlled investigation.

```mermaid
flowchart LR
  Repo[Escalation Desk repo] --> CI[GitHub Actions]
  CI -->|signed event| API[FastAPI]
  API --> Queue[Background event processing]
  Queue --> DB[(PostgreSQL metadata)]
  Queue --> Loki[(Loki logs)]
  Queue --> Graph[LangGraph engine]
  Graph --> Evidence[Diagnosis and evidence]
  Evidence --> Patch[Isolated patch proposal]
  Patch --> Validate[Sandboxed CI validation]
  Validate --> Review[Human approval]
  Review --> PR[Draft pull request]
  UI[Next.js dashboard] <--> API
```

Backend owns API contracts, authentication, persistence, and integration adapters. Agent engine owns typed graph state and bounded investigation logic. Frontend renders API data only. A queue isolates webhook response time from long work; choose a durable queue after the initial vertical slice. PostgreSQL holds metadata/history; Loki holds raw logs.

Use provider interfaces for the LLM and GitHub so local development can use fixtures. JEV is a project classifier component name, not an assumed external dependency.
