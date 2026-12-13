import type { ReactNode } from "react";

interface LayoutProps {
  page: "overview" | "courses" | "course";
  children: ReactNode;
  onNavigate: (hash: string) => void;
}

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

export function Layout({ page, children, onNavigate }: LayoutProps) {
  return (
    <div className="app-layout">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <a
          className="brand"
          href="#overview"
          onClick={() => onNavigate("#overview")}
          aria-label="CourseForge AI overview"
        >
          <Mark />
          <span>
            CourseForge <span className="brand-ai">AI</span>
            <small>TECHNICAL COURSE STUDIO</small>
          </span>
        </a>
        <div className="sidebar-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          <a
            className={`nav-item ${page === "overview" ? "active" : ""}`}
            href="#overview"
            onClick={() => onNavigate("#overview")}
          >
            <span aria-hidden="true">◈</span> Overview{" "}
            <span className="nav-arrow" aria-hidden="true">
              ↗
            </span>
          </a>
          <a
            className={`nav-item ${page === "courses" || page === "course" ? "active" : ""}`}
            href="#courses"
            onClick={() => onNavigate("#courses")}
          >
            <span aria-hidden="true">▦</span> All courses{" "}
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
            FOUNDATION RELEASE<small>CF-002 · v0.2.0</small>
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
            {page === "overview"
              ? "Overview"
              : page === "courses"
                ? "All courses"
                : "Course workspace"}
          </span>
          <span className="release-tag">
            CF-002 <span>Persistent foundation</span>
          </span>
        </header>
        <main id="main" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}
