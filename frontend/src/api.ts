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
  const response = await fetch(apiUrl(path), {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init.body ? { "Content-Type": "application/json" } : {}),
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
