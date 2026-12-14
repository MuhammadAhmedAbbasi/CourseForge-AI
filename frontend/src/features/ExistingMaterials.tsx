import { useCallback, useEffect, useMemo, useState } from "react";
import type { CurriculumResponse, TechnicalContext } from "../types";
import {
  cancelCourseImport,
  confirmCourseImport,
  createCourseImport,
  downloadImportedFile,
  getCourseImport,
  getImportOptions,
  listCourseImports,
  listImportedFiles,
  listTechnicalContextRevisions,
  scanCourseImport,
  updateCourseImportReview,
  uploadImportFile,
  verifyImportedFile,
} from "../importsApi";
import type {
  ContextRevision,
  ImportAssociation,
  ImportDetail,
  ImportFileAction,
  ImportOptions,
  ImportReviewInput,
} from "../importsApi";

interface ExistingMaterialsProps {
  courseId: string;
  curriculum: CurriculumResponse;
  context: TechnicalContext;
}

const MAX_BROWSER_FILES = 500;

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 * 1024 * 1024)
    return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function associationKey(value: ImportAssociation): string {
  return `${value.scope}:${value.project_id ?? ""}:${value.task_id ?? ""}`;
}

function associationLabel(
  value: ImportAssociation,
  curriculum: CurriculumResponse,
): string {
  if (value.scope === "course") return "Whole course";
  const project = curriculum.projects.find(
    (item) => item.id === value.project_id,
  );
  if (!project) return "Unknown project";
  if (value.scope === "project") return project.title_zh;
  const task = project.tasks.find((item) => item.id === value.task_id);
  return task ? `${project.title_zh} / ${task.title_zh}` : project.title_zh;
}

function existingContextValue(context: TechnicalContext, key: string): string {
  const value = context[key as keyof TechnicalContext];
  if (Array.isArray(value)) return value.join(", ") || "No existing values";
  if (typeof value === "string") return value || "No existing value";
  return "No existing value";
}

function isConflictError(error: unknown): boolean {
  return (
    error instanceof Error &&
    /revision conflict|current revision/i.test(error.message)
  );
}

