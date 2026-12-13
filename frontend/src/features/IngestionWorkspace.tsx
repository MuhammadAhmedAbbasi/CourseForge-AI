import { useEffect, useMemo, useState } from "react";
import {
  confirmIngestion,
  createTextIngestion,
  getIngestion,
  updateIngestionReview,
  uploadCourseSource,
} from "../api";
import type {
  IngestionDetail,
  ParsedCourse,
  ParsedProject,
  ParsedTask,
} from "../api";
import type { HoursRequirement } from "../types";

interface IngestionWorkspaceProps {
  onBack: () => void;
  onCreated: (courseId: string) => void;
  onDirtyChange?: (dirty: boolean) => void;
}

const supportedFormats = ".txt, .md, .markdown, .json, .docx, .pdf";

export function IngestionWorkspace({
  onBack,
  onCreated,
  onDirtyChange,
}: IngestionWorkspaceProps) {
  const [outline, setOutline] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [ingestion, setIngestion] = useState<IngestionDetail | null>(null);
  const [curriculum, setCurriculum] = useState<ParsedCourse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirmedByUser, setConfirmedByUser] = useState(false);
  const [titleChanged, setTitleChanged] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [staleRevision, setStaleRevision] = useState(false);

  useEffect(() => {
    onDirtyChange?.(dirty);
  }, [dirty, onDirtyChange]);

  useEffect(() => {
    if (!dirty) return;
    const warnBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warnBeforeUnload);
    return () => window.removeEventListener("beforeunload", warnBeforeUnload);
  }, [dirty]);

  function markDirty() {
    setDirty(true);
    onDirtyChange?.(true);
    setSaved(false);
  }

  const taskCount = useMemo(
    () =>
      curriculum?.projects.reduce(
        (count, project) => count + project.tasks.length,
        0,
      ) ?? 0,
    [curriculum],
  );
  const blockingWarnings =
    ingestion?.warnings.filter((warning) => warning.severity === "error") ?? [];

  async function analyze() {
    if (!file && !outline.trim()) return;
    setBusy(true);
    setError(null);
    setStaleRevision(false);
    try {
      const created = file
        ? await uploadCourseSource(file)
        : await createTextIngestion(outline);
      const detail = await getIngestion(created.id);
      setIngestion(detail);
      setCurriculum(detail.curriculum);
      setDirty(false);
      onDirtyChange?.(false);
      setSaved(false);
      setTitleChanged(false);
      setConfirmedByUser(false);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The source could not be analyzed.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function saveReview() {
    if (!ingestion || !curriculum) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await updateIngestionReview(
        ingestion.id,
        ingestion.revision,
        curriculum,
      );
      setIngestion(updated);
      setCurriculum(updated.curriculum);
      setSaved(true);
      setDirty(false);
      onDirtyChange?.(false);
      setStaleRevision(false);
    } catch (caught) {
      setStaleRevision(
        caught instanceof Error &&
          caught.message.toLowerCase().includes("revision conflict"),
      );
      setError(
        caught instanceof Error
          ? caught.message
          : "The review could not be saved.",
      );
      setSaved(false);
    } finally {
      setBusy(false);
    }
  }

  async function reloadLatestReview() {
    if (!ingestion) return;
    if (
      dirty &&
      !window.confirm(
        "Reloading the latest review will discard your unsaved local edits. Continue?",
      )
    )
      return;
    setBusy(true);
    setError(null);
    try {
      const latest = await getIngestion(ingestion.id);
      setIngestion(latest);
      setCurriculum(latest.curriculum);
      setDirty(false);
      onDirtyChange?.(false);
      setSaved(latest.status === "ready_for_confirmation");
      setStaleRevision(false);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The latest review could not be loaded.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!ingestion || !saved || !confirmedByUser || blockingWarnings.length > 0)
      return;
    setBusy(true);
    setError(null);
    try {
      const result = await confirmIngestion(ingestion.id, ingestion.revision);
      setDirty(false);
      onDirtyChange?.(false);
      onCreated(result.course.id);
    } catch (caught) {
      setStaleRevision(
        caught instanceof Error &&
          caught.message.toLowerCase().includes("revision conflict"),
      );
      setError(
        caught instanceof Error
          ? caught.message
          : "The course could not be created.",
      );
      setBusy(false);
    }
  }

  function setCourseField<K extends keyof ParsedCourse>(
    key: K,
    value: ParsedCourse[K],
  ) {
    setCurriculum((current) =>
      current ? { ...current, [key]: value } : current,
    );
    markDirty();
  }

  function updateProject(index: number, values: Partial<ParsedProject>) {
    setCurriculum((current) => {
      if (!current) return current;
      return {
        ...current,
        projects: current.projects.map((project, itemIndex) =>
          itemIndex === index ? { ...project, ...values } : project,
        ),
      };
    });
    markDirty();
  }

  function moveProject(index: number, offset: -1 | 1) {
    setCurriculum((current) => {
      if (!current) return current;
      const nextIndex = index + offset;
      if (nextIndex < 0 || nextIndex >= current.projects.length) return current;
      const projects = [...current.projects];
      [projects[index], projects[nextIndex]] = [
        projects[nextIndex],
        projects[index],
      ];
      return {
        ...current,
        projects: projects.map((project, position) => ({
          ...project,
          position,
        })),
      };
    });
    markDirty();
  }

  function updateTask(
    projectIndex: number,
    taskIndex: number,
    values: Partial<ParsedProject["tasks"][number]>,
  ) {
    setCurriculum((current) => {
      if (!current) return current;
      return {
        ...current,
        projects: current.projects.map((project, currentProjectIndex) =>
          currentProjectIndex === projectIndex
            ? {
                ...project,
                tasks: project.tasks.map((task, currentTaskIndex) =>
                  currentTaskIndex === taskIndex
                    ? { ...task, ...values }
                    : task,
                ),
              }
            : project,
        ),
      };
    });
    markDirty();
  }

  function moveTask(projectIndex: number, taskIndex: number, offset: -1 | 1) {
    setCurriculum((current) => {
      if (!current) return current;
      const project = current.projects[projectIndex];
      const nextIndex = taskIndex + offset;
      if (!project || nextIndex < 0 || nextIndex >= project.tasks.length)
        return current;
      const tasks = [...project.tasks];
      [tasks[taskIndex], tasks[nextIndex]] = [
        tasks[nextIndex],
        tasks[taskIndex],
      ];
      return {
        ...current,
        projects: current.projects.map((item, index) =>
          index === projectIndex
            ? {
                ...item,
                tasks: tasks.map((task, position) => ({ ...task, position })),
              }
            : item,
        ),
      };
    });
    markDirty();
  }

  function addProject() {
    setCurriculum((current) => {
      if (!current) return current;
      return {
        ...current,
        projects: [
          ...current.projects,
          {
            title_zh: null,
            original_number: null,
            position: current.projects.length,
            description: null,
            objectives: [],
            teaching_hours: null,
            teaching_hours_proposed: false,
            tasks: [],
            source_references: [],
          },
        ],
      };
    });
    markDirty();
  }

  function removeProject(index: number) {
    const project = curriculum?.projects[index];
    if (!project) return;
    if (
      project.tasks.length > 0 &&
      !window.confirm(
        `Remove this project and its ${project.tasks.length} draft task(s)? This only changes the unconfirmed draft.`,
      )
    ) {
      return;
    }
    setCurriculum((current) =>
      current
        ? {
            ...current,
            projects: current.projects
              .filter((_, itemIndex) => itemIndex !== index)
              .map((item, position) => ({
                ...item,
                position,
                tasks: item.tasks.map((task, taskPosition) => ({
                  ...task,
                  position: taskPosition,
                })),
              })),
          }
        : current,
    );
    markDirty();
  }

  function removeTask(projectIndex: number, taskIndex: number) {
    setCurriculum((current) =>
      current
        ? {
            ...current,
            projects: current.projects.map((project, index) =>
              index === projectIndex
                ? {
                    ...project,
                    tasks: project.tasks
                      .filter((_, itemIndex) => itemIndex !== taskIndex)
                      .map((task, position) => ({ ...task, position })),
                  }
                : project,
            ),
          }
        : current,
    );
    markDirty();
  }

  function moveTaskToProject(
    fromProjectIndex: number,
    taskIndex: number,
    toProjectIndex: number,
  ) {
    if (fromProjectIndex === toProjectIndex) return;
    setCurriculum((current) => {
      if (!current) return current;
      const projects = current.projects.map((project) => ({
        ...project,
        tasks: [...project.tasks],
      }));
      const source = projects[fromProjectIndex];
      const target = projects[toProjectIndex];
      if (!source || !target || !source.tasks[taskIndex]) return current;
      const [task] = source.tasks.splice(taskIndex, 1);
      target.tasks.push(task);
      return {
        ...current,
        projects: projects.map((project, position) => ({
          ...project,
          position,
          tasks: project.tasks.map((item, taskPosition) => ({
            ...item,
            position: taskPosition,
          })),
        })),
      };
    });
    markDirty();
  }

  function addTask(projectIndex: number) {
    setCurriculum((current) => {
      if (!current) return current;
      return {
        ...current,
        projects: current.projects.map((project, index) =>
          index === projectIndex
            ? {
                ...project,
                tasks: [
                  ...project.tasks,
                  {
                    title_zh: null,
                    original_number: null,
                    position: project.tasks.length,
                    description: null,
                    teaching_hours: null,
                    teaching_hours_proposed: false,
                    requirements: [],
                    source_references: [],
                  },
                ],
              }
            : project,
        ),
      };
    });
    markDirty();
  }

  function returnToSource() {
    if (
      dirty &&
      !window.confirm("Replace this source and discard unsaved review edits?")
    )
      return;
    setIngestion(null);
    setCurriculum(null);
    setError(null);
    setSaved(false);
    setDirty(false);
    onDirtyChange?.(false);
    setStaleRevision(false);
  }

  function leaveImporter() {
    if (
      dirty &&
      !window.confirm("Leave this importer and discard unsaved changes?")
    )
      return;
    setDirty(false);
    onDirtyChange?.(false);
    onBack();
  }

  if (!ingestion || !curriculum) {
    return (
      <section
        className="ingestion-workspace"
        aria-labelledby="ingestion-title"
      >
        <button className="back-link" onClick={leaveImporter}>
          ← Courses
        </button>
        <div className="page-heading ingestion-heading">
          <div>
            <p className="eyebrow">LOCAL COURSE INGESTION</p>
            <h1 id="ingestion-title">Import a course outline.</h1>
          </div>
          <span className="quiet-tag">Deterministic · no model required</span>
        </div>
        <p className="intro">
          Paste a Chinese outline or choose a local document. Analysis creates a
          review draft; it does not create a course.
        </p>
        <form
          className="form-panel ingestion-source-form"
          onSubmit={(event) => {
            event.preventDefault();
            void analyze();
          }}
        >
          <label className="field field-wide">
            Course outline
            <textarea
              aria-label="Course outline"
              rows={16}
              maxLength={1_000_000}
              value={outline}
              onChange={(event) => {
                setOutline(event.target.value);
                if (event.target.value) setFile(null);
                markDirty();
              }}
              placeholder="Paste the original course outline, including project and task headings."
            />
            <small>
              Up to 1,000,000 characters. Original Unicode text is retained
              unchanged.
            </small>
          </label>
          <div className="ingestion-file-row">
            <label className="field">
              Or select a document
              <input
                aria-label="Select course source file"
                type="file"
                accept={supportedFormats}
                onChange={(event) => {
                  const selected = event.target.files?.[0] ?? null;
                  setFile(selected);
                  if (selected) setOutline("");
                  markDirty();
                }}
              />
              <small>
                Supported: {supportedFormats}. Maximum file size: 5 MiB.
              </small>
            </label>
            {file && (
              <span className="ingestion-selected-file">{file.name}</span>
            )}
          </div>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <div className="form-actions">
            <button
              className="quiet-button"
              type="button"
              onClick={leaveImporter}
            >
              Cancel
            </button>
            <button
              className="primary-button"
              type="submit"
              disabled={busy || (!file && !outline.trim())}
            >
              {busy ? "Extracting locally…" : "Analyze outline"}
            </button>
          </div>
        </form>
        <p className="ingestion-privacy-note">
          Files stay on this machine. Scanned PDFs without selectable text need
          manual entry; OCR and external services are not used.
        </p>
      </section>
    );
  }

  const editable =
    ingestion.status !== "confirmed" &&
    ingestion.status !== "cancelled" &&
    ingestion.status !== "failed";
  return (
    <section className="ingestion-workspace" aria-labelledby="ingestion-title">
      <button className="back-link" onClick={returnToSource}>
        ← Replace source
      </button>
      <div className="page-heading ingestion-heading">
        <div>
          <p className="eyebrow">STEP 2 · REVIEW PARSED CURRICULUM</p>
          <h1 id="ingestion-title">Check the source against the draft.</h1>
        </div>
        <span className={`status-pill ${ingestion.status}`}>
          {ingestion.status.replaceAll("_", " ")}
        </span>
      </div>
      <p className="intro">
        {ingestion.original_filename ?? "Pasted outline"} · SHA-256{" "}
        {ingestion.source_sha256}
        <span className="ingestion-parser-version">
          Parser {ingestion.parser_version}
        </span>
      </p>
      <div className="ingestion-summary" aria-label="Parsed curriculum counts">
        <div>
          <strong>{curriculum.projects.length}</strong>
          <span>projects</span>
        </div>
        <div>
          <strong>{taskCount}</strong>
          <span>tasks</span>
        </div>
        <div>
          <strong>{ingestion.warnings.length}</strong>
          <span>review notes</span>
        </div>
      </div>

      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
      {staleRevision && (
        <div className="inline-error" role="alert">
          The saved draft changed elsewhere. Your local edits are still here.
          <button
            className="quiet-button"
            disabled={busy}
            onClick={() => void reloadLatestReview()}
          >
            Load latest draft
          </button>
        </div>
      )}
      {ingestion.status === "failed" && (
        <div className="inline-error" role="status">
          This source could not be parsed and cannot be manually promoted.
          Choose a replacement source to create a new review draft.
          <button className="quiet-button" onClick={returnToSource}>
            Choose replacement source
          </button>
        </div>
      )}
      {ingestion.warnings.length > 0 && (
        <section className="ingestion-warnings" aria-label="Parsing warnings">
          <h2>Review notes</h2>
          <ul>
            {ingestion.warnings.map((warning, index) => (
              <li
                className={`warning-${warning.severity}`}
                key={`${warning.code}-${index}`}
              >
                <strong>{warning.severity}</strong> {warning.message}
                {warning.source_references[0] && (
                  <small>
                    Source line {warning.source_references[0].line_start}
                  </small>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="ingestion-review-grid">
        <div className="ingestion-fields">
          <section
            className="form-panel"
            aria-labelledby="course-fields-heading"
          >
            <div className="form-heading">
              <div>
                <p className="eyebrow">COURSE</p>
                <h2 id="course-fields-heading">Official requirements</h2>
              </div>
              <span className="quiet-tag">User review required</span>
            </div>
            <div className="form-grid">
              <label className="field field-wide">
                Official Chinese title
                <input
                  value={curriculum.title_zh ?? ""}
                  disabled={!editable}
                  onChange={(event) => {
                    setCourseField("title_zh", event.target.value || null);
                    setTitleChanged(true);
                  }}
                />
                {titleChanged && (
                  <small className="edited-note">
                    Edited by reviewer. Original source title:{" "}
                    {JSON.stringify(ingestion.source_curriculum.title_zh)}
                  </small>
                )}
                {!titleChanged &&
                  ingestion.source_curriculum.title_zh !==
                    curriculum.title_zh && (
                    <small className="edited-note">
                      Source title:{" "}
                      {JSON.stringify(ingestion.source_curriculum.title_zh)}
                    </small>
                  )}
              </label>
              <label className="field field-wide">
                English subtitle <span className="optional">optional</span>
                <input
                  value={curriculum.title_en ?? ""}
                  disabled={!editable}
                  onChange={(event) =>
                    setCourseField("title_en", event.target.value || null)
                  }
                />
              </label>
              <label className="field field-wide">
                Course description
                <textarea
                  rows={4}
                  value={curriculum.description ?? ""}
                  disabled={!editable}
                  onChange={(event) =>
                    setCourseField("description", event.target.value || null)
                  }
                />
              </label>
              <label className="field field-wide">
                Course positioning
                <textarea
                  rows={2}
                  value={curriculum.positioning ?? ""}
                  disabled={!editable}
                  onChange={(event) =>
                    setCourseField("positioning", event.target.value || null)
                  }
                />
              </label>
              <label className="field field-wide">
                Industry relevance
                <textarea
                  rows={2}
                  value={curriculum.industry_relevance ?? ""}
                  disabled={!editable}
                  onChange={(event) =>
                    setCourseField(
                      "industry_relevance",
                      event.target.value || null,
                    )
                  }
                />
              </label>
              <TextListField
                label="Target roles"
                values={curriculum.target_roles}
                disabled={!editable}
                onChange={(values) => setCourseField("target_roles", values)}
              />
              <TextListField
                label="Course design methodology"
                values={
                  curriculum.design_methodology
                    ? [curriculum.design_methodology]
                    : []
                }
                disabled={!editable}
                onChange={(values) =>
                  setCourseField(
                    "design_methodology",
                    values.join("\n") || null,
                  )
                }
              />
              <HourField
                label="Total teaching hours"
                value={curriculum.total_teaching_hours}
                proposedValue={curriculum.proposed_total_teaching_hours}
                requirement={curriculum.total_teaching_hours_requirement}
                disabled={!editable}
                onValue={(value) =>
                  setCourseField("total_teaching_hours", value)
                }
                onRequirement={(value) =>
                  setCourseField("total_teaching_hours_requirement", value)
                }
                onProposedValue={(value) =>
                  setCourseField("proposed_total_teaching_hours", value)
                }
              />
              <HourField
                label="Practical teaching hours"
                value={curriculum.practical_teaching_hours}
                proposedValue={curriculum.proposed_practical_teaching_hours}
                requirement={curriculum.practical_teaching_hours_requirement}
                disabled={!editable}
                onValue={(value) =>
                  setCourseField("practical_teaching_hours", value)
                }
                onRequirement={(value) =>
                  setCourseField("practical_teaching_hours_requirement", value)
                }
                onProposedValue={(value) =>
                  setCourseField("proposed_practical_teaching_hours", value)
                }
              />
              <TextListField
                label="Learning objectives"
                values={curriculum.learning_objectives}
                disabled={!editable}
                onChange={(values) =>
                  setCourseField("learning_objectives", values)
                }
              />
              <TextListField
                label="Required technologies"
                values={curriculum.required_technologies}
                disabled={!editable}
                onChange={(values) =>
                  setCourseField("required_technologies", values)
                }
              />
              <TextListField
                label="Selected datasets"
                values={curriculum.datasets}
                disabled={!editable}
                onChange={(values) => setCourseField("datasets", values)}
              />
              <TextListField
                label="Hardware requirements"
                values={curriculum.required_hardware}
                disabled={!editable}
                onChange={(values) =>
                  setCourseField("required_hardware", values)
                }
              />
              <TextListField
                label="Supporting teaching deliverables"
                values={curriculum.supporting_deliverables}
                disabled={!editable}
                onChange={(values) =>
                  setCourseField("supporting_deliverables", values)
                }
              />
              <label className="field field-wide">
                Expected engineering deliverable
                <textarea
                  rows={2}
                  value={curriculum.final_deliverable ?? ""}
                  disabled={!editable}
                  onChange={(event) =>
                    setCourseField(
                      "final_deliverable",
                      event.target.value || null,
                    )
                  }
                />
              </label>
            </div>
          </section>

          <section
            className="ingestion-curriculum"
            aria-label="Project and task hierarchy"
          >
            <div className="section-heading">
              <div>
                <p className="eyebrow">CURRICULUM</p>
                <h2>Ordered project and task structure</h2>
              </div>
              <button
                className="quiet-button"
                disabled={!editable}
                onClick={addProject}
              >
                Add project
              </button>
            </div>
            {curriculum.projects.map((project, projectIndex) => (
              <details
                className="ingestion-project"
                key={`${project.original_number}-${project.position}`}
                open
              >
                <summary>
                  <span>{String(project.position + 1).padStart(2, "0")}</span>
                  <strong>{project.title_zh || "Untitled project"}</strong>
                  <small>{project.tasks.length} tasks</small>
                </summary>
                <div className="ingestion-project-editor">
                  <div className="ingestion-order-actions">
                    <button
                      type="button"
                      className="quiet-button"
                      disabled={!editable || projectIndex === 0}
                      onClick={() => moveProject(projectIndex, -1)}
                    >
                      Move up
                    </button>
                    <button
                      type="button"
                      className="quiet-button"
                      disabled={
                        !editable ||
                        projectIndex === curriculum.projects.length - 1
                      }
                      onClick={() => moveProject(projectIndex, 1)}
                    >
                      Move down
                    </button>
                  </div>
                  <label className="field">
                    Project title
                    <input
                      value={project.title_zh ?? ""}
                      disabled={!editable}
                      onChange={(event) =>
                        updateProject(projectIndex, {
                          title_zh: event.target.value || null,
                        })
                      }
                    />
                  </label>
                  <small className="source-title-note">
                    Source title:{" "}
                    {JSON.stringify(
                      sourceProjectFor(ingestion, project, projectIndex)
                        ?.title_zh ?? null,
                    )}
                  </small>
                  <button
                    type="button"
                    className="row-archive"
                    disabled={!editable}
                    onClick={() => removeProject(projectIndex)}
                  >
                    Remove project
                  </button>
                  <label className="field">
                    Project description
                    <textarea
                      rows={2}
                      value={project.description ?? ""}
                      disabled={!editable}
                      onChange={(event) =>
                        updateProject(projectIndex, {
                          description: event.target.value || null,
                        })
                      }
                    />
                  </label>
                  <label className="field">
                    Project teaching hours
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={project.teaching_hours ?? ""}
                      disabled={!editable}
                      onChange={(event) =>
                        updateProject(projectIndex, {
                          teaching_hours:
                            event.target.value === ""
                              ? null
                              : Number(event.target.value),
                          teaching_hours_proposed: false,
                        })
                      }
                    />
                    {project.teaching_hours_proposed && (
                      <small>
                        Parsed as a proposal; confirm its status before saving.
                      </small>
                    )}
                  </label>
                  <TextListField
                    label="Project objectives"
                    values={project.objectives}
                    disabled={!editable}
                    onChange={(objectives) =>
                      updateProject(projectIndex, { objectives })
                    }
                  />
                  <ol className="ingestion-task-list">
                    {project.tasks.map((task, taskIndex) => (
                      <li key={`${task.original_number}-${task.position}`}>
                        <div className="ingestion-order-actions">
                          <button
                            type="button"
                            className="quiet-button"
                            disabled={!editable || taskIndex === 0}
                            onClick={() =>
                              moveTask(projectIndex, taskIndex, -1)
                            }
                          >
                            Move up
                          </button>
                          <button
                            type="button"
                            className="quiet-button"
                            disabled={
                              !editable ||
                              taskIndex === project.tasks.length - 1
                            }
                            onClick={() => moveTask(projectIndex, taskIndex, 1)}
                          >
                            Move down
                          </button>
                        </div>
                        <label className="field">
                          Task {taskIndex + 1}
                          <input
                            value={task.title_zh ?? ""}
                            disabled={!editable}
                            onChange={(event) =>
                              updateTask(projectIndex, taskIndex, {
                                title_zh: event.target.value || null,
                              })
                            }
                          />
                        </label>
                        <small className="source-title-note">
                          Source title:{" "}
                          {JSON.stringify(
                            sourceTaskFor(
                              ingestion,
                              project,
                              task,
                              projectIndex,
                              taskIndex,
                            )?.title_zh ?? null,
                          )}
                        </small>
                        <label className="field ingestion-move-task">
                          Move task to project
                          <select
                            aria-label={`Move task ${taskIndex + 1} to project`}
                            value={projectIndex}
                            disabled={
                              !editable || curriculum.projects.length < 2
                            }
                            onChange={(event) =>
                              moveTaskToProject(
                                projectIndex,
                                taskIndex,
                                Number(event.target.value),
                              )
                            }
                          >
                            {curriculum.projects.map((target, targetIndex) => (
                              <option value={targetIndex} key={targetIndex}>
                                {targetIndex + 1}.{" "}
                                {target.title_zh || "Untitled project"}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="field">
                          Task description
                          <textarea
                            rows={2}
                            value={task.description ?? ""}
                            disabled={!editable}
                            onChange={(event) =>
                              updateTask(projectIndex, taskIndex, {
                                description: event.target.value || null,
                              })
                            }
                          />
                        </label>
                        <label className="field">
                          Task teaching hours
                          <input
                            type="number"
                            min="0"
                            step="0.01"
                            value={task.teaching_hours ?? ""}
                            disabled={!editable}
                            onChange={(event) =>
                              updateTask(projectIndex, taskIndex, {
                                teaching_hours:
                                  event.target.value === ""
                                    ? null
                                    : Number(event.target.value),
                              })
                            }
                          />
                        </label>
                        <label className="confirm-consent">
                          <input
                            type="checkbox"
                            checked={task.teaching_hours_proposed}
                            disabled={!editable || task.teaching_hours === null}
                            onChange={(event) =>
                              updateTask(projectIndex, taskIndex, {
                                teaching_hours_proposed: event.target.checked,
                              })
                            }
                          />
                          Treat this value as a proposed allocation, not an
                          official requirement.
                        </label>
                        <TextListField
                          label="Explicit task requirements"
                          values={task.requirements}
                          disabled={!editable}
                          onChange={(requirements) =>
                            updateTask(projectIndex, taskIndex, {
                              requirements,
                            })
                          }
                        />
                        {task.requirements.length > 0 && (
                          <small>
                            Requirements retained:{" "}
                            {task.requirements.join("; ")}
                          </small>
                        )}
                        <button
                          type="button"
                          className="row-archive"
                          disabled={!editable}
                          onClick={() => removeTask(projectIndex, taskIndex)}
                        >
                          Remove task
                        </button>
                      </li>
                    ))}
                  </ol>
                  <button
                    className="quiet-button"
                    type="button"
                    disabled={!editable}
                    onClick={() => addTask(projectIndex)}
                  >
                    Add task
                  </button>
                </div>
              </details>
            ))}
          </section>
          {curriculum.unrecognized_content.length > 0 && (
            <details className="ingestion-unrecognized">
              <summary>
                Unrecognized source content (
                {curriculum.unrecognized_content.length})
              </summary>
              <pre>{curriculum.unrecognized_content.join("\n")}</pre>
            </details>
          )}
        </div>
        <aside className="ingestion-source-compare">
          <p className="eyebrow">SOURCE PROVENANCE</p>
          <h2>Original text</h2>
          <p>
            The extracted text is unchanged. File bytes are preserved
            separately.
          </p>
          <details open>
            <summary>Compare with extracted source</summary>
            <pre>
              {ingestion.source_text ||
                "No selectable text was extracted. You can enter a corrected curriculum above."}
            </pre>
          </details>
          {ingestion.review_changes.length > 0 && (
            <details className="ingestion-review-changes">
              <summary>
                Source-to-review corrections ({ingestion.review_changes.length})
              </summary>
              <ul>
                {ingestion.review_changes.map((change, index) => (
                  <li key={`${change.revision}-${change.path}-${index}`}>
                    <code>{change.path}</code>
                    <span>
                      {JSON.stringify(change.source_value)} →{" "}
                      {JSON.stringify(change.reviewed_value)}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </aside>
      </div>

      <section
        className="ingestion-confirm-panel"
        aria-labelledby="confirm-heading"
      >
        <div>
          <p className="eyebrow">STEP 3 · CONFIRMATION</p>
          <h2 id="confirm-heading">Create one integrated course.</h2>
          <p>
            {curriculum.projects.length} projects and {taskCount} tasks will be
            written together. No project or task hours are inferred.
          </p>
          {blockingWarnings.length > 0 && (
            <p className="form-error">
              Resolve {blockingWarnings.length} structural error(s) before
              confirmation.
            </p>
          )}
          {saved && (
            <p className="ingestion-saved" role="status">
              Review saved at revision {ingestion.revision}.
            </p>
          )}
        </div>
        <div className="ingestion-confirm-actions">
          <button
            className="quiet-button"
            disabled={busy || !editable}
            onClick={() => void saveReview()}
          >
            {busy ? "Saving…" : "Save review"}
          </button>
          <label className="confirm-consent">
            <input
              type="checkbox"
              checked={confirmedByUser}
              disabled={!saved || blockingWarnings.length > 0}
              onChange={(event) => setConfirmedByUser(event.target.checked)}
            />{" "}
            I reviewed the course structure and want to create it.
          </label>
          <button
            className="primary-button"
            disabled={
              busy || !saved || !confirmedByUser || blockingWarnings.length > 0
            }
            onClick={() => void confirm()}
          >
            {busy ? "Creating course…" : "Confirm and create course"}
          </button>
        </div>
      </section>
    </section>
  );
}

function HourField({
  label,
  value,
  proposedValue,
  requirement,
  disabled,
  onValue,
  onRequirement,
  onProposedValue,
}: {
  label: string;
  value: string | number | null;
  proposedValue: string | number | null;
  requirement: HoursRequirement;
  disabled: boolean;
  onValue: (value: number | null) => void;
  onRequirement: (value: HoursRequirement) => void;
  onProposedValue: (value: number | null) => void;
}) {
  return (
    <div className="field ingestion-hour-field">
      <span>{label}</span>
      <div className="ingestion-hour-inputs">
        <input
          aria-label={`${label} value`}
          type="number"
          min="0"
          step="0.01"
          value={value ?? ""}
          disabled={disabled}
          onChange={(event) =>
            onValue(
              event.target.value === "" ? null : Number(event.target.value),
            )
          }
        />
        <select
          aria-label={`${label} qualifier`}
          value={requirement}
          disabled={disabled}
          onChange={(event) =>
            onRequirement(event.target.value as HoursRequirement)
          }
        >
          <option value="unspecified">Unspecified</option>
          <option value="exact">Exact</option>
          <option value="minimum">Minimum</option>
          <option value="proposed">Proposed</option>
        </select>
      </div>
      <label className="ingestion-proposed-hours">
        Proposed allocation (separate from official requirement)
        <input
          aria-label={`${label} proposed allocation`}
          type="number"
          min="0"
          step="0.01"
          value={proposedValue ?? ""}
          disabled={disabled}
          onChange={(event) =>
            onProposedValue(
              event.target.value === "" ? null : Number(event.target.value),
            )
          }
        />
      </label>
    </div>
  );
}

function TextListField({
  label,
  values,
  disabled,
  onChange,
}: {
  label: string;
  values: string[];
  disabled: boolean;
  onChange: (values: string[]) => void;
}) {
  return (
    <label className="field">
      {label}
      <textarea
        rows={3}
        value={values.join("\n")}
        disabled={disabled}
        onChange={(event) =>
          onChange(
            event.target.value
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean),
          )
        }
      />
      <small>One value per line; source order is preserved.</small>
    </label>
  );
}

function sameSourceReference(
  left: ParsedProject["source_references"],
  right: ParsedProject["source_references"],
): boolean {
  return left.some((candidate) =>
    right.some(
      (reference) =>
        candidate.line_start === reference.line_start &&
        candidate.line_end === reference.line_end &&
        candidate.excerpt === reference.excerpt,
    ),
  );
}

function sourceProjectFor(
  ingestion: IngestionDetail,
  project: ParsedProject,
  index: number,
): ParsedProject | undefined {
  return (
    ingestion.source_curriculum.projects.find(
      (source) =>
        source.source_references.length > 0 &&
        sameSourceReference(
          source.source_references,
          project.source_references,
        ),
    ) ??
    ingestion.source_curriculum.projects.find(
      (source) =>
        project.original_number !== null &&
        source.original_number === project.original_number,
    ) ??
    ingestion.source_curriculum.projects[index]
  );
}

function sourceTaskFor(
  ingestion: IngestionDetail,
  project: ParsedProject,
  task: ParsedTask,
  projectIndex: number,
  taskIndex: number,
): ParsedTask | undefined {
  const allSourceTasks = ingestion.source_curriculum.projects.flatMap(
    (sourceProject) => sourceProject.tasks,
  );
  const byReference = allSourceTasks.find(
    (source) =>
      source.source_references.length > 0 &&
      sameSourceReference(source.source_references, task.source_references),
  );
  if (byReference) return byReference;
  const sourceProject = sourceProjectFor(ingestion, project, projectIndex);
  if (!sourceProject) return undefined;
  return (
    sourceProject.tasks.find(
      (source) =>
        source.source_references.length > 0 &&
        sameSourceReference(source.source_references, task.source_references),
    ) ??
    sourceProject.tasks.find(
      (source) =>
        task.original_number !== null &&
        source.original_number === task.original_number,
    ) ??
    sourceProject.tasks[taskIndex]
  );
}
