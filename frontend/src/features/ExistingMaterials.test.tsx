import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  cancelCourseImport,
  confirmCourseImport,
  createCourseImport,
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
import type { ImportDetail } from "../importsApi";
import type { CurriculumResponse, TechnicalContext } from "../types";
import { ExistingMaterials } from "./ExistingMaterials";

vi.mock("../importsApi", () => ({
  cancelCourseImport: vi.fn(),
  confirmCourseImport: vi.fn(),
  createCourseImport: vi.fn(),
  getCourseImport: vi.fn(),
  getImportOptions: vi.fn(),
  listCourseImports: vi.fn(),
  listImportedFiles: vi.fn(),
  listTechnicalContextRevisions: vi.fn(),
  scanCourseImport: vi.fn(),
  updateCourseImportReview: vi.fn(),
  uploadImportFile: vi.fn(),
  verifyImportedFile: vi.fn(),
}));

const curriculum: CurriculumResponse = {
  course: {
    id: "course-1",
    title_zh: "Course",
  } as CurriculumResponse["course"],
  projects: [
    {
      id: "project-1",
      title_zh: "Project 1",
      position: 0,
      tasks: [{ id: "task-1", title_zh: "Task 1", position: 0 }],
    } as CurriculumResponse["projects"][number],
  ],
};

const context: TechnicalContext = {
  id: "context-1",
  revision: 4,
  created_at: "2026-12-14T00:00:00Z",
  updated_at: "2026-12-14T00:00:00Z",
  course_id: "course-1",
  technologies: [],
  datasets: ["FabriD"],
  models: [],
  hardware: [],
  constraints: [],
  approved_notes: null,
};

const scanned: ImportDetail = {
  id: "import-1",
  course_id: "course-1",
  revision: 2,
  status: "scanned",
  source_type: "uploads",
  source_label: "1 browser-selected file",
  files: [
    {
      id: "file-1",
      relative_path: "src/preprocess.py",
      original_filename: "preprocess.py",
      extension: ".py",
      size_bytes: 80,
      sha256: "b".repeat(64),
      category: "source_code",
      media_type: "text/x-python",
      status: "inspected",
      warnings: [],
      metadata: { functions: ["resize_image"], execution: "not executed" },
      duplicate_of: null,
      action: "skip",
      suggested_associations: [
        {
          scope: "task",
          project_id: "project-1",
          task_id: "task-1",
          label: "Project 1 / Task 1",
        },
      ],
      associations: [],
    },
  ],
  proposed_facts: [
    {
      key: "datasets",
      value: "OtherDataset",
      source_file_id: "file-1",
      origin: "extracted",
      conflict: true,
      decision: "reject",
      resolve_conflict: false,
    },
  ],
  warnings: [],
  file_count: 1,
  total_bytes: 80,
  scanned_at: "2026-12-14T00:00:00Z",
  confirmed_at: null,
  expected_context_revision: 4,
};

const reviewed: ImportDetail = { ...scanned, revision: 3, status: "reviewed" };