export function ExistingMaterials({
  courseId,
  curriculum,
  context,
}: ExistingMaterialsProps) {
  const [options, setOptions] = useState<ImportOptions | null>(null);
  const [imports, setImports] = useState<ImportDetail[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ImportDetail | null>(null);
  const [managedFiles, setManagedFiles] = useState<
    Awaited<ReturnType<typeof listImportedFiles>>["items"]
  >([]);
  const [revisionCount, setRevisionCount] = useState(0);
  const [contextRevisions, setContextRevisions] = useState<ContextRevision[]>(
    [],
  );
  const [sourceMode, setSourceMode] = useState<"uploads" | "local">("uploads");
  const [files, setFiles] = useState<File[]>([]);
  const [localRootId, setLocalRootId] = useState("");
  const [relativeDirectory, setRelativeDirectory] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [associationFilter, setAssociationFilter] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);

  const loadOverview = useCallback(async () => {
    const [nextOptions, nextImports, nextFiles, revisions] = await Promise.all([
      getImportOptions(courseId),
      listCourseImports(courseId),
      listImportedFiles(courseId),
      listTechnicalContextRevisions(courseId),
    ]);
    setOptions(nextOptions);
    setImports(
      await Promise.all(
        nextImports.items
          .slice(0, 20)
          .map((item) => getCourseImport(courseId, item.id).catch(() => null)),
      ).then((items) =>
        items.filter((item): item is ImportDetail => item !== null),
      ),
    );
    setManagedFiles(nextFiles.items);
    setRevisionCount(revisions.total);
    setContextRevisions(revisions.items);
    setLocalRootId((current) => current || nextOptions.roots[0]?.id || "");
  }, [courseId]);

  useEffect(() => {
    let active = true;
    void Promise.all([
      getImportOptions(courseId),
      listCourseImports(courseId),
      listImportedFiles(courseId),
      listTechnicalContextRevisions(courseId),
    ])
      .then(async ([nextOptions, nextImports, nextFiles, revisions]) => {
        if (!active) return;
        const details = await Promise.all(
          nextImports.items
            .slice(0, 20)
            .map((item) =>
              getCourseImport(courseId, item.id).catch(() => null),
            ),
        );
        if (!active) return;
        setOptions(nextOptions);
        setImports(
          details.filter((item): item is ImportDetail => item !== null),
        );
        setManagedFiles(nextFiles.items);
        setRevisionCount(revisions.total);
        setContextRevisions(revisions.items);
        setLocalRootId(nextOptions.roots[0]?.id ?? "");
      })
      .catch((caught: unknown) => {
        if (active)
          setError(
            caught instanceof Error
              ? caught.message
              : "Existing materials could not be loaded.",
          );
      });
    return () => {
      active = false;
    };
  }, [courseId]);

  const projects = useMemo(() => curriculum.projects, [curriculum.projects]);
  const visibleFiles = useMemo(
    () =>
      (detail?.files ?? []).filter((file) => {
        const matchesCategory =
          categoryFilter === "all" || file.category === categoryFilter;
        const matchesAssociation =
          associationFilter === "all" ||
          (associationFilter === "assigned"
            ? file.associations.length > 0
            : file.associations.length === 0);
        return matchesCategory && matchesAssociation;
      }),
    [detail, categoryFilter, associationFilter],
  );
  const categories = useMemo(
    () =>
      [...new Set((detail?.files ?? []).map((file) => file.category))].sort(),
    [detail],
  );

  const taskMaterials = useMemo(() => {
    const byTask = new Map<string, typeof managedFiles>();
    for (const file of managedFiles) {
      for (const association of file.associations) {
        if (association.scope !== "task" || !association.task_id) continue;
        const current = byTask.get(association.task_id) ?? [];
        byTask.set(association.task_id, [...current, file]);
      }
    }
    return byTask;
  }, [managedFiles]);

  function applyDetail(next: ImportDetail) {
    const savedFiles = new Map(
      (next.review?.files ?? []).map((file) => [file.file_id, file]),
    );
    const savedFacts = next.review?.facts ?? [];
    const hydrated: ImportDetail = {
      ...next,
      files: next.files.map((file) => {
        const saved = savedFiles.get(file.id);
        return saved
          ? { ...file, action: saved.action, associations: saved.associations }
          : file;
      }),
      proposed_facts: next.proposed_facts.map((fact, index) => {
        const saved =
          savedFacts.find(
            (item) =>
              item.key === fact.key &&
              item.source_file_id === fact.source_file_id &&
              item.value === fact.value,
          ) ?? savedFacts[index];
        return saved
          ? {
              ...fact,
              decision: saved.decision,
              resolve_conflict: saved.resolve_conflict,
            }
          : fact;
      }),
    };
    setDetail(hydrated);
    setSelectedId(hydrated.id);
    setDirty(false);
    setImports((current) => {
      const without = current.filter((item) => item.id !== hydrated.id);
      return [hydrated, ...without].slice(0, 20);
    });
  }

  async function createUploadDraft() {
    if (!files.length) throw new Error("Choose at least one file to upload.");
    const maxFiles = Math.min(
      MAX_BROWSER_FILES,
      options?.limits.max_files ?? MAX_BROWSER_FILES,
    );
    if (files.length > maxFiles)
      throw new Error(`Select no more than ${maxFiles} files at a time.`);
    const maxFileBytes = options?.limits.max_file_bytes;
    if (maxFileBytes && files.some((file) => file.size > maxFileBytes))
      throw new Error(
        `Each selected file must be no larger than ${formatBytes(maxFileBytes)}.`,
      );
    const total = files.reduce((sum, file) => sum + file.size, 0);
    const maxTotal = options?.limits.max_total_bytes;
    if (maxTotal && total > maxTotal)
      throw new Error(
        `The selected files exceed the ${formatBytes(maxTotal)} import limit.`,
      );
    const initial = await createCourseImport(courseId, {
      source_type: "uploads",
      source_label: `${files.length} browser-selected file${files.length === 1 ? "" : "s"}`,
    });
    let revision = initial.revision;
    try {
      for (const file of files) {
        const relativePath =
          (file as File & { webkitRelativePath?: string }).webkitRelativePath ||
          file.name;
        const updated = await uploadImportFile(
          courseId,
          initial.id,
          relativePath,
          file,
          revision,
        );
        revision = updated.revision;
      }
      const scanned = await scanCourseImport(courseId, initial.id, revision);
      setFiles([]);
      return scanned;
    } catch (error) {
      try {
        applyDetail(await getCourseImport(courseId, initial.id));
      } catch {
        // Keep the upload error visible; a failed draft can be recovered from history.
      }
      throw error;
    }
  }

  async function startImport() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next =
        sourceMode === "uploads"
          ? await createUploadDraft()
          : await (async () => {
              const draft = await createCourseImport(courseId, {
                source_type: "local",
                source_label:
                  options?.roots.find((root) => root.id === localRootId)
                    ?.label ?? "Approved local source",
                root_id: localRootId,
                relative_directory: relativeDirectory,
              });
              return scanCourseImport(courseId, draft.id, draft.revision);
            })();
      applyDetail(next);
      setNotice(
        "Scan complete. Review every file and suggested association before saving.",
      );
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The import could not be scanned.",
      );
    } finally {
      setBusy(false);
    }
  }

  function guardDiscard(): boolean {
    if (!dirty) return true;
    return window.confirm("Discard unsaved import review changes?");
  }

  async function selectImport(id: string) {
    if (!guardDiscard()) return;
    setSelectedId(id);
    setBusy(true);
    setError(null);
    try {
      applyDetail(await getCourseImport(courseId, id));
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Import details could not be loaded.",
      );
    } finally {
      setBusy(false);
    }
  }

  function updateFile(
    fileId: string,
    update: (
      file: ImportDetail["files"][number],
    ) => ImportDetail["files"][number],
  ) {
    setDetail((current) => {
      if (!current) return current;
      return {
        ...current,
        files: current.files.map((file) =>
          file.id === fileId ? update(file) : file,
        ),
      };
    });
    setDirty(true);
  }

  function addAssociation(fileId: string, value: ImportAssociation) {
    const association: ImportAssociation = {
      scope: value.scope,
      ...(value.project_id ? { project_id: value.project_id } : {}),
      ...(value.task_id ? { task_id: value.task_id } : {}),
    };
    updateFile(fileId, (file) =>
      file.associations.some(
        (item) => associationKey(item) === associationKey(association),
      )
        ? file
        : { ...file, associations: [...file.associations, association] },
    );
  }

  async function saveReview() {
    if (!detail) return;
    if (
      detail.proposed_facts.some(
        (fact) => !fact.key.trim() || fact.value === "",
      )
    ) {
      setError(
        "Every technical fact needs a name and a value before review can be saved.",
      );
      return;
    }
    const acceptedConflicts = detail.proposed_facts.some(
      (fact) =>
        fact.conflict && fact.decision === "accept" && !fact.resolve_conflict,
    );
    if (acceptedConflicts) {
      setError(
        "Resolve each accepted technical-context conflict before saving.",
      );
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    const input: ImportReviewInput = {
      expected_revision: detail.revision,
      expected_context_revision:
        detail.expected_context_revision ?? context.revision,
      files: detail.files.map(({ id, action, associations }) => ({
        id,
        action,
        associations,
      })),
      facts: detail.proposed_facts.map((fact) => ({
        key: fact.key,
        value: fact.value,
        source_file_id: fact.source_file_id,
        origin: fact.origin,
        decision: fact.decision ?? "reject",
        resolve_conflict: fact.resolve_conflict ?? false,
      })),
    };
    try {
      applyDetail(await updateCourseImportReview(courseId, detail.id, input));
      setNotice("Review saved. Confirmation remains a separate step.");
    } catch (caught) {
      if (isConflictError(caught))
        setError(
          "Revision conflict: saved import or technical context changed. Your edits remain here; load the latest draft only when ready.",
        );
      else
        setError(
          caught instanceof Error
            ? caught.message
            : "The review could not be saved.",
        );
    } finally {
      setBusy(false);
    }
  }

  async function reloadLatest() {
    if (!detail || !guardDiscard()) return;
    setBusy(true);
    try {
      applyDetail(await getCourseImport(courseId, detail.id));
      setError(null);
      setNotice("Latest saved import review loaded.");
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The latest import could not be loaded.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function confirmImport() {
    if (!detail || detail.status !== "reviewed") return;
    if (
      !window.confirm(
        "Confirm this import? Approved files and technical facts will be linked to the course.",
      )
    )
      return;
    setBusy(true);
    setError(null);
    try {
      const confirmed = await confirmCourseImport(
        courseId,
        detail.id,
        detail.revision,
      );
      applyDetail(confirmed);
      setNotice(
        "Import confirmed. Imported files remain evidence of prior work, not task verification.",
      );
      void loadOverview().catch(() =>
        setError(
          "Import confirmed, but the course materials list could not refresh.",
        ),
      );
    } catch (caught) {
      if (isConflictError(caught))
        setError(
          "Revision conflict: the import changed before confirmation. Your review remains visible; reload the latest draft to continue.",
        );
      else
        setError(
          caught instanceof Error
            ? caught.message
            : "The import could not be confirmed.",
        );
    } finally {
      setBusy(false);
    }
  }

  async function cancelImport() {
    if (
      !detail ||
      !window.confirm(
        "Cancel this import draft? Original source files will remain unchanged.",
      )
    )
      return;
    setBusy(true);
    try {
      applyDetail(
        await cancelCourseImport(courseId, detail.id, detail.revision),
      );
      setNotice("Import draft cancelled.");
      void loadOverview().catch(() =>
        setError(
          "Import draft cancelled, but the import list could not refresh.",
        ),
      );
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The import could not be cancelled.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function verifyFile(fileId: string) {
    setBusy(true);
    setError(null);
    try {
      const result = await verifyImportedFile(courseId, fileId);
      setNotice(
        result.integrity_status === "verified"
          ? `SHA-256 verified for ${result.relative_path}.`
          : `Integrity status: ${result.integrity_status}.`,
      );
      const next = await listImportedFiles(courseId);
      setManagedFiles(next.items);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "File integrity could not be checked.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function downloadFile(file: ImportDetail["files"][number]) {
    setBusy(true);
    setError(null);
    try {
      const blob = await downloadImportedFile(courseId, file.id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = file.original_filename;
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The imported file could not be retrieved.",
      );
    } finally {
      setBusy(false);
    }
  }

  function updateFact(
    index: number,
    update: (
      fact: ImportDetail["proposed_facts"][number],
    ) => ImportDetail["proposed_facts"][number],
  ) {
    setDetail((current) =>
      current
        ? {
            ...current,
            proposed_facts: current.proposed_facts.map((fact, position) =>
              position === index ? update(fact) : fact,
            ),
          }
        : current,
    );
    setDirty(true);
  }

  function addManualFact() {
    if (!detail) return;
    setDetail({
      ...detail,
      proposed_facts: [
        ...detail.proposed_facts,
        {
          key: "technologies",
          value: "",
          source_file_id: null,
          origin: "user",
          conflict: false,
          decision: "accept",
          resolve_conflict: false,
        },
      ],
    });
    setDirty(true);
  }

  const isTerminal =
    detail?.status === "confirmed" || detail?.status === "cancelled";

  return (
    <section
      className="existing-materials"
      aria-labelledby="existing-materials-title"
    >
      <div className="section-heading">
        <div>
          <p className="eyebrow">ENGINEERING CONTINUITY</p>
          <h2 id="existing-materials-title">Existing materials.</h2>
          <p className="existing-materials-intro">
            Inventory local course files and record reviewed associations.
            Importing files never runs code or changes task completion,
            verification, or approval.
          </p>
        </div>
      </div>
      {error && (
        <div className="workspace-error compact" role="alert">
          <p>{error}</p>
          {isConflictError(new Error(error)) && detail && (
            <button
              className="quiet-button"
              onClick={() => void reloadLatest()}
            >
              Load latest draft
            </button>
          )}
        </div>
      )}
      {notice && (
        <p className="existing-notice" role="status">
          {notice}
        </p>
      )}
      <section
        className="existing-task-readiness"
        aria-labelledby="existing-task-readiness-title"
      >
        <h3 id="existing-task-readiness-title">Task material inventory</h3>
        <p>
          These labels describe imported materials only; they are not task
          completion or verification results.
        </p>
        {curriculum.projects.map((project) => (
          <div className="existing-task-project" key={project.id}>
            <h4>{project.title_zh}</h4>
            {project.tasks.map((task) => {
              const files = taskMaterials.get(task.id) ?? [];
              const hasIntegrityIssue = files.some((file) =>
                [
                  "changed",
                  "integrity_error",
                  "missing",
                  "missing_or_unavailable",
                ].includes(file.integrity_status ?? ""),
              );
              return (
                <div className="existing-task-readiness-row" key={task.id}>
                  <span>{task.title_zh}</span>
                  <span>
                    {hasIntegrityIssue
                      ? "Materials need review"
                      : files.length
                        ? `Existing materials imported · ${files.length}`
                        : "No existing materials"}
                  </span>
                </div>
              );
            })}
          </div>
        ))}
      </section>
      {options && (
        <div className="existing-import-start">
          <div
            className="source-tabs"
            role="group"
            aria-label="Import source type"
          >
            <button
              type="button"
              className={sourceMode === "uploads" ? "active" : ""}
              onClick={() => setSourceMode("uploads")}
            >
              Choose files
            </button>
            <button
              type="button"
              className={sourceMode === "local" ? "active" : ""}
              onClick={() => setSourceMode("local")}
            >
              Approved local source
            </button>
          </div>
          {sourceMode === "uploads" ? (
            <div className="existing-upload-grid">
              <label>
                Choose multiple files
                <input
                  aria-label="Choose existing course files"
                  type="file"
                  multiple
                  onChange={(event) =>
                    setFiles(Array.from(event.currentTarget.files ?? []))
                  }
                />
              </label>
              <label>
                Choose a project folder
                <input
                  aria-label="Choose existing course folder"
                  type="file"
                  multiple
                  {...{ webkitdirectory: "" }}
                  onChange={(event) =>
                    setFiles(Array.from(event.currentTarget.files ?? []))
                  }
                />
              </label>
              <p>
                {files.length
                  ? `${files.length} files selected · ${formatBytes(files.reduce((sum, file) => sum + file.size, 0))}`
                  : "Folder selection depends on browser support. Multiple file selection is the fallback."}
              </p>
            </div>
          ) : (
            <div className="existing-local-grid">
              <label>
                Approved source
                <select
                  value={localRootId}
                  onChange={(event) => setLocalRootId(event.target.value)}
                >
                  {options.roots.map((root) => (
                    <option key={root.id} value={root.id}>
                      {root.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Folder within this source
                <input
                  value={relativeDirectory}
                  onChange={(event) => setRelativeDirectory(event.target.value)}
                  placeholder="project/subfolder"
                />
              </label>
              <p>
                Only configured root IDs and relative folders are sent. The
                browser cannot request an arbitrary host path.
              </p>
            </div>
          )}
          <div className="existing-start-actions">
            <small>
              {options.limits.max_files
                ? `Up to ${options.limits.max_files} files · ${formatBytes(options.limits.max_total_bytes ?? 0)} total`
                : "Local-only scan limits are enforced by the API."}
            </small>
            <button
              className="primary-button"
              disabled={
                busy ||
                !options ||
                (sourceMode === "uploads" ? files.length === 0 : !localRootId)
              }
              onClick={() => void startImport()}
            >
              {busy ? "Scanning…" : "Inventory materials"}
            </button>
          </div>
        </div>
      )}

      <div className="existing-work-grid">
        <aside className="existing-import-list" aria-label="Import drafts">
          <div className="section-heading">
            <div>
              <p className="eyebrow">IMPORT HISTORY</p>
              <h3>{imports.length} recent imports</h3>
            </div>
          </div>
          {imports.length === 0 ? (
            <p className="empty-inline">
              No existing materials have been imported.
            </p>
          ) : (
            imports.map((item) => (
              <button
                key={item.id}
                className={`existing-import-item ${selectedId === item.id ? "selected" : ""}`}
                onClick={() => void selectImport(item.id)}
              >
                <strong>{item.source_label}</strong>
                <span>
                  {item.status.replaceAll("_", " ")} · {item.file_count} files
                </span>
                <small>
                  {new Date(item.scanned_at ?? Date.now()).toLocaleDateString()}
                </small>
              </button>
            ))
          )}
          <div className="context-revision-note">
            <strong>Technical context</strong>
            <span>
              Revision {context.revision} · {revisionCount} recorded changes
            </span>
            {contextRevisions.length > 0 && (
              <details>
                <summary>Review provenance history</summary>
                {contextRevisions.map((revision) => (
                  <article key={revision.id}>
                    <strong>
                      Context revision {revision.context_revision}
                    </strong>
                    <span>Import {revision.import_id}</span>
                    <small>
                      {new Date(revision.created_at).toLocaleString()} ·{" "}
                      {revision.source_references.length} source references
                    </small>
                    <pre>
                      {JSON.stringify(
                        {
                          before: revision.before_values,
                          after: revision.after_values,
                        },
                        null,
                        2,
                      )}
                    </pre>
                  </article>
                ))}
              </details>
            )}
          </div>
        </aside>
        <div className="existing-review">
          {detail ? (
            <>
              <div className="section-heading">
                <div>
                  <p className="eyebrow">
                    {detail.source_type === "local"
                      ? "APPROVED LOCAL ROOT"
                      : "BROWSER UPLOAD"}
                  </p>
                  <h3>{detail.source_label}</h3>
                  <p>
                    {detail.file_count} files ·{" "}
                    {formatBytes(detail.total_bytes)} ·{" "}
                    {detail.status.replaceAll("_", " ")}
                  </p>
                </div>
                <span className={`status-pill ${detail.status}`}>
                  {detail.status}
                </span>
              </div>
              {detail.warnings.length > 0 && (
                <ul className="existing-warnings">
                  {detail.warnings.map((warning, index) => (
                    <li key={`${index}-${warning}`}>{warning}</li>
                  ))}
                </ul>
              )}
              {dirty && (
                <p className="existing-dirty-note" role="status">
                  Unsaved review changes remain local until Save review is
                  selected.
                </p>
              )}
              {detail.status !== "draft" && (
                <>
                  <div className="existing-filters">
                    <label>
                      Category
                      <select
                        value={categoryFilter}
                        onChange={(event) =>
                          setCategoryFilter(event.target.value)
                        }
                      >
                        <option value="all">All categories</option>
                        {categories.map((category) => (
                          <option key={category}>{category}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Association
                      <select
                        value={associationFilter}
                        onChange={(event) =>
                          setAssociationFilter(event.target.value)
                        }
                      >
                        <option value="all">All files</option>
                        <option value="assigned">Associated</option>
                        <option value="unassigned">Unassigned</option>
                      </select>
                    </label>
                  </div>
                  <div
                    className="import-confirmation-summary"
                    aria-label="Import review summary"
                  >
                    <span>
                      <strong>
                        {
                          detail.files.filter(
                            (file) => file.action === "managed",
                          ).length
                        }
                      </strong>{" "}
                      managed copies
                    </span>
                    <span>
                      <strong>
                        {
                          detail.files.filter(
                            (file) => file.action === "reference",
                          ).length
                        }
                      </strong>{" "}
                      external references
                    </span>
                    <span>
                      <strong>
                        {
                          detail.files.filter((file) => file.action === "skip")
                            .length
                        }
                      </strong>{" "}
                      skipped files
                    </span>
                    <span>
                      <strong>
                        {detail.files.reduce(
                          (count, file) => count + file.associations.length,
                          0,
                        )}
                      </strong>{" "}
                      approved associations
                    </span>
                    <span>
                      <strong>
                        {
                          detail.proposed_facts.filter(
                            (fact) => fact.decision === "accept",
                          ).length
                        }
                      </strong>{" "}
                      accepted context facts
                    </span>
                    <span>
                      Managed storage estimate:{" "}
                      {formatBytes(
                        detail.files
                          .filter((file) => file.action === "managed")
                          .reduce((sum, file) => sum + file.size_bytes, 0),
                      )}
                    </span>
                  </div>
                  <div className="existing-file-list">
                    {visibleFiles.map((file) => (
                      <article className="existing-file-row" key={file.id}>
                        <div className="existing-file-main">
                          <strong>{file.relative_path}</strong>
                          <span>
                            {file.category.replaceAll("_", " ")} ·{" "}
                            {formatBytes(file.size_bytes)} ·{" "}
                            {file.status.replaceAll("_", " ")}
                          </span>
                          {file.sha256 && <code>SHA-256 {file.sha256}</code>}
                          {file.duplicate_of && (
                            <small>Same content as {file.duplicate_of}</small>
                          )}
                          {file.warnings.map((warning) => (
                            <small className="edited-note" key={warning}>
                              {warning}
                            </small>
                          ))}
                          {Object.keys(file.metadata).length > 0 && (
                            <details>
                              <summary>Safe extracted metadata</summary>
                              <pre>
                                {JSON.stringify(file.metadata, null, 2)}
                              </pre>
                            </details>
                          )}
                        </div>
                        <label>
                          Storage
                          <select
                            aria-label={`Storage for ${file.relative_path}`}
                            value={file.action}
                            disabled={isTerminal || detail.status === "draft"}
                            onChange={(event) =>
                              updateFile(file.id, (current) => ({
                                ...current,
                                action: event.target.value as ImportFileAction,
                              }))
                            }
                          >
                            <option value="skip">Skip</option>
                            <option
                              value="managed"
                              disabled={
                                file.status === "skipped" ||
                                file.status === "rejected" ||
                                (options?.limits.max_file_bytes !== undefined &&
                                  file.size_bytes >
                                    options.limits.max_file_bytes)
                              }
                            >
                              Copy into CourseForge
                            </option>
                            <option
                              value="reference"
                              disabled={
                                detail.source_type !== "local" ||
                                file.status === "skipped" ||
                                file.status === "rejected"
                              }
                            >
                              Keep external reference
                            </option>
                          </select>
                        </label>
                        <div className="existing-association">
                          <label>
                            Associate with
                            <select
                              aria-label={`Associate ${file.relative_path}`}
                              disabled={isTerminal || detail.status === "draft"}
                              value=""
                              onChange={(event) => {
                                const value = event.target.value;
                                if (!value) return;
                                const [scope, projectId, taskId] =
                                  value.split("|");
                                addAssociation(file.id, {
                                  scope: scope as ImportAssociation["scope"],
                                  ...(projectId
                                    ? { project_id: projectId }
                                    : {}),
                                  ...(taskId ? { task_id: taskId } : {}),
                                });
                              }}
                            >
                              <option value="">Add association…</option>
                              <option value="course">Whole course</option>
                              {projects.map((project) => (
                                <optgroup
                                  key={project.id}
                                  label={project.title_zh}
                                >
                                  <option value={`project|${project.id}`}>
                                    Project: {project.title_zh}
                                  </option>
                                  {project.tasks.map((task) => (
                                    <option
                                      key={task.id}
                                      value={`task|${project.id}|${task.id}`}
                                    >
                                      Task: {task.title_zh}
                                    </option>
                                  ))}
                                </optgroup>
                              ))}
                            </select>
                          </label>
                          <div className="association-chips">
                            {file.associations.map((association) => (
                              <button
                                key={associationKey(association)}
                                disabled={
                                  isTerminal || detail.status === "draft"
                                }
                                title="Remove association"
                                onClick={() =>
                                  updateFile(file.id, (current) => ({
                                    ...current,
                                    associations: current.associations.filter(
                                      (item) =>
                                        associationKey(item) !==
                                        associationKey(association),
                                    ),
                                  }))
                                }
                              >
                                {associationLabel(association, curriculum)} ×
                              </button>
                            ))}
                          </div>
                          {file.suggested_associations.length > 0 && (
                            <details>
                              <summary>Suggested associations</summary>
                              {file.suggested_associations.map(
                                (suggestion, index) => (
                                  <button
                                    className="text-button"
                                    key={`${associationKey(suggestion)}-${index}`}
                                    disabled={
                                      isTerminal || detail.status === "draft"
                                    }
                                    onClick={() =>
                                      addAssociation(file.id, suggestion)
                                    }
                                  >
                                    {suggestion.label} · add suggestion
                                  </button>
                                ),
                              )}
                            </details>
                          )}
                        </div>
                      </article>
                    ))}
                    {!visibleFiles.length && (
                      <p className="empty-inline">
                        No files match these filters.
                      </p>
                    )}
                  </div>

                  <div className="existing-facts">
                    <div className="section-heading">
                      <div>
                        <p className="eyebrow">TECHNICAL CONTEXT REVIEW</p>
                        <h3>Source-linked facts.</h3>
                        <p>
                          Imported declarations are unverified until checked
                          separately. Existing confirmed context is never
                          silently replaced.
                        </p>
                      </div>
                      <button
                        className="quiet-button"
                        disabled={isTerminal}
                        onClick={addManualFact}
                      >
                        Add user fact
                      </button>
                    </div>
                    {detail.proposed_facts.map((fact, index) => {
                      const source = detail.files.find(
                        (file) => file.id === fact.source_file_id,
                      );
                      return (
                        <article
                          className={`existing-fact ${fact.conflict ? "conflict" : ""}`}
                          key={`${fact.key}-${fact.source_file_id ?? "manual"}-${index}`}
                        >
                          <div>
                            <label>
                              Technical context field
                              <select
                                aria-label={`Fact name ${index + 1}`}
                                disabled={
                                  isTerminal || detail.status === "draft"
                                }
                                value={fact.key}
                                onChange={(event) =>
                                  updateFact(index, (current) => ({
                                    ...current,
                                    key: event.target.value,
                                  }))
                                }
                              >
                                <option value="technologies">
                                  Technologies
                                </option>
                                <option value="datasets">Datasets</option>
                                <option value="models">Models</option>
                                <option value="hardware">Hardware</option>
                                <option value="constraints">Constraints</option>
                              </select>
                            </label>
                            <label>
                              Declared value
                              <input
                                aria-label={`Fact value ${index + 1}`}
                                disabled={
                                  isTerminal || detail.status === "draft"
                                }
                                value={
                                  typeof fact.value === "string"
                                    ? fact.value
                                    : JSON.stringify(fact.value)
                                }
                                onChange={(event) =>
                                  updateFact(index, (current) => ({
                                    ...current,
                                    value: event.target.value,
                                  }))
                                }
                              />
                            </label>
                            <small>
                              {fact.origin} · source:{" "}
                              {source?.relative_path ?? "entered by operator"}
                            </small>
                          </div>
                          {fact.conflict && (
                            <p className="conflict-message">
                              Existing confirmed value for {fact.key}:{" "}
                              <strong>
                                {existingContextValue(context, fact.key)}
                              </strong>
                              . Acceptance records this new source-linked fact
                              and preserves the current value.
                            </p>
                          )}
                          <label>
                            Decision
                            <select
                              aria-label={`Decision for ${fact.key}`}
                              disabled={isTerminal || detail.status === "draft"}
                              value={fact.decision ?? "reject"}
                              onChange={(event) =>
                                updateFact(index, (current) => ({
                                  ...current,
                                  decision: event.target.value as
                                    | "accept"
                                    | "reject",
                                }))
                              }
                            >
                              <option value="reject">Do not add</option>
                              <option value="accept">
                                Accept as an additional fact
                              </option>
                            </select>
                          </label>
                          {fact.conflict && fact.decision === "accept" && (
                            <label className="conflict-resolution">
                              <input
                                type="checkbox"
                                checked={fact.resolve_conflict ?? false}
                                onChange={(event) =>
                                  updateFact(index, (current) => ({
                                    ...current,
                                    resolve_conflict: event.target.checked,
                                  }))
                                }
                              />{" "}
                              I reviewed the conflict; retain both the existing
                              value and this source-linked value.
                            </label>
                          )}
                        </article>
                      );
                    })}
                  </div>
                </>
              )}
              {detail.status === "scanned" || detail.status === "reviewed" ? (
                <div className="existing-review-actions">
                  <button
                    className="quiet-button"
                    disabled={busy || !dirty}
                    onClick={() => void saveReview()}
                  >
                    Save review
                  </button>
                  {detail.status === "reviewed" && (
                    <button
                      className="primary-button"
                      disabled={busy || dirty}
                      onClick={() => void confirmImport()}
                    >
                      Confirm reviewed import
                    </button>
                  )}
                  <button
                    className="text-button"
                    disabled={busy || isTerminal}
                    onClick={() => void cancelImport()}
                  >
                    Cancel draft
                  </button>
                </div>
              ) : null}
            </>
          ) : (
            <div className="empty-inline">
              <h3>Review an import.</h3>
              <p>
                Choose an import to inspect its inventory, provenance, and
                technical facts.
              </p>
            </div>
          )}
        </div>
      </div>

      <section
        className="confirmed-materials"
        aria-labelledby="confirmed-materials-title"
      >
        <div className="section-heading">
          <div>
            <p className="eyebrow">COURSE MATERIALS</p>
            <h3 id="confirmed-materials-title">Confirmed imported files.</h3>
          </div>
          <span>{managedFiles.length} recent files</span>
        </div>
        {managedFiles.length === 0 ? (
          <p className="empty-inline">
            No files have been associated with this course.
          </p>
        ) : (
          <div className="confirmed-file-list">
            {managedFiles.map((file) => (
              <article key={file.id}>
                <div>
                  <strong>{file.relative_path}</strong>
                  <span>
                    {file.category.replaceAll("_", " ")} ·{" "}
                    {formatBytes(file.size_bytes)} ·{" "}
                    {file.integrity_status ?? "integrity unchecked"}
                  </span>
                  {file.associations.map((association) => (
                    <small key={associationKey(association)}>
                      {associationLabel(association, curriculum)}
                    </small>
                  ))}
                </div>
                <div className="confirmed-file-actions">
                  {file.action === "managed" && (
                    <button
                      className="quiet-button"
                      disabled={busy}
                      onClick={() => void downloadFile(file)}
                    >
                      Download managed copy
                    </button>
                  )}
                  {file.action === "managed" && (
                    <button
                      className="quiet-button"
                      disabled={busy}
                      onClick={() => void verifyFile(file.id)}
                    >
                      Verify managed copy
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </section>
  );
}
