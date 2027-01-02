# PipelinePilot AI UX contract

This file records shared interface behavior. Visual tokens and layout direction live in [DESIGN.md](DESIGN.md).

## Current dashboard states
- API connection starts as “Checking API”, then becomes “API connected” or “API unavailable” in a polite live status region.
- Health checks are read-only and time out after four seconds. Leaving the page aborts the request.
- Empty metrics use an em dash and explanatory text. They never imply a zero count or fabricated data. Unimplemented metrics (`Investigations`, `Awaiting review`) remain em dashes until those phases exist.
- Repository connection stays disabled until automated repository installation flows are added; GitHub App readiness is reported from `/api/dashboard/metrics`. Implemented sections (`Overview`, `Pipeline runs`, `Error events`, `Investigations`, `Agents & LLM`) are interactive navigation items; unimplemented sections (`Remediations`) remain labeled “Soon” and are not interactive links.
- Run and job log excerpts returned by `/api/pipelines/{id}` are treated as untrusted text and displayed in escaped monospace containers.
- Human approval remains required for repository changes; the dashboard must not imply automatic merge or deployment.

## Shared behavior as the product grows
- Use sentence case, stable terms, explicit action labels, visible focus, and native keyboard behavior.
- Every data view must distinguish loading, empty, error, and populated states.
- Preserve filters and navigation context when returning from run or investigation details.
- Show evidence and provenance beside diagnoses and validation claims.
- Treat logs and repository content as untrusted. Never expose model output as an authorized action without policy checks and human review.
