import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from app.schemas.api import CourseCreate, CourseUpdate, TaskCreate, TaskUpdate
from app.schemas.v1 import (
    Agent,
    AgentAssignment,
    ApprovalRequest,
    Artifact,
    ArtifactReference,
    Course,
    EvaluationResult,
    ExecutionEvidence,
    PolicyReference,
    Project,
    Task,
    TechnicalContext,
)
from pydantic import ValidationError


def representative_contracts():
    course = Course(title_zh="  工业机器人技术与应用（一）  ", title_en="Industrial robotics")
    project = Project(course_id=course.id, title_zh="项目二：工作站搭建", position=1)
    task = Task(
        project_id=project.id, title_zh="任务三：配置网络", position=2, teaching_hours="2.50"
    )
    agent = Agent(name="reviewer", role="technical_review")
    assignment = AgentAssignment(course_id=course.id, task_id=task.id, agent_id=agent.id)
    artifact = Artifact(
        course_id=course.id,
        task_id=task.id,
        storage_key=f"{course.id}/notes/v1.md",
        media_type="text/markdown",
        created_by_assignment_id=assignment.id,
    )
    ref = ArtifactReference(artifact_id=artifact.id, version=artifact.version)
    context = TechnicalContext(course_id=course.id, technologies=["Python 3.12"], source_refs=[ref])
    policy = PolicyReference(
        course_id=course.id, name="课程规范", policy_version="1", source_ref=ref
    )
    evidence = ExecutionEvidence(course_id=course.id, task_id=task.id)
    evaluation = EvaluationResult(
        course_id=course.id, task_id=task.id, rubric_ref=ref, artifact_refs=[ref]
    )
    approval = ApprovalRequest(
        course_id=course.id,
        artifact_refs=[ref],
        requested_by="reviewer-id",
        reason="Review the referenced version",
    )
    return (
        course,
        project,
        task,
        agent,
        assignment,
        artifact,
        context,
        policy,
        evidence,
        evaluation,
        approval,
    )


@pytest.mark.parametrize("index", range(11))
def test_all_contracts_roundtrip(index):
    entity = representative_contracts()[index]
    encoded = entity.model_dump_json()
    assert type(entity).model_validate_json(encoded) == entity
    assert entity.schema_version == "1.0"
    assert entity.revision == 1


def test_unicode_and_distinct_english_title():
    course = representative_contracts()[0]
    payload = json.loads(course.model_dump_json())
    assert payload["title_zh"] == "  工业机器人技术与应用（一）  "
    assert payload["title_en"] == "Industrial robotics"
    assert Course(title_zh="中文").title_en is None


def test_missing_and_zero_hours_and_multiple_courses():
    first, second = Course(title_zh="课程甲"), Course(title_zh="课程乙", teaching_hours=0)
    assert first.id != second.id
    assert first.teaching_hours is None
    assert json.loads(first.model_dump_json())["teaching_hours"] is None
    assert second.teaching_hours == Decimal(0)
    assert representative_contracts()[2].teaching_hours == Decimal("2.50")


def test_course_hours_qualifiers_and_legacy_field_compatibility():
    exact = Course(
        title_zh="精确学时课程",
        total_teaching_hours="64",
        practical_teaching_hours="32",
        teaching_hours_requirement="exact",
    )
    minimum = Course(
        title_zh="最低学时课程",
        total_teaching_hours="64",
        teaching_hours_requirement="minimum",
    )
    proposed = Course(
        title_zh="建议学时课程",
        total_teaching_hours="60",
        teaching_hours_requirement="proposed",
    )
    legacy = Course(title_zh="兼容课程", teaching_hours="48")
    independent = Course(
        title_zh="独立要求课程",
        total_teaching_hours="64",
        practical_teaching_hours="32",
        total_teaching_hours_requirement="minimum",
        practical_teaching_hours_requirement="exact",
    )
    assert exact.total_teaching_hours == Decimal("64")
    assert exact.practical_teaching_hours == Decimal("32")
    assert minimum.teaching_hours_requirement == "minimum"
    assert proposed.teaching_hours_requirement == "proposed"
    assert legacy.total_teaching_hours == Decimal("48")
    assert independent.total_teaching_hours_requirement == "minimum"
    assert independent.practical_teaching_hours_requirement == "exact"
    with pytest.raises(ValidationError):
        Course(
            title_zh="invalid exact hours",
            total_teaching_hours=24,
            practical_teaching_hours=32,
            total_teaching_hours_requirement="exact",
            practical_teaching_hours_requirement="exact",
        )


