# Security design

- GitHub App with repository-scoped, least-privilege permissions; separate read and write capabilities.
- Verify webhook HMAC against raw request bytes; reject invalid signatures and oversized payloads, deduplicate delivery IDs in PostgreSQL, and enforce the configured repository allowlist.
- Store secrets outside source control; never expose production credentials to an agent or validation job.
- Treat code, workflow files, issue text, and logs as hostile input, including prompt injection.
- Give investigation tools read-only access. Patch writes require an explicit capability and isolated workspace.
- Never pass model-produced shell text directly to a shell. Use a fixed allowlist of validation commands in a sandbox with network and resource controls.
- Require a human decision before draft PR creation where write access is involved; never auto-merge or deploy.
- Record tool calls, approvals, and state transitions in an auditable history.
- Scope tokens, redact sensitive output, and define retention for logs and investigation data.
- System prompts live in backend source (`apps/backend/app/agents/prompts/`) and cannot be edited or submitted by users; there is no user-facing chatbot or arbitrary prompt input.
- Note on current auth boundary: Phase 8 user authentication/RBAC is not yet implemented; do not expose Phase 1–5 API endpoints publicly without placing them behind authenticated reverse-proxy/RBAC controls.