describe("ExistingMaterials", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getImportOptions).mockResolvedValue({
      roots: [{ id: "approved-root", label: "Approved workspace" }],
      limits: {
        max_files: 500,
        max_total_bytes: 1000000,
        max_file_bytes: 100000,
      },
    });
    vi.mocked(listCourseImports).mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
    });
    vi.mocked(listImportedFiles).mockResolvedValue({
      items: [],
      total: 0,
      limit: 100,
      offset: 0,
    });
    vi.mocked(listTechnicalContextRevisions).mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
    });
    vi.mocked(createCourseImport).mockResolvedValue({
      id: "import-1",
      course_id: "course-1",
      status: "draft",
      source_type: "uploads",
      source_label: "1 browser-selected file",
      revision: 1,
      file_count: 0,
      total_bytes: 0,
      warnings: [],
      scanned_at: null,
    });
    vi.mocked(uploadImportFile).mockResolvedValue({
      id: "import-1",
      course_id: "course-1",
      revision: 2,
      status: "draft",
      source_type: "uploads",
      source_label: "1 browser-selected file",
      file_count: 1,
      total_bytes: 80,
      warnings: [],
      scanned_at: null,
    });
    vi.mocked(scanCourseImport).mockResolvedValue(scanned);
    vi.mocked(updateCourseImportReview).mockResolvedValue(reviewed);
    vi.mocked(confirmCourseImport).mockResolvedValue({
      ...reviewed,
      revision: 4,
      status: "confirmed",
    });
    vi.mocked(getCourseImport).mockResolvedValue(scanned);
    vi.mocked(cancelCourseImport).mockResolvedValue({
      ...scanned,
      status: "cancelled",
    });
    vi.mocked(verifyImportedFile).mockResolvedValue({
      ...scanned.files[0],
      action: "managed",
      integrity_status: "verified",
    });
  });

  it("uploads, inventories, maps, reviews a dataset conflict, and confirms explicitly", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(
      <ExistingMaterials
        courseId="course-1"
        curriculum={curriculum}
        context={context}
      />,
    );
    expect(await screen.findByText("No existing materials")).toBeTruthy();

    const file = new File(["def preprocess(): pass"], "preprocess.py", {
      type: "text/x-python",
    });
    await user.upload(
      await screen.findByLabelText("Choose existing course files"),
      file,
    );
    await user.click(
      screen.getByRole("button", { name: "Inventory materials" }),
    );
    expect(await screen.findByText("src/preprocess.py")).toBeTruthy();
    expect(screen.getByText(/FabriD/)).toBeTruthy();
    await user.click(screen.getByText("Suggested associations"));
    await user.click(
      screen.getByRole("button", { name: /Project 1 \/ Task 1/ }),
    );
    await user.selectOptions(
      screen.getByLabelText("Storage for src/preprocess.py"),
      "managed",
    );
    await user.selectOptions(
      screen.getByLabelText("Decision for datasets"),
      "accept",
    );
    await user.click(screen.getByRole("button", { name: "Save review" }));
    expect(
      await screen.findByText(
        /Resolve each accepted technical-context conflict/,
      ),
    ).toBeTruthy();

    await user.click(
      screen.getByRole("checkbox", { name: /I reviewed the conflict/ }),
    );
    await user.click(screen.getByRole("button", { name: "Save review" }));
    await waitFor(() =>
      expect(updateCourseImportReview).toHaveBeenCalledWith(
        "course-1",
        "import-1",
        expect.objectContaining({ expected_context_revision: 4 }),
      ),
    );
    await user.click(
      await screen.findByRole("button", { name: "Confirm reviewed import" }),
    );
    expect(confirmCourseImport).toHaveBeenCalledWith("course-1", "import-1", 3);
    expect(uploadImportFile).toHaveBeenCalledWith(
      "course-1",
      "import-1",
      "preprocess.py",
      file,
      1,
    );
    const reviewRequest = vi.mocked(updateCourseImportReview).mock.calls[0][2];
    expect(reviewRequest.files[0].action).toBe("managed");
    expect(reviewRequest.files[0].associations).toEqual([
      { scope: "task", project_id: "project-1", task_id: "task-1" },
    ]);
    expect(reviewRequest.facts[0]).toMatchObject({
      decision: "accept",
      resolve_conflict: true,
    });
    expect(screen.getByText(/not task verification/i)).toBeTruthy();
  });

  it("uses a configured local root and sends a relative directory only", async () => {
    const user = userEvent.setup();
    render(
      <ExistingMaterials
        courseId="course-1"
        curriculum={curriculum}
        context={context}
      />,
    );
    await user.click(
      await screen.findByRole("button", { name: "Approved local source" }),
    );
    await user.type(
      screen.getByLabelText("Folder within this source"),
      "project/current",
    );
    await user.click(
      screen.getByRole("button", { name: "Inventory materials" }),
    );
    await waitFor(() =>
      expect(createCourseImport).toHaveBeenCalledWith("course-1", {
        source_type: "local",
        source_label: "Approved workspace",
        root_id: "approved-root",
        relative_directory: "project/current",
      }),
    );
    expect(scanCourseImport).toHaveBeenCalledWith("course-1", "import-1", 1);
  });

  it("uploads selected files sequentially with the latest optimistic revision", async () => {
    const user = userEvent.setup();
    vi.mocked(uploadImportFile)
      .mockResolvedValueOnce({
        id: "import-1",
        course_id: "course-1",
        revision: 2,
        status: "draft",
        source_type: "uploads",
        source_label: "2 browser-selected files",
        file_count: 1,
        total_bytes: 8,
        warnings: [],
        scanned_at: null,
      })
      .mockResolvedValueOnce({
        id: "import-1",
        course_id: "course-1",
        revision: 3,
        status: "draft",
        source_type: "uploads",
        source_label: "2 browser-selected files",
        file_count: 2,
        total_bytes: 16,
        warnings: [],
        scanned_at: null,
      });
    render(
      <ExistingMaterials
        courseId="course-1"
        curriculum={curriculum}
        context={context}
      />,
    );
    const selected = [
      new File(["first"], "first.py"),
      new File(["second"], "second.py"),
    ];
    await user.upload(
      await screen.findByLabelText("Choose existing course files"),
      selected,
    );
    await user.click(
      screen.getByRole("button", { name: "Inventory materials" }),
    );
    await waitFor(() => expect(uploadImportFile).toHaveBeenCalledTimes(2));
    expect(
      vi.mocked(uploadImportFile).mock.calls.map((call) => call[4]),
    ).toEqual([1, 2]);
    expect(scanCourseImport).toHaveBeenCalledWith("course-1", "import-1", 3);
  });

  it("keeps local review values after a stale revision and asks before reloading", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.mocked(updateCourseImportReview).mockRejectedValueOnce(
      new Error("Revision conflict: current revision is newer"),
    );
    vi.mocked(getCourseImport).mockResolvedValueOnce({
      ...scanned,
      files: [{ ...scanned.files[0], metadata: { note: "latest" } }],
    });
    render(
      <ExistingMaterials
        courseId="course-1"
        curriculum={curriculum}
        context={context}
      />,
    );
    const file = new File(["x"], "preprocess.py");
    await user.upload(
      await screen.findByLabelText("Choose existing course files"),
      file,
    );
    await user.click(
      screen.getByRole("button", { name: "Inventory materials" }),
    );
    await screen.findByText("src/preprocess.py");
    await user.selectOptions(
      screen.getByLabelText("Storage for src/preprocess.py"),
      "managed",
    );
    await user.click(screen.getByRole("button", { name: "Save review" }));
    expect(await screen.findByText(/Your edits remain here/)).toBeTruthy();
    expect(
      (
        screen.getByLabelText(
          "Storage for src/preprocess.py",
        ) as HTMLSelectElement
      ).value,
    ).toBe("managed");
    await user.click(screen.getByRole("button", { name: "Load latest draft" }));
    await waitFor(() =>
      expect(getCourseImport).toHaveBeenCalledWith("course-1", "import-1"),
    );
    expect(
      (
        screen.getByLabelText(
          "Storage for src/preprocess.py",
        ) as HTMLSelectElement
      ).value,
    ).toBe("skip");
  });
});
