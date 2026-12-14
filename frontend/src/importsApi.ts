export type ImportStatus =
  | "draft"
  | "scanned"
  | "reviewed"
  | "confirmed"
  | "cancelled";
export type ImportFileAction = "skip" | "managed" | "reference";
export type AssociationScope = "course" | "project" | "task";

export interface ImportAssociation {
  scope: AssociationScope;
  project_id?: string;
  task_id?: string;
}

export interface SuggestedAssociation extends ImportAssociation {
  label: string;
  confidence?: "low" | "medium" | "high";
}

export interface ImportedFile {
  id: string;
  relative_path: string;
  original_filename: string;
  extension: string;
  size_bytes: number;
  sha256: string | null;
  category: string;
  media_type: string | null;
  status: "inspected" | "metadata_only" | "skipped" | "rejected";
  warnings: string[];
  metadata: Record<string, unknown>;
  duplicate_of: string | null;
  action: ImportFileAction;
  suggested_associations: SuggestedAssociation[];
  associations: ImportAssociation[];
  integrity_status?:
    | "unchecked"
    | "not_imported"
    | "verified"
    | "changed"
    | "integrity_error"
    | "missing"
    | "missing_or_unavailable";
}

export interface ProposedFact {
  key: string;
  value: unknown;
  source_file_id: string | null;
  origin: "extracted" | "user" | "proposed";
  conflict: boolean;
  decision?: "accept" | "reject";
  resolve_conflict?: boolean;
}

export interface ImportDetail {
  id: string;
  course_id: string;
  revision: number;
  status: ImportStatus;
  source_type: "uploads" | "local";
  source_label: string;
  files: ImportedFile[];
  proposed_facts: ProposedFact[];
  warnings: string[];
  file_count: number;
  total_bytes: number;
  scanned_at: string | null;
  confirmed_at: string | null;
  expected_context_revision?: number;
  review?: {
    files?: Array<{
      file_id: string;
      action: ImportFileAction;
      associations: ImportAssociation[];
    }>;
    facts?: Array<
      ProposedFact & {
        decision?: "accept" | "reject";
        resolve_conflict?: boolean;
      }
    >;
  };
}

export interface ImportSummary {
  id: string;
  course_id: string;
  revision: number;
  status: ImportStatus;
  source_type: "uploads" | "local";
  source_label: string;
  file_count: number;
  total_bytes: number;
  warnings: string[];
  scanned_at: string | null;
  confirmed_at?: string | null;
}

export interface ImportOptions {
  roots: Array<{ id: string; label: string }>;
  limits: Record<string, number>;
}

