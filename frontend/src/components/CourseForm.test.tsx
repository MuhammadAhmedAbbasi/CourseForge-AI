import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CourseForm } from "./CourseForm";
import { createCourse } from "../api";

vi.mock("../api", () => ({ createCourse: vi.fn() }));

const savedCourse = {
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

describe("CourseForm", () => {
  beforeEach(() => vi.mocked(createCourse).mockResolvedValue(savedCourse));

  it("submits the original title, hour qualifiers, and null unknown hours", async () => {
    const user = userEvent.setup();
    const onCreated = vi.fn();
    render(<CourseForm onCreated={onCreated} onCancel={vi.fn()} />);
    await user.type(
      screen.getByLabelText(/Original Chinese title/),
      "工业视觉课程",
    );
    await user.selectOptions(
      screen.getByLabelText("Total hours requirement"),
      "minimum",
    );
    await user.selectOptions(
      screen.getByLabelText("Practical hours requirement"),
      "exact",
    );
    await user.type(screen.getByLabelText(/Total teaching hours/), "64");
    await user.click(screen.getByRole("button", { name: "Create course" }));
    await waitFor(() => expect(createCourse).toHaveBeenCalledOnce());
    expect(createCourse).toHaveBeenCalledWith(
      expect.objectContaining({
        title_zh: "工业视觉课程",
        total_teaching_hours: 64,
        practical_teaching_hours: null,
        total_teaching_hours_requirement: "minimum",
        practical_teaching_hours_requirement: "exact",
      }),
    );
    expect(onCreated).toHaveBeenCalledWith(savedCourse);
  });

  it("shows the backend conflict and keeps the form available for recovery", async () => {
    vi.mocked(createCourse).mockRejectedValueOnce(
      new Error("A conflict occurred."),
    );
    const user = userEvent.setup();
    render(<CourseForm onCreated={vi.fn()} onCancel={vi.fn()} />);
    await user.type(
      screen.getByLabelText(/Original Chinese title/),
      "工业视觉课程",
    );
    await user.click(screen.getByRole("button", { name: "Create course" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "A conflict occurred.",
    );
    expect(
      (
        screen.getByRole("button", {
          name: "Create course",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false);
  });

  it("rejects whitespace-only official titles before calling the API", async () => {
    render(<CourseForm onCreated={vi.fn()} onCancel={vi.fn()} />);
    fireEvent.change(screen.getByLabelText(/Original Chinese title/), {
      target: { value: "   " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create course" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "original Chinese title is required",
    );
    expect(createCourse).not.toHaveBeenCalled();
  });
});
