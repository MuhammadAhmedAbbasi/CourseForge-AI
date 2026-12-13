"""Staged deterministic curriculum parsing; never invokes a model or network API."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError

from app.ingestion.extractors import SourceExtractionError
from app.schemas.ingestion import (
    ParsedCourse,
    ParsedJSONEnvelope,
    ParsedProject,
    ParsedTask,
    ParsingWarning,
    SourceReference,
    WarningSeverity,
)
from app.schemas.v1 import TeachingHoursRequirement

PARSER_VERSION = "cf003-deterministic-1"
_CHINESE_NUMERALS = (
    "\u96f6\u3007\u4e00\u4e8c\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u767e\u5343"
)
_PROJECT = re.compile(
    rf"^\s*(?:[-*+]\s*)?(?:\d+[.)\u3001]\s*)?(?:#{{1,6}}\s*)?(?:\u7b2c\s*)?\u9879\u76ee(?!(?:\u6559\u5b66)?\u5b66\u65f6)\s*"
    rf"(?P<number>(?:\d+(?:\.\d+)?|[{_CHINESE_NUMERALS}]+|[\uff08(][{_CHINESE_NUMERALS}0-9]+[\uff09)]))?"
    rf"\s*(?:[.\uff0e\u3001:\uff1a)\uff09-]\s*)?(?P<title>.*?)\s*$"
)
_PROJECT_ENGLISH = re.compile(
    r"^\s*(?:[-*+]\s*)?(?:\d+[.)]\s*)?(?:#\s*)?project(?!\s+hours?)\s*"
    r"(?P<number>\d+(?:\.\d+)?|[\uff08(][0-9]+[\uff09)])?"
    r"\s*[.\uff0e\u3001:\uff1a)\uff09-]?\s*(?P<title>.*?)\s*$",
    re.IGNORECASE,
)
_TASK = re.compile(
    rf"^\s*(?:[-*+]\s*)?(?:\d+[.)\u3001]\s*)?(?:#{{1,6}}\s*)?(?:\u7b2c\s*)?\u4efb\u52a1(?!(?:\u6559\u5b66)?\u5b66\u65f6)\s*"
    rf"(?P<number>(?:\d+(?:\.\d+)?|[{_CHINESE_NUMERALS}]+|[\uff08(][{_CHINESE_NUMERALS}0-9]+[\uff09)]))?"
    rf"\s*(?:[.\uff0e\u3001:\uff1a)\uff09-]\s*)?(?P<title>.*?)\s*$",
    re.IGNORECASE,
)
_ENGLISH_TASK = re.compile(
    r"^\s*(?:[-*+]\s*)?(?:#{1,6}\s*)?task(?!\s+hours?)\s*"
    r"(?P<number>\d+(?:\.\d+)?|[\uff08(][0-9]+[\uff09)])\s*"
    r"[.\uff0e\u3001:\uff1a)\uff09-]?\s*(?P<title>.*?)\s*$",
    re.IGNORECASE,
)
_NESTED_NUMBER = re.compile(
    r"^\s*(?P<number>\d+\.\d+)\s*[.\u3001:\uff1a)\uff09-]?\s*(?P<title>\S.*?)\s*$"
)
_HOUR = re.compile(
    rf"(?P<kind>\u5b9e\u8df5\u6559\u5b66\u5c0f\u65f6\u6570?|\u5b9e\u8df5\u6559\u5b66\u5b66\u65f6|"
    rf"\u5b9e\u8df5\u5c0f\u65f6\u6570?|\u5b9e\u8df5\u5b66\u65f6|\u5b9e\u8bad\u5b66\u65f6|"
    rf"\u603b\u6559\u5b66\u5c0f\u65f6\u6570?|\u603b\u6559\u5b66\u5b66\u65f6|\u603b\u5b66\u65f6\u6570?|"
    rf"\u8bfe\u7a0b\u603b\u5b66\u65f6|\u603b\u6559\u5b66\u65f6\u95f4|"
    rf"\u9879\u76ee\u6559\u5b66\u5b66\u65f6|\u9879\u76ee\u5b66\u65f6|"
    rf"\u4efb\u52a1\u6559\u5b66\u5b66\u65f6|\u4efb\u52a1\u5b66\u65f6|project\s+hours?|task\s+hours?|"
    rf"practical\s+teaching\s+hours?|practical\s+hours?|total\s+teaching\s+hours?|total\s+hours?)"
    rf"\s*[:\uff1a=]?\s*"
    rf"(?P<qualifier>\u4e0d\u5c11\u4e8e|\u4e0d\u4f4e\u4e8e|\u81f3\u5c11|\u81f3\u591a|\u4e0d\u8d85\u8fc7|"
    rf"exact|minimum|\u7cbe\u786e|\u6700\u4f4e|"
    rf"\u5efa\u8bae|\u8ba1\u5212|\u62df\u5b9a|at\s+least|no\s+less\s+than|minimum|proposed|planned)?\s*"
    rf"(?P<value>\d+(?:\.\d+)?|[{_CHINESE_NUMERALS}]+)",
    re.IGNORECASE,
)
_FIELD_LABELS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "title_en",
        re.compile(
            r"^(?:\u8bfe\u7a0b\u82f1\u6587\u540d\u79f0|\u82f1\u6587\u526f\u6807\u9898|title\s*en|english\s*title)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "title_zh",
        re.compile(
            r"^(?:\u5b98\u65b9\u8bfe\u7a0b\u6807\u9898|official\s+course\s+title|\u8bfe\u7a0b\u540d\u79f0|\u8bfe\u7a0b\u6807\u9898|course\s*title)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "description",
        re.compile(
            r"^(?:\u8bfe\u7a0b\u7b80\u4ecb|\u8bfe\u7a0b\u63cf\u8ff0|\u8bfe\u7a0b\u6982\u8ff0|course\s*description)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "positioning",
        re.compile(r"^(?:\u8bfe\u7a0b\u5b9a\u4f4d|course\s*positioning)\s*[:\uff1a]\s*(.*)$", re.I),
    ),
    (
        "industry_relevance",
        re.compile(
            r"^(?:\u884c\u4e1a\u80cc\u666f|\u4ea7\u4e1a\u80cc\u666f|\u884c\u4e1a\u76f8\u5173\u6027|industry\s*relevance)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "learning_objectives",
        re.compile(
            r"^(?:\u8bfe\u7a0b\u76ee\u6807|\u5b66\u4e60\u76ee\u6807|course\s*objectives?|learning\s*objectives?)\s*[:\uff1a]?\s*(.*)$",
            re.I,
        ),
    ),
    (
        "design_methodology",
        re.compile(
            r"^(?:\u8bfe\u7a0b\u8bbe\u8ba1\u65b9\u6cd5|\u6559\u5b66\u8bbe\u8ba1\u65b9\u6cd5|design\s*methodology)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "required_technologies",
        re.compile(
            r"^(?:\u6240\u9700\u6280\u672f|\u6280\u672f\u8981\u6c42|\u6280\u672f\u6808|required\s*technologies)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "required_hardware",
        re.compile(
            r"^(?:\u6240\u9700\u786c\u4ef6|\u786c\u4ef6\u8981\u6c42|required\s*hardware)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "datasets",
        re.compile(
            r"^(?:\u7528\u6237\u9009\u62e9\u6570\u636e\u96c6|\u7528\u6237\u9009\u62e9\u7684?\u6570\u636e\u96c6|\u6240\u9009\u6570\u636e\u96c6|\u6570\u636e\u96c6|user-selected\s+dataset|datasets?)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "final_deliverable",
        re.compile(
            r"^(?:\u6700\u7ec8\u5de5\u7a0b\u4ea4\u4ed8\u7269|\u6700\u7ec8\u4ea4\u4ed8\u7269|\u8bfe\u7a0b\u4ea4\u4ed8\u7269|final\s*deliverable)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "supporting_deliverables",
        re.compile(
            r"^(?:\u914d\u5957\u6559\u5b66\u4ea4\u4ed8\u7269|\u8f85\u52a9\u4ea4\u4ed8\u7269|supporting\s*deliverables?)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
    (
        "target_roles",
        re.compile(
            r"^(?:\u76ee\u6807\u5c97\u4f4d|\u9002\u7528\u5c97\u4f4d|target\s*roles?)\s*[:\uff1a]\s*(.*)$",
            re.I,
        ),
    ),
)


def _cn_number(value: str) -> int | None:
    value = value.strip("\uff08\uff09() ")
    if value.isdigit():
        return int(value)
    digits = {
        char: index
        for index, char in enumerate("\u96f6\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d")
    }
    digits["\u3007"] = digits["\u96f6"]
    digits["\u4e24"] = 2
    if value and all(char in digits for char in value):
        return int("".join(str(digits[char]) for char in value))
    units = {"\u5341": 10, "\u767e": 100, "\u5343": 1000}
    total = current = 0
    for char in value:
        if char in digits:
            current = digits[char]
        elif char in units:
            unit = units[char]
            total += (current or (1 if unit == 10 else 0)) * unit
            current = 0
        else:
            return None
    result = total + current
    return result if result else None


def _reference(line_number: int, text: str) -> SourceReference:
    return SourceReference(line_start=line_number, line_end=line_number, excerpt=text[:500])


def _split_table_line(line: str) -> list[str] | None:
    candidate = line.strip()
    if "|" not in candidate and "\t" not in candidate:
        return None
    if candidate.startswith("|"):
        candidate = candidate[1:]
    if candidate.endswith("|"):
        candidate = candidate[:-1]
    cells = [cell.strip().strip("`*") for cell in re.split(r"\s*\|\s*|\t+", candidate)]
    cells = [cell for cell in cells if cell]
    if not cells or all(re.fullmatch(r"[-: ]+", cell) for cell in cells):
        return None
    return cells


def _line_content(line: str) -> str:
    line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)
    cells = _split_table_line(line)
    if cells:
        first = cells[0]
        rest = " | ".join(cells[1:])
        if re.match(
            r"^(?:\u7b2c\s*)?(?:\u9879\u76ee|\u4efb\u52a1)|^task\s*\d|^project\s*\d", first, re.I
        ):
            return f"{first}\uff1a{rest}" if rest else first
        if re.match(r"^\d+\.\d+", first) and rest:
            return f"{first} {rest}"
    return line.strip()


def _hour_value(value: str) -> Decimal | None:
    integer = _cn_number(value)
    try:
        return Decimal(integer if integer is not None else value).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _hour_requirement(qualifier: str | None) -> TeachingHoursRequirement:
    if qualifier and qualifier.lower() in {
        "at least",
        "no less than",
        "minimum",
        "exact",
        "精确",
        "最低",
    }:
        if qualifier.lower() in {"exact", "精确"}:
            return TeachingHoursRequirement.EXACT
        return TeachingHoursRequirement.MINIMUM
    if qualifier in {"\u4e0d\u5c11\u4e8e", "\u4e0d\u4f4e\u4e8e", "\u81f3\u5c11"}:
        return TeachingHoursRequirement.MINIMUM
    if qualifier and qualifier.lower() in {"proposed", "planned"}:
        return TeachingHoursRequirement.PROPOSED
    if qualifier in {"\u5efa\u8bae", "\u8ba1\u5212", "\u62df\u5b9a"}:
        return TeachingHoursRequirement.PROPOSED
    return TeachingHoursRequirement.EXACT


def _hours_warning(course: ParsedCourse) -> ParsingWarning | None:
    total = course.total_teaching_hours
    practical = course.practical_teaching_hours
    if total is None or practical is None:
        return None
    if (
        course.total_teaching_hours_requirement == TeachingHoursRequirement.EXACT
        and course.practical_teaching_hours_requirement
        in {TeachingHoursRequirement.EXACT, TeachingHoursRequirement.MINIMUM}
        and practical > total
    ):
        return ParsingWarning(
            code="inconsistent_official_hours",
            message="Practical hours exceed an exact total-hours requirement.",
            severity=WarningSeverity.ERROR,
        )
    return None


def _preserve_contract_overflow(course: ParsedCourse) -> list[ParsingWarning]:
    """Keep values too large for editable fields in source notes instead of truncating."""
    preserved: list[str] = []
    warnings: list[ParsingWarning] = []

    def move_scalar(label: str, value: str | None, maximum: int) -> str | None:
        if value is not None and len(value) > maximum:
            preserved.append(
                f"{label} exceeds {maximum} characters and was retained here:\n{value}"
            )
            return None
        return value

    def move_list(label: str, values: list[str], maximum: int) -> list[str]:
        kept: list[str] = []
        for index, value in enumerate(values):
            if len(value) > maximum:
                preserved.append(
                    f"{label}[{index}] exceeds {maximum} characters and was retained here:\n{value}"
                )
            else:
                kept.append(value)
        return kept

    for field in (
        "title_zh",
        "title_en",
    ):
        setattr(course, field, move_scalar(field, getattr(course, field), 500))
    for field in (
        "description",
        "positioning",
        "industry_relevance",
        "design_methodology",
        "final_deliverable",
    ):
        setattr(course, field, move_scalar(field, getattr(course, field), 10000))
    for field in (
        "target_roles",
        "learning_objectives",
        "required_technologies",
        "required_hardware",
        "datasets",
        "supporting_deliverables",
    ):
        setattr(course, field, move_list(field, getattr(course, field), 10000))
    for project_index, project in enumerate(course.projects):
        project.title_zh = move_scalar(f"projects[{project_index}].title_zh", project.title_zh, 500)
        project.description = move_scalar(
            f"projects[{project_index}].description", project.description, 10000
        )
        project.objectives = move_list(
            f"projects[{project_index}].objectives", project.objectives, 10000
        )
        for task_index, task in enumerate(project.tasks):
            task.title_zh = move_scalar(
                f"projects[{project_index}].tasks[{task_index}].title_zh",
                task.title_zh,
                500,
            )
            task.description = move_scalar(
                f"projects[{project_index}].tasks[{task_index}].description",
                task.description,
                10000,
            )
            task.requirements = move_list(
                f"projects[{project_index}].tasks[{task_index}].requirements",
                task.requirements,
                10000,
            )
    if preserved:
        course.unrecognized_content.extend(preserved)
        warnings.append(
            ParsingWarning(
                code="field_size_review_required",
                message=(
                    f"{len(preserved)} oversized parsed values were moved to unrecognized "
                    "content without truncation."
                ),
                severity=WarningSeverity.WARNING,
            )
        )
    return warnings


def validate_curriculum(course: ParsedCourse) -> list[ParsingWarning]:
    warnings: list[ParsingWarning] = []
    if not course.title_zh or not course.title_zh.strip():
        warnings.append(
            ParsingWarning(
                code="missing_course_title",
                message="Add the official Chinese course title.",
                severity=WarningSeverity.ERROR,
            )
        )
    if not course.projects:
        warnings.append(
            ParsingWarning(
                code="missing_projects",
                message="Add at least one project before confirmation.",
                severity=WarningSeverity.ERROR,
            )
        )
    else:
        seen_projects: set[str] = set()
        for project_index, project in enumerate(course.projects):
            if not project.title_zh or not project.title_zh.strip():
                warnings.append(
                    ParsingWarning(
                        code="missing_project_title",
                        message=f"Add a title for project at position {project.position + 1}.",
                        severity=WarningSeverity.ERROR,
                        source_references=project.source_references,
                    )
                )
            if project.original_number:
                if project.original_number in seen_projects:
                    warnings.append(
                        ParsingWarning(
                            code="duplicate_project_number",
                            message=(
                                f"Project number {project.original_number} appears more than once; "
                                "both entries were preserved."
                            ),
                            source_references=project.source_references,
                        )
                    )
                seen_projects.add(project.original_number)
            if project.position != project_index:
                warnings.append(
                    ParsingWarning(
                        code="project_position_mismatch",
                        message=(
                            "Project order values must match their displayed order "
                            "before confirmation."
                        ),
                        severity=WarningSeverity.ERROR,
                        source_references=project.source_references,
                    )
                )
            if not project.tasks:
                warnings.append(
                    ParsingWarning(
                        code="project_without_tasks",
                        message="This project has no tasks yet.",
                        source_references=project.source_references,
                    )
                )
            seen_tasks: set[str] = set()
            for task_index, task in enumerate(project.tasks):
                if task.position != task_index:
                    warnings.append(
                        ParsingWarning(
                            code="task_position_mismatch",
                            message=(
                                "Task order values must match their displayed order "
                                "before confirmation."
                            ),
                            severity=WarningSeverity.ERROR,
                            source_references=task.source_references,
                        )
                    )
                if not task.title_zh or not task.title_zh.strip():
                    warnings.append(
                        ParsingWarning(
                            code="missing_task_title",
                            message=f"Add a title for task at position {task.position + 1}.",
                            severity=WarningSeverity.ERROR,
                            source_references=task.source_references,
                        )
                    )
                if task.original_number:
                    if task.original_number in seen_tasks:
                        warnings.append(
                            ParsingWarning(
                                code="duplicate_task_number",
                                message=(
                                    f"Task number {task.original_number} appears more than once; "
                                    "both entries were preserved."
                                ),
                                source_references=task.source_references,
                            )
                        )
                    seen_tasks.add(task.original_number)
    hour_warning = _hours_warning(course)
    if hour_warning:
        warnings.append(hour_warning)
    if course.unrecognized_content:
        warnings.append(
            ParsingWarning(
                code="unrecognized_content",
                message=(
                    f"{len(course.unrecognized_content)} source lines remain available for review."
                ),
                severity=WarningSeverity.INFO,
            )
        )
    return warnings


def parse_text_outline(source_text: str) -> tuple[ParsedCourse, list[ParsingWarning]]:
    """Recognize labeled course facts and ordered project/task blocks from text."""
    course = ParsedCourse()
    warnings: list[ParsingWarning] = []
    pending_list_field: str | None = None
    pending_text_field: str | None = None
    current_project: ParsedProject | None = None
    current_task: ParsedTask | None = None
    saw_course_content = False

    for line_number, raw_line in enumerate(source_text.splitlines(), 1):
        line = _line_content(raw_line)
        if not line:
            continue
        project_match = _PROJECT.match(line) or _PROJECT_ENGLISH.match(line)
        task_match = _TASK.match(line) or _ENGLISH_TASK.match(line)
        if task_match is None and current_project is not None:
            task_match = _NESTED_NUMBER.match(line)
        if project_match and (project_match.group("number") or project_match.group("title")):
            raw_number = (project_match.group("number") or "").strip("\uff08\uff09() ")
            title = (project_match.group("title") or "").strip()
            project = ParsedProject(
                original_number=raw_number or None,
                position=len(course.projects),
                source_references=[_reference(line_number, raw_line.strip())],
            )
            project.title_zh = title or None
            course.projects.append(project)
            current_project = project
            current_task = None
            pending_list_field = pending_text_field = None
            saw_course_content = True
            if not raw_number:
                warnings.append(
                    ParsingWarning(
                        code="project_number_missing",
                        message="Project numbering is unclear; source order was preserved.",
                        source_references=project.source_references,
                    )
                )
            continue
        if task_match:
            raw_number = (task_match.group("number") or "").strip("\uff08\uff09() ")
            title = (task_match.group("title") or "").strip()
            if not current_project:
                course.unrecognized_content.append(raw_line)
                warnings.append(
                    ParsingWarning(
                        code="orphan_task",
                        message=(
                            "A task-like heading appears before any project and remains "
                            "in source notes."
                        ),
                        source_references=[_reference(line_number, raw_line.strip())],
                    )
                )
                continue
            task = ParsedTask(
                original_number=raw_number or None,
                position=len(current_project.tasks),
                source_references=[_reference(line_number, raw_line.strip())],
            )
            task.title_zh = title or None
            current_project.tasks.append(task)
            current_task = task
            pending_list_field = pending_text_field = None
            saw_course_content = True
            if not raw_number:
                warnings.append(
                    ParsingWarning(
                        code="task_number_missing",
                        message="Task numbering is unclear; source order was preserved.",
                        source_references=task.source_references,
                    )
                )
            continue

        proposed_prefix = re.match(
            r"^(?:\u5efa\u8bae|\u8ba1\u5212|\u62df\u5b9a|proposed)\s*", line, re.I
        )
        hour_line = line[proposed_prefix.end() :] if proposed_prefix else line
        hour_match = _HOUR.search(hour_line)
        if hour_match:
            value = _hour_value(hour_match.group("value"))
            if value is not None:
                kind = hour_match.group("kind").lower()
                field = (
                    "practical"
                    if any(token in kind for token in ("\u5b9e\u8df5", "\u5b9e\u8bad", "practical"))
                    else "total"
                )
                is_task_hours = "task" in kind or "\u4efb\u52a1" in kind
                is_project_hours = "project" in kind or "\u9879\u76ee" in kind
                raw_qualifier = hour_match.group("qualifier") or (
                    "proposed" if proposed_prefix else None
                )
                qualifier = _hour_requirement(raw_qualifier)
                if raw_qualifier in {"\u81f3\u591a", "\u4e0d\u8d85\u8fc7"}:
                    warnings.append(
                        ParsingWarning(
                            code="unsupported_maximum_hours_qualifier",
                            message=(
                                "A maximum-hours qualifier cannot be represented by the current "
                                "official-hours contract; review it manually."
                            ),
                            severity=WarningSeverity.ERROR,
                            source_references=[_reference(line_number, raw_line.strip())],
                        )
                    )
                    course.unrecognized_content.append(raw_line)
                    qualifier = TeachingHoursRequirement.UNSPECIFIED
                if is_task_hours and current_task:
                    current_task.teaching_hours = value
                    current_task.teaching_hours_proposed = (
                        qualifier == TeachingHoursRequirement.PROPOSED
                    )
                elif is_project_hours and current_project:
                    current_project.teaching_hours = value
                    current_project.teaching_hours_proposed = (
                        qualifier == TeachingHoursRequirement.PROPOSED
                    )
                elif is_task_hours or is_project_hours:
                    warnings.append(
                        ParsingWarning(
                            code="unscoped_curriculum_hours",
                            message=(
                                "A project/task hour value appeared outside its curriculum heading."
                            ),
                            severity=WarningSeverity.WARNING,
                            source_references=[_reference(line_number, raw_line.strip())],
                        )
                    )
                    course.unrecognized_content.append(raw_line)
                elif field == "practical" and qualifier == TeachingHoursRequirement.PROPOSED:
                    course.proposed_practical_teaching_hours = value
                elif field == "total" and qualifier == TeachingHoursRequirement.PROPOSED:
                    course.proposed_total_teaching_hours = value
                elif field == "practical":
                    course.practical_teaching_hours = value
                    course.practical_teaching_hours_requirement = qualifier
                else:
                    course.total_teaching_hours = value
                    course.total_teaching_hours_requirement = qualifier
                course.source_references.append(_reference(line_number, raw_line.strip()))
                line = (hour_line[: hour_match.start()] + hour_line[hour_match.end() :]).strip(
                    " :\uff1a,\uff0c\u3002;."
                )
                if not line:
                    continue

        if current_task and re.match(r"^(?:\u8981\u6c42|requirements?)\s*[:\uff1a]", line, re.I):
            requirement = re.sub(
                r"^(?:\u8981\u6c42|requirements?)\s*[:\uff1a]\s*", "", line, flags=re.I
            ).strip()
            if requirement:
                current_task.requirements.append(requirement)
                current_task.source_references.append(_reference(line_number, raw_line.strip()))
            continue

        matched_field = False
        for field, pattern in _FIELD_LABELS:
            match = pattern.match(line)
            if not match:
                continue
            value = match.group(1).strip(" :\uff1a-\u2014")
            list_fields = {
                "target_roles",
                "learning_objectives",
                "required_technologies",
                "required_hardware",
                "datasets",
                "supporting_deliverables",
            }
            if field in list_fields:
                pending_list_field = field
                if value:
                    getattr(course, field).extend(_split_values(value))
                    pending_list_field = None
            else:
                pending_text_field = field
                if value:
                    setattr(course, field, value)
                    pending_text_field = None
            course.source_references.append(_reference(line_number, raw_line.strip()))
            matched_field = True
            saw_course_content = True
            break
        if matched_field:
            continue

        if pending_list_field:
            values = _split_values(line.lstrip("- *0123456789.)\u3001"))
            getattr(course, pending_list_field).extend(values)
            continue
        if pending_text_field:
            existing = getattr(course, pending_text_field)
            setattr(course, pending_text_field, f"{existing}\n{line}".strip() if existing else line)
            continue
        if current_task and current_task.title_zh is None:
            current_task.title_zh = line
            current_task.source_references.append(_reference(line_number, raw_line.strip()))
            continue
        if current_project and current_task is None and current_project.title_zh is None:
            current_project.title_zh = line
            current_project.source_references.append(_reference(line_number, raw_line.strip()))
            continue
        if current_task:
            current_task.description = _append(current_task.description, line)
            current_task.source_references.append(_reference(line_number, raw_line.strip()))
        elif current_project:
            current_project.description = _append(current_project.description, line)
            current_project.source_references.append(_reference(line_number, raw_line.strip()))
        elif not course.title_zh and not _looks_like_metadata(line):
            course.title_zh = line.strip()
            course.source_references.append(_reference(line_number, raw_line.strip()))
            saw_course_content = True
        else:
            course.unrecognized_content.append(raw_line)

    warnings.extend(_preserve_contract_overflow(course))
    if not saw_course_content and not course.unrecognized_content:
        warnings.append(
            ParsingWarning(
                code="empty_outline",
                message="No curriculum structure was recognized.",
                severity=WarningSeverity.ERROR,
            )
        )
    warnings.extend(validate_curriculum(course))
    return course, warnings


def _split_values(value: str) -> list[str]:
    stripped = " \t,\uff0c;\uff1b\u3001\u3002."
    return [
        item.strip(stripped)
        for item in re.split(r"[,\uff0c;\uff1b\u3001]+", value)
        if item.strip(stripped)
    ]


def _append(existing: str | None, line: str) -> str:
    return f"{existing}\n{line}" if existing else line


def _looks_like_metadata(line: str) -> bool:
    return bool(_HOUR.search(line)) or any(pattern.match(line) for _, pattern in _FIELD_LABELS)


def parse_json_outline(source_text: str) -> tuple[ParsedCourse, list[ParsingWarning]]:
    """Parse the documented `ParsedCourse` JSON shape or `{schema_version, course}`."""
    try:
        source: Any = json.loads(source_text)
    except json.JSONDecodeError as exc:
        raise SourceExtractionError("malformed_json", "The JSON source is malformed.") from exc
    if not isinstance(source, dict):
        raise SourceExtractionError("invalid_json_shape", "The JSON source must be an object.")
    if "course" in source:
        try:
            envelope = ParsedJSONEnvelope.model_validate(source)
        except ValidationError as exc:
            raise SourceExtractionError(
                "invalid_json_schema",
                "The JSON source does not match the supported curriculum schema.",
            ) from exc
        course = envelope.course
        unknown = sorted(set(source) - {"course", "schema_version"})
    else:
        normalized = _fill_json_positions(source)
        try:
            course = ParsedCourse.model_validate(normalized)
        except ValidationError as exc:
            raise SourceExtractionError(
                "invalid_json_schema",
                "The JSON source does not match the supported curriculum schema.",
            ) from exc
        unknown = sorted(set(source) - set(ParsedCourse.model_fields))
    for key in unknown:
        course.unrecognized_content.append(
            f"Unmapped JSON field {key}: {json.dumps(source[key], ensure_ascii=False)}"
        )
    warnings = _preserve_contract_overflow(course)
    warnings.extend(validate_curriculum(course))
    if unknown:
        warnings.append(
            ParsingWarning(
                code="json_unmapped_fields",
                message=f"{len(unknown)} additional JSON fields were retained for review.",
            )
        )
    return course, warnings


def _fill_json_positions(source: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(source)
    projects = normalized.get("projects", [])
    if isinstance(projects, list):
        updated_projects = []
        for project_index, project in enumerate(projects):
            if not isinstance(project, dict):
                updated_projects.append(project)
                continue
            project_value = dict(project)
            project_value.setdefault("position", project_index)
            tasks = project_value.get("tasks", [])
            if isinstance(tasks, list):
                project_value["tasks"] = [
                    (
                        {**task, "position": task_index}
                        if isinstance(task, dict) and "position" not in task
                        else task
                    )
                    for task_index, task in enumerate(tasks)
                ]
            updated_projects.append(project_value)
        normalized["projects"] = updated_projects
    return normalized
