import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { listCourses } from "../api";
import { CoursesPage } from "./CoursesPage";

vi.mock("../api", () => ({ listCourses: vi.fn(), archiveCourse: vi.fn() }));

const course = {
  id: "course-id",
  revision: 1,
  created_at: "2026-12-13T00:00:00Z",
  updated_at: "2026-12-13T00:00:00Z",
  title_zh: "工业视觉课程",
  title_en: "Industrial vision",
  description: "Build a reliable inspection workflow.",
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
  project_count: 2,
  task_count: 4,
};

describe("CoursesPage", () => {
  it("renders persisted backend course values and opens the selected course", async () => {
    vi.mocked(listCourses).mockResolvedValue({
      items: [course],
      total: 1,
      limit: 100,
      offset: 0,
    });
    const onOpenCourse = vi.fn();
    render(<CoursesPage onOpenCourse={onOpenCourse} />);
    const row = await screen.findByRole("button", {
      name: "Open 工业视觉课程",
    });
    expect(row).toBeTruthy();
    expect(screen.getByText("Industrial vision")).toBeTruthy();
    expect(
      screen.getByText("Build a reliable inspection workflow."),
    ).toBeTruthy();
    expect(row.closest(".course-table-row")?.textContent).toContain(
      "2 projects",
    );
    await userEvent.click(row);
    expect(onOpenCourse).toHaveBeenCalledWith("course-id");
  });

  it("loads an empty state after a backend failure and offers a retry", async () => {
    vi.mocked(listCourses)
      .mockRejectedValueOnce(new Error("Database is unavailable"))
      .mockResolvedValueOnce({ items: [], total: 0, limit: 100, offset: 0 });
    render(<CoursesPage onOpenCourse={vi.fn()} />);
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Database is unavailable",
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() =>
      expect(screen.getByText("No courses match this view.")).toBeTruthy(),
    );
  });
});
