"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type ApiStatus = "checking" | "connected" | "unavailable";
type FeedState = "loading" | "ready" | "error";

interface HealthResponse {
  status?: string;
  service?: string;
  version?: string;
}

interface DashboardMetrics {
  total_runs: number;
  failed_runs: number;
  pending_log_fetches: number;
  error_events_count: number;
  investigations: number | null;
  awaiting_review: number | null;
  github_app_configured: boolean;
  allowed_repository: string | null;
}

interface PipelineRunSummary {
  id: string;
  delivery_id: string;
  repository_full_name: string;
  workflow_run_id: number;
  workflow_name: string;
  run_number: number | null;
  head_branch: string;
  head_sha: string;
  status: string;
  conclusion: string | null;
  html_url: string;
  log_status: string;
  log_error: string | null;
  loki_pushed: boolean;
  jobs_count: number;
  failed_jobs_count: number;
  error_events_count: number;
  created_at: string;
  updated_at: string;
}

interface ErrorEventRecord {
  id: string;
  pipeline_run_id: string;
  pipeline_job_id: string;
  category: string;
  confidence: number;
  severity: string;
  fingerprint: string;
  failed_step: string | null;
  title: string;
  summary: string;
  evidence_lines: Array<{ line_number: number; text: string }>;
  metadata_tags: Record<string, string | number>;
  loki_reference: string | null;
  created_at: string;
}

interface PipelineStepSummary {
  number: number | null;
  name: string;
  status: string;
  conclusion: string | null;
}

interface PipelineJob {
  id: string;
  github_job_id: number;
  name: string;
  status: string;
  conclusion: string | null;
  html_url: string;
  started_at: string | null;
  completed_at: string | null;
  steps_summary: PipelineStepSummary[];
  log_status: string;
  log_excerpt: string | null;
  loki_stream_label: string | null;
}

interface PipelineDetail extends PipelineRunSummary {
  jobs: PipelineJob[];
  error_events: ErrorEventRecord[];
}

interface FixtureInfo {
  name: string;
  description: string;
  repository: string;
  workflow_name: string;
  conclusion: string;
}

interface JobLogStream {
  source: string;
  lines: string[];
  notice: string | null;
}

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

function conclusionTone(conclusion: string | null): string {
  const val = (conclusion ?? "").toLowerCase();
  if (val === "success") return "tone-success";
  if (["failure", "timed_out", "cancelled", "startup_failure", "action_required"].includes(val)) {
    return "tone-failure";
  }
  if (val === "pending" || val === "fetching" || val === "in_progress") return "tone-pending";
  return "tone-info";
}

function logStatusTone(logStatus: string): string {
  if (logStatus === "fetched") return "tone-success";
  if (logStatus === "failed") return "tone-failure";
  if (logStatus === "pending" || logStatus === "fetching" || logStatus === "partial") {
    return "tone-pending";
  }
  return "tone-info";
}

