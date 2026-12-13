import type {
  Course,
  CourseCreateInput,
  CourseListResponse,
  CourseStats,
  CurriculumResponse,
  HoursRequirement,
  LifecycleStatus,
  Project,
  Task,
  TechnicalContext,
  WorkStatus,
} from "./types";

export interface Health {
  status: "ok";
  service: "courseforge-api";
  version: string;
  scope: "process";
}

interface APIError {
  error?: { code?: string; message?: string; request_id?: string };
}

function getBaseUrl(): string {
  const configured =
    import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
  if (configured === "") return "";
  const url = new URL(configured);
  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    url.pathname !== "/"
  ) {
    throw new Error(
      "Set VITE_API_BASE_URL to an HTTP(S) origin or an empty string.",
    );
  }
  return url.origin;
}

export function apiUrl(path: string): string {
  return `${getBaseUrl()}${path}`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const jsonBody = typeof init.body === "string";
  const response = await fetch(apiUrl(path), {
    ...init,
    headers: {
      Accept: "application/json",
      ...(jsonBody ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
    cache: "no-store",
    credentials: "omit",
  });
  const data = (await response.json().catch(() => null)) as APIError | T | null;
  if (!response.ok) {
    const message =
      typeof data === "object" && data && "error" in data
        ? data.error?.message
        : undefined;
    throw new Error(message ?? `The API returned HTTP ${response.status}.`);
  }
  return data as T;
}

export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const data = await request<Health>("/api/v1/health", { signal });
  if (
    data.status !== "ok" ||
    data.service !== "courseforge-api" ||
    data.scope !== "process"
  ) {
    throw new Error("The API returned an unexpected health response.");
  }
  return data;
}

export function listCourses(
  params: {
    search?: string;
    status?: LifecycleStatus | "all";
    limit?: number;
    offset?: number;
  } = {},
): Promise<CourseListResponse> {
  const query = new URLSearchParams({
    limit: String(params.limit ?? 100),
    offset: String(params.offset ?? 0),
  });
  if (params.search) query.set("q", params.search);
  if (params.status && params.status !== "all")
    query.set("status", params.status);
  return request<CourseListResponse>(`/api/v1/courses?${query}`);
}

export function getCourseStats(): Promise<CourseStats> {
  return request<CourseStats>("/api/v1/courses/stats");
}

export function createCourse(input: CourseCreateInput): Promise<Course> {
  return request<Course>("/api/v1/courses", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function getCourse(courseId: string): Promise<Course> {
  return request<Course>(`/api/v1/courses/${courseId}`);
}

export function updateCourse(
  courseId: string,
  expected_revision: number,
  fields: Partial<CourseCreateInput> & { status?: LifecycleStatus },
): Promise<Course> {
  return request<Course>(`/api/v1/courses/${courseId}`, {
    method: "PATCH",
    body: JSON.stringify({ expected_revision, ...fields }),
  });
}

export function archiveCourse(
  courseId: string,
  expected_revision: number,
): Promise<Course> {
  return request<Course>(`/api/v1/courses/${courseId}/archive`, {
    method: "POST",
    body: JSON.stringify({ expected_revision }),
  });
}

export function getCurriculum(courseId: string): Promise<CurriculumResponse> {
  return request<CurriculumResponse>(`/api/v1/courses/${courseId}/curriculum`);
}

export function createProject(
  courseId: string,
  input: Record<string, unknown>,
): Promise<Project> {
  return request<Project>(`/api/v1/courses/${courseId}/projects`, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function createTask(
  courseId: string,
  projectId: string,
  input: Record<string, unknown>,
): Promise<Task> {
  return request<Task>(
    `/api/v1/courses/${courseId}/projects/${projectId}/tasks`,
    {
      method: "POST",
      body: JSON.stringify(input),
    },
  );
}

export function updateProject(
  courseId: string,
  projectId: string,
  expected_revision: number,
  fields: Record<string, unknown>,
): Promise<Project> {
  return request<Project>(`/api/v1/courses/${courseId}/projects/${projectId}`, {
    method: "PATCH",
    body: JSON.stringify({ expected_revision, ...fields }),
  });
}

export function updateTask(
  courseId: string,
  projectId: string,
  taskId: string,
  expected_revision: number,
  fields: {
    title_en?: string | null;
    description?: string | null;
    status?: WorkStatus;
  },
): Promise<Task> {
  return request<Task>(
    `/api/v1/courses/${courseId}/projects/${projectId}/tasks/${taskId}`,
    { method: "PATCH", body: JSON.stringify({ expected_revision, ...fields }) },
  );
}

export function getTechnicalContext(
  courseId: string,
): Promise<TechnicalContext> {
  return request<TechnicalContext>(
    `/api/v1/courses/${courseId}/technical-context`,
  );
}

export interface SourceReference {
  line_start: number;
  line_end: number;
  excerpt: string;
}

export interface ParsingWarning {
  code: string;
  message: string;
  severity: "info" | "warning" | "error";
  source_references: SourceReference[];
}

export interface ParsedTask {
  title_zh: string | null;
  original_number: string | null;
  position: number;
  description: string | null;
  teaching_hours: string | number | null;
  teaching_hours_proposed: boolean;
  requirements: string[];
  source_references: SourceReference[];
}

export interface ParsedProject {
  title_zh: string | null;
  original_number: string | null;
  position: number;
  description: string | null;
  objectives: string[];
  teaching_hours: string | number | null;
  teaching_hours_proposed: boolean;
  tasks: ParsedTask[];
  source_references: SourceReference[];
}

export interface ParsedCourse {
  title_zh: string | null;
  title_en: string | null;
  description: string | null;
  positioning: string | null;
  industry_relevance: string | null;
  target_roles: string[];
  learning_objectives: string[];
  design_methodology: string | null;
  total_teaching_hours: string | number | null;
  total_teaching_hours_requirement: HoursRequirement;
  practical_teaching_hours: string | number | null;
  practical_teaching_hours_requirement: HoursRequirement;
  proposed_total_teaching_hours: string | number | null;
  proposed_practical_teaching_hours: string | number | null;
  required_technologies: string[];
  required_hardware: string[];
  datasets: string[];
  final_deliverable: string | null;
  supporting_deliverables: string[];
  projects: ParsedProject[];
  unrecognized_content: string[];
  source_references: SourceReference[];
}

export interface IngestionSummary {
  id: string;
  revision: number;
  created_at: string;
  updated_at: string;
  source_type: "pasted_text" | "txt" | "markdown" | "json" | "docx" | "pdf";
  original_filename: string | null;
  source_sha256: string;
  parser_version: string;
  status:
    | "uploaded"
    | "parsed"
    | "needs_review"
    | "ready_for_confirmation"
    | "confirmed"
    | "failed"
    | "cancelled";
  warnings: ParsingWarning[];
  curriculum: ParsedCourse;
  course_id: string | null;
}

export interface IngestionDetail extends IngestionSummary {
  source_text: string;
  source_file_reference: string | null;
  source_curriculum: ParsedCourse;
  review_changes: ReviewChange[];
}

export interface ReviewChange {
  path: string;
  source_value: unknown;
  reviewed_value: unknown;
  revision: number;
}

export interface IngestionConfirmationResponse {
  ingestion: IngestionSummary;
  course: Course;
  already_confirmed: boolean;
}

export function createTextIngestion(text: string): Promise<IngestionSummary> {
  return request<IngestionSummary>("/api/v1/ingestions/text", {
    method: "POST",
    body: JSON.stringify({ text }),
  });
}

export async function uploadCourseSource(
  file: File,
): Promise<IngestionSummary> {
  const query = new URLSearchParams({ filename: file.name });
  return request<IngestionSummary>(`/api/v1/ingestions/file?${query}`, {
    method: "POST",
    headers: { "Content-Type": file.type || "application/octet-stream" },
    body: await file.arrayBuffer(),
  });
}

export function getIngestion(ingestionId: string): Promise<IngestionDetail> {
  return request<IngestionDetail>(`/api/v1/ingestions/${ingestionId}`);
}

export function updateIngestionReview(
  ingestionId: string,
  revision: number,
  curriculum: ParsedCourse,
): Promise<IngestionDetail> {
  return request<IngestionDetail>(`/api/v1/ingestions/${ingestionId}/review`, {
    method: "PATCH",
    body: JSON.stringify({ expected_revision: revision, curriculum }),
  });
}

export function confirmIngestion(
  ingestionId: string,
  revision: number,
): Promise<IngestionConfirmationResponse> {
  return request<IngestionConfirmationResponse>(
    `/api/v1/ingestions/${ingestionId}/confirm`,
    { method: "POST", body: JSON.stringify({ expected_revision: revision }) },
  );
}

export function updateTechnicalContext(
  courseId: string,
  expected_revision: number,
  input: Omit<
    TechnicalContext,
    "id" | "revision" | "created_at" | "updated_at" | "course_id"
  >,
): Promise<TechnicalContext> {
  return request<TechnicalContext>(
    `/api/v1/courses/${courseId}/technical-context`,
    {
      method: "PATCH",
      body: JSON.stringify({ expected_revision, ...input }),
    },
  );
}

export const hourRequirementLabels: Record<HoursRequirement, string> = {
  exact: "Exact",
  minimum: "Minimum",
  proposed: "Proposed",
  unspecified: "Unspecified",
};
