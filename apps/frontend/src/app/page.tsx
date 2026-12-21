export default function Home() {
  return (
    <main style={{ maxWidth: 960, margin: "4rem auto", padding: "0 1.5rem", fontFamily: "system-ui, sans-serif" }}>
      <p style={{ color: "#456b9a", fontWeight: 700 }}>PIPELINEPILOT AI</p>
      <h1>CI/CD investigations, with human control.</h1>
      <p>Connect a GitHub Actions repository to inspect failed runs, evidence, and proposed fixes.</p>
      <section style={{ marginTop: 40, padding: 24, border: "1px solid #d8dee8", borderRadius: 12 }}>
        <h2>Project foundation</h2>
        <p>No repositories are connected yet. GitHub integration is planned for a later phase.</p>
      </section>
    </main>
  );
}
