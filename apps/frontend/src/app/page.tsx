"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type ApiStatus = "checking" | "connected" | "unavailable";

interface HealthResponse {
  status?: string;
  service?: string;
  version?: string;
}

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

function OrbitTraceEmblem() {
  return (
    <svg
      width="34"
      height="34"
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
    >
      <ellipse
        cx="18"
        cy="18"
        rx="14"
        ry="7.5"
        transform="rotate(-24 18 18)"
        stroke="#B8C9DA"
        strokeWidth="1.25"
      />
      <ellipse
        cx="18"
        cy="18"
        rx="14"
        ry="7.5"
        transform="rotate(36 18 18)"
        stroke="#CEDAE6"
        strokeWidth="1.25"
      />
      <circle cx="18" cy="18" r="5.5" fill="#172637" />
      <circle cx="18" cy="18" r="2.25" fill="#82B5E0" />
      <circle cx="29" cy="13" r="2.5" fill="#23866C" stroke="#FFFFFF" strokeWidth="1.2" />
      <circle cx="8" cy="23" r="2.25" fill="#3779B9" stroke="#FFFFFF" strokeWidth="1.2" />
    </svg>
  );
}

function BrandMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <path
        d="M15.5 6.5A6.5 6.5 0 1 0 16 12"
        stroke="#82B5E0"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      <circle cx="10" cy="10" r="2.2" fill="#E7EEF4" />
      <circle cx="15.8" cy="6.2" r="2" fill="#23866C" />
    </svg>
  );
}

function IconGrid() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="2" y="2" width="5" height="5" rx="1.2" stroke="currentColor" strokeWidth="1.4" />
      <rect x="9" y="2" width="5" height="5" rx="1.2" stroke="currentColor" strokeWidth="1.4" />
      <rect x="2" y="9" width="5" height="5" rx="1.2" stroke="currentColor" strokeWidth="1.4" />
      <rect x="9" y="9" width="5" height="5" rx="1.2" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

function IconWorkflow() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="4" cy="4" r="2" stroke="currentColor" strokeWidth="1.4" />
      <circle cx="12" cy="12" r="2" stroke="currentColor" strokeWidth="1.4" />
      <path
        d="M6 4h3.5A2.5 2.5 0 0 1 12 6.5V10"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <path d="M4 6v6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function IconSearch() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.4" />
      <path d="M10.5 10.5 14 14" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function IconShieldCheck() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M8 1.8 13 3.8v4c0 3.2-2.1 5.6-5 6.4-2.9-.8-5-3.2-5-6.4v-4l5-2Z"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <path
        d="m5.8 8.1 1.5 1.5 3-3.1"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function IconAlert() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M8 2.4 14 13H2L8 2.4Z"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <path d="M8 6.4v3" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      <circle cx="8" cy="11.2" r="0.7" fill="currentColor" />
    </svg>
  );
}

function IconRefresh() {
  return (
    <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M13.5 8a5.5 5.5 0 1 1-1.4-3.7"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M13.5 2.5v3h-3"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function IconCheck() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="m3.5 8.5 3 3 6-6.5"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function IconLock() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="3.5" y="7" width="9" height="6.5" rx="1.5" stroke="currentColor" strokeWidth="1.4" />
      <path
        d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </svg>
  );
}

