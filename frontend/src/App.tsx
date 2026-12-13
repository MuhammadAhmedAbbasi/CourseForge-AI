import { useEffect, useState } from "react";
import { apiUrl, fetchHealth } from "./api";
import type { Health } from "./api";

type Connection =
  | { status: "loading" }
  | { status: "connected"; health: Health; checkedAt: string }
  | { status: "error"; message: string };

function Mark({ small = false }: { small?: boolean }) {
  return (
    <span className={`brand-mark ${small ? "small" : ""}`} aria-hidden="true">
      <svg viewBox="0 0 32 32" fill="none">
        <path
          d="M7 9h18M7 16h13M7 23h8"
          stroke="currentColor"
          strokeWidth="3"
        />
        <path d="m20 20 5 3-5 3" stroke="currentColor" strokeWidth="2" />
      </svg>
    </span>
  );
}

export function App() {
  const [connection, setConnection] = useState<Connection>({
    status: "loading",
  });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 8000);
    setConnection({ status: "loading" });
    fetchHealth(controller.signal)
      .then((health) => {
        if (active)
          setConnection({
            status: "connected",
            health,
            checkedAt: new Date().toLocaleTimeString(),
          });
      })
      .catch((error: unknown) => {
        if (active)
          setConnection({
            status: "error",
            message: controller.signal.aborted
              ? "The connection timed out. Check that the backend is running."
              : error instanceof Error
                ? error.message
                : "The API could not be reached.",
          });
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      active = false;
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [attempt]);

  let docsUrl: string | null = null;
  try {
    docsUrl = apiUrl("/api/v1/docs");
  } catch {
    /* Configuration error appears in connection state. */
  }

  return (
    <div className="app-layout">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <a className="brand" href="#main" aria-label="CourseForge AI overview">
          <Mark />
          <span>
            CourseForge <span className="brand-ai">AI</span>
            <small>TECHNICAL COURSE STUDIO</small>
          </span>
        </a>
        <div className="sidebar-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          <a className="nav-item active" href="#main" aria-current="page">
            <span aria-hidden="true">◈</span> Overview{" "}
            <span className="nav-arrow" aria-hidden="true">
              ↗
            </span>
          </a>
        </nav>
        <div className="sidebar-note">
          <span className="outline-dot" aria-hidden="true" /> Local by design
          <p>A considered workspace for building technical courses.</p>
        </div>
        <div className="sidebar-footer">
          <Mark small />
          <span>
            FOUNDATION RELEASE<small>CF-001 · v0.1.0</small>
          </span>
        </div>
      </aside>

      <div className="main-layout">
        <header className="topbar">
          <span>
            <span className="muted">Workspace</span>
            <span className="breadcrumb" aria-hidden="true">
              /
            </span>
            Overview
          </span>
          <span className="release-tag">
            CF-001 <span>Foundation</span>
          </span>
        </header>
        <main id="main" tabIndex={-1}>
          <div className="page-heading">
            <div>
              <p className="eyebrow">YOUR COURSE DEVELOPMENT WORKSPACE</p>
              <h1>A solid place to start.</h1>
            </div>
            <span className="chapter" aria-hidden="true">
              01 / FOUNDATION
            </span>
          </div>
          <p className="intro">
            Technical courses begin with a clear structure. This first release
            establishes the workspace and its connection to your local API.
          </p>

          <section
            className="connection-panel"
            aria-labelledby="connection-heading"
          >
            <div className="connection-top">
              <span className="eyebrow">SYSTEM CONNECTION</span>
              <code>GET /api/v1/health</code>
            </div>
            <div className="connection-content">
              <div
                className={`connection-icon ${connection.status}`}
                aria-hidden="true"
              >
                {connection.status === "connected"
                  ? "↗"
                  : connection.status === "error"
                    ? "!"
                    : "·"}
              </div>
              <div
                className="connection-copy"
                role="status"
                aria-live="polite"
                aria-atomic="true"
              >
                <h2 id="connection-heading">
                  {connection.status === "loading"
                    ? "Connecting to your backend…"
                    : connection.status === "connected"
                      ? "Your backend is connected."
                      : "Let’s reconnect your backend."}
                </h2>
                <p>
                  {connection.status === "loading"
                    ? "Checking the CourseForge API. This may take a moment."
                    : connection.status === "connected"
                      ? "The API process is responding and ready for the next development milestone."
                      : connection.message}
                </p>
                {connection.status === "connected" && (
                  <div className="connection-meta">
                    <span className="status-dot" />
                    API v{connection.health.version}
                    <span aria-hidden="true">/</span>Checked{" "}
                    {connection.checkedAt}
                  </div>
                )}
                {connection.status === "error" && (
                  <p className="recovery">
                    Start the backend, check your API URL and allowed origin,
                    then try again.
                  </p>
                )}
              </div>
              <button
                className="check-button"
                disabled={connection.status === "loading"}
                onClick={() => setAttempt((value) => value + 1)}
              >
                {connection.status === "loading"
                  ? "Checking…"
                  : connection.status === "error"
                    ? "Try again"
                    : "Check again"}
                <span aria-hidden="true">↻</span>
              </button>
            </div>
            <div className="connection-bottom">
              <span>Process health</span>
              <p>
                This check confirms API connectivity. Database, models, and
                execution are outside its scope.
              </p>
            </div>
          </section>

          <section
            className="workspace-section"
            aria-labelledby="workspace-heading"
          >
            <div className="section-heading">
              <h2 id="workspace-heading">The workspace, taking shape.</h2>
              <span className="quiet-tag">FOUNDATION ONLY</span>
            </div>
            <div className="workspace-grid">
              <div className="empty-workspace">
                <div className="paper-icon" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </div>
                <h3>Room for your next course.</h3>
                <p>
                  Course creation and import will arrive in a later milestone.
                  No courses are stored in this release.
                </p>
                <span className="planned-label">
                  Planned · Course management
                </span>
              </div>
              <div className="foundation-list">
                <p className="eyebrow">IN THIS RELEASE</p>
                <div>
                  <span className="list-number">01</span>
                  <div>
                    <h3>A connected application shell</h3>
                    <p>
                      A real health check between this workspace and the API.
                    </p>
                  </div>
                </div>
                <div>
                  <span className="list-number">02</span>
                  <div>
                    <h3>Contracts for what comes next</h3>
                    <p>
                      Versioned schemas for courses, tasks, artifacts, and
                      approvals.
                    </p>
                  </div>
                </div>
                <div>
                  <span className="list-number">03</span>
                  <div>
                    <h3>Clear execution boundaries</h3>
                    <p>
                      Agent orchestration and code execution remain future work.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </section>
          <footer className="content-footer">
            <span>Built for deliberate, verifiable course development.</span>
            {docsUrl && (
              <a href={docsUrl} target="_blank" rel="noreferrer">
                Explore API documentation <span aria-hidden="true">↗</span>
              </a>
            )}
          </footer>
        </main>
      </div>
    </div>
  );
}
