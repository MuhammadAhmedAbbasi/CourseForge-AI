import { useState } from "react";
import type { FormEvent } from "react";
import { createCourse } from "../api";
import type { Course, CourseCreateInput, HoursRequirement } from "../types";

interface CourseFormProps {
  onCreated: (course: Course) => void;
  onCancel: () => void;
}

function lines(value: string): string[] {
  return value
    .split("\n")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function CourseForm({ onCreated, onCancel }: CourseFormProps) {
  const [titleZh, setTitleZh] = useState("");
  const [titleEn, setTitleEn] = useState("");
  const [description, setDescription] = useState("");
  const [positioning, setPositioning] = useState("");
  const [objectives, setObjectives] = useState("");
  const [deliverable, setDeliverable] = useState("");
  const [outline, setOutline] = useState("");
  const [totalHours, setTotalHours] = useState("");
  const [practicalHours, setPracticalHours] = useState("");
  const [totalRequirement, setTotalRequirement] =
    useState<HoursRequirement>("unspecified");
  const [practicalRequirement, setPracticalRequirement] =
    useState<HoursRequirement>("unspecified");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!titleZh.trim()) {
      setError("The original Chinese title is required.");
      return;
    }
    const parseHours = (value: string): number | null => {
      if (!value.trim()) return null;
      const parsed = Number(value);
      return Number.isFinite(parsed) && parsed >= 0 ? parsed : NaN;
    };
    const total = parseHours(totalHours);
    const practical = parseHours(practicalHours);
    if (Number.isNaN(total) || Number.isNaN(practical)) {
      setError("Teaching hours must be non-negative numbers.");
      return;
    }
    setSaving(true);
    setError(null);
    const input: CourseCreateInput = {
      title_zh: titleZh,
      title_en: titleEn || null,
      description: description || null,
      positioning: positioning || null,
      learning_objectives: lines(objectives),
      final_deliverable: deliverable || null,
      original_outline: outline || null,
      total_teaching_hours: total,
      practical_teaching_hours: practical,
      total_teaching_hours_requirement: totalRequirement,
      practical_teaching_hours_requirement: practicalRequirement,
    };
    try {
      onCreated(await createCourse(input));
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The course could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="form-panel" onSubmit={submit}>
      <div className="form-heading">
        <div>
          <p className="eyebrow">NEW COURSE</p>
          <h2>Give the course a clear beginning.</h2>
        </div>
        <button type="button" className="quiet-button" onClick={onCancel}>
          Close
        </button>
      </div>
      <div className="form-grid">
        <label className="field field-wide">
          Original Chinese title <span aria-hidden="true">*</span>
          <input
            value={titleZh}
            onChange={(event) => setTitleZh(event.target.value)}
            required
            maxLength={500}
            placeholder="例如：工业视觉缺陷检测综合项目实训"
          />
          <small>
            Stored exactly as entered. It will not be translated or normalized.
          </small>
        </label>
        <label className="field">
          English display title <span className="optional">Optional</span>
          <input
            value={titleEn}
            onChange={(event) => setTitleEn(event.target.value)}
            maxLength={500}
            placeholder="Industrial vision inspection"
          />
        </label>
        <label className="field">
          Total hours requirement
          <select
            value={totalRequirement}
            onChange={(event) =>
              setTotalRequirement(event.target.value as HoursRequirement)
            }
          >
            <option value="unspecified">Unspecified</option>
            <option value="exact">Exact</option>
            <option value="minimum">Minimum</option>
            <option value="proposed">Proposed</option>
          </select>
        </label>
        <label className="field">
          Practical hours requirement
          <select
            value={practicalRequirement}
            onChange={(event) =>
              setPracticalRequirement(event.target.value as HoursRequirement)
            }
          >
            <option value="unspecified">Unspecified</option>
            <option value="exact">Exact</option>
            <option value="minimum">Minimum</option>
            <option value="proposed">Proposed</option>
          </select>
        </label>
        <label className="field">
          Total teaching hours <span className="optional">Optional</span>
          <input
            inputMode="decimal"
            type="number"
            min="0"
            step="0.25"
            value={totalHours}
            onChange={(event) => setTotalHours(event.target.value)}
            placeholder="Unknown stays empty"
          />
        </label>
        <label className="field">
          Practical teaching hours <span className="optional">Optional</span>
          <input
            inputMode="decimal"
            type="number"
            min="0"
            step="0.25"
            value={practicalHours}
            onChange={(event) => setPracticalHours(event.target.value)}
            placeholder="Unknown stays empty"
          />
        </label>
        <label className="field field-wide">
          Description <span className="optional">Optional</span>
          <textarea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            rows={3}
            maxLength={10000}
            placeholder="What this course helps someone build or understand."
          />
        </label>
        <label className="field">
          Positioning <span className="optional">Optional</span>
          <textarea
            value={positioning}
            onChange={(event) => setPositioning(event.target.value)}
            rows={4}
            maxLength={10000}
            placeholder="Where this course sits in the curriculum."
          />
        </label>
        <label className="field">
          Learning objectives <span className="optional">One per line</span>
          <textarea
            value={objectives}
            onChange={(event) => setObjectives(event.target.value)}
            rows={4}
            placeholder="Explain the inspection pipeline\nEvaluate a model against evidence"
          />
        </label>
        <label className="field">
          Expected final deliverable <span className="optional">Optional</span>
          <textarea
            value={deliverable}
            onChange={(event) => setDeliverable(event.target.value)}
            rows={3}
            maxLength={10000}
            placeholder="The engineering result learners should produce."
          />
        </label>
        <label className="field">
          Original course outline <span className="optional">Optional</span>
          <textarea
            value={outline}
            onChange={(event) => setOutline(event.target.value)}
            rows={3}
            maxLength={50000}
            placeholder="Preserved source outline; parsing is a future milestone."
          />
        </label>
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="form-actions">
        <button type="button" className="quiet-button" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="primary-button" disabled={saving}>
          {saving ? "Saving…" : "Create course"}
          <span aria-hidden="true">↗</span>
        </button>
      </div>
    </form>
  );
}
