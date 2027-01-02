"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type ApiStatus = "checking" | "connected" | "unavailable";
type FeedState = "loading" | "ready" | "error";
type ActiveTab = "overview" | "runs" | "events" | "investigations" | "agents";
type RunFilter = "all" | "failed" | "success";
type RouteFilter = "all" | "category_investigation" | "general_investigation" | "human_triage";
type EventCategoryFilter = string;

interface HealthResponse {
  status?: string;
  service?: string;
  version?: string;
}

interface LLMStatusInfo {
  provider: string;
  model: string;
  base_url: string;
  reachable: boolean;
  model_available: boolean;
  error: string | null;
  temperature: number;
  connect_timeout_seconds: number;
  request_timeout_seconds: number;
  max_tokens: number;
  num_ctx: number;
}

interface AgentsStatusInfo {
  prompt_version: string;
  registered_agents: string[];
  read_only_tools: string[];
  auto_run_enabled: boolean;
  state_counts: Record<string, number>;
}

interface DashboardMetrics {
  total_runs: number;
  failed_runs: number;
  pending_log_fetches: number;
  error_events_count: number;
  investigations: number | null;
  awaiting_review: number | null;
  routing_breakdown?: {
    category_investigation: number;
    general_investigation: number;
    human_triage: number;
  };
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
  route: string | null;
  classified_category: string | null;
  classification_confidence: number | null;
  created_at: string;
  updated_at: string;
}

interface ClassificationDecision {
  id: string;
  pipeline_run_id: string;
  provider: string;
  category: string;
  confidence: number;
  security_finding: boolean;
  route: string;
  routing_reason: string;
  rationale: string;
  evidence_event_ids: string[];
  policy_snapshot: Record<string, number>;
  created_at: string;
  updated_at: string;
}

interface InvestigationStep {
  id: string;
  step_order: number;
  agent_name: string;
  status: string;
  summary: string;
  findings: Record<string, unknown>;
  evidence_refs: Array<{ source_type?: string; reference?: string; excerpt?: string }>;
  duration_ms: number | null;
  error_message: string | null;
  created_at: string;
}

interface ProposedChange {
  file_path: string;
  original_snippet?: string;
  proposed_snippet: string;
  rationale: string;
}

