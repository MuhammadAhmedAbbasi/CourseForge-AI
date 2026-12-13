import { useCallback, useEffect, useState } from "react";
import { archiveCourse, listCourses } from "../api";
import type { Course, LifecycleStatus } from "../types";
import { CourseForm } from "../components/CourseForm";
import { EmptyState } from "./OverviewPage";
import { IngestionWorkspace } from "./IngestionWorkspace";

interface CoursesPageProps {
  onOpenCourse: (id: string) => void;
  onIngestionDirtyChange?: (dirty: boolean) => void;
}

export function CoursesPage({
  onOpenCourse,
  onIngestionDirtyChange,
}: CoursesPageProps) {
  const [courses, setCourses] = useState<Course[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const pageSize = 25;
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<LifecycleStatus | "all">("all");
  const [showForm, setShowForm] = useState(false);
  const [showImporter, setShowImporter] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await listCourses({
        search,
        status,
        limit: pageSize,
        offset,
      });
      setCourses(result.items);
      setTotal(result.total);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Courses could not be loaded.",
      );
    } finally {
      setLoading(false);
    }
  }, [offset, search, status]);

  useEffect(() => {
    void load();
  }, [load]);

  async function archive(course: Course) {
    if (
      !window.confirm(
        `Archive “${course.title_zh}”? Archived courses remain readable but cannot be edited.`,
      )
    )
      return;
    try {
      await archiveCourse(course.id, course.revision);
      await load();
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The course could not be archived.",
      );
    }
  }

  if (showImporter) {
    return (
      <IngestionWorkspace
        onBack={() => setShowImporter(false)}
        onCreated={(id) => onOpenCourse(id)}
        onDirtyChange={onIngestionDirtyChange}
      />
    );
  }

  if (showImporter) {
    return (
      <IngestionWorkspace
        onBack={() => setShowImporter(false)}
        onCreated={(id) => onOpenCourse(id)}
        onDirtyChange={onIngestionDirtyChange}
      />
    );
  }

  return (
    <>
      <div className="page-heading page-heading-with-action">
        <div>
          <p className="eyebrow">CURRICULUM LIBRARY</p>
          <h1>All courses.</h1>
        </div>
        <button className="quiet-button" onClick={() => setShowImporter(true)}>
          Import course
        </button>
        <button className="primary-button" onClick={() => setShowForm(true)}>
          Create course <span aria-hidden="true">↗</span>
        </button>
      </div>
      <p className="intro">
        Every course is stored with its original title, lifecycle status, and
        curriculum counts. Search and filter the persisted collection below.
      </p>
      {showForm && (
        <CourseForm
          onCancel={() => setShowForm(false)}
          onCreated={(course) => {
            setShowForm(false);
            onOpenCourse(course.id);
          }}
        />
      )}
      <section className="list-panel" aria-labelledby="courses-heading">
        <div className="list-toolbar">
          <div>
            <p className="eyebrow">PERSISTED COURSES</p>
            <h2 id="courses-heading">A library with a memory.</h2>
          </div>
          <div className="list-controls">
            <label className="search-field">
              <span aria-hidden="true">⌕</span>
              <input
                aria-label="Search courses"
                value={search}
                onChange={(event) => {
                  setOffset(0);
                  setSearch(event.target.value);
                }}
                placeholder="Search titles"
              />
            </label>
            <select
              aria-label="Filter course status"
              value={status}
              onChange={(event) => {
                setOffset(0);
                setStatus(event.target.value as LifecycleStatus | "all");
              }}
            >
              <option value="all">All statuses</option>
              <option value="draft">Draft</option>
              <option value="active">Active</option>
              <option value="completed">Completed</option>
              <option value="archived">Archived</option>
            </select>
          </div>
        </div>
        {error && (
          <div className="inline-error" role="alert">
            <span>{error}</span>
            <button className="quiet-button" onClick={() => void load()}>
              Retry
            </button>
          </div>
        )}
        {loading && (
          <div className="loading-block" role="status">
            Loading persisted courses…
          </div>
        )}
        {!loading && !error && courses.length === 0 && (
          <EmptyState
            title="No courses match this view."
            detail={
              search || status !== "all"
                ? "Try another search or status filter."
                : "Create a course to begin the curriculum."
            }
            action={
              search || status !== "all" ? "Clear filters" : "Create a course"
            }
            onClick={() => {
              if (search || status !== "all") {
                setOffset(0);
                setSearch("");
                setStatus("all");
              } else setShowForm(true);
            }}
          />
        )}
        {!loading && courses.length > 0 && (
          <div className="course-table" role="table" aria-label="Courses">
            <div className="course-table-head" role="row">
              <span>COURSE</span>
              <span>CURRICULUM</span>
              <span>UPDATED</span>
              <span>STATUS</span>
              <span />
            </div>
            {courses.map((course) => (
              <div className="course-table-row" role="row" key={course.id}>
                <button
                  className="course-name-cell"
                  onClick={() => onOpenCourse(course.id)}
                >
                  <strong>{course.title_zh}</strong>
                  {course.title_en && <small>{course.title_en}</small>}
                  <span>{course.description ?? "No description yet."}</span>
                </button>
                <span className="curriculum-count">
                  <strong>{course.project_count}</strong> projects
                  <br />
                  <strong>{course.task_count}</strong> tasks
                </span>
                <time dateTime={course.updated_at}>
                  {formatDate(course.updated_at)}
                </time>
                <span className={`status-pill ${course.status}`}>
                  {course.status}
                </span>
                <div className="row-actions">
                  <button
                    className="row-open"
                    onClick={() => onOpenCourse(course.id)}
                    aria-label={`Open ${course.title_zh}`}
                  >
                    Open ↗
                  </button>
                  {course.status !== "archived" && (
                    <button
                      className="row-archive"
                      onClick={() => void archive(course)}
                    >
                      Archive
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
      {total > pageSize && (
        <nav className="pagination" aria-label="Course pages">
          <button
            className="quiet-button"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - pageSize))}
          >
            Previous
          </button>
          <span>
            Showing {offset + 1}–{Math.min(offset + courses.length, total)} of{" "}
            {total}
          </span>
          <button
            className="quiet-button"
            disabled={offset + pageSize >= total}
            onClick={() => setOffset(offset + pageSize)}
          >
            Next
          </button>
        </nav>
      )}
      <footer className="content-footer">
        <span>Original titles and unknown hours are preserved as entered.</span>
        <span>
          {total} result{total === 1 ? "" : "s"}
        </span>
      </footer>
    </>
  );
}

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.valueOf())
    ? "Unknown"
    : date.toLocaleDateString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
}
