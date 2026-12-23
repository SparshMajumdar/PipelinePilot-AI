"use client";

import { useEffect, useState } from "react";

type ApiStatus = "checking" | "connected" | "unavailable";
const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export default function Home() {
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");

  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 4000);
    fetch(`${apiBase}/health`, { signal: controller.signal, headers: { Accept: "application/json" } })
      .then((response) => {
        if (!response.ok) throw new Error("API health request failed");
        return response.json() as Promise<{ status?: string }>;
      })
      .then((body) => setApiStatus(body.status === "ok" ? "connected" : "unavailable"))
      .catch(() => setApiStatus("unavailable"))
      .finally(() => window.clearTimeout(timeout));
    return () => { window.clearTimeout(timeout); controller.abort(); };
  }, []);

  const statusText = { checking: "Checking API", connected: "API connected", unavailable: "API unavailable" }[apiStatus];

  return (
    <main className="app-shell">
      <aside className="sidebar" aria-label="Primary navigation">
        <a className="brand" href="#overview" aria-label="PipelinePilot AI overview"><span className="brand-mark" aria-hidden="true">P</span><span>pipelinepilot<span className="brand-ai">.ai</span></span></a>
        <div className="workspace-label">WORKSPACE</div>
        <div className="workspace-switcher"><span className="workspace-avatar">ED</span><span className="workspace-copy"><strong>Escalation Desk</strong><small>GitHub repository</small></span><span className="switcher-chevron" aria-hidden="true">⌄</span></div>
        <nav className="nav-list" aria-label="Workspace">
          <a className="nav-item nav-active" href="#overview" aria-current="page"><span className="nav-icon" aria-hidden="true">◫</span>Overview</a>
          <span className="nav-item nav-muted"><span className="nav-icon" aria-hidden="true">⇄</span>Pipeline runs<span className="nav-soon">SOON</span></span>
          <span className="nav-item nav-muted"><span className="nav-icon" aria-hidden="true">◎</span>Investigations<span className="nav-soon">SOON</span></span>
          <span className="nav-item nav-muted"><span className="nav-icon" aria-hidden="true">◇</span>Remediations<span className="nav-soon">SOON</span></span>
        </nav>
        <div className="sidebar-bottom"><div className="safety-note"><span className="safety-icon" aria-hidden="true">⌑</span><div><strong>Human controlled</strong><p>Changes need your review.</p></div></div><div className="profile"><span className="profile-avatar">SM</span><span className="profile-copy"><strong>Local workspace</strong><small>Development mode</small></span><span className="profile-dots" aria-hidden="true">···</span></div></div>
      </aside>

      <section className="main-panel" id="overview">
        <header className="topbar"><div className="breadcrumbs"><span>Escalation Desk</span><span className="crumb-separator">/</span><strong>Overview</strong></div><div className={`connection-pill connection-${apiStatus}`} role="status" aria-live="polite"><span className="connection-dot" aria-hidden="true" />{statusText}</div></header>
        <div className="page-content">
          <section className="intro-row"><div><div className="eyebrow"><span className="eyebrow-line" />CI/CD CONTROL ROOM</div><h1>Pipeline overview</h1><p className="intro-copy">A clear view of your builds, failures, and the work waiting for your review.</p></div><button className="connect-button" type="button" disabled aria-describedby="connect-help"><span aria-hidden="true">＋</span> Connect repository</button></section>

          <section className="setup-banner" aria-labelledby="setup-title"><div className="setup-art" aria-hidden="true"><span className="orbit orbit-one"/><span className="orbit orbit-two"/><span className="orbit-core">↗</span><span className="orbit-node node-one"/><span className="orbit-node node-two"/><span className="orbit-node node-three"/></div><div className="setup-copy"><div className="setup-kicker">YOUR WORKSPACE IS READY</div><h2 id="setup-title">Bring your first pipeline into view.</h2><p>Connect GitHub Actions to see run history and start evidence-backed failure investigations.</p><span id="connect-help" className="setup-footnote">Repository connection is the next implementation step.</span></div><div className="setup-step"><span className="step-number">01</span><div><strong>Connect GitHub</strong><small>Coming next</small></div><span className="step-arrow" aria-hidden="true">↗</span></div></section>

          <section className="metric-grid" aria-label="Pipeline metrics">
            <article className="metric-card"><div className="metric-head"><span>PIPELINE RUNS</span><span className="metric-icon icon-blue" aria-hidden="true">⇄</span></div><div className="metric-value metric-empty">—</div><div className="metric-caption">No runs received yet</div><div className="metric-rule"><span/></div></article>
            <article className="metric-card"><div className="metric-head"><span>FAILED RUNS</span><span className="metric-icon icon-red" aria-hidden="true">!</span></div><div className="metric-value metric-empty">—</div><div className="metric-caption">Failure history will appear here</div><div className="metric-rule rule-red"><span/></div></article>
            <article className="metric-card"><div className="metric-head"><span>INVESTIGATIONS</span><span className="metric-icon icon-violet" aria-hidden="true">◎</span></div><div className="metric-value metric-empty">—</div><div className="metric-caption">Agent activity, with evidence</div><div className="metric-rule rule-violet"><span/></div></article>
            <article className="metric-card"><div className="metric-head"><span>NEEDS YOUR REVIEW</span><span className="metric-icon icon-amber" aria-hidden="true">◇</span></div><div className="metric-value metric-empty">—</div><div className="metric-caption">You stay in control of changes</div><div className="metric-rule rule-amber"><span/></div></article>
          </section>

          <section className="activity-card" aria-labelledby="activity-title"><div className="activity-heading"><div><div className="section-kicker">MONITOR</div><h2 id="activity-title">Recent pipeline activity</h2></div><span className="activity-range">ALL ACTIVITY <span aria-hidden="true">⌄</span></span></div><div className="activity-empty"><div className="empty-graphic" aria-hidden="true"><span className="empty-ring ring-a"/><span className="empty-ring ring-b"/><span className="empty-center">⌁</span><span className="empty-spark spark-a">✳</span><span className="empty-spark spark-b">·</span></div><strong>Nothing in the queue yet</strong><p>When GitHub sends a workflow event, the run and its status will show up here.</p><span className="activity-hint"><span className={`tiny-status ${apiStatus}`} />{apiStatus === "connected" ? "API is ready for the next integration" : apiStatus === "checking" ? "Checking the API connection…" : "Start the API to enable local connectivity"}</span></div></section>

          <footer className="page-footer"><span>PIPELINEPILOT AI <span className="footer-version">· 0.1.0 foundation</span></span><span className="footer-safety"><span aria-hidden="true">◈</span> No changes are made without your approval</span></footer>
        </div>
      </section>
    </main>
  );
}
