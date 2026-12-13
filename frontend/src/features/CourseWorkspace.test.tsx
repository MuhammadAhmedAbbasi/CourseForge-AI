import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { createProject, getCurriculum, getTechnicalContext } from "../api";
import { CourseWorkspace } from "./CourseWorkspace";

vi.mock("../api", () => ({
  createProject: vi.fn(),
  createTask: vi.fn(),
  getCurriculum: vi.fn(),
  getTechnicalContext: vi.fn(),
  updateCourse: vi.fn(),
  updateProject: vi.fn(),
  updateTask: vi.fn(),
  updateTechnicalContext: vi.fn(),
}));

const course = {
  id: "course-id",
  revision: 1,
  created_at: "2026-12-13T00:00:00Z",
  updated_at: "2026-12-13T00:00:00Z",
  title_zh: "工业视觉课程",
  title_en: null,
  description: null,
  positioning: null,
  learning_objectives: [],
  final_deliverable: null,
  original_outline: null,
  total_teaching_hours: null,
  practical_teaching_hours: null,
  total_teaching_hours_requirement: "unspecified" as const,
  practical_teaching_hours_requirement: "unspecified" as const,
  teaching_hours_requirement: "unspecified" as const,
  teaching_hours: null,
  status: "draft" as const,
  project_count: 0,
  task_count: 0,
};

const context = {
  id: "context-id",
  revision: 1,
  created_at: course.created_at,
  updated_at: course.updated_at,
  course_id: course.id,
  technologies: ["Python"],
  datasets: ["FabriD"],
  models: [],
  hardware: [],
  constraints: [],
  approved_notes: null,
};

describe("CourseWorkspace", () => {
  it("shows ordered curriculum and adds a persisted project", async () => {
    const user = userEvent.setup();
    vi.mocked(getCurriculum).mockResolvedValue({ course, projects: [] });
    vi.mocked(getTechnicalContext).mockResolvedValue(context);
    const createdProject = {
      id: "project-id",
      revision: 1,
      created_at: course.created_at,
      updated_at: course.updated_at,
      course_id: course.id,
      title_zh: "项目一",
      title_en: null,
      description: null,
      learning_objectives: [],
      position: 0,
      teaching_hours: null,
      status: "draft" as const,
      task_count: 0,
    };
    vi.mocked(createProject).mockResolvedValue(createdProject);
    vi.mocked(getCurriculum)
      .mockResolvedValueOnce({ course, projects: [] })
      .mockResolvedValueOnce({
        course: { ...course, project_count: 1 },
        projects: [{ ...createdProject, tasks: [] }],
      });

    render(<CourseWorkspace courseId={course.id} onBack={vi.fn()} />);
    expect(
      await screen.findByRole("heading", { name: "工业视觉课程" }),
    ).toBeTruthy();
    expect(screen.getByText("FabriD")).toBeTruthy();
    await user.click(screen.getAllByRole("button", { name: "Add project" })[0]);
    await user.type(
      screen.getByLabelText("Original Chinese project title"),
      "项目一",
    );
    await user.click(screen.getAllByRole("button", { name: "Add project" })[1]);
    await waitFor(() =>
      expect(createProject).toHaveBeenCalledWith(course.id, {
        title_zh: "项目一",
        description: null,
      }),
    );
    expect(screen.getByRole("button", { name: /项目一/ })).toBeTruthy();
  });

  it("renders persisted tasks in their ordered project hierarchy", async () => {
    const project = {
      id: "project-id",
      revision: 1,
      created_at: course.created_at,
      updated_at: course.updated_at,
      course_id: course.id,
      title_zh: "项目一：视觉检测",
      title_en: null,
      description: null,
      learning_objectives: [],
      position: 0,
      teaching_hours: null,
      status: "draft" as const,
      task_count: 1,
      tasks: [
        {
          id: "task-id",
          revision: 1,
          created_at: course.created_at,
          updated_at: course.updated_at,
          project_id: "project-id",
          title_zh: "任务一：配置采集",
          title_en: null,
          description: null,
          position: 0,
          teaching_hours: null,
          status: "pending" as const,
          verification_status: "not_verified" as const,
          approval_status: "not_requested" as const,
        },
      ],
    };
    vi.mocked(getCurriculum).mockResolvedValue({ course, projects: [project] });
    vi.mocked(getTechnicalContext).mockResolvedValue(context);
    const user = userEvent.setup();
    render(<CourseWorkspace courseId={course.id} onBack={vi.fn()} />);
    await user.click(
      await screen.findByRole("button", { name: /项目一：视觉检测/ }),
    );
    expect(
      await screen.findByRole("button", { name: /任务一：配置采集/ }),
    ).toBeTruthy();
    expect(
      screen.getByRole("button", { name: /项目一：视觉检测/ }),
    ).toBeTruthy();
  });
});