export default function Home() {
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [apiInfo, setApiInfo] = useState<{ service: string; version: string } | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  const checkHealth = useCallback(() => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;

    setApiStatus("checking");
    const startedAt = performance.now();
    const timeout = window.setTimeout(() => controller.abort(), 4000);

    fetch(`${apiBase}/health`, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    })
      .then((response) => {
        if (!response.ok) {
          throw new Error("API health request failed");
        }
        return response.json() as Promise<HealthResponse>;
      })
      .then((body) => {
        if (controller.signal.aborted) return;
        const elapsed = Math.max(1, Math.round(performance.now() - startedAt));
        if (body.status === "ok") {
          setApiStatus("connected");
          setLatencyMs(elapsed);
          setApiInfo({
            service: body.service ?? "pipelinepilot-api",
            version: body.version ?? "0.1.0",
          });
        } else {
          setApiStatus("unavailable");
          setLatencyMs(null);
          setApiInfo(null);
        }
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setApiStatus("unavailable");
        setLatencyMs(null);
        setApiInfo(null);
      })
      .finally(() => {
        window.clearTimeout(timeout);
      });
  }, []);

  useEffect(() => {
    checkHealth();
    return () => {
      controllerRef.current?.abort();
    };
  }, [checkHealth]);

  const statusText = {
    checking: "Checking API",
    connected: "API connected",
    unavailable: "API unavailable",
  }[apiStatus];

  const pipelineStages = [
    {
      num: "01",
      title: "Webhook inbox",
      detail: "Signed workflow_run events stored with delivery deduplication.",
      badge: "Ready",
      state: "ready",
    },
    {
      num: "02",
      title: "Log ingestion",
      detail: "GitHub App job log retrieval and Loki stream indexing.",
      badge: "Soon",
      state: "planned",
    },
    {
      num: "03",
      title: "Triage & graph",
      detail: "Deterministic classification and bounded LangGraph diagnosis.",
      badge: "Soon",
      state: "planned",
    },
    {
      num: "04",
      title: "Isolated check",
      detail: "Minimal patch validation inside an allowlisted sandbox.",
      badge: "Soon",
      state: "planned",
    },
    {
      num: "05",
      title: "Human gate",
      detail: "Explicit engineer review required before opening a draft PR.",
      badge: "Policy",
      state: "gate",
    },
  ] as const;

  return (
    <main className="app-shell">
      <aside className="sidebar" aria-label="Primary navigation">
        <a className="brand" href="#overview" aria-label="PipelinePilot AI overview">
          <span className="brand-mark">
            <BrandMark />
          </span>
          <span className="brand-copy">
            <span className="brand-name">
              pipelinepilot<span>.ai</span>
            </span>
            <span className="brand-tag">OPS CONSOLE</span>
          </span>
        </a>

        <div className="rail-section rail-section-workspace">
          <span className="rail-label">Monitored workload</span>
          <div className="workspace-card">
            <span className="workspace-avatar" aria-hidden="true">
              ED
            </span>
            <div className="workspace-meta">
              <strong>Escalation Desk</strong>
              <span>GitHub Actions · Node.js</span>
            </div>
          </div>
        </div>

        <div className="rail-section">
          <span className="rail-label">Navigation</span>
          <nav className="nav-list" aria-label="Workspace">
            <a className="nav-item nav-active" href="#overview" aria-current="page">
              <span className="nav-icon">
                <IconGrid />
              </span>
              Overview
            </a>
            <span className="nav-item nav-disabled">
              <span className="nav-icon">
                <IconWorkflow />
              </span>
              Pipeline runs
              <span className="nav-badge">Soon</span>
            </span>
            <span className="nav-item nav-disabled">
              <span className="nav-icon">
                <IconSearch />
              </span>
              Investigations
              <span className="nav-badge">Soon</span>
            </span>
            <span className="nav-item nav-disabled">
              <span className="nav-icon">
                <IconShieldCheck />
              </span>
              Remediations
              <span className="nav-badge">Soon</span>
            </span>
          </nav>
        </div>

        <div className="sidebar-footer">
          <div className="policy-card">
            <span className="policy-icon" aria-hidden="true">
              <IconCheck />
            </span>
            <div>
              <strong>Human approval gate</strong>
              <p>Proposed patches are never merged or deployed automatically.</p>
            </div>
          </div>

          <div className="env-strip">
            <div className="env-identity">
              <span className="env-dot" aria-hidden="true" />
              <div>
                <strong>Local workspace</strong>
                <span>{apiInfo?.service ?? "pipelinepilot-api"}</span>
              </div>
            </div>
            <span className="env-version">v{apiInfo?.version ?? "0.1.0"}</span>
          </div>
        </div>
      </aside>

      <section className="main-panel" id="overview">
        <header className="topbar">
          <div className="breadcrumbs">
            <span>Workspace</span>
            <span className="crumb-sep" aria-hidden="true">
              /
            </span>
            <strong>Overview</strong>
            <span className="crumb-repo">Escalation Desk</span>
          </div>

          <div className="topbar-controls">
            <div
              className={`connection-pill connection-${apiStatus}`}
              role="status"
              aria-live="polite"
            >
              <span className="connection-dot" aria-hidden="true" />
              <span>{statusText}</span>
              {apiStatus === "connected" && latencyMs !== null ? (
                <span className="latency-tag">{latencyMs} ms</span>
              ) : null}
            </div>

            <button
              type="button"
              className="recheck-btn"
              onClick={checkHealth}
              disabled={apiStatus === "checking"}
              aria-label="Re-check API health"
            >
              <IconRefresh />
              <span>Re-check</span>
            </button>
          </div>
        </header>

        <div className="page-content">
          <section className="page-header">
            <div>
              <div className="eyebrow">
                <span className="eyebrow-pip" aria-hidden="true" />
                Delivery observability
              </div>
              <h1>CI failure triage console</h1>
              <p className="page-subtitle">
                Deterministic webhook ingestion, evidence-backed failure investigations, and
                human-reviewed remediations for Escalation Desk.
              </p>
            </div>

            <div className="header-actions">
              <button
                className="connect-button"
                type="button"
                disabled
                aria-describedby="repo-connect-note"
              >
                <IconLock />
                Connect repository
                <span className="soon-chip">Soon</span>
              </button>
            </div>
          </section>

          <section className="architecture-card" aria-labelledby="architecture-title">
            <div className="architecture-top">
              <div className="architecture-intro">
                <div className="orbit-emblem">
                  <OrbitTraceEmblem />
                </div>
                <div>
                  <div className="kicker-row">Control plane · Phase 2 in progress</div>
                  <h2 id="architecture-title">
                    Evidence first, isolated validation, human merge authority
                  </h2>
                  <p id="repo-connect-note">
                    Signed <code>workflow_run</code> webhooks are accepted and deduplicated in
                    PostgreSQL. GitHub App authentication and job log retrieval are the next
                    integration step before repository connection unlocks.
                  </p>
                </div>
              </div>

              <div className="endpoint-box" aria-label="Backend endpoint diagnostics">
                <div className="endpoint-row">
                  <span className="endpoint-label">API origin</span>
                  <span className="endpoint-value">{apiBase}</span>
                </div>
                <div className="endpoint-row">
                  <span className="endpoint-label">Webhook route</span>
                  <span className="endpoint-value">POST /api/webhooks/github</span>
                </div>
                <div className="endpoint-row">
                  <span className="endpoint-label">Health status</span>
                  <span className="endpoint-value">
                    {apiStatus === "connected"
                      ? `200 OK · ${latencyMs ?? "—"} ms`
                      : statusText}
                  </span>
                </div>
              </div>
            </div>

            <div className="pipeline-rail" role="list" aria-label="Troubleshooting pipeline stages">
              {pipelineStages.map((stage) => (
                <div
                  key={stage.num}
                  role="listitem"
                  className={`stage-step ${
                    stage.state === "ready"
                      ? "stage-ready"
                      : stage.state === "gate"
                        ? "stage-gate"
                        : ""
                  }`}
                >
                  <div className="stage-head">
                    <span className="stage-num">{stage.num}</span>
                    <span className="stage-pill">{stage.badge}</span>
                  </div>
                  <strong>{stage.title}</strong>
                  <p>{stage.detail}</p>
                </div>
              ))}
            </div>
          </section>

          <section aria-label="Pipeline metrics">
            <div className="section-header">
              <h2>Run health</h2>
              <span className="section-meta">Awaiting first connected delivery</span>
            </div>

            <div className="metric-grid">
              <article className="metric-card">
                <div className="metric-top">
                  <span className="metric-label">Pipeline runs</span>
                  <span className="metric-badge badge-blue" aria-hidden="true">
                    <IconWorkflow />
                  </span>
                </div>
                <div className="metric-value" aria-label="No pipeline runs recorded yet">
                  —
                </div>
                <div className="metric-caption">
                  Completed GitHub Actions runs recorded in the inbox
                </div>
              </article>

              <article className="metric-card tone-danger">
                <div className="metric-top">
                  <span className="metric-label">Failed runs</span>
                  <span className="metric-badge badge-danger" aria-hidden="true">
                    <IconAlert />
                  </span>
                </div>
                <div className="metric-value" aria-label="No failed runs recorded yet">
                  —
                </div>
                <div className="metric-caption">
                  Failures queued for log retrieval and classification
                </div>
              </article>

              <article className="metric-card tone-violet">
                <div className="metric-top">
                  <span className="metric-label">Investigations</span>
                  <span className="metric-badge badge-violet" aria-hidden="true">
                    <IconSearch />
                  </span>
                </div>
                <div className="metric-value" aria-label="No investigations recorded yet">
                  —
                </div>
                <div className="metric-caption">
                  Diagnoses grounded in workflow logs and code evidence
                </div>
              </article>

              <article className="metric-card tone-amber">
                <div className="metric-top">
                  <span className="metric-label">Awaiting review</span>
                  <span className="metric-badge badge-amber" aria-hidden="true">
                    <IconShieldCheck />
                  </span>
                </div>
                <div className="metric-value" aria-label="No remediations awaiting review">
                  —
                </div>
                <div className="metric-caption">
                  Validated patch proposals requiring engineer sign-off
                </div>
              </article>
            </div>
          </section>

          <section className="workspace-grid" aria-label="Activity and guardrails">
            <div className="panel-card" aria-labelledby="activity-title">
              <div className="panel-header">
                <div className="panel-title-group">
                  <h2 id="activity-title">Recent pipeline activity</h2>
                  <p>Normalized workflow_run deliveries for Escalation Desk</p>
                </div>
                <span className="listener-badge">
                  <span
                    className={`listener-dot ${
                      apiStatus === "connected"
                        ? "online"
                        : apiStatus === "unavailable"
                          ? "offline"
                          : ""
                    }`}
                    aria-hidden="true"
                  />
                  {apiStatus === "connected"
                    ? "Inbox online"
                    : apiStatus === "checking"
                      ? "Checking API"
                      : "API unreachable"}
                </span>
              </div>

              <div className="table-header-row" aria-hidden="true">
                <span>Workflow / Run</span>
                <span>Branch &amp; SHA</span>
                <span>Stage</span>
                <span>Status</span>
              </div>

              <div className="activity-empty">
                <div className="empty-icon-box" aria-hidden="true">
                  <IconWorkflow />
                </div>
                <strong>No workflow deliveries received yet</strong>
                <p>
                  Once GitHub delivers a signed <code>workflow_run</code> completion event over
                  HTTPS, run metadata and investigation state will appear here.
                </p>
                <div className="empty-endpoint-hint">
                  {apiStatus === "connected"
                    ? `Health endpoint verified at ${apiBase}/health`
                    : apiStatus === "checking"
                      ? `Probing ${apiBase}/health (4s read-only timeout)...`
                      : `Start the FastAPI backend at ${apiBase} to enable local connectivity`}
                </div>
              </div>
            </div>

            <aside className="panel-card" aria-labelledby="guardrails-title">
              <div className="panel-header">
                <div className="panel-title-group">
                  <h2 id="guardrails-title">Operational guardrails</h2>
                  <p>Deterministic controls enforced outside the LLM</p>
                </div>
              </div>

              <ul className="guardrails-list">
                <li className="guardrail-item">
                  <span className="guardrail-marker" aria-hidden="true">
                    <IconCheck />
                  </span>
                  <div className="guardrail-copy">
                    <strong>HMAC-SHA256 &amp; allowlist</strong>
                    <span>
                      Webhooks require a valid signature, 1 MiB size cap, and configured repository
                      match.
                    </span>
                  </div>
                </li>

                <li className="guardrail-item">
                  <span className="guardrail-marker" aria-hidden="true">
                    <IconCheck />
                  </span>
                  <div className="guardrail-copy">
                    <strong>Idempotent PostgreSQL inbox</strong>
                    <span>
                      GitHub delivery IDs are deduplicated atomically on conflict before queuing.
                    </span>
                  </div>
                </li>

                <li className="guardrail-item">
                  <span className="guardrail-marker pending" aria-hidden="true">
                    <IconLock />
                  </span>
                  <div className="guardrail-copy">
                    <strong>Isolated sandbox validation</strong>
                    <span>
                      Proposed fixes will execute only allowlisted checks with bounded resources.
                    </span>
                  </div>
                </li>

                <li className="guardrail-item">
                  <span className="guardrail-marker pending" aria-hidden="true">
                    <IconLock />
                  </span>
                  <div className="guardrail-copy">
                    <strong>Human merge authority</strong>
                    <span>
                      No autonomous merges or deployments. Engineers review evidence and draft PRs.
                    </span>
                  </div>
                </li>
              </ul>
            </aside>
          </section>

          <footer className="page-footer">
            <span>
              PIPELINEPILOT AI · {apiInfo?.service ?? "pipelinepilot-api"} v
              {apiInfo?.version ?? "0.1.0"}
            </span>
            <span className="footer-note">
              <IconShieldCheck />
              Human approval required for all repository changes
            </span>
          </footer>
        </div>
      </section>
    </main>
  );
}
