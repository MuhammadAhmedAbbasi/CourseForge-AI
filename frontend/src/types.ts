export type LifecycleStatus = "draft" | "active" | "completed" | "archived";
export type WorkStatus =
  | "pending"
  | "in_progress"
  | "blocked"
  | "completed"
  | "failed"
  | "cancelled";
export type VerificationStatus =
  | "not_verified"
  | "pending"
  | "passed"
  | "failed"
  | "inconclusive";
export type ApprovalStatus =
  | "not_requested"
  | "pending"
  | "approved"
  | "rejected"
  | "cancelled";
export type HoursRequirement = "exact" | "minimum" | "proposed" | "unspecified";

export interface Course {
  id: string;
  revision: number;
  created_at: string;
  updated_at: string;
  title_zh: string;
  title_en: string | null;
  description: string | null;
  positioning: string | null;
  learning_objectives: string[];
  final_deliverable: string | null;
  original_outline: string | null;
  total_teaching_hours: string | null;
  practical_teaching_hours: string | null;
  total_teaching_hours_requirement: HoursRequirement;
  practical_teaching_hours_requirement: HoursRequirement;
  /** Legacy shared qualifier; unspecified when the independent values differ. */
  teaching_hours_requirement: HoursRequirement;
  teaching_hours: string | null;
  status: LifecycleStatus;
  project_count: number;
  task_count: number;
}

export interface CourseListResponse {
  items: Course[];
  total: number;
  limit: number;
  offset: number;
}

export interface CourseStats {
  active_courses: number;
  non_archived_courses: number;
  archived_courses: number;
  projects: number;
  tasks: number;
}

export interface Project {
  id: string;
  revision: number;
  created_at: string;
  updated_at: string;
  course_id: string;
  title_zh: string;
  title_en: string | null;
  description: string | null;
  learning_objectives: string[];
  position: number;
  teaching_hours: string | null;
  status: LifecycleStatus;
  task_count: number;
}

export interface Task {
  id: string;
  revision: number;
  created_at: string;
  updated_at: string;
  project_id: string;
  title_zh: string;
  title_en: string | null;
  description: string | null;
  position: number;
  teaching_hours: string | null;
  status: WorkStatus;
  verification_status: VerificationStatus;
  approval_status: ApprovalStatus;
}

export interface CurriculumProject extends Project {
  tasks: Task[];
}

export interface CurriculumResponse {
  course: Course;
  projects: CurriculumProject[];
}

export interface TechnicalContext {
  id: string;
  revision: number;
  created_at: string;
  updated_at: string;
  course_id: string;
  technologies: string[];
  datasets: string[];
  models: string[];
  hardware: string[];
  constraints: string[];
  approved_notes: string | null;
}

export interface CourseCreateInput {
  title_zh: string;
  title_en?: string | null;
  description?: string | null;
  positioning?: string | null;
  learning_objectives?: string[];
  final_deliverable?: string | null;
  original_outline?: string | null;
  total_teaching_hours?: number | null;
  practical_teaching_hours?: number | null;
  total_teaching_hours_requirement?: HoursRequirement;
  practical_teaching_hours_requirement?: HoursRequirement;
  /** Legacy input qualifier accepted for existing CF-002 clients. */
  teaching_hours_requirement?: HoursRequirement;
}