interface InvestigationRecord {
  id: string;
  pipeline_run_id: string;
  classification_id: string;
  state: string;
  route: string;
  category: string;
  confidence: number;
  hypothesis: string | null;
  retry_count: number;
  max_retries: number;
  current_node: string | null;
  agent_findings: Record<string, unknown>;
  evidence_references: Array<{ source_type?: string; reference?: string; excerpt?: string }>;
  root_cause: string | null;
  root_cause_confidence: number | null;
  is_confirmed: boolean;
  affected_files: string[];
  proposed_changes: ProposedChange[];
  explanation: string | null;
  validation_recommendations: string[];
  risks: string[];
  model_provider: string | null;
  model_name: string | null;
  prompt_version: string | null;
  execution_duration_ms: number | null;
  error_message: string | null;
  steps?: InvestigationStep[];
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
  classification: ClassificationDecision | null;
  investigation: InvestigationRecord | null;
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

interface BenchmarkReport {
  provider: string;
  total_cases: number;
  passed_cases: number;
  category_accuracy: number;
  route_accuracy: number;
  mean_confidence: number;
  high_threshold: number;
  medium_threshold: number;
  results: Array<{
    case_id: string;
    expected_category: string;
    actual_category: string;
    expected_route: string;
    actual_route: string;
    expected_security_finding: boolean;
    actual_security_finding: boolean;
    confidence: number;
    passed: boolean;
  }>;
}

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const FAILED_SET = new Set([
  "failure",
  "timed_out",
  "cancelled",
  "startup_failure",
  "action_required",
]);

function conclusionTone(conclusion: string | null): string {
  const val = (conclusion ?? "").toLowerCase();
  if (val === "success") return "tone-success";
  if (FAILED_SET.has(val)) return "tone-failure";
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

function routeTone(route: string | null): string {
  if (route === "category_investigation") return "tone-success";
  if (route === "general_investigation") return "tone-pending";
  if (route === "human_triage") return "tone-failure";
  return "tone-info";
}

function investigationStateTone(state: string | null): string {
  if (state === "completed") return "tone-success";
  if (state === "failed" || state === "human_triage") return "tone-failure";
  if (
    state === "pending" ||
    state === "waiting_for_llm" ||
    state === "insufficient_evidence" ||
    state === "running" ||
    state?.startsWith("analyzing_") ||
    state === "synthesizing"
  ) {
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

function IconCpu() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="4" y="4" width="8" height="8" rx="1.4" stroke="currentColor" strokeWidth="1.4" />
      <rect x="6.5" y="6.5" width="3" height="3" rx="0.5" fill="currentColor" />
      <path
        d="M6 1.8v2.2M10 1.8v2.2M6 12v2.2M10 12v2.2M1.8 6H4M1.8 10H4M12 6h2.2M12 10h2.2"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
      />
    </svg>
  );
}

export default function Home() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("overview");
  const [runFilter, setRunFilter] = useState<RunFilter>("all");
  const [routeFilter, setRouteFilter] = useState<RouteFilter>("all");
  const [eventCategoryFilter, setEventCategoryFilter] = useState<EventCategoryFilter>("all");

  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [apiInfo, setApiInfo] = useState<{ service: string; version: string } | null>(null);
  const [llmStatus, setLlmStatus] = useState<LLMStatusInfo | null>(null);
  const [agentsStatus, setAgentsStatus] = useState<AgentsStatusInfo | null>(null);

  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [runs, setRuns] = useState<PipelineRunSummary[]>([]);
  const [errorEvents, setErrorEvents] = useState<ErrorEventRecord[]>([]);
  const [investigations, setInvestigations] = useState<InvestigationRecord[]>([]);
  const [fixtures, setFixtures] = useState<FixtureInfo[]>([]);
  const [selectedFixture, setSelectedFixture] = useState<string>("");
  const [replaying, setReplaying] = useState(false);
  const [feedState, setFeedState] = useState<FeedState>("loading");

  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<PipelineDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [syncingRunId, setSyncingRunId] = useState<string | null>(null);
  const [reclassifyingId, setReclassifyingId] = useState<string | null>(null);
  const [retryingInvId, setRetryingInvId] = useState<string | null>(null);
  const [jobStreams, setJobStreams] = useState<Record<string, JobLogStream>>({});
  const [loadingJobStreamId, setLoadingJobStreamId] = useState<string | null>(null);

  const [benchmark, setBenchmark] = useState<BenchmarkReport | null>(null);
  const [benchmarkLoading, setBenchmarkLoading] = useState(false);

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
          const [metricsResp, runsResp, invResp, fixturesResp, llmResp, eventsResp, agentsResp] =
            await Promise.all([
              fetch(`${apiBase}/api/dashboard/metrics`, {
                signal: controller.signal,
                headers: { Accept: "application/json" },
              }),
              fetch(`${apiBase}/api/pipelines?limit=50`, {
                signal: controller.signal,
                headers: { Accept: "application/json" },
              }),
              fetch(`${apiBase}/api/investigations?limit=50`, {
                signal: controller.signal,
                headers: { Accept: "application/json" },
              }),
              fetch(`${apiBase}/api/fixtures`, {
                signal: controller.signal,
                headers: { Accept: "application/json" },
              }),
              fetch(`${apiBase}/api/llm/status`, {
                signal: controller.signal,
                headers: { Accept: "application/json" },
              }),
              fetch(`${apiBase}/api/error-events?limit=50`, {
                signal: controller.signal,
                headers: { Accept: "application/json" },
              }),
              fetch(`${apiBase}/api/agents/status`, {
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

          if (invResp.ok) {
            const invData = (await invResp.json()) as {
              items: InvestigationRecord[];
              total: number;
            };
            setInvestigations(invData.items);
          }

          if (fixturesResp.ok) {
            const fixturesData = (await fixturesResp.json()) as { items: FixtureInfo[] };
            setFixtures(fixturesData.items);
            if (!selectedFixture && fixturesData.items.length > 0) {
              setSelectedFixture(fixturesData.items[0].name);
            }
          }

          if (llmResp.ok) {
            setLlmStatus((await llmResp.json()) as LLMStatusInfo);
          }

          if (eventsResp.ok) {
            const evData = (await eventsResp.json()) as {
              items: ErrorEventRecord[];
              total: number;
            };
            setErrorEvents(evData.items);
          }

          if (agentsResp.ok) {
            setAgentsStatus((await agentsResp.json()) as AgentsStatusInfo);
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

  const handleOpenInvestigationRun = (pipelineRunId: string) => {
    setSelectedRunId(pipelineRunId);
    setJobStreams({});
    void loadRunDetail(pipelineRunId);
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

  const handleReclassify = async (runId: string) => {
    setReclassifyingId(runId);
    try {
      const resp = await fetch(`${apiBase}/api/pipelines/${runId}/classify`, {
        method: "POST",
        headers: { Accept: "application/json" },
      });
      if (resp.ok) {
        refreshConsole();
        void loadRunDetail(runId);
      }
    } finally {
      setReclassifyingId(null);
    }
  };

  const handleRetryInvestigation = async (invId: string) => {
    setRetryingInvId(invId);
    try {
      const resp = await fetch(`${apiBase}/api/investigations/${invId}/retry`, {
        method: "POST",
        headers: { Accept: "application/json" },
      });
      if (resp.ok) {
        window.setTimeout(() => {
          refreshConsole();
        }, 1500);
      }
    } finally {
      setRetryingInvId(null);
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

  const handleRunBenchmark = async () => {
    if (benchmark) {
      setBenchmark(null);
      return;
    }
    setBenchmarkLoading(true);
    try {
      const resp = await fetch(`${apiBase}/api/classification/benchmark`, {
        headers: { Accept: "application/json" },
      });
      if (resp.ok) {
        setBenchmark((await resp.json()) as BenchmarkReport);
      }
    } finally {
      setBenchmarkLoading(false);
    }
  };

  const statusText = {
    checking: "Checking API",
    connected: "API connected",
    unavailable: "API unavailable",
  }[apiStatus];

  const llmReady = Boolean(llmStatus?.reachable && llmStatus?.model_available);
  const hasRuns = (metrics?.total_runs ?? 0) > 0;
  const githubAppReady = Boolean(metrics?.github_app_configured);
  const monitoredRepo = metrics?.allowed_repository ?? "Escalation Desk";

  const filteredRuns = runs.filter((run) => {
    if (runFilter === "failed") {
      return FAILED_SET.has((run.conclusion ?? "").toLowerCase());
    }
    if (runFilter === "success") {
      return (run.conclusion ?? "").toLowerCase() === "success";
    }
    return true;
  });

  const filteredInvestigations = investigations.filter((inv) => {
    if (routeFilter === "all") return true;
    return inv.route === routeFilter;
  });

  const eventCategories = Array.from(new Set(errorEvents.map((ev) => ev.category)));
  const filteredErrorEvents = errorEvents.filter((ev) => {
    if (eventCategoryFilter === "all") return true;
    return ev.category === eventCategoryFilter;
  });

  const breadcrumbLabel = {
    overview: "Overview",
    runs: "Pipeline runs",
    events: "Error events",
    investigations: "Investigations",
    agents: "Agents & LLM",
  }[activeTab];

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
      title: "Classify & route",
      detail: "JEV classifier interface with deterministic threshold routing.",
      badge: "Ready",
      state: "ready",
    },
    {
      num: "05",
      title: "Root cause AI",
      detail: "LangGraph multi-agent diagnosis & read-only fix proposals.",
      badge: llmReady ? "Ready" : "LLM",
      state: llmReady ? "ready" : "gate",
    },
  ] as const;

  const renderInvestigationReport = (inv: InvestigationRecord) => {
    const canRetry =
      (inv.route === "category_investigation" || inv.route === "general_investigation") &&
      inv.retry_count < inv.max_retries &&
      !inv.state.startsWith("analyzing_") &&
      inv.state !== "running" &&
      inv.state !== "synthesizing";

    const steps = inv.steps ?? [];

    return (
      <section className="ai-report-card" aria-label="AI Root Cause Investigation Report">
        <div className="ai-report-head">
          <div className="event-badges">
            <span className={`status-badge ${investigationStateTone(inv.state)}`}>
              status: {inv.state}
            </span>
            {inv.root_cause_confidence !== null ? (
              <span className="event-confidence">
                confidence {Math.round(inv.root_cause_confidence * 100)}%
              </span>
            ) : null}
            {inv.root_cause ? (
              <span className={`status-badge ${inv.is_confirmed ? "tone-success" : "tone-pending"}`}>
                {inv.is_confirmed ? "confirmed cause" : "hypothesis"}
              </span>
            ) : null}
          </div>

          <div className="detail-actions">
            {canRetry ? (
              <button
                type="button"
                className="action-btn"
                disabled={retryingInvId === inv.id}
                onClick={() => void handleRetryInvestigation(inv.id)}
              >
                <IconRefresh />
                {retryingInvId === inv.id
                  ? "Retrying..."
                  : inv.state === "pending" || inv.state === "waiting_for_llm"
                    ? "Run / Resume AI"
                    : `Retry (${inv.retry_count}/${inv.max_retries})`}
              </button>
            ) : null}
          </div>
        </div>

        <div className="ai-report-body">
          <div className="ai-meta-strip">
            <span>route: {inv.route}</span>
            {inv.model_name ? (
              <span>
                model: {inv.model_provider}/{inv.model_name}
              </span>
            ) : null}
            {inv.prompt_version ? <span>prompts: {inv.prompt_version}</span> : null}
            {inv.execution_duration_ms ? <span>duration: {inv.execution_duration_ms} ms</span> : null}
            <span>
              retries: {inv.retry_count}/{inv.max_retries}
            </span>
            {inv.current_node ? <span>node: {inv.current_node}</span> : null}
          </div>

          {inv.error_message ? (
            <div className="detail-alert">
              <strong>Investigation notice:</strong> {inv.error_message}
            </div>
          ) : null}

          {inv.root_cause ? (
            <div>
              <h4 className="events-section-title">Root cause</h4>
              <p className="ai-root-cause">{inv.root_cause}</p>
              {inv.explanation ? <p className="ai-explanation">{inv.explanation}</p> : null}
            </div>
          ) : null}

          {inv.affected_files.length > 0 ? (
            <div>
              <h4 className="events-section-title">Affected files</h4>
              <div className="event-tags" style={{ marginTop: "6px" }}>
                {inv.affected_files.map((fp) => (
                  <span key={fp} className="event-tag">
                    {fp}
                  </span>
                ))}
              </div>
            </div>
          ) : null}

          {inv.proposed_changes.length > 0 ? (
            <div className="events-section">
              <h4 className="events-section-title">
                Suggested code correction (proposal only · human approval required)
              </h4>
              {inv.proposed_changes.map((chg, idx) => (
                <div key={`${chg.file_path}-${idx}`} className="proposal-card">
                  <div className="proposal-head">
                    <strong>{chg.file_path}</strong>
                    <span className="status-badge tone-pending">Proposal only</span>
                  </div>
                  <p className="agent-step-summary">{chg.rationale}</p>
                  <div className="proposal-diff-grid">
                    {chg.original_snippet ? (
                      <pre className="proposal-pre before">{chg.original_snippet}</pre>
                    ) : null}
                    <pre className="proposal-pre after">{chg.proposed_snippet}</pre>
                  </div>
                </div>
              ))}
            </div>
          ) : null}

          {inv.validation_recommendations.length > 0 || inv.risks.length > 0 ? (
            <div className="two-col-lists">
              {inv.validation_recommendations.length > 0 ? (
                <div>
                  <h4 className="events-section-title">Validation recommendations</h4>
                  <ul className="compact-ul">
                    {inv.validation_recommendations.map((rec, idx) => (
                      <li key={`val-${idx}`}>{rec}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {inv.risks.length > 0 ? (
                <div>
                  <h4 className="events-section-title">Risks &amp; side effects</h4>
                  <ul className="compact-ul">
                    {inv.risks.map((risk, idx) => (
                      <li key={`risk-${idx}`}>{risk}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}

          {steps.length > 0 ? (
            <div className="events-section">
              <h4 className="events-section-title">Agent execution progress ({steps.length})</h4>
              <div className="agents-timeline">
                {steps.map((step) => (
                  <div key={step.id} className="agent-step-card">
                    <div className="agent-step-top">
                      <strong>
                        {step.step_order}. {step.agent_name}
                      </strong>
                      <span className={`status-badge ${investigationStateTone(step.status)}`}>
                        {step.status}
                      </span>
                    </div>
                    <p className="agent-step-summary">{step.summary}</p>
                    {step.duration_ms ? (
                      <span className="run-stage-sub">{step.duration_ms} ms</span>
                    ) : null}
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </section>
    );
  };

  const renderRunDetailPanel = () => {
    if (!selectedRunId) return null;
    return (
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
            {selectedDetail && selectedDetail.conclusion !== "success" ? (
              <button
                type="button"
                className="action-btn"
                disabled={reclassifyingId === selectedRunId}
                onClick={() => void handleReclassify(selectedRunId)}
              >
                {reclassifyingId === selectedRunId ? "Classifying..." : "Re-classify"}
              </button>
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
            <p>Loading workflow jobs, classification decision, AI investigation, and log excerpts...</p>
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

              {selectedDetail.classification ? (
                <div
                  className={`classification-card ${
                    selectedDetail.classification.route === "human_triage"
                      ? "route-triage"
                      : selectedDetail.classification.route === "general_investigation"
                        ? "route-general"
                        : ""
                  }`}
                >
                  <div className="classification-head">
                    <div className="event-badges">
                      <span
                        className={`status-badge ${routeTone(selectedDetail.classification.route)}`}
                      >
                        route: {selectedDetail.classification.route}
                      </span>
                      <span className="event-category">
                        {selectedDetail.classification.category}
                      </span>
                      <span className="event-confidence">
                        confidence {Math.round(selectedDetail.classification.confidence * 100)}%
                      </span>
                      {selectedDetail.classification.security_finding ? (
                        <span className="status-badge tone-failure">security_finding</span>
                      ) : null}
                    </div>
                    <span className="classification-meta">
                      {selectedDetail.classification.provider}
                      {selectedDetail.investigation
                        ? ` · state: ${selectedDetail.investigation.state}`
                        : ""}
                    </span>
                  </div>

                  <p className="classification-rationale">
                    {selectedDetail.classification.rationale}
                  </p>
                  <p className="classification-policy">
                    Policy: {selectedDetail.classification.routing_reason}
                  </p>
                </div>
              ) : null}

              {selectedDetail.investigation
                ? renderInvestigationReport(selectedDetail.investigation)
                : null}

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
                        <span className="event-fingerprint">fp:{ev.fingerprint.slice(0, 12)}</span>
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
                              <a href={job.html_url} target="_blank" rel="noopener noreferrer">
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
                                Normalized log stream ({loadedStream.source}) — untrusted input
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
    );
  };

  return (
    <main className="app-shell">
      <aside className="sidebar" aria-label="Primary navigation">
        <button
          type="button"
          className="brand"
          onClick={() => setActiveTab("overview")}
          aria-label="PipelinePilot AI overview"
          style={{ border: 0, background: "transparent", cursor: "pointer", textAlign: "left" }}
        >
          <span className="brand-mark">
            <BrandMark />
          </span>
          <span className="brand-copy">
            <span className="brand-name">
              pipelinepilot<span>.ai</span>
            </span>
            <span className="brand-tag">OPS CONSOLE</span>
          </span>
        </button>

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
            <button
              type="button"
              className={`nav-item ${activeTab === "overview" ? "nav-active" : ""}`}
              aria-current={activeTab === "overview" ? "page" : undefined}
              onClick={() => setActiveTab("overview")}
            >
              <span className="nav-icon">
                <IconGrid />
              </span>
              Overview
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === "runs" ? "nav-active" : ""}`}
              aria-current={activeTab === "runs" ? "page" : undefined}
              onClick={() => setActiveTab("runs")}
            >
              <span className="nav-icon">
                <IconWorkflow />
              </span>
              Pipeline runs
              {hasRuns ? <span className="nav-count">{metrics?.total_runs}</span> : null}
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === "events" ? "nav-active" : ""}`}
              aria-current={activeTab === "events" ? "page" : undefined}
              onClick={() => setActiveTab("events")}
            >
              <span className="nav-icon">
                <IconAlert />
              </span>
              Error events
              {metrics?.error_events_count ? (
                <span className="nav-count">{metrics.error_events_count}</span>
              ) : null}
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === "investigations" ? "nav-active" : ""}`}
              aria-current={activeTab === "investigations" ? "page" : undefined}
              onClick={() => setActiveTab("investigations")}
            >
              <span className="nav-icon">
                <IconSearch />
              </span>
              Investigations
              {metrics?.investigations ? (
                <span className="nav-count">{metrics.investigations}</span>
              ) : null}
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === "agents" ? "nav-active" : ""}`}
              aria-current={activeTab === "agents" ? "page" : undefined}
              onClick={() => setActiveTab("agents")}
            >
              <span className="nav-icon">
                <IconCpu />
              </span>
              Agents &amp; LLM
              {llmStatus ? (
                <span className={`nav-count ${llmReady ? "ok" : "off"}`}>
                  {llmReady ? "ready" : "offline"}
                </span>
              ) : null}
            </button>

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
              <span
                className={`env-dot ${
                  apiStatus === "connected"
                    ? "online"
                    : apiStatus === "unavailable"
                      ? "offline"
                      : ""
                }`}
                aria-hidden="true"
              />
              <div>
                <strong>Local workspace</strong>
                <span>{apiInfo?.service ?? "pipelinepilot-api"}</span>
              </div>
            </div>
            <span className="env-version">Ph5 · v{apiInfo?.version ?? "0.1.0"}</span>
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
            <strong>{breadcrumbLabel}</strong>
            <span className="crumb-repo">{monitoredRepo}</span>
          </div>

          <div className="topbar-controls">
            {llmStatus ? (
              <div
                className={`connection-pill ${
                  llmReady ? "connection-connected" : "connection-unavailable"
                }`}
                title={llmStatus.error ?? `Ollama ${llmStatus.model} at ${llmStatus.base_url}`}
              >
                <span className="connection-dot" aria-hidden="true" />
                <span>
                  {llmStatus.model} · {llmReady ? "ready" : "offline"}
                </span>
              </div>
            ) : null}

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
          {activeTab === "overview" ? (
            <>
              <section className="page-header">
                <div>
                  <div className="eyebrow">
                    <span className="eyebrow-pip" aria-hidden="true" />
                    Delivery observability
                  </div>
                  <h1>CI failure triage console</h1>
                  <p className="page-subtitle">
                    Deterministic webhook ingestion, JEV routing, LangGraph root-cause
                    investigations, and human-reviewed proposals for Escalation Desk.
                  </p>
                </div>

                <div className="header-actions">
                  <button
                    type="button"
                    className="action-btn"
                    disabled={apiStatus !== "connected" || benchmarkLoading}
                    onClick={() => void handleRunBenchmark()}
                  >
                    {benchmarkLoading
                      ? "Running benchmark..."
                      : benchmark
                        ? "Hide JEV benchmark"
                        : "Run JEV benchmark"}
                  </button>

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

              {benchmark ? (
                <section className="benchmark-panel" aria-label="JEV labeled fixture benchmark">
                  <div className="panel-header">
                    <div className="panel-title-group">
                      <h2>JEV Labeled Fixture Benchmark ({benchmark.provider})</h2>
                      <p>
                        Thresholds: high &ge; {benchmark.high_threshold.toFixed(2)}, medium &ge;{" "}
                        {benchmark.medium_threshold.toFixed(2)}
                      </p>
                    </div>
                    <div className="benchmark-summary">
                      <span className="status-badge tone-success">
                        {benchmark.passed_cases}/{benchmark.total_cases} passed
                      </span>
                      <span>Cat acc: {Math.round(benchmark.category_accuracy * 100)}%</span>
                      <span>Route acc: {Math.round(benchmark.route_accuracy * 100)}%</span>
                    </div>
                  </div>
                  <table className="benchmark-table">
                    <thead>
                      <tr>
                        <th>Case</th>
                        <th>Expected Category</th>
                        <th>Actual Category</th>
                        <th>Expected Route</th>
                        <th>Actual Route</th>
                        <th>Confidence</th>
                        <th>Result</th>
                      </tr>
                    </thead>
                    <tbody>
                      {benchmark.results.map((r) => (
                        <tr key={r.case_id}>
                          <td>{r.case_id}</td>
                          <td>{r.expected_category}</td>
                          <td>{r.actual_category}</td>
                          <td>{r.expected_route}</td>
                          <td>{r.actual_route}</td>
                          <td>{Math.round(r.confidence * 100)}%</td>
                          <td>
                            <span
                              className={`status-badge ${r.passed ? "tone-success" : "tone-failure"}`}
                            >
                              {r.passed ? "pass" : "fail"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              ) : null}

              <section className="architecture-card" aria-labelledby="architecture-title">
                <div className="architecture-top">
                  <div className="architecture-intro">
                    <div className="orbit-emblem">
                      <OrbitTraceEmblem />
                    </div>
                    <div>
                      <div className="kicker-row">
                        Control plane · Phase 5 agentic root cause investigation
                      </div>
                      <h2 id="architecture-title">
                        Evidence first, read-only agent analysis, human merge authority
                      </h2>
                      <p id="repo-connect-note">
                        Eligible classified failures run through LangGraph specialists (Log, Code,
                        Dependency, Infrastructure, Root Cause) powered by{" "}
                        <code>{llmStatus?.model ?? "qwen2.5-coder:7b"}</code>.
                      </p>
                    </div>
                  </div>

                  <div className="endpoint-box" aria-label="Backend endpoint diagnostics">
                    <div className="endpoint-row">
                      <span className="endpoint-label">LLM runtime</span>
                      <span className="endpoint-value">
                        {llmStatus
                          ? `${llmStatus.provider} · ${llmStatus.model} (${
                              llmReady ? "online" : "offline"
                            })`
                          : statusText}
                      </span>
                    </div>
                    <div className="endpoint-row">
                      <span className="endpoint-label">Routing breakdown</span>
                      <span className="endpoint-value">
                        {metrics?.routing_breakdown
                          ? `cat:${metrics.routing_breakdown.category_investigation} · gen:${metrics.routing_breakdown.general_investigation} · triage:${metrics.routing_breakdown.human_triage}`
                          : "—"}
                      </span>
                    </div>
                    <div className="endpoint-row">
                      <span className="endpoint-label">GitHub App auth</span>
                      <span className="endpoint-value">
                        {metrics
                          ? metrics.github_app_configured
                            ? "Configured (read-only)"
                            : "Not configured"
                          : statusText}
                      </span>
                    </div>
                  </div>
                </div>

                <div
                  className="pipeline-rail"
                  role="list"
                  aria-label="Troubleshooting pipeline stages"
                >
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
                      ? `${metrics?.total_runs} deliveries · ${
                          metrics?.error_events_count ?? 0
                        } error events`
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
                      Root cause investigations grounded in logs and code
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
                    <span>JEV Route &amp; Logs</span>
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
                        Trigger a GitHub Actions workflow or replay a built-in fixture above to
                        inspect JEV classification, LangGraph analysis, and root-cause proposals.
                      </p>
                      <div className="empty-endpoint-hint">
                        Health verified at {apiBase}/health
                        {latencyMs !== null ? ` (${latencyMs} ms)` : ""}
                      </div>
                    </div>
                  ) : (
                    <div className="runs-list">
                      {runs.slice(0, 10).map((run) => (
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
                            {run.route ? (
                              <>
                                <span className={`status-badge ${routeTone(run.route)}`}>
                                  {run.route}
                                </span>
                                <span className="run-stage-sub">
                                  {run.classified_category} (
                                  {Math.round((run.classification_confidence ?? 0) * 100)}%)
                                </span>
                              </>
                            ) : (
                              <>
                                <span className={`status-badge ${logStatusTone(run.log_status)}`}>
                                  {run.log_status}
                                </span>
                                <span className="run-stage-sub">
                                  {run.loki_pushed ? "Indexed in Loki" : "PostgreSQL metadata"}
                                </span>
                              </>
                            )}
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
                        <strong>Read-only investigation tools</strong>
                        <span>
                          LangGraph agents read Loki logs and GitHub files/commits only; zero branch
                          writes or shell execution.
                        </span>
                      </div>
                    </li>

                    <li className="guardrail-item">
                      <span className="guardrail-marker" aria-hidden="true">
                        <IconCheck />
                      </span>
                      <div className="guardrail-copy">
                        <strong>Prompt-injection isolation</strong>
                        <span>
                          System prompts are backend-controlled; logs and code are wrapped as
                          untrusted data with secret redaction.
                        </span>
                      </div>
                    </li>

                    <li className="guardrail-item">
                      <span className="guardrail-marker" aria-hidden="true">
                        <IconCheck />
                      </span>
                      <div className="guardrail-copy">
                        <strong>Security &amp; confidence gates</strong>
                        <span>
                          Security signals and low-confidence failures route directly to human
                          triage without agent execution.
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
                          All generated code fixes are stored as reviewable proposals only.
                        </span>
                      </div>
                    </li>
                  </ul>
                </aside>
              </section>

              {renderRunDetailPanel()}
            </>
          ) : activeTab === "runs" ? (
            <>
              <section className="page-header">
                <div>
                  <div className="eyebrow">
                    <span className="eyebrow-pip" aria-hidden="true" />
                    GitHub Actions inbox
                  </div>
                  <h1>Pipeline runs</h1>
                  <p className="page-subtitle">
                    Inspect completed workflow deliveries, job logs, Loki streams, and AI root
                    cause proposals.
                  </p>
                </div>

                <div className="filter-tabs" role="group" aria-label="Filter runs by conclusion">
                  {(["all", "failed", "success"] as const).map((filterKey) => (
                    <button
                      key={filterKey}
                      type="button"
                      className={`filter-tab ${runFilter === filterKey ? "active" : ""}`}
                      onClick={() => setRunFilter(filterKey)}
                    >
                      {filterKey}
                    </button>
                  ))}
                </div>
              </section>

              <section className="panel-card">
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
                  <span>JEV Route &amp; Logs</span>
                </div>

                {feedState === "loading" ? (
                  <div className="activity-empty">
                    <strong>Loading pipeline runs...</strong>
                  </div>
                ) : filteredRuns.length === 0 ? (
                  <div className="activity-empty">
                    <strong>No pipeline runs match filter &ldquo;{runFilter}&rdquo;</strong>
                    <p>Switch filters or replay a fixture above to inspect run details.</p>
                  </div>
                ) : (
                  <div className="runs-list">
                    {filteredRuns.map((run) => (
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
                          {run.route ? (
                            <>
                              <span className={`status-badge ${routeTone(run.route)}`}>
                                {run.route}
                              </span>
                              <span className="run-stage-sub">
                                {run.classified_category} (
                                {Math.round((run.classification_confidence ?? 0) * 100)}%)
                              </span>
                            </>
                          ) : (
                            <>
                              <span className={`status-badge ${logStatusTone(run.log_status)}`}>
                                {run.log_status}
                              </span>
                              <span className="run-stage-sub">
                                {run.loki_pushed ? "Indexed in Loki" : "PostgreSQL metadata"}
                              </span>
                            </>
                          )}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </section>

              {renderRunDetailPanel()}
            </>
          ) : activeTab === "events" ? (
            <>
              <section className="page-header">
                <div>
                  <div className="eyebrow">
                    <span className="eyebrow-pip" aria-hidden="true" />
                    Log normalization &amp; extraction
                  </div>
                  <h1>Error events</h1>
                  <p className="page-subtitle">
                    Normalized, secret-redacted failure events extracted deterministically from
                    failed job logs and linked to Loki streams.
                  </p>
                </div>

                <div className="filter-tabs" role="group" aria-label="Filter by error category">
                  {["all", ...eventCategories].map((cat) => (
                    <button
                      key={cat}
                      type="button"
                      className={`filter-tab ${eventCategoryFilter === cat ? "active" : ""}`}
                      onClick={() => setEventCategoryFilter(cat)}
                    >
                      {cat}
                    </button>
                  ))}
                </div>
              </section>

              <section className="panel-card">
                <div className="panel-header">
                  <div className="panel-title-group">
                    <h2>Extracted events ({filteredErrorEvents.length})</h2>
                    <p>Click any event to inspect its parent pipeline run, logs, and AI diagnosis</p>
                  </div>
                </div>

                <div className="table-header-row" aria-hidden="true">
                  <span>Title &amp; Step</span>
                  <span>Category &amp; Fingerprint</span>
                  <span>Confidence</span>
                  <span>Loki &amp; Time</span>
                </div>

                {filteredErrorEvents.length === 0 ? (
                  <div className="activity-empty">
                    <strong>No extracted error events yet</strong>
                    <p>
                      Failed GitHub Actions workflows or replayed fixtures produce structured error
                      events here.
                    </p>
                  </div>
                ) : (
                  <div className="runs-list">
                    {filteredErrorEvents.map((ev) => (
                      <button
                        key={ev.id}
                        type="button"
                        className={`run-row ${selectedRunId === ev.pipeline_run_id ? "selected" : ""}`}
                        onClick={() => handleOpenInvestigationRun(ev.pipeline_run_id)}
                      >
                        <div className="run-primary">
                          <strong>{ev.title}</strong>
                          <span>{ev.failed_step ?? "Workflow job failure"}</span>
                        </div>

                        <div className="run-branch">
                          <span className="event-category">{ev.category}</span>
                          <span>fp:{ev.fingerprint.slice(0, 12)}</span>
                        </div>

                        <div className="run-stage-meta">
                          <strong>{Math.round(ev.confidence * 100)}%</strong>
                          <span className="run-stage-sub">{ev.severity}</span>
                        </div>

                        <div className="run-stage-meta">
                          <span className={`status-badge ${ev.loki_reference ? "tone-success" : "tone-info"}`}>
                            {ev.loki_reference ? "Loki linked" : "PostgreSQL"}
                          </span>
                          <span className="run-stage-sub">
                            {formatRelativeTime(ev.created_at)}
                          </span>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </section>

              {renderRunDetailPanel()}
            </>
          ) : activeTab === "agents" ? (
            <>
              <section className="page-header">
                <div>
                  <div className="eyebrow">
                    <span className="eyebrow-pip" aria-hidden="true" />
                    LangGraph &amp; local Ollama runtime
                  </div>
                  <h1>Agents &amp; LLM runtime</h1>
                  <p className="page-subtitle">
                    Read-only investigation agents, versioned backend prompts, and local Ollama
                    health configuration.
                  </p>
                </div>

                <div className="header-actions">
                  <button
                    type="button"
                    className="action-btn"
                    disabled={apiStatus !== "connected" || benchmarkLoading}
                    onClick={() => void handleRunBenchmark()}
                  >
                    {benchmarkLoading
                      ? "Running benchmark..."
                      : benchmark
                        ? "Hide JEV benchmark"
                        : "Run JEV benchmark"}
                  </button>
                </div>
              </section>

              <section className="workspace-grid">
                <div className="panel-card">
                  <div className="panel-header">
                    <div className="panel-title-group">
                      <h2>LLM Runtime ({llmStatus?.provider ?? "ollama"})</h2>
                      <p>Host runtime connectivity and bounded 16 GB RAM limits</p>
                    </div>
                    <span
                      className={`status-badge ${llmReady ? "tone-success" : "tone-failure"}`}
                    >
                      {llmReady ? "Model ready" : "Unavailable"}
                    </span>
                  </div>

                  <div className="detail-body">
                    {llmStatus?.error ? (
                      <div className="detail-alert">{llmStatus.error}</div>
                    ) : null}
                    <div className="endpoint-box" style={{ borderLeft: 0, borderRadius: "6px" }}>
                      <div className="endpoint-row">
                        <span className="endpoint-label">Model</span>
                        <span className="endpoint-value">{llmStatus?.model ?? "qwen2.5-coder:7b"}</span>
                      </div>
                      <div className="endpoint-row">
                        <span className="endpoint-label">Base URL</span>
                        <span className="endpoint-value">{llmStatus?.base_url ?? "—"}</span>
                      </div>
                      <div className="endpoint-row">
                        <span className="endpoint-label">Context / Max tokens</span>
                        <span className="endpoint-value">
                          {llmStatus
                            ? `num_ctx=${llmStatus.num_ctx} · max_tokens=${llmStatus.max_tokens}`
                            : "—"}
                        </span>
                      </div>
                      <div className="endpoint-row">
                        <span className="endpoint-label">Timeouts / Temp</span>
                        <span className="endpoint-value">
                          {llmStatus
                            ? `connect=${llmStatus.connect_timeout_seconds}s · request=${llmStatus.request_timeout_seconds}s · temp=${llmStatus.temperature}`
                            : "—"}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="panel-card">
                  <div className="panel-header">
                    <div className="panel-title-group">
                      <h2>LangGraph Agents</h2>
                      <p>
                        Prompt version: {agentsStatus?.prompt_version ?? "—"} · Auto-run:{" "}
                        {agentsStatus?.auto_run_enabled ? "enabled" : "disabled"}
                      </p>
                    </div>
                  </div>

                  <div className="detail-body">
                    <div>
                      <h4 className="events-section-title">Registered specialist agents</h4>
                      <div className="event-tags" style={{ marginTop: "6px" }}>
                        {(agentsStatus?.registered_agents ?? []).map((ag) => (
                          <span key={ag} className="event-category">
                            {ag}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div>
                      <h4 className="events-section-title">Allowlisted read-only tools</h4>
                      <div className="event-tags" style={{ marginTop: "6px" }}>
                        {(agentsStatus?.read_only_tools ?? []).map((tool) => (
                          <span key={tool} className="event-tag">
                            {tool}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div>
                      <h4 className="events-section-title">Investigations by state</h4>
                      <div className="event-tags" style={{ marginTop: "6px" }}>
                        {Object.entries(agentsStatus?.state_counts ?? {}).length > 0 ? (
                          Object.entries(agentsStatus?.state_counts ?? {}).map(([st, cnt]) => (
                            <span key={st} className={`status-badge ${investigationStateTone(st)}`}>
                              {st}: {cnt}
                            </span>
                          ))
                        ) : (
                          <span className="event-tag">No investigations yet</span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              </section>

              {benchmark ? (
                <section className="benchmark-panel" aria-label="JEV labeled fixture benchmark">
                  <div className="panel-header">
                    <div className="panel-title-group">
                      <h2>JEV Labeled Fixture Benchmark ({benchmark.provider})</h2>
                      <p>
                        Thresholds: high &ge; {benchmark.high_threshold.toFixed(2)}, medium &ge;{" "}
                        {benchmark.medium_threshold.toFixed(2)}
                      </p>
                    </div>
                    <div className="benchmark-summary">
                      <span className="status-badge tone-success">
                        {benchmark.passed_cases}/{benchmark.total_cases} passed
                      </span>
                      <span>Cat acc: {Math.round(benchmark.category_accuracy * 100)}%</span>
                      <span>Route acc: {Math.round(benchmark.route_accuracy * 100)}%</span>
                    </div>
                  </div>
                  <table className="benchmark-table">
                    <thead>
                      <tr>
                        <th>Case</th>
                        <th>Expected Category</th>
                        <th>Actual Category</th>
                        <th>Expected Route</th>
                        <th>Actual Route</th>
                        <th>Confidence</th>
                        <th>Result</th>
                      </tr>
                    </thead>
                    <tbody>
                      {benchmark.results.map((r) => (
                        <tr key={r.case_id}>
                          <td>{r.case_id}</td>
                          <td>{r.expected_category}</td>
                          <td>{r.actual_category}</td>
                          <td>{r.expected_route}</td>
                          <td>{r.actual_route}</td>
                          <td>{Math.round(r.confidence * 100)}%</td>
                          <td>
                            <span
                              className={`status-badge ${r.passed ? "tone-success" : "tone-failure"}`}
                            >
                              {r.passed ? "pass" : "fail"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              ) : null}
            </>
          ) : (
            <>
              <section className="page-header">
                <div>
                  <div className="eyebrow">
                    <span className="eyebrow-pip" aria-hidden="true" />
                    LangGraph root cause engine
                  </div>
                  <h1>Investigations queue</h1>
                  <p className="page-subtitle">
                    Failures routed by JEV into multi-agent root-cause diagnosis or human triage.
                  </p>
                </div>

                <div className="header-actions">
                  <button
                    type="button"
                    className="action-btn"
                    disabled={apiStatus !== "connected" || benchmarkLoading}
                    onClick={() => void handleRunBenchmark()}
                  >
                    {benchmarkLoading
                      ? "Running benchmark..."
                      : benchmark
                        ? "Hide JEV benchmark"
                        : "Run JEV benchmark"}
                  </button>
                </div>
              </section>

              {benchmark ? (
                <section className="benchmark-panel" aria-label="JEV labeled fixture benchmark">
                  <div className="panel-header">
                    <div className="panel-title-group">
                      <h2>JEV Labeled Fixture Benchmark ({benchmark.provider})</h2>
                      <p>
                        Thresholds: high &ge; {benchmark.high_threshold.toFixed(2)}, medium &ge;{" "}
                        {benchmark.medium_threshold.toFixed(2)}
                      </p>
                    </div>
                    <div className="benchmark-summary">
                      <span className="status-badge tone-success">
                        {benchmark.passed_cases}/{benchmark.total_cases} passed
                      </span>
                      <span>Cat acc: {Math.round(benchmark.category_accuracy * 100)}%</span>
                      <span>Route acc: {Math.round(benchmark.route_accuracy * 100)}%</span>
                    </div>
                  </div>
                  <table className="benchmark-table">
                    <thead>
                      <tr>
                        <th>Case</th>
                        <th>Expected Category</th>
                        <th>Actual Category</th>
                        <th>Expected Route</th>
                        <th>Actual Route</th>
                        <th>Confidence</th>
                        <th>Result</th>
                      </tr>
                    </thead>
                    <tbody>
                      {benchmark.results.map((r) => (
                        <tr key={r.case_id}>
                          <td>{r.case_id}</td>
                          <td>{r.expected_category}</td>
                          <td>{r.actual_category}</td>
                          <td>{r.expected_route}</td>
                          <td>{r.actual_route}</td>
                          <td>{Math.round(r.confidence * 100)}%</td>
                          <td>
                            <span
                              className={`status-badge ${r.passed ? "tone-success" : "tone-failure"}`}
                            >
                              {r.passed ? "pass" : "fail"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              ) : null}

              <section className="panel-card">
                <div className="panel-header">
                  <div className="panel-title-group">
                    <h2>Routed failures ({filteredInvestigations.length})</h2>
                    <p>Click any investigation row to view agent findings, proposals &amp; logs</p>
                  </div>

                  <div className="filter-tabs" role="group" aria-label="Filter by deterministic route">
                    {(
                      [
                        "all",
                        "category_investigation",
                        "general_investigation",
                        "human_triage",
                      ] as const
                    ).map((rk) => (
                      <button
                        key={rk}
                        type="button"
                        className={`filter-tab ${routeFilter === rk ? "active" : ""}`}
                        onClick={() => setRouteFilter(rk)}
                      >
                        {rk}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="table-header-row" aria-hidden="true">
                  <span>Category &amp; ID</span>
                  <span>Deterministic route</span>
                  <span>Confidence</span>
                  <span>AI Investigation State</span>
                </div>

                {filteredInvestigations.length === 0 ? (
                  <div className="activity-empty">
                    <strong>No routed investigations yet</strong>
                    <p>
                      Failed GitHub runs or replayed failure fixtures automatically create a
                      classified investigation record here.
                    </p>
                  </div>
                ) : (
                  <div className="runs-list">
                    {filteredInvestigations.map((inv) => (
                      <button
                        key={inv.id}
                        type="button"
                        className={`run-row ${selectedRunId === inv.pipeline_run_id ? "selected" : ""}`}
                        onClick={() => handleOpenInvestigationRun(inv.pipeline_run_id)}
                      >
                        <div className="run-primary">
                          <strong>{inv.category}</strong>
                          <span>inv:{inv.id.slice(0, 8)}</span>
                        </div>
                        <div>
                          <span className={`status-badge ${routeTone(inv.route)}`}>{inv.route}</span>
                        </div>
                        <div className="run-stage-meta">
                          <strong>
                            {Math.round((inv.root_cause_confidence ?? inv.confidence) * 100)}%
                          </strong>
                          <span className="run-stage-sub">
                            {inv.root_cause ? (inv.is_confirmed ? "Confirmed" : "Hypothesis") : "JEV"}
                          </span>
                        </div>
                        <div className="run-stage-meta">
                          <span className={`status-badge ${investigationStateTone(inv.state)}`}>
                            {inv.state}
                          </span>
                          <span className="run-stage-sub">
                            {formatRelativeTime(inv.updated_at)}
                          </span>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </section>

              {renderRunDetailPanel()}
            </>
          )}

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
