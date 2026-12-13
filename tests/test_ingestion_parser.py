from pathlib import Path

import pytest
from app.ingestion.extractors import SourceExtractionError
from app.ingestion.parser import _cn_number, parse_json_outline, parse_text_outline
from app.schemas.v1 import TeachingHoursRequirement

FIXTURE = Path(__file__).parent / "fixtures" / "cf003_demonstration_outline.md"
OFFICIAL_TITLE = "\u5236\u9020\u884c\u4e1a-\u6570\u636e\u9a71\u52a8\u7684\u5de5\u4e1a\u89c6\u89c9\u7f3a\u9677\u68c0\u6d4b\u7efc\u5408\u9879\u76ee\u5b9e\u8bad"


def test_demonstration_outline_preserves_exact_titles_order_and_requirements():
    source_text = FIXTURE.read_text(encoding="utf-8")
    source_lines = source_text.splitlines()
    expected_projects = []
    for index, line in enumerate(source_lines):
        if line.startswith("### Project "):
            expected_projects.append(
                next(item.strip() for item in source_lines[index + 1 :] if item.strip())
            )
    expected_tasks = [
        line.split(":", 1)[1].strip()
        for line in source_lines
        if line.startswith("Task ") and ":" in line
    ]
    course, warnings = parse_text_outline(source_text)

    assert course.title_zh == OFFICIAL_TITLE
    assert [project.position for project in course.projects] == list(range(7))
    assert [len(project.tasks) for project in course.projects] == [4, 3, 3, 3, 3, 3, 3]
    assert sum(len(project.tasks) for project in course.projects) == 22
    assert [project.title_zh for project in course.projects] == expected_projects
    assert [
        task.title_zh for project in course.projects for task in project.tasks
    ] == expected_tasks
    assert course.total_teaching_hours == 64
    assert course.total_teaching_hours_requirement == TeachingHoursRequirement.MINIMUM
    assert course.practical_teaching_hours == 32
    assert course.practical_teaching_hours_requirement == TeachingHoursRequirement.MINIMUM
    assert course.datasets == ["FabriD"]
    assert all(project.teaching_hours is None for project in course.projects)
    assert all(task.teaching_hours is None for project in course.projects for task in project.tasks)
    assert not warnings


def test_mixed_chinese_and_english_headings_keep_punctuation_and_order():
    outline = (
        "\u5b98\u65b9\u8bfe\u7a0b\u6807\u9898:\n"
        "\u4e2d\u6587\u6807\u9898\uff08USB/OpenCV\uff09\n"
        "## Project 1\n\u5de5\u4e1a\u9879\u76ee\uff1aA/B\n"
        "Task 1.1: USB\u76f8\u673a\uff08USB3\uff09\n"
        "1.2 \u7b2c\u4e8c\u4e2a\u4efb\u52a1\uff1bRESTful API"
    )
    course, _ = parse_text_outline(outline)

    assert course.title_zh == "\u4e2d\u6587\u6807\u9898\uff08USB/OpenCV\uff09"
    assert course.projects[0].title_zh == "\u5de5\u4e1a\u9879\u76ee\uff1aA/B"
    assert [task.title_zh for task in course.projects[0].tasks] == [
        "USB\u76f8\u673a\uff08USB3\uff09",
        "\u7b2c\u4e8c\u4e2a\u4efb\u52a1\uff1bRESTful API",
    ]


@pytest.mark.parametrize(
    ("source", "total_rule", "practical_rule", "expected_error"),
    [
        (
            "\u603b\u5b66\u65f6: exact 64\n\u5b9e\u8df5\u5b66\u65f6: minimum 80",
            "exact",
            "minimum",
            True,
        ),
        (
            "\u603b\u5b66\u65f6: minimum 64\n\u5b9e\u8df5\u5b66\u65f6: exact 80",
            "minimum",
            "exact",
            False,
        ),
    ],
)
def test_official_hour_consistency(source, total_rule, practical_rule, expected_error):
    base = (
        "\u8bfe\u7a0b\u540d\u79f0:\u8bfe\u7a0b\n"
        f"{source}\n"
        "\u9879\u76ee1:\u9879\u76ee\n\u4efb\u52a11:\u4efb\u52a1"
    )
    _, warnings = parse_text_outline(base)
    assert (
        "inconsistent_official_hours" in {warning.code for warning in warnings}
    ) is expected_error


