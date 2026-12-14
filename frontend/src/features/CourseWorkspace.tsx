import { useCallback, useEffect, useState } from "react";
import { ExistingMaterials } from "./ExistingMaterials";
import {
  createProject,
  createTask,
  getCurriculum,
  getTechnicalContext,
  updateCourse,
  updateProject,
  updateTask,
  updateTechnicalContext,
} from "../api";
import type {
  Course,
  CurriculumResponse,
  HoursRequirement,
  Task,
  TechnicalContext,
  WorkStatus,
} from "../types";

interface CourseWorkspaceProps {
  courseId: string;
  onBack: () => void;
}

function splitLines(value: string): string[] {
  return value
    .split("\n")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function CourseWorkspace({ courseId, onBack }: CourseWorkspaceProps) {
  const [curriculum, setCurriculum] = useState<CurriculumResponse | null>(null);
  const [context, setContext] = useState<TechnicalContext | null>(null);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showProjectForm, setShowProjectForm] = useState(false);
  const [showTaskForm, setShowTaskForm] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(
    null,
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [nextCurriculum, nextContext] = await Promise.all([
        getCurriculum(courseId),
        getTechnicalContext(courseId),
      ]);
      setCurriculum(nextCurriculum);
      setContext(nextContext);
      setSelectedProjectId((current) =>
        current && nextCurriculum.projects.some((item) => item.id === current)
          ? current
          : (nextCurriculum.projects[0]?.id ?? null),
      );
      setSelectedTask((current) =>
        current
          ? (nextCurriculum.projects
              .flatMap((project) => project.tasks)
              .find((task) => task.id === current.id) ?? null)
          : null,
      );
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The course workspace could not be loaded.",
      );
    } finally {
      setLoading(false);
    }
  }, [courseId]);
  useEffect(() => {
    void load();
  }, [load]);

  if (loading)
    return (
      <div className="loading-block large" role="status">
        Loading the persisted course workspace…
      </div>
    );
  if (error || !curriculum || !context)
    return (
      <div className="workspace-error" role="alert">
        <h2>Course workspace unavailable.</h2>
        <p>{error ?? "The API returned incomplete course data."}</p>
        <button className="quiet-button" onClick={() => void load()}>
          Retry
        </button>
        <button className="text-button" onClick={onBack}>
          Back to all courses
        </button>
      </div>
    );

  const { course } = curriculum;
  const selectedProject =
    curriculum.projects.find((project) => project.id === selectedProjectId) ??
    null;

  async function addProject(input: Record<string, unknown>) {
    await createProject(courseId, input);
    setShowProjectForm(false);
    await load();
  }
  async function addTask(projectId: string, input: Record<string, unknown>) {
    await createTask(courseId, projectId, input);
    setShowTaskForm(null);
    await load();
  }
  async function saveCourse(fields: Parameters<typeof updateCourse>[2]) {
    await updateCourse(course.id, course.revision, fields);
    await load();
  }
  async function saveContext(
    input: Omit<
      TechnicalContext,
      "id" | "revision" | "created_at" | "updated_at" | "course_id"
    >,
  ) {
    if (!context) throw new Error("Technical context is unavailable.");
    setContext(await updateTechnicalContext(courseId, context.revision, input));
  }
  async function saveTask(
    task: Task,
    fields: {
      title_en?: string | null;
      description?: string | null;
      status?: WorkStatus;
    },
  ) {
    await updateTask(courseId, task.project_id, task.id, task.revision, fields);
    setSelectedTask(null);
    await load();
  }
  async function saveProject(fields: Record<string, unknown>) {
    if (!selectedProject) return;
    await updateProject(
      courseId,
      selectedProject.id,
      selectedProject.revision,
      fields,
    );
    await load();
  }

  return (
    <>
      <button className="back-link" onClick={onBack}>
        ← All courses
      </button>
      <div className="workspace-heading">
        <div>
          <p className="eyebrow">COURSE WORKSPACE</p>
          <h1>{course.title_zh}</h1>
          {course.title_en && (
            <p className="workspace-subtitle">{course.title_en}</p>
          )}
        </div>
        <span className={`status-pill ${course.status}`}>{course.status}</span>
      </div>
      <div className="workspace-meta">
        <span>{course.project_count} projects</span>
        <span aria-hidden="true">·</span>
        <span>{course.task_count} tasks</span>
        <span aria-hidden="true">·</span>
        <span>
          {course.total_teaching_hours ?? "—"} total hours (
          {course.total_teaching_hours_requirement}) ·{" "}
          {course.practical_teaching_hours ?? "—"} practical (
          {course.practical_teaching_hours_requirement})
        </span>
        <span className="revision-note">Revision {course.revision}</span>
      </div>
      <section className="workspace-overview">
        <div>
          <p className="eyebrow">COURSE OVERVIEW</p>
          <p className="overview-copy">
            {course.description ?? "No course description has been added yet."}
          </p>
          {course.positioning && (
            <p className="overview-secondary">{course.positioning}</p>
          )}
        </div>
        <CourseEdit course={course} onSave={saveCourse} />
      </section>
      <section
        className="curriculum-section"
        aria-labelledby="curriculum-heading"
      >
        <div className="section-heading">
          <div>
            <p className="eyebrow">OFFICIAL ORDER</p>
            <h2 id="curriculum-heading">Curriculum hierarchy.</h2>
          </div>
          <button
            className="primary-button"
            onClick={() => setShowProjectForm(true)}
          >
            Add project <span aria-hidden="true">↗</span>
          </button>
        </div>
        {showProjectForm && (
          <ProjectForm
            onCancel={() => setShowProjectForm(false)}
            onSubmit={addProject}
          />
        )}
        {curriculum.projects.length === 0 && !showProjectForm && (
          <div className="empty-inline">
            <h3>The outline is ready for its first project.</h3>
            <p>
              Projects and tasks will keep their explicit positions as you add
              them.
            </p>
          </div>
        )}
        {curriculum.projects.length > 0 && (
          <div className="curriculum-grid">
            <div className="curriculum-tree">
              {curriculum.projects.map((project) => (
                <div
                  className={`project-block ${selectedProjectId === project.id ? "selected" : ""}`}
                  key={project.id}
                >
                  <button
                    className="project-row"
                    onClick={() => {
                      setSelectedProjectId(project.id);
                      setSelectedTask(null);
                    }}
                  >
                    <span className="tree-index">
                      {String(project.position + 1).padStart(2, "0")}
                    </span>
                    <span>
                      <strong>{project.title_zh}</strong>
                      {project.title_en && <small>{project.title_en}</small>}
                    </span>
                    <span className="tree-count">
                      {project.task_count} tasks
                    </span>
                    <span aria-hidden="true">
                      {selectedProjectId === project.id ? "⌄" : "›"}
                    </span>
                  </button>
                  {selectedProjectId === project.id && (
                    <div className="task-list">
                      {project.tasks.map((task) => (
                        <button
                          className={`task-row ${selectedTask?.id === task.id ? "selected" : ""}`}
                          key={task.id}
                          onClick={() => setSelectedTask(task)}
                        >
                          <span>
                            {String(task.position + 1).padStart(2, "0")}
                          </span>
                          <span>
                            <strong>{task.title_zh}</strong>
                            {task.title_en && <small>{task.title_en}</small>}
                          </span>
                          <span className={`status-pill ${task.status}`}>
                            {task.status.replace("_", " ")}
                          </span>
                        </button>
                      ))}
                      {showTaskForm === project.id ? (
                        <TaskForm
                          onCancel={() => setShowTaskForm(null)}
                          onSubmit={(input) => addTask(project.id, input)}
                        />
                      ) : (
                        <button
                          className="add-task-button"
                          onClick={() => setShowTaskForm(project.id)}
                        >
                          + Add task
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
            <div className="selection-panel">
              {selectedTask ? (
                <TaskEdit task={selectedTask} onSave={saveTask} />
              ) : selectedProject ? (
                <ProjectEdit project={selectedProject} onSave={saveProject} />
              ) : (
                <div className="selection-empty">
                  <span aria-hidden="true">⌁</span>
                  <p>Select a project or task to inspect the curriculum.</p>
                </div>
              )}
            </div>
          </div>
        )}
      </section>
      <TechnicalContextEditor context={context} onSave={saveContext} />
      <ExistingMaterials
        courseId={courseId}
        curriculum={curriculum}
        context={context}
      />
      <footer className="content-footer">
        <button className="text-button" onClick={onBack}>
          Back to all courses
        </button>
        <span>
          Course data is persisted in PostgreSQL · Revision {course.revision}
        </span>
      </footer>
    </>
  );
}

function CourseEdit({
  course,
  onSave,
}: {
  course: Course;
  onSave: (fields: Parameters<typeof updateCourse>[2]) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [description, setDescription] = useState(course.description ?? "");
  const [positioning, setPositioning] = useState(course.positioning ?? "");
  const [titleEn, setTitleEn] = useState(course.title_en ?? "");
  const [totalHours, setTotalHours] = useState(
    course.total_teaching_hours ?? "",
  );
  const [practicalHours, setPracticalHours] = useState(
    course.practical_teaching_hours ?? "",
  );
  const [totalRequirement, setTotalRequirement] = useState<HoursRequirement>(
    course.total_teaching_hours_requirement,
  );
  const [practicalRequirement, setPracticalRequirement] =
    useState<HoursRequirement>(course.practical_teaching_hours_requirement);
  const [error, setError] = useState<string | null>(null);
  if (!editing)
    return (
      <button className="quiet-button" onClick={() => setEditing(true)}>
        Edit course details
      </button>
    );
  return (
    <form
      className="mini-edit"
      onSubmit={async (event) => {
        event.preventDefault();
        try {
          const total = totalHours.trim() ? Number(totalHours) : null;
          const practical = practicalHours.trim()
            ? Number(practicalHours)
            : null;
          if (
            (total !== null && (!Number.isFinite(total) || total < 0)) ||
            (practical !== null &&
              (!Number.isFinite(practical) || practical < 0))
          ) {
            setError("Teaching hours must be non-negative numbers.");
            return;
          }
          await onSave({
            description: description || null,
            positioning: positioning || null,
            title_en: titleEn || null,
            total_teaching_hours: total,
            practical_teaching_hours: practical,
            total_teaching_hours_requirement: totalRequirement,
            practical_teaching_hours_requirement: practicalRequirement,
          });
          setEditing(false);
        } catch (caught) {
          setError(
            caught instanceof Error
              ? caught.message
              : "Could not save course details.",
          );
        }
      }}
    >
      <label>
        English display title
        <input
          value={titleEn}
          onChange={(event) => setTitleEn(event.target.value)}
        />
      </label>
      <label>
        Description
        <textarea
          rows={3}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>
      <label>
        Positioning
        <textarea
          rows={2}
          value={positioning}
          onChange={(event) => setPositioning(event.target.value)}
        />
      </label>
      <label>
        Total teaching hours
        <input
          type="number"
          min="0"
          step="0.25"
          value={totalHours}
          onChange={(event) => setTotalHours(event.target.value)}
        />
      </label>
      <label>
        Total hours requirement
        <select
          value={totalRequirement}
          onChange={(event) =>
            setTotalRequirement(event.target.value as HoursRequirement)
          }
        >
          <option value="unspecified">Unspecified</option>
          <option value="exact">Exact</option>
          <option value="minimum">Minimum</option>
          <option value="proposed">Proposed</option>
        </select>
      </label>
      <label>
        Practical teaching hours
        <input
          type="number"
          min="0"
          step="0.25"
          value={practicalHours}
          onChange={(event) => setPracticalHours(event.target.value)}
        />
      </label>
      <label>
        Practical hours requirement
        <select
          value={practicalRequirement}
          onChange={(event) =>
            setPracticalRequirement(event.target.value as HoursRequirement)
          }
        >
          <option value="unspecified">Unspecified</option>
          <option value="exact">Exact</option>
          <option value="minimum">Minimum</option>
          <option value="proposed">Proposed</option>
        </select>
      </label>
      {error && <p className="form-error">{error}</p>}
      <div>
        <button
          type="button"
          className="quiet-button"
          onClick={() => setEditing(false)}
        >
          Cancel
        </button>
        <button className="primary-button" type="submit">
          Save details
        </button>
      </div>
    </form>
  );
}

function ProjectForm({
  onCancel,
  onSubmit,
}: {
  onCancel: () => void;
  onSubmit: (input: Record<string, unknown>) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  return (
    <form
      className="inline-form"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!title.trim()) {
          setError("A project title is required.");
          return;
        }
        setSaving(true);
        try {
          await onSubmit({ title_zh: title, description: description || null });
        } catch (caught) {
          setError(
            caught instanceof Error
              ? caught.message
              : "Project could not be saved.",
          );
        } finally {
          setSaving(false);
        }
      }}
    >
      <label>
        Original Chinese project title
        <input
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          autoFocus
        />
      </label>
      <label>
        Description
        <input
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>
      {error && <p className="form-error">{error}</p>}
      <button type="button" className="quiet-button" onClick={onCancel}>
        Cancel
      </button>
      <button className="primary-button" disabled={saving}>
        {saving ? "Saving…" : "Add project"}
      </button>
    </form>
  );
}

function TaskForm({
  onCancel,
  onSubmit,
}: {
  onCancel: () => void;
  onSubmit: (input: Record<string, unknown>) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  return (
    <form
      className="task-form"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!title.trim()) {
          setError("A task title is required.");
          return;
        }
        setSaving(true);
        try {
          await onSubmit({ title_zh: title });
        } catch (caught) {
          setError(
            caught instanceof Error
              ? caught.message
              : "Task could not be saved.",
          );
        } finally {
          setSaving(false);
        }
      }}
    >
      <label>
        Original Chinese task title
        <input
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          autoFocus
        />
      </label>
      {error && <p className="form-error">{error}</p>}
      <button type="button" className="quiet-button" onClick={onCancel}>
        Cancel
      </button>
      <button className="primary-button" disabled={saving}>
        {saving ? "Saving…" : "Add task"}
      </button>
    </form>
  );
}

function TaskEdit({
  task,
  onSave,
}: {
  task: Task;
  onSave: (
    task: Task,
    fields: {
      title_en?: string | null;
      description?: string | null;
      status?: WorkStatus;
    },
  ) => Promise<void>;
}) {
  const [titleEn, setTitleEn] = useState(task.title_en ?? "");
  const [description, setDescription] = useState(task.description ?? "");
  const [status, setStatus] = useState<WorkStatus>(task.status);
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="task-edit"
      onSubmit={async (event) => {
        event.preventDefault();
        try {
          await onSave(task, {
            title_en: titleEn || null,
            description: description || null,
            status,
          });
        } catch (caught) {
          setError(
            caught instanceof Error
              ? caught.message
              : "Task could not be updated.",
          );
        }
      }}
    >
      <p className="eyebrow">
        TASK {String(task.position + 1).padStart(2, "0")}
      </p>
      <h3>{task.title_zh}</h3>
      <label>
        English display title
        <input
          value={titleEn}
          onChange={(event) => setTitleEn(event.target.value)}
        />
      </label>
      <label>
        Description
        <textarea
          rows={4}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>
      <label>
        Work status
        <select
          value={status}
          onChange={(event) => setStatus(event.target.value as WorkStatus)}
        >
          <option value="pending">Pending</option>
          <option value="in_progress">In progress</option>
          <option value="blocked">Blocked</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </label>
      {error && <p className="form-error">{error}</p>}
      <button className="primary-button">Save task</button>
    </form>
  );
}

function ProjectEdit({
  project,
  onSave,
}: {
  project: CurriculumResponse["projects"][number];
  onSave: (fields: Record<string, unknown>) => Promise<void>;
}) {
  const [titleEn, setTitleEn] = useState(project.title_en ?? "");
  const [description, setDescription] = useState(project.description ?? "");
  const [objectives, setObjectives] = useState(
    project.learning_objectives.join("\n"),
  );
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="task-edit"
      onSubmit={async (event) => {
        event.preventDefault();
        try {
          await onSave({
            title_en: titleEn || null,
            description: description || null,
            learning_objectives: splitLines(objectives),
          });
        } catch (caught) {
          setError(
            caught instanceof Error
              ? caught.message
              : "Project could not be updated.",
          );
        }
      }}
    >
      <p className="eyebrow">
        PROJECT {String(project.position + 1).padStart(2, "0")}
      </p>
      <h3>{project.title_zh}</h3>
      <label>
        English display title
        <input
          value={titleEn}
          onChange={(event) => setTitleEn(event.target.value)}
        />
      </label>
      <label>
        Description
        <textarea
          rows={3}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>
      <label>
        Learning objectives
        <textarea
          rows={3}
          value={objectives}
          onChange={(event) => setObjectives(event.target.value)}
        />
      </label>
      <div className="selection-facts">
        <span>{project.task_count} tasks</span>
        <span>{project.teaching_hours ?? "—"} hours</span>
        <span className={`status-pill ${project.status}`}>
          {project.status}
        </span>
      </div>
      {error && <p className="form-error">{error}</p>}
      <button className="primary-button">Save project</button>
    </form>
  );
}

function TechnicalContextEditor({
  context,
  onSave,
}: {
  context: TechnicalContext;
  onSave: (
    input: Omit<
      TechnicalContext,
      "id" | "revision" | "created_at" | "updated_at" | "course_id"
    >,
  ) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [datasets, setDatasets] = useState(context.datasets.join("\n"));
  const [technologies, setTechnologies] = useState(
    context.technologies.join("\n"),
  );
  const [models, setModels] = useState(context.models.join("\n"));
  const [hardware, setHardware] = useState(context.hardware.join("\n"));
  const [constraints, setConstraints] = useState(
    context.constraints.join("\n"),
  );
  const [notes, setNotes] = useState(context.approved_notes ?? "");
  const [error, setError] = useState<string | null>(null);
  if (!editing)
    return (
      <section className="context-panel">
        <div className="section-heading">
          <div>
            <p className="eyebrow">TECHNICAL CONTEXT</p>
            <h2>What this course is built around.</h2>
          </div>
          <button className="quiet-button" onClick={() => setEditing(true)}>
            Edit context
          </button>
        </div>
        <div className="context-grid">
          <ContextValue label="Technologies" values={context.technologies} />
          <ContextValue label="Datasets" values={context.datasets} />
          <ContextValue label="Models" values={context.models} />
          <ContextValue label="Hardware" values={context.hardware} />
          <ContextValue label="Constraints" values={context.constraints} />
          <div className="context-notes">
            <span>Approved notes</span>
            <p>{context.approved_notes ?? "No approved notes recorded."}</p>
          </div>
        </div>
      </section>
    );
  return (
    <section className="context-panel">
      <div className="section-heading">
        <div>
          <p className="eyebrow">TECHNICAL CONTEXT</p>
          <h2>Update the course context.</h2>
        </div>
      </div>
      <form
        className="context-form"
        onSubmit={async (event) => {
          event.preventDefault();
          try {
            await onSave({
              technologies: splitLines(technologies),
              datasets: splitLines(datasets),
              models: splitLines(models),
              hardware: splitLines(hardware),
              constraints: splitLines(constraints),
              approved_notes: notes || null,
            });
            setEditing(false);
          } catch (caught) {
            setError(
              caught instanceof Error
                ? caught.message
                : "Technical context could not be saved.",
            );
          }
        }}
      >
        <label>
          Technologies
          <textarea
            rows={3}
            value={technologies}
            onChange={(event) => setTechnologies(event.target.value)}
          />
        </label>
        <label>
          Datasets
          <textarea
            rows={3}
            value={datasets}
            onChange={(event) => setDatasets(event.target.value)}
          />
        </label>
        <label>
          Models
          <textarea
            rows={3}
            value={models}
            onChange={(event) => setModels(event.target.value)}
          />
        </label>
        <label>
          Hardware
          <textarea
            rows={3}
            value={hardware}
            onChange={(event) => setHardware(event.target.value)}
          />
        </label>
        <label>
          Constraints
          <textarea
            rows={3}
            value={constraints}
            onChange={(event) => setConstraints(event.target.value)}
          />
        </label>
        <label className="field-wide">
          Approved notes
          <textarea
            rows={3}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
          />
        </label>
        {error && <p className="form-error">{error}</p>}
        <div className="form-actions">
          <button
            type="button"
            className="quiet-button"
            onClick={() => setEditing(false)}
          >
            Cancel
          </button>
          <button className="primary-button">Save context</button>
        </div>
      </form>
    </section>
  );
}

function ContextValue({ label, values }: { label: string; values: string[] }) {
  return (
    <div className="context-value">
      <span>{label}</span>
      {values.length ? (
        <div>
          {values.map((value) => (
            <em key={value}>{value}</em>
          ))}
        </div>
      ) : (
        <p>Not recorded</p>
      )}
    </div>
  );
}
