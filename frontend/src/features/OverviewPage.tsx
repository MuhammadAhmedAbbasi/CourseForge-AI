import { useCallback, useEffect, useState } from "react";
import { fetchHealth, getCourseStats, listCourses } from "../api";
import type { Health } from "../api";
import type { Course, CourseStats } from "../types";

interface OverviewPageProps {
  onOpenCourses: () => void;
  onOpenCourse: (id: string) => void;
}

export function OverviewPage({
  onOpenCourses,
  onOpenCourse,
}: OverviewPageProps) {
  const [courses, setCourses] = useState<Course[]>([]);
  const [stats, setStats] = useState<CourseStats | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const [courseData, statsData, healthData] = await Promise.all([
        listCourses({ limit: 4 }),
        getCourseStats(),
        fetchHealth(),
      ]);
      setCourses(courseData.items);
      setStats(statsData);
      setHealth(healthData);
      setState("ready");
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The overview could not be loaded.",
      );
      setState("error");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">YOUR COURSE DEVELOPMENT WORKSPACE</p>
          <h1>A solid place to build.</h1>
        </div>
        <span className="chapter" aria-hidden="true">
          02 / PERSISTENCE
        </span>
      </div>
      <p className="intro">
        Your curriculum now has a place to live. Create a course, shape its
        hierarchy, and return to the same work after a restart.
      </p>
      {state === "error" && (
        <div className="inline-error" role="alert">
          <strong>Could not load the workspace.</strong>
          <span>{error}</span>
          <button className="quiet-button" onClick={() => void load()}>
            Try again
          </button>
        </div>
      )}
      <section className="stats-grid" aria-label="Course workspace statistics">
        <Stat
          label="Courses"
          value={
            state === "loading" || !stats
              ? "—"
              : String(stats.non_archived_courses)
          }
          detail="Non-archived"
        />
        <Stat
          label="Active courses"
          value={
            state === "loading" || !stats ? "—" : String(stats.active_courses)
          }
          detail="Lifecycle status"
        />
        <Stat
          label="Projects"
          value={state === "loading" || !stats ? "—" : String(stats.projects)}
          detail="Across all courses"
        />
        <Stat
          label="Tasks"
          value={state === "loading" || !stats ? "—" : String(stats.tasks)}
          detail={
            stats
              ? `${stats.archived_courses} archived course${stats.archived_courses === 1 ? "" : "s"}`
              : ""
          }
        />
      </section>
      <section
        className="connection-panel compact-panel"
        aria-labelledby="connection-heading"
      >
        <div className="connection-top">
          <span className="eyebrow">SYSTEM CONNECTION</span>
          <code>GET /api/v1/health</code>
        </div>
        <div className="connection-content compact-content">
          <div
            className={`connection-icon ${health ? "connected" : state === "error" ? "error" : "loading"}`}
            aria-hidden="true"
          >
            {health ? "↗" : state === "error" ? "!" : "·"}
          </div>
          <div className="connection-copy" role="status" aria-live="polite">
            <h2 id="connection-heading">
              {health
                ? "Your backend is connected."
                : state === "loading"
                  ? "Connecting to your backend…"
                  : "The backend needs attention."}
            </h2>
            <p>
              {health
                ? "Persisted course metadata is available to this workspace."
                : (error ?? "Checking the CourseForge API.")}
            </p>
            {health && (
              <div className="connection-meta">
                <span className="status-dot" />
                API v{health.version}
                <span aria-hidden="true">/</span>Persistence enabled
              </div>
            )}
          </div>
          <button
            className="check-button"
            disabled={state === "loading"}
            onClick={() => void load()}
          >
            {state === "loading" ? "Checking…" : "Check again"}
            <span aria-hidden="true">↻</span>
          </button>
        </div>
      </section>
      <section className="recent-section" aria-labelledby="recent-heading">
        <div className="section-heading">
          <h2 id="recent-heading">Recently updated courses.</h2>
          <button className="text-button" onClick={onOpenCourses}>
            View all courses <span aria-hidden="true">↗</span>
          </button>
        </div>
        {state === "ready" && courses.length === 0 && (
          <EmptyState
            title="The workspace is ready."
            detail="Create your first course to begin a persistent curriculum."
            action="Create a course"
            onClick={onOpenCourses}
          />
        )}
        {state === "ready" && courses.length > 0 && (
          <div className="recent-list">
            {courses.slice(0, 4).map((course) => (
              <button
                className="recent-row"
                key={course.id}
                onClick={() => onOpenCourse(course.id)}
              >
                <span className="recent-index">
                  {String(course.project_count).padStart(2, "0")}
                </span>
                <span className="recent-title">
                  <strong>{course.title_zh}</strong>
                  {course.title_en && <small>{course.title_en}</small>}
                </span>
                <span className={`status-pill ${course.status}`}>
                  {course.status}
                </span>
                <span className="recent-count">
                  {course.project_count} project
                  {course.project_count === 1 ? "" : "s"} · {course.task_count}{" "}
                  task{course.task_count === 1 ? "" : "s"}
                </span>
                <span className="row-arrow" aria-hidden="true">
                  ↗
                </span>
              </button>
            ))}
          </div>
        )}
      </section>
      <footer className="content-footer">
        <span>Built for deliberate, verifiable course development.</span>
        <span>
          {state === "ready"
            ? `${courses.length} persisted course${courses.length === 1 ? "" : "s"}`
            : "Persistence status unavailable"}
        </span>
      </footer>
    </>
  );
}

function Stat({
  label,
  value,
  detail,
}: {
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <div className="stat-card">
      <p className="eyebrow">{label}</p>
      <strong>{value}</strong>
      <span>{detail}</span>
    </div>
  );
}

export function EmptyState({
  title,
  detail,
  action,
  onClick,
}: {
  title: string;
  detail: string;
  action: string;
  onClick: () => void;
}) {
  return (
    <div className="empty-state">
      <div className="paper-icon" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
      <h3>{title}</h3>
      <p>{detail}</p>
      <button className="primary-button" onClick={onClick}>
        {action}
        <span aria-hidden="true">↗</span>
      </button>
    </div>
  );
}