def test_course_create_supports_independent_qualifiers_and_legacy_mapping():
    independent = CourseCreate.model_validate(
        {
            "title_zh": "课程",
            "total_teaching_hours": 64,
            "practical_teaching_hours": 48,
            "total_teaching_hours_requirement": "minimum",
            "practical_teaching_hours_requirement": "exact",
        }
    )
    assert independent.total_teaching_hours_requirement == "minimum"
    assert independent.practical_teaching_hours_requirement == "exact"
    legacy = CourseCreate.model_validate(
        {"title_zh": "兼容", "teaching_hours_requirement": "minimum"}
    )
    assert legacy.teaching_hours_requirement == "minimum"
    with pytest.raises(ValidationError):
        CourseCreate.model_validate(
            {
                "title_zh": "legacy exact total with oversized practical minimum",
                "total_teaching_hours": 64,
                "practical_teaching_hours": 80,
                "teaching_hours_requirement": "exact",
            }
        )
    valid_minimum_total = CourseCreate.model_validate(
        {
            "title_zh": "minimum total with larger exact practical hours",
            "total_teaching_hours": 64,
            "practical_teaching_hours": 80,
            "total_teaching_hours_requirement": "minimum",
            "practical_teaching_hours_requirement": "exact",
        }
    )
    assert valid_minimum_total.total_teaching_hours == 64
    with pytest.raises(ValidationError):
        CourseUpdate.model_validate({"expected_revision": 1, "teaching_hours_requirement": None})
    with pytest.raises(ValidationError):
        CourseCreate.model_validate(
            {
                "title_zh": "invalid",
                "total_teaching_hours": 24,
                "practical_teaching_hours": 32,
                "total_teaching_hours_requirement": "exact",
                "practical_teaching_hours_requirement": "exact",
            }
        )


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "learning_objectives",
        "total_teaching_hours_requirement",
        "practical_teaching_hours_requirement",
    ],
)
def test_course_patch_rejects_explicit_null_for_required_fields(field):
    with pytest.raises(ValidationError):
        CourseUpdate.model_validate({"expected_revision": 1, field: None})


def test_course_description_and_outline_roundtrip():
    course = Course(
        title_zh="工程课程",
        description="Course description",
        positioning="Advanced programme",
        learning_objectives=["Build a workflow", "Evaluate evidence"],
        final_deliverable="Validated project",
        original_outline="第一章\n  原始章节标题  ",
    )
    assert Course.model_validate_json(course.model_dump_json()) == course
    assert course.original_outline == "第一章\n  原始章节标题  "


def test_http_create_contract_rejects_server_owned_metadata():
    with pytest.raises(ValidationError):
        CourseCreate.model_validate({"title_zh": "课程", "id": str(uuid4())})
    with pytest.raises(ValidationError):
        CourseCreate.model_validate({"title_zh": "课程", "schema_version": "1.0"})
    with pytest.raises(ValidationError):
        TaskCreate.model_validate(
            {"title_zh": "任务", "project_id": str(uuid4()), "approval_status": "approved"}
        )
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({"title_zh": "任务", "verification_status": "passed"})
    with pytest.raises(ValidationError):
        TaskUpdate.model_validate({"expected_revision": 1, "approval_status": "approved"})
    with pytest.raises(ValidationError):
        TaskUpdate.model_validate({"expected_revision": 1, "verification_status": "passed"})


def test_project_and_task_ordering():
    course, project, task, *_ = representative_contracts()
    assert project.course_id == course.id and project.position == 1
    assert task.project_id == project.id and task.position == 2
    other = Project(course_id=course.id, title_zh="项目一", position=0)
    assert sorted([project, other], key=lambda p: p.position) == [other, project]