function formatRelativeTime(iso: string): string {
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) return iso;
  const diffSec = Math.max(0, Math.floor((Date.now() - parsed) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  return new Date(parsed).toLocaleDateString();
}

function OrbitTraceEmblem() {
  return (
    <svg width="34" height="34" viewBox="0 0 36 36" fill="none" aria-hidden="true">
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

  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [runs, setRuns] = useState<PipelineRunSummary[]>([]);
  const [fixtures, setFixtures] = useState<FixtureInfo[]>([]);
  const [selectedFixture, setSelectedFixture] = useState<string>("");
  const [replaying, setReplaying] = useState(false);
  const [feedState, setFeedState] = useState<FeedState>("loading");

  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<PipelineDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [syncingRunId, setSyncingRunId] = useState<string | null>(null);
  const [jobStreams, setJobStreams] = useState<Record<string, JobLogStream>>({});
  const [loadingJobStreamId, setLoadingJobStreamId] = useState<string | null>(null);

  const controllerRef = useRef<AbortController | null>(null);

  const loadRunDetail = useCallback(async (pipelineId: string, signal?: AbortSignal) => {
    setDetailLoading(true);
    try {
      const resp = await fetch(`${apiBase}/api/pipelines/${pipelineId}`, {
        signal,
        headers: { Accept: "application/json" },
      });
      if (!resp.ok) throw new Error("Failed to load run details");
      const detail = (await resp.json()) as PipelineDetail;
      if (!signal?.aborted) {
        setSelectedDetail(detail);
      }
    } catch {
      if (!signal?.aborted) {
        setSelectedDetail(null);
      }
    } finally {
      if (!signal?.aborted) {
        setDetailLoading(false);
      }
    }
  }, []);

  const refreshConsole = useCallback(() => {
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
      .then(async (body) => {
        if (controller.signal.aborted) return;
        const elapsed = Math.max(1, Math.round(performance.now() - startedAt));
        if (body.status !== "ok") {
          setApiStatus("unavailable");
          setLatencyMs(null);
          setApiInfo(null);
          setFeedState("error");
          return;
        }

        setApiStatus("connected");
        setLatencyMs(elapsed);
        setApiInfo({
          service: body.service ?? "pipelinepilot-api",
          version: body.version ?? "0.1.0",
        });

        try {
          const [metricsResp, runsResp, fixturesResp] = await Promise.all([
            fetch(`${apiBase}/api/dashboard/metrics`, {
              signal: controller.signal,
              headers: { Accept: "application/json" },
            }),
            fetch(`${apiBase}/api/pipelines?limit=20`, {
              signal: controller.signal,
              headers: { Accept: "application/json" },
            }),
            fetch(`${apiBase}/api/fixtures`, {
              signal: controller.signal,
              headers: { Accept: "application/json" },
            }),
          ]);
          if (controller.signal.aborted) return;
          if (!metricsResp.ok || !runsResp.ok) {
            setFeedState("error");
            return;
          }
          const metricsData = (await metricsResp.json()) as DashboardMetrics;
          const runsData = (await runsResp.json()) as { items: PipelineRunSummary[]; total: number };
          setMetrics(metricsData);
          setRuns(runsData.items);
          if (fixturesResp.ok) {
            const fixturesData = (await fixturesResp.json()) as { items: FixtureInfo[] };
            setFixtures(fixturesData.items);
            if (!selectedFixture && fixturesData.items.length > 0) {
              setSelectedFixture(fixturesData.items[0].name);
            }
          }
          setFeedState("ready");

          if (selectedRunId) {
            void loadRunDetail(selectedRunId, controller.signal);
          }
        } catch {
          if (!controller.signal.aborted) {
            setFeedState("error");
          }
        }
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setApiStatus("unavailable");
        setLatencyMs(null);
        setApiInfo(null);
        setFeedState("error");
      })
      .finally(() => {
        window.clearTimeout(timeout);
      });
  }, [loadRunDetail, selectedFixture, selectedRunId]);

  useEffect(() => {
    refreshConsole();
    return () => {
      controllerRef.current?.abort();
    };
  }, [refreshConsole]);

  const handleSelectRun = (runId: string) => {
    if (selectedRunId === runId) {
      setSelectedRunId(null);
      setSelectedDetail(null);
      return;
    }
    setSelectedRunId(runId);
    setJobStreams({});
    void loadRunDetail(runId);
  };

  const handleSyncRun = async (runId: string) => {
    setSyncingRunId(runId);
    try {
      const resp = await fetch(`${apiBase}/api/pipelines/${runId}/sync`, {
        method: "POST",
        headers: { Accept: "application/json" },
      });
      if (resp.ok) {
        window.setTimeout(() => {
          refreshConsole();
        }, 1200);
      }
    } finally {
      setSyncingRunId(null);
    }
  };

  const handleReplayFixture = async () => {
    if (!selectedFixture || replaying) return;
    setReplaying(true);
    try {
      const resp = await fetch(`${apiBase}/api/fixtures/${selectedFixture}/replay`, {
        method: "POST",
        headers: { Accept: "application/json" },
      });
      if (resp.ok) {
        const created = (await resp.json()) as PipelineRunSummary;
        setSelectedRunId(created.id);
        setJobStreams({});
        refreshConsole();
        void loadRunDetail(created.id);
      }
    } finally {
      setReplaying(false);
    }
  };

  const handleLoadLokiStream = async (pipelineId: string, jobId: string) => {
    setLoadingJobStreamId(jobId);
    try {
      const resp = await fetch(`${apiBase}/api/pipelines/${pipelineId}/logs/${jobId}`, {
        headers: { Accept: "application/json" },
      });
      if (resp.ok) {
        const data = (await resp.json()) as JobLogStream;
        setJobStreams((prev) => ({ ...prev, [jobId]: data }));
      }
    } finally {
      setLoadingJobStreamId(null);
    }
  };

  const statusText = {
    checking: "Checking API",
    connected: "API connected",
    unavailable: "API unavailable",
  }[apiStatus];

  const hasRuns = (metrics?.total_runs ?? 0) > 0;
  const githubAppReady = Boolean(metrics?.github_app_configured);
  const monitoredRepo = metrics?.allowed_repository ?? "Escalation Desk";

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
      badge: githubAppReady ? "Ready" : "Soon",
      state: githubAppReady ? "ready" : "planned",
    },
    {
      num: "03",
      title: "Error extraction",
      detail: "Secret redaction, structured error events, 14d Loki retention.",
      badge: "Ready",
      state: "ready",
    },
    {
      num: "04",
      title: "Triage & sandbox",
      detail: "JEV classification, LangGraph diagnosis, and isolated checks.",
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
              <span>{monitoredRepo}</span>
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
            <span className="crumb-repo">{monitoredRepo}</span>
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
              onClick={refreshConsole}
              disabled={apiStatus === "checking"}
              aria-label="Re-check API health and refresh runs"
            >
              <IconRefresh />
              <span>Refresh</span>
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
                Deterministic webhook ingestion, normalized error event extraction, and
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
                {githubAppReady ? "GitHub App active" : "Connect repository"}
                <span className="soon-chip">{githubAppReady ? "Scoped" : "Soon"}</span>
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
                  <div className="kicker-row">Control plane · Phase 3 logs &amp; events</div>
                  <h2 id="architecture-title">
                    Evidence first, isolated validation, human merge authority
                  </h2>
                  <p id="repo-connect-note">
                    Completed <code>workflow_run</code> events are ingested via GitHub App,
                    redacted and indexed in Loki (14-day retention), and normalized into
                    structured <code>error_events</code>.
                  </p>
                </div>
              </div>

              <div className="endpoint-box" aria-label="Backend endpoint diagnostics">
                <div className="endpoint-row">
                  <span className="endpoint-label">API origin</span>
                  <span className="endpoint-value">{apiBase}</span>
                </div>
                <div className="endpoint-row">
                  <span className="endpoint-label">Extracted events</span>
                  <span className="endpoint-value">
                    {hasRuns ? `${metrics?.error_events_count ?? 0} stored` : "—"}
                  </span>
                </div>
                <div className="endpoint-row">
                  <span className="endpoint-label">GitHub App auth</span>
                  <span className="endpoint-value">
                    {metrics
                      ? metrics.github_app_configured
                        ? "Configured"
                        : "Not configured"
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
              <span className="section-meta">
                {hasRuns
                  ? `${metrics?.total_runs} deliveries · ${metrics?.error_events_count ?? 0} error events`
                  : "Awaiting first connected delivery"}
              </span>
            </div>

            <div className="metric-grid">
              <article className="metric-card">
                <div className="metric-top">
                  <span className="metric-label">Pipeline runs</span>
                  <span className="metric-badge badge-blue" aria-hidden="true">
                    <IconWorkflow />
                  </span>
                </div>
                <div className="metric-value">{hasRuns ? metrics?.total_runs : "—"}</div>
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
                <div className="metric-value">{hasRuns ? metrics?.failed_runs : "—"}</div>
                <div className="metric-caption">
                  Failures with normalized error event extraction
                </div>
              </article>

              <article className="metric-card tone-violet">
                <div className="metric-top">
                  <span className="metric-label">Investigations</span>
                  <span className="metric-badge badge-violet" aria-hidden="true">
                    <IconSearch />
                  </span>
                </div>
                <div className="metric-value">{metrics?.investigations ?? "—"}</div>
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
                <div className="metric-value">{metrics?.awaiting_review ?? "—"}</div>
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
                  <p>Normalized workflow_run deliveries for {monitoredRepo}</p>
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

              {fixtures.length > 0 ? (
                <div className="fixture-bar">
                  <span className="fixture-bar-label">Replayable failure fixtures:</span>
                  <div className="fixture-controls">
                    <select
                      aria-label="Select replayable failure fixture"
                      className="fixture-select"
                      value={selectedFixture}
                      onChange={(e) => setSelectedFixture(e.target.value)}
                    >
                      {fixtures.map((f) => (
                        <option key={f.name} value={f.name}>
                          {f.name} — {f.workflow_name}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="action-btn"
                      disabled={replaying || !selectedFixture}
                      onClick={() => void handleReplayFixture()}
                    >
                      {replaying ? "Replaying..." : "Replay fixture"}
                    </button>
                  </div>
                </div>
              ) : null}

              <div className="table-header-row" aria-hidden="true">
                <span>Workflow / Run</span>
                <span>Branch &amp; SHA</span>
                <span>Conclusion</span>
                <span>Logs &amp; Events</span>
              </div>

              {feedState === "loading" ? (
                <div className="activity-empty">
                  <strong>Loading pipeline runs...</strong>
                  <p>Querying stored GitHub Actions deliveries from {apiBase}.</p>
                </div>
              ) : feedState === "error" ? (
                <div className="activity-empty">
                  <strong>Unable to load pipeline runs</strong>
                  <p>
                    Check that the FastAPI backend and PostgreSQL database are reachable at{" "}
                    <code>{apiBase}</code>.
                  </p>
                </div>
              ) : runs.length === 0 ? (
                <div className="activity-empty">
                  <div className="empty-icon-box" aria-hidden="true">
                    <IconWorkflow />
                  </div>
                  <strong>No workflow deliveries received yet</strong>
                  <p>
                    Trigger a GitHub Actions workflow or replay a built-in fixture above to inspect
                    normalized logs and extracted error events.
                  </p>
                  <div className="empty-endpoint-hint">
                    Health verified at {apiBase}/health
                    {latencyMs !== null ? ` (${latencyMs} ms)` : ""}
                  </div>
                </div>
              ) : (
                <div className="runs-list">
                  {runs.map((run) => (
                    <button
                      key={run.id}
                      type="button"
                      className={`run-row ${selectedRunId === run.id ? "selected" : ""}`}
                      onClick={() => handleSelectRun(run.id)}
                    >
                      <div className="run-primary">
                        <strong>{run.workflow_name}</strong>
                        <span>
                          #{run.run_number ?? run.workflow_run_id} ·{" "}
                          {formatRelativeTime(run.created_at)}
                        </span>
                      </div>

                      <div className="run-branch">
                        <code>{run.head_branch}</code>
                        <span>{run.head_sha.slice(0, 7)}</span>
                      </div>

                      <div className="run-stage-meta">
                        <span className={`status-badge ${conclusionTone(run.conclusion)}`}>
                          {run.conclusion ?? run.status}
                        </span>
                        <span className="run-stage-sub">
                          {run.jobs_count > 0
                            ? `${run.failed_jobs_count}/${run.jobs_count} jobs failed`
                            : "Jobs pending"}
                        </span>
                      </div>

                      <div className="run-stage-meta">
                        <span className={`status-badge ${logStatusTone(run.log_status)}`}>
                          {run.log_status}
                          {run.error_events_count > 0
                            ? ` · ${run.error_events_count} evt`
                            : ""}
                        </span>
                        <span className="run-stage-sub">
                          {run.loki_pushed ? "Indexed in Loki" : "PostgreSQL metadata"}
                        </span>
                      </div>
                    </button>
                  ))}
                </div>
              )}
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
                    <strong>Secret redaction &amp; normalization</strong>
                    <span>
                      GitHub tokens, Bearer headers, and DB passwords are scrubbed before Loki or
                      PostgreSQL persistence.
                    </span>
                  </div>
                </li>

                <li className="guardrail-item">
                  <span className="guardrail-marker" aria-hidden="true">
                    <IconCheck />
                  </span>
                  <div className="guardrail-copy">
                    <strong>Deterministic error extraction</strong>
                    <span>
                      CI logs are parsed into typed, fingerprinted error events without model
                      execution.
                    </span>
                  </div>
                </li>

                <li className="guardrail-item">
                  <span className="guardrail-marker" aria-hidden="true">
                    <IconCheck />
                  </span>
                  <div className="guardrail-copy">
                    <strong>Bounded retention rules</strong>
                    <span>
                      Loki enforces 14-day retention via compactor; PostgreSQL excerpts and events
                      support deterministic purge policies.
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

          {selectedRunId ? (
            <section className="run-detail-panel" aria-label="Selected pipeline run details">
              <div className="detail-header">
                <div className="detail-title">
                  <h3>
                    {selectedDetail
                      ? `${selectedDetail.workflow_name} (#${
                          selectedDetail.run_number ?? selectedDetail.workflow_run_id
                        })`
                      : "Loading run details..."}
                  </h3>
                  <span>
                    {selectedDetail
                      ? `Delivery ${selectedDetail.delivery_id} · ${
                          selectedDetail.head_branch
                        }@${selectedDetail.head_sha.slice(0, 7)}`
                      : `Run ${selectedRunId}`}
                  </span>
                </div>

                <div className="detail-actions">
                  {selectedDetail ? (
                    <a
                      className="action-link"
                      href={selectedDetail.html_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Open on GitHub
                    </a>
                  ) : null}
                  {selectedDetail && !selectedDetail.delivery_id.startsWith("fixture-") ? (
                    <button
                      type="button"
                      className="action-btn"
                      disabled={!githubAppReady || syncingRunId === selectedRunId}
                      onClick={() => void handleSyncRun(selectedRunId)}
                    >
                      <IconRefresh />
                      {syncingRunId === selectedRunId ? "Syncing..." : "Re-sync jobs"}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className="action-btn"
                    onClick={() => {
                      setSelectedRunId(null);
                      setSelectedDetail(null);
                    }}
                  >
                    Close
                  </button>
                </div>
              </div>

              <div className="detail-body">
                {detailLoading && !selectedDetail ? (
                  <p>Loading workflow jobs, extracted events, and log excerpts...</p>
                ) : !selectedDetail ? (
                  <div className="detail-alert">
                    Unable to load job details for this pipeline run.
                  </div>
                ) : (
                  <>
                    {selectedDetail.log_error ? (
                      <div className="detail-alert">
                        <strong>Log ingestion notice:</strong> {selectedDetail.log_error}
                      </div>
                    ) : null}

                    {selectedDetail.error_events.length > 0 ? (
                      <div className="events-section">
                        <h4 className="events-section-title">
                          Extracted error events ({selectedDetail.error_events.length})
                        </h4>
                        {selectedDetail.error_events.map((ev) => (
                          <article key={ev.id} className="event-card">
                            <div className="event-card-top">
                              <div className="event-badges">
                                <span className="event-category">{ev.category}</span>
                                <span className="event-confidence">
                                  confidence {Math.round(ev.confidence * 100)}%
                                </span>
                                {ev.failed_step ? (
                                  <span className="event-confidence">step: {ev.failed_step}</span>
                                ) : null}
                              </div>
                              <span className="event-fingerprint">
                                fp:{ev.fingerprint.slice(0, 12)}
                              </span>
                            </div>

                            <div className="event-title">{ev.title}</div>

                            <div className="event-tags">
                              {Object.entries(ev.metadata_tags).map(([k, v]) => (
                                <span key={k} className="event-tag">
                                  {k}={String(v)}
                                </span>
                              ))}
                              {ev.loki_reference ? (
                                <span className="event-tag">loki={ev.loki_reference}</span>
                              ) : null}
                            </div>
                          </article>
                        ))}
                      </div>
                    ) : null}

                    {selectedDetail.jobs.length === 0 ? (
                      <p>
                        No jobs recorded yet for this run (status:{" "}
                        <code>{selectedDetail.log_status}</code>).
                      </p>
                    ) : (
                      <div className="jobs-stack">
                        {selectedDetail.jobs.map((job) => {
                          const loadedStream = jobStreams[job.id];
                          return (
                            <article key={job.id} className="job-card">
                              <div className="job-card-head">
                                <div className="job-card-title">
                                  <span
                                    className={`status-badge ${conclusionTone(
                                      job.conclusion ?? job.status
                                    )}`}
                                  >
                                    {job.conclusion ?? job.status}
                                  </span>
                                  <strong>{job.name}</strong>
                                </div>

                                <div className="job-meta-tags">
                                  <span>logs: {job.log_status}</span>
                                  {job.loki_stream_label ? (
                                    <button
                                      type="button"
                                      className="action-btn"
                                      disabled={loadingJobStreamId === job.id}
                                      onClick={() =>
                                        void handleLoadLokiStream(selectedDetail.id, job.id)
                                      }
                                    >
                                      {loadingJobStreamId === job.id
                                        ? "Querying Loki..."
                                        : loadedStream
                                          ? `Stream (${loadedStream.source})`
                                          : "Query Loki stream"}
                                    </button>
                                  ) : null}
                                  {job.html_url ? (
                                    <a
                                      href={job.html_url}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                    >
                                      GitHub job ↗
                                    </a>
                                  ) : null}
                                </div>
                              </div>

                              {job.steps_summary.length > 0 ? (
                                <div className="steps-strip">
                                  {job.steps_summary.map((step, idx) => (
                                    <span
                                      key={`${job.id}-step-${step.number ?? idx}`}
                                      className={`step-chip ${
                                        step.conclusion === "failure" ? "step-failed" : ""
                                      }`}
                                    >
                                      {step.number ? `${step.number}. ` : ""}
                                      {step.name} ({step.conclusion ?? step.status})
                                    </span>
                                  ))}
                                </div>
                              ) : null}

                              {loadedStream ? (
                                <div className="log-viewer-wrap">
                                  <div className="log-viewer-label">
                                    <span>
                                      Normalized log stream ({loadedStream.source}) — untrusted
                                      input
                                    </span>
                                    <span>{loadedStream.lines.length} lines</span>
                                  </div>
                                  <pre className="log-pre">{loadedStream.lines.join("\n")}</pre>
                                </div>
                              ) : job.log_excerpt ? (
                                <div className="log-viewer-wrap">
                                  <div className="log-viewer-label">
                                    <span>Untrusted workflow log excerpt (redacted, bounded)</span>
                                    <span>{job.loki_stream_label ?? "PostgreSQL excerpt"}</span>
                                  </div>
                                  <pre className="log-pre">{job.log_excerpt}</pre>
                                </div>
                              ) : null}
                            </article>
                          );
                        })}
                      </div>
                    )}
                  </>
                )}
              </div>
            </section>
          ) : null}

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