export interface ImportListResponse {
  items: ImportSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface ImportedFilesResponse {
  items: ImportedFile[];
  total: number;
  limit: number;
  offset: number;
}

export interface ContextRevision {
  id: string;
  import_id: string;
  context_revision: number;
  before_values: Record<string, unknown>;
  after_values: Record<string, unknown>;
  source_references: unknown[];
  created_at: string;
}

export interface ContextRevisionResponse {
  items: ContextRevision[];
  total: number;
  limit: number;
  offset: number;
}

export interface ImportReviewInput {
  expected_revision: number;
  expected_context_revision: number;
  files: Array<{
    id: string;
    action: ImportFileAction;
    associations: ImportAssociation[];
  }>;
  facts: Array<{
    key: string;
    value: unknown;
    source_file_id: string | null;
    origin: "extracted" | "user" | "proposed";
    decision: "accept" | "reject";
    resolve_conflict: boolean;
  }>;
}

interface APIError {
  error?: { message?: string };
}

function baseUrl(): string {
  const configured =
    import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
  return configured === "" ? "" : new URL(configured).origin;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isJson = typeof init.body === "string";
  const response = await fetch(`${baseUrl()}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(isJson ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
    cache: "no-store",
    credentials: "omit",
  });
  const body = (await response.json().catch(() => null)) as APIError | T | null;
  if (!response.ok) {
    const message =
      body && typeof body === "object" && "error" in body
        ? body.error?.message
        : undefined;
    throw new Error(message ?? `The API returned HTTP ${response.status}.`);
  }
  return body as T;
}

function coursePath(courseId: string): string {
  return `/api/v1/courses/${encodeURIComponent(courseId)}`;
}

export function getImportOptions(courseId: string): Promise<ImportOptions> {
  return request(`${coursePath(courseId)}/imports/options`);
}

export function listCourseImports(
  courseId: string,
  limit = 25,
  offset = 0,
): Promise<ImportListResponse> {
  return request(
    `${coursePath(courseId)}/imports?limit=${limit}&offset=${offset}`,
  );
}

export function createCourseImport(
  courseId: string,
  input:
    | { source_type: "uploads"; source_label: string }
    | {
        source_type: "local";
        source_label: string;
        root_id: string;
        relative_directory: string;
      },
): Promise<ImportSummary> {
  return request(`${coursePath(courseId)}/imports`, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function uploadImportFile(
  courseId: string,
  importId: string,
  relativePath: string,
  file: File,
  expectedRevision: number,
): Promise<ImportSummary> {
  const query = new URLSearchParams({
    relative_path: relativePath,
    expected_revision: String(expectedRevision),
  });
  return request(`${coursePath(courseId)}/imports/${importId}/files?${query}`, {
    method: "POST",
    headers: { "Content-Type": file.type || "application/octet-stream" },
    body: file,
  });
}

export function scanCourseImport(
  courseId: string,
  importId: string,
  expectedRevision: number,
): Promise<ImportDetail> {
  return request(`${coursePath(courseId)}/imports/${importId}/scan`, {
    method: "POST",
    body: JSON.stringify({ expected_revision: expectedRevision }),
  });
}

export function getCourseImport(
  courseId: string,
  importId: string,
): Promise<ImportDetail> {
  return request(`${coursePath(courseId)}/imports/${importId}`);
}

export function updateCourseImportReview(
  courseId: string,
  importId: string,
  input: ImportReviewInput,
): Promise<ImportDetail> {
  return request(`${coursePath(courseId)}/imports/${importId}/review`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function confirmCourseImport(
  courseId: string,
  importId: string,
  expectedRevision: number,
): Promise<ImportDetail> {
  return request(`${coursePath(courseId)}/imports/${importId}/confirm`, {
    method: "POST",
    body: JSON.stringify({ expected_revision: expectedRevision }),
  });
}

export function cancelCourseImport(
  courseId: string,
  importId: string,
  expectedRevision: number,
): Promise<ImportDetail> {
  return request(`${coursePath(courseId)}/imports/${importId}/cancel`, {
    method: "POST",
    body: JSON.stringify({ expected_revision: expectedRevision }),
  });
}

export function listImportedFiles(
  courseId: string,
  limit = 100,
  offset = 0,
): Promise<ImportedFilesResponse> {
  return request(
    `${coursePath(courseId)}/imported-files?limit=${limit}&offset=${offset}`,
  );
}

export function verifyImportedFile(
  courseId: string,
  fileId: string,
): Promise<ImportedFile> {
  return request(`${coursePath(courseId)}/imported-files/${fileId}/verify`, {
    method: "POST",
  });
}

export async function downloadImportedFile(
  courseId: string,
  fileId: string,
): Promise<Blob> {
  const response = await fetch(
    `${baseUrl()}${coursePath(courseId)}/imported-files/${fileId}/content`,
    {
      headers: { Accept: "application/octet-stream" },
      cache: "no-store",
      credentials: "omit",
    },
  );
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as APIError | null;
    throw new Error(
      body?.error?.message ?? `The API returned HTTP ${response.status}.`,
    );
  }
  return response.blob();
}

export function listTechnicalContextRevisions(
  courseId: string,
  limit = 25,
  offset = 0,
): Promise<ContextRevisionResponse> {
  return request(
    `${coursePath(courseId)}/technical-context/revisions?limit=${limit}&offset=${offset}`,
  );
}