def test_chinese_numerals_proposed_allocations_and_unknown_hours():
    outline = (
        "\u8bfe\u7a0b\u540d\u79f0:\u8bfe\u7a0b\n"
        "\u603b\u5b66\u65f6:\u4e0d\u5c11\u4e8e\u516d\u5341\u56db\n"
        "\u5efa\u8bae \u5b9e\u8df5\u5b66\u65f6: 36\n"
        "\u9879\u76ee\u4e00:\u9879\u76ee\n\u4efb\u52a1\u4e00:\u4efb\u52a1"
    )
    course, _ = parse_text_outline(outline)

    assert _cn_number("\u4e8c\u5341\u4e09") == 23
    assert course.total_teaching_hours == 64
    assert course.total_teaching_hours_requirement == TeachingHoursRequirement.MINIMUM
    assert course.practical_teaching_hours is None
    assert course.proposed_practical_teaching_hours == 36
    assert course.projects[0].teaching_hours is None
    assert course.projects[0].tasks[0].teaching_hours is None


def test_project_and_task_hour_allocations_are_separate_and_proposals_stay_marked():
    outline = (
        "\u8bfe\u7a0b\u540d\u79f0:\u8bfe\u7a0b\n"
        "\u9879\u76ee1:\u9879\u76ee\n"
        "\u9879\u76ee\u5b66\u65f6: 8\n"
        "\u4efb\u52a11:\u4efb\u52a1\n"
        "\u5efa\u8bae\u4efb\u52a1\u5b66\u65f6: 2"
    )
    course, _ = parse_text_outline(outline)
    project = course.projects[0]
    task = project.tasks[0]
    assert project.teaching_hours == 8
    assert project.teaching_hours_proposed is False
    assert task.teaching_hours == 2
    assert task.teaching_hours_proposed is True
    assert course.total_teaching_hours is None


def test_duplicate_numbering_is_warned_without_dropping_items():
    source = (
        "\u8bfe\u7a0b\u540d\u79f0:\u8bfe\u7a0b\n"
        "\u9879\u76ee1:\u7532\n\u4efb\u52a11:\u540c\u540d\n\u4efb\u52a11:\u540c\u540d\n"
        "\u9879\u76ee1:\u4e59"
    )
    course, warnings = parse_text_outline(source)

    assert len(course.projects) == 2
    assert len(course.projects[0].tasks) == 2
    assert "duplicate_project_number" in {warning.code for warning in warnings}
    assert "duplicate_task_number" in {warning.code for warning in warnings}


def test_missing_titles_and_ambiguous_hierarchy_are_reviewable():
    course, warnings = parse_text_outline("\u9879\u76ee1\n\u4efb\u52a11")
    codes = {warning.code for warning in warnings}

    assert course.projects[0].title_zh is None
    assert course.projects[0].tasks[0].title_zh is None
    assert {"missing_course_title", "missing_project_title", "missing_task_title"} <= codes


def test_oversized_parsed_fields_are_preserved_without_truncation():
    oversized_title = "X" * 501
    source = (
        "\u5b98\u65b9\u8bfe\u7a0b\u6807\u9898: "
        + oversized_title
        + "\n\u9879\u76ee1: \u9879\u76ee\n\u4efb\u52a11: \u4efb\u52a1"
    )
    course, warnings = parse_text_outline(source)

    assert course.title_zh is None
    assert any(oversized_title in item for item in course.unrecognized_content)
    assert "field_size_review_required" in {warning.code for warning in warnings}


def test_structured_json_schema_and_malformed_json():
    import json

    exact_title = "  \u5236\u9020\u4e13\u4e1a\uff08USB/OpenCV\uff09  "
    project_title = " Project\uff08A/B\uff09  "
    task_title = "  \u4efb\u52a1\uff1aTask 1  "
    source = json.dumps(
        {
            "title_zh": exact_title,
            "projects": [
                {
                    "title_zh": project_title,
                    "tasks": [{"title_zh": task_title}],
                }
            ],
        },
        ensure_ascii=False,
    )
    parsed, _ = parse_json_outline(source)
    assert parsed.title_zh == exact_title
    assert parsed.projects[0].title_zh == project_title
    assert parsed.projects[0].tasks[0].title_zh == task_title
    assert parsed.projects[0].position == 0
    assert parsed.projects[0].tasks[0].position == 0
    with pytest.raises(SourceExtractionError, match="malformed"):
        parse_json_outline("{broken")