@pytest.mark.parametrize(
    "updates",
    [
        {"title_zh": ""},
        {"title_zh": "   "},
        {"title_zh": None},
        {"title_en": " "},
        {"teaching_hours": -1},
        {"teaching_hours": "NaN"},
        {"teaching_hours": "Infinity"},
        {"teaching_hours": "1.001"},
        {"status": "invented"},
        {"schema_version": "2.0"},
        {"id": "not-a-uuid"},
        {"binary_data": "unwanted"},
        {"revision": 0},
        {"created_at": "2026-01-01T00:00:00"},
    ],
)
def test_invalid_course_input(updates):
    with pytest.raises(ValidationError):
        Course.model_validate({"title_zh": "课程", **updates})


def test_course_rejects_conflicting_legacy_and_total_hour_fields():
    with pytest.raises(ValidationError):
        Course(title_zh="课程", teaching_hours=40, total_teaching_hours=64)


@pytest.mark.parametrize("position", [-1, True, 1.5, "1"])
def test_invalid_ordering(position):
    with pytest.raises(ValidationError):
        Project(course_id=uuid4(), title_zh="项目", position=position)


@pytest.mark.parametrize(
    "key",
    [
        "../secret",
        "/etc/secret",
        "C:/secret",
        "a\\b",
        "https://host/key",
        "a/../b",
        "a//b",
        "a/./b",
        "a/",
    ],
)
def test_invalid_storage_keys(key):
    with pytest.raises(ValidationError):
        Artifact(course_id=uuid4(), storage_key=key, media_type="text/plain")


def test_artifact_versions_and_provenance():
    artifact = representative_contracts()[5]
    revised = Artifact(
        course_id=artifact.course_id,
        version=2,
        supersedes_id=artifact.id,
        storage_key="notes/v2.md",
        media_type="text/markdown",
        source_refs=[ArtifactReference(artifact_id=artifact.id, version=1)],
    )
    assert revised.version == 2 and revised.supersedes_id == artifact.id
    with pytest.raises(ValidationError):
        ArtifactReference(artifact_id=artifact.id, version=0)


def test_safe_unverified_defaults():
    _, _, task, _, _, artifact, _, _, evidence, evaluation, approval = representative_contracts()
    for item in (task, artifact):
        assert item.verification_status == "not_verified"
        assert item.approval_status == "not_requested"
    assert evidence.status == evaluation.status == "not_verified"
    assert approval.status == "pending"


def test_passed_execution_requires_completed_evidence():
    now = datetime.now(UTC)
    values = {"course_id": uuid4(), "task_id": uuid4(), "status": "passed"}
    with pytest.raises(ValidationError):
        ExecutionEvidence(**values)
    evidence = ExecutionEvidence(
        **values,
        exit_code=0,
        started_at=now,
        finished_at=now,
        output_refs=[ArtifactReference(artifact_id=uuid4(), version=1)],
    )
    assert evidence.status == "passed"
    with pytest.raises(ValidationError):
        ExecutionEvidence(
            course_id=uuid4(),
            task_id=uuid4(),
            started_at=now,
            finished_at=now - timedelta(seconds=1),
        )


def test_approval_decisions_require_identity_and_time():
    approval = representative_contracts()[-1]
    data = approval.model_dump()
    with pytest.raises(ValidationError):
        ApprovalRequest.model_validate({**data, "status": "approved"})
    approved = ApprovalRequest.model_validate(
        {
            **data,
            "status": "approved",
            "decided_by": "human-reviewer",
            "decided_at": datetime.now(UTC),
        }
    )
    assert approved.status == "approved"
    with pytest.raises(ValidationError):
        ApprovalRequest.model_validate(
            {**data, "status": "pending", "decided_by": "human-reviewer"}
        )


@pytest.mark.parametrize("score", [-0.1, 1.1, "NaN", "Infinity"])
def test_invalid_evaluation_scores(score):
    data = representative_contracts()[-2].model_dump()
    with pytest.raises(ValidationError):
        EvaluationResult.model_validate({**data, "score": score})
