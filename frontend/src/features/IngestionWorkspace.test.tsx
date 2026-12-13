import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  confirmIngestion,
  createTextIngestion,
  getIngestion,
  updateIngestionReview,
  uploadCourseSource,
} from "../api";
import type { IngestionDetail, ParsedCourse } from "../api";
import { IngestionWorkspace } from "./IngestionWorkspace";

vi.mock("../api", () => ({
  confirmIngestion: vi.fn(),
  createTextIngestion: vi.fn(),
  getIngestion: vi.fn(),
  updateIngestionReview: vi.fn(),
  uploadCourseSource: vi.fn(),
}));

const curriculum: ParsedCourse = {
  title_zh: "工业视觉课程",
  title_en: null,
  description: null,
  positioning: null,
  industry_relevance: null,
  target_roles: [],
  learning_objectives: [],
  design_methodology: null,
  total_teaching_hours: null,
  total_teaching_hours_requirement: "unspecified",
  practical_teaching_hours: null,
  practical_teaching_hours_requirement: "unspecified",
  proposed_total_teaching_hours: null,
  proposed_practical_teaching_hours: null,
  required_technologies: [],
  required_hardware: [],
  datasets: ["FabriD"],
  final_deliverable: null,
  supporting_deliverables: [],
  projects: [
    {
      title_zh: "项目一",
      original_number: "1",
      position: 0,
      description: null,
      objectives: [],
      teaching_hours: null,
      teaching_hours_proposed: false,
      tasks: [
        {
          title_zh: "任务一",
          original_number: "1",
          position: 0,
          description: null,
          teaching_hours: null,
          teaching_hours_proposed: false,
          requirements: [],
          source_references: [],
        },
      ],
      source_references: [],
    },
  ],
  unrecognized_content: [],
  source_references: [],
};

const detail: IngestionDetail = {
  id: "ingestion-id",
  revision: 1,
  created_at: "2026-12-13T00:00:00Z",
  updated_at: "2026-12-13T00:00:00Z",
  source_type: "pasted_text",
  original_filename: null,
  source_sha256: "a".repeat(64),
  parser_version: "cf003-deterministic-1",
  status: "needs_review",
  warnings: [
    {
      code: "unrecognized_content",
      message: "One source line remains for review.",
      severity: "info",
      source_references: [
        { line_start: 2, line_end: 2, excerpt: "Other notes" },
      ],
    },
  ],
  curriculum,
  course_id: null,
  source_text: "工业视觉课程\n项目一：项目一\n任务一：任务一",
  source_file_reference: null,
};

describe("IngestionWorkspace", () => {
  beforeEach(() => {
    vi.mocked(createTextIngestion).mockResolvedValue(detail);
    vi.mocked(uploadCourseSource).mockResolvedValue(detail);
    vi.mocked(getIngestion).mockResolvedValue(detail);
    vi.mocked(updateIngestionReview).mockResolvedValue({
      ...detail,
      revision: 2,
      status: "ready_for_confirmation",
    });
    vi.mocked(confirmIngestion).mockResolvedValue({
      ingestion: {
        ...detail,
        revision: 3,
        status: "confirmed",
        course_id: "course-id",
      },
      course: {
        id: "course-id",
      } as never,
      already_confirmed: false,
    });
  });

  it("analyzes, displays warnings and source, saves review, then confirms navigation", async () => {
    const user = userEvent.setup();
    const onCreated = vi.fn();
    render(<IngestionWorkspace onBack={vi.fn()} onCreated={onCreated} />);

    await user.type(screen.getByLabelText("Course outline"), "工业视觉课程");
    await user.click(screen.getByRole("button", { name: "Analyze outline" }));
    expect(
      await screen.findByText("One source line remains for review."),
    ).toBeTruthy();
    expect(
      document.querySelector(".ingestion-source-compare pre")?.textContent,
    ).toBe(detail.source_text);
    expect(document.querySelectorAll(".ingestion-summary strong")).toHaveLength(
      3,
    );

    await user.click(screen.getByRole("button", { name: "Save review" }));
    await waitFor(() => expect(updateIngestionReview).toHaveBeenCalled());
    expect(screen.getByRole("status").textContent).toContain("Review saved");
    await user.click(
      screen.getByRole("checkbox", {
        name: "I reviewed the course structure and want to create it.",
      }),
    );
    await user.click(
      screen.getByRole("button", { name: "Confirm and create course" }),
    );
    await waitFor(() =>
      expect(confirmIngestion).toHaveBeenCalledWith("ingestion-id", 2),
    );
    expect(onCreated).toHaveBeenCalledWith("course-id");
  });

  it("uploads a local file and recovers from backend errors", async () => {
    const user = userEvent.setup();
    vi.mocked(uploadCourseSource).mockRejectedValueOnce(
      new Error("Parser unavailable"),
    );
    render(<IngestionWorkspace onBack={vi.fn()} onCreated={vi.fn()} />);
    const file = new File(["course"], "outline.txt", { type: "text/plain" });
    await user.upload(screen.getByLabelText("Select course source file"), file);
    await user.click(screen.getByRole("button", { name: "Analyze outline" }));
    expect(await screen.findByRole("alert")).toHaveProperty(
      "textContent",
      "Parser unavailable",
    );
    await user.click(screen.getByRole("button", { name: "Analyze outline" }));
    expect(await screen.findByText("Official requirements")).toBeTruthy();
    expect(uploadCourseSource).toHaveBeenCalledWith(file);
  });
});
