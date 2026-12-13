"""PostgreSQL integration suite. Requires a migrated disposable test database."""

import os
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings, get_settings
from app.db import get_db_session, get_engine
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

TEST_DATABASE_URL = os.getenv("CF_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set CF_TEST_DATABASE_URL to a disposable migrated PostgreSQL database",
)


@pytest.fixture
def postgres_client(monkeypatch, tmp_path) -> Generator[tuple[TestClient, Session], None, None]:
    assert TEST_DATABASE_URL is not None
    monkeypatch.setenv("CF_DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    get_engine.cache_clear()
    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    factory = sessionmaker(engine, expire_on_commit=False)
    app = create_app(
        Settings(
            _env_file=None,
            environment="test",
            database_url=TEST_DATABASE_URL,
            ingestion_root=tmp_path / "ingestions",
        )
    )

    def database_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = database_session
    # Override the endpoint dependency itself, which wraps get_db_session.
    from app.dependencies import database_session as endpoint_database_session

    app.dependency_overrides[endpoint_database_session] = database_session
    cleanup_session = factory()
    with TestClient(app) as client:
        yield client, cleanup_session
    cleanup_session.close()
    get_engine.cache_clear()
    get_settings.cache_clear()
    engine.dispose()


def cleanup_course(session: Session, course_id: str) -> None:
    session.execute(text("DELETE FROM courses WHERE id = :id"), {"id": course_id})
    session.commit()


def test_postgres_course_curriculum_context_revision_and_restart(postgres_client):
    client, session = postgres_client
    title = (Path(__file__).parent / "fixtures" / "cf003_official_course_title.txt").read_text(
        encoding="utf-8"
    )
    response = client.post(
        "/api/v1/courses",
        json={
            "title_zh": title,
            "total_teaching_hours": 64,
            "practical_teaching_hours": 32,
            "total_teaching_hours_requirement": "minimum",
            "practical_teaching_hours_requirement": "minimum",
        },
    )
    assert response.status_code == 201, response.text
    course = response.json()
    course_id = course["id"]
    assert course["title_zh"] == title
    assert course["total_teaching_hours"] == "64.00"
    assert course["teaching_hours"] == "64.00"
    assert course["practical_teaching_hours"] == "32.00"
    assert course["total_teaching_hours_requirement"] == "minimum"
    assert course["practical_teaching_hours_requirement"] == "minimum"

    project_titles = [
        "\u5de5\u4e1a\u89c6\u89c9\u7f3a\u9677\u68c0\u6d4b\u9879\u76ee\u6574\u4f53\u8ba4\u77e5\u4e0e\u89c4\u5212"
    ]
    project_ids = []
    for title_zh in project_titles:
        created = client.post(f"/api/v1/courses/{course_id}/projects", json={"title_zh": title_zh})
        assert created.status_code == 201, created.text
        project_ids.append(created.json()["id"])
        assert created.json()["teaching_hours"] is None

    task_titles = [
        "\u5de5\u4e1a\u89c6\u89c9\u8d28\u68c0\u4e1a\u52a1\u6d41\u7a0b\u4e0e\u6570\u636e\u5de5\u7a0b\u4ef7\u503c\u8ba4\u77e5",
        "\u9879\u76ee\u6280\u672f\u65b9\u6848\u8bbe\u8ba1\uff08\u91c7\u96c6\u3001\u5904\u7406\u3001\u5efa\u6a21\u3001\u90e8\u7f72\uff09",
        "\u5f00\u53d1\u73af\u5883\u4e0e\u5de5\u5177\u94fe\u642d\u5efa\uff08Python, OpenCV, TensorFlow/PyTorch, \u6811\u8393\u6d3e\uff09",
        "\u8bfe\u7a0b\u5b66\u4e60\u8def\u5f84\u4e0e\u9879\u76ee\u91cc\u7a0b\u7891\u89c4\u5212",
    ]
    for position, title_zh in enumerate(task_titles):
        created = client.post(
            f"/api/v1/courses/{course_id}/projects/{project_ids[0]}/tasks",
            json={"title_zh": title_zh},
        )
        assert created.status_code == 201, created.text
        assert created.json()["position"] == position
        assert created.json()["teaching_hours"] is None
        assert created.json()["status"] == "pending"
        assert created.json()["verification_status"] == "not_verified"
        assert created.json()["approval_status"] == "not_requested"

    context_response = client.patch(
        f"/api/v1/courses/{course_id}/technical-context",
        json={"expected_revision": 1, "datasets": ["FabriD"]},
    )
    assert context_response.status_code == 200
    assert context_response.json()["datasets"] == ["FabriD"]
    partial_context = client.patch(
        f"/api/v1/courses/{course_id}/technical-context",
        json={
            "expected_revision": context_response.json()["revision"],
            "technologies": ["OpenCV"],
        },
    )
    assert partial_context.status_code == 200
    assert partial_context.json()["datasets"] == ["FabriD"]
    assert partial_context.json()["technologies"] == ["OpenCV"]
    stale_context = client.patch(
        f"/api/v1/courses/{course_id}/technical-context",
        json={"expected_revision": 1, "technologies": ["stale"]},
    )
    assert stale_context.status_code == 409

    curriculum = client.get(f"/api/v1/courses/{course_id}/curriculum").json()
    assert [item["title_zh"] for item in curriculum["projects"]] == project_titles
    assert [item["title_zh"] for item in curriculum["projects"][0]["tasks"]] == task_titles
    assert client.get(f"/api/v1/courses/{course_id}/technical-context").json()["datasets"] == [
        "FabriD"
    ]

    # A second application/client reads committed PostgreSQL data, modeling restart recovery.
    with TestClient(
        create_app(Settings(_env_file=None, database_url=TEST_DATABASE_URL))
    ) as restarted:
        reread = restarted.get(f"/api/v1/courses/{course_id}")
        assert reread.status_code == 200
        assert reread.json()["title_zh"] == title
        assert reread.json()["task_count"] == len(task_titles)

    updated = client.patch(
        f"/api/v1/courses/{course_id}",
        json={
            "expected_revision": reread.json()["revision"],
            "positioning": "\u7efc\u5408\u5b9e\u8bad",
        },
    )
    assert updated.status_code == 200
    stale = client.patch(
        f"/api/v1/courses/{course_id}",
        json={"expected_revision": reread.json()["revision"], "description": "stale"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "conflict"

    archived = client.post(
        f"/api/v1/courses/{course_id}/archive",
        json={"expected_revision": updated.json()["revision"]},
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"
    archived_context = client.patch(
        f"/api/v1/courses/{course_id}/technical-context",
        json={
            "expected_revision": partial_context.json()["revision"],
            "datasets": ["changed"],
        },
    )
    assert archived_context.status_code == 409
    assert client.get(f"/api/v1/courses/{course_id}/technical-context").json()["datasets"] == [
        "FabriD"
    ]
    cleanup_course(session, course_id)


def test_postgres_unique_positions_and_nested_course_ownership(postgres_client):
    client, session = postgres_client
    first = client.post(
        "/api/v1/courses",
        json={
            "title_zh": "\u7532\u8bfe",
            "total_teaching_hours": 64,
            "practical_teaching_hours": 48,
            "total_teaching_hours_requirement": "minimum",
            "practical_teaching_hours_requirement": "exact",
        },
    ).json()
    second = client.post("/api/v1/courses", json={"title_zh": "\u4e59\u8bfe"}).json()
    try:
        project = client.post(
            f"/api/v1/courses/{first['id']}/projects",
            json={"title_zh": "\u7532\u9879\u76ee", "position": 4},
        ).json()
        duplicate = client.post(
            f"/api/v1/courses/{first['id']}/projects",
            json={"title_zh": "\u91cd\u590d", "position": 4},
        )
        assert duplicate.status_code == 409
        mismatch = client.get(f"/api/v1/courses/{second['id']}/projects/{project['id']}")
        assert mismatch.status_code == 404
        task = client.post(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}/tasks",
            json={"title_zh": "\u7532\u4efb\u52a1", "position": 2},
        ).json()
        mismatch_task = client.get(
            f"/api/v1/courses/{second['id']}/projects/{project['id']}/tasks/{task['id']}"
        )
        assert mismatch_task.status_code == 404
        duplicate_task = client.post(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}/tasks",
            json={"title_zh": "\u91cd\u590d\u4efb\u52a1", "position": 2},
        )
        assert duplicate_task.status_code == 409
        listed = client.get("/api/v1/courses", params={"q": "甲", "status": "draft", "limit": 1})
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["id"] == first["id"]
        stats = client.get("/api/v1/courses/stats").json()
        assert stats == {
            "schema_version": "1.0",
            "active_courses": 0,
            "non_archived_courses": 2,
            "archived_courses": 0,
            "projects": 1,
            "tasks": 1,
        }
        current_project = client.get(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}"
        ).json()
        updated_project = client.patch(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}",
            json={"expected_revision": current_project["revision"], "title_en": "Project alpha"},
        )
        assert updated_project.status_code == 200
        task_update = client.patch(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}/tasks/{task['id']}",
            json={"expected_revision": task["revision"], "status": "in_progress"},
        )
        assert task_update.status_code == 200
        assert task_update.json()["status"] == "in_progress"
        unverified_pass = client.patch(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}/tasks/{task['id']}",
            json={
                "expected_revision": task_update.json()["revision"],
                "verification_status": "passed",
            },
        )
        assert unverified_pass.status_code == 422
        unauthorized_approval = client.patch(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}/tasks/{task['id']}",
            json={
                "expected_revision": task_update.json()["revision"],
                "approval_status": "approved",
            },
        )
        assert unauthorized_approval.status_code == 422
        current = client.get(f"/api/v1/courses/{first['id']}").json()
        archived = client.post(
            f"/api/v1/courses/{first['id']}/archive",
            json={"expected_revision": current["revision"]},
        )
        assert archived.status_code == 200
        current_project = client.get(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}"
        ).json()
        current_task = client.get(
            f"/api/v1/courses/{first['id']}/projects/{project['id']}/tasks/{task['id']}"
        ).json()
        assert (
            client.post(
                f"/api/v1/courses/{first['id']}/projects",
                json={"title_zh": "\u65b0\u9879\u76ee"},
            ).status_code
            == 409
        )
        assert (
            client.post(
                f"/api/v1/courses/{first['id']}/projects/{project['id']}/tasks",
                json={"title_zh": "\u65b0\u4efb\u52a1"},
            ).status_code
            == 409
        )
        assert (
            client.patch(
                f"/api/v1/courses/{first['id']}/projects/{project['id']}",
                json={"expected_revision": current_project["revision"], "description": "blocked"},
            ).status_code
            == 409
        )
        assert (
            client.patch(
                f"/api/v1/courses/{first['id']}/projects/{project['id']}/tasks/{task['id']}",
                json={"expected_revision": current_task["revision"], "description": "blocked"},
            ).status_code
            == 409
        )
        context = client.get(f"/api/v1/courses/{first['id']}/technical-context").json()
        assert (
            client.patch(
                f"/api/v1/courses/{first['id']}/technical-context",
                json={"expected_revision": context["revision"], "datasets": ["blocked"]},
            ).status_code
            == 409
        )
        assert client.get(f"/api/v1/courses/{first['id']}").status_code == 200
        assert client.get(f"/api/v1/courses/{second['id']}").json()["status"] == "draft"
        null_status = client.patch(
            f"/api/v1/courses/{second['id']}",
            json={"expected_revision": 1, "status": None},
        )
        assert null_status.status_code == 422
        second_project = client.post(
            f"/api/v1/courses/{second['id']}/projects",
            json={"title_zh": "\u4e59\u9879\u76ee"},
        ).json()
        null_position = client.patch(
            f"/api/v1/courses/{second['id']}/projects/{second_project['id']}",
            json={"expected_revision": 1, "position": None},
        )
        assert null_position.status_code == 422
    finally:
        cleanup_course(session, first["id"])
        cleanup_course(session, second["id"])


def test_postgres_readiness_and_invalid_foreign_key(postgres_client):
    client, session = postgres_client
    assert client.get("/api/v1/ready").json() == {
        "schema_version": "1.0",
        "status": "ready",
        "database": "ok",
        "service": "courseforge-api",
    }
    from app.models import Project

    session.add(Project(course_id=uuid4(), title_zh="invalid", position=0))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_concurrent_course_updates_allow_one_revision_winner(postgres_client):
    client, cleanup_session = postgres_client
    course_response = client.post("/api/v1/courses", json={"title_zh": "并发修订课程"})
    assert course_response.status_code == 201, course_response.text
    course_id = course_response.json()["id"]
    start_together = Barrier(2)
    factory = sessionmaker(cleanup_session.get_bind(), expire_on_commit=False)

    def update_description(description: str) -> str:
        from app.schemas.api import CourseUpdate
        from app.services import Conflict, CourseService

        start_together.wait(timeout=5)
        with factory() as session:
            try:
                updated = CourseService(session).update(
                    UUID(course_id),
                    CourseUpdate(expected_revision=1, description=description),
                )
                return f"updated:{updated.description}"
            except Conflict:
                return "conflict"

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(update_description, ["first", "second"]))
        assert outcomes.count("conflict") == 1
        assert sum(outcome.startswith("updated:") for outcome in outcomes) == 1
        final = client.get(f"/api/v1/courses/{course_id}")
        assert final.status_code == 200
        assert final.json()["revision"] == 2
        assert final.json()["description"] in {"first", "second"}
    finally:
        cleanup_course(cleanup_session, course_id)


def test_ingestion_review_confirmation_is_atomic_idempotent_and_persistent(postgres_client):
    import hashlib

    client, session = postgres_client
    source = (
        "\u8bfe\u7a0b\u540d\u79f0:\u5236\u9020\u884c\u4e1a-\u6570\u636e\u9a71\u52a8"
        "\u7684\u5de5\u4e1a\u89c6\u89c9\u7f3a\u9677\u68c0\u6d4b\u7efc\u5408\u9879\u76ee\u5b9e\u8bad\n"
        "\u8bfe\u7a0b\u76ee\u6807: \u4e00\u4f53\u5316\u5de5\u4e1a\u89c6\u89c9\u7f3a\u9677\u68c0\u6d4b\n"
        "\u603b\u5b66\u65f6: \u4e0d\u5c11\u4e8e64\n"
        "\u5b9e\u8df5\u5b66\u65f6: \u4e0d\u5c11\u4e8e32\n"
        "\u6570\u636e\u96c6: FabriD\n"
        "\u9879\u76ee1: \u7b2c\u4e00\u4e2a\u9879\u76ee\n"
        "\u4efb\u52a11: \u7b2c\u4e00\u4e2a\u4efb\u52a1\n"
        "\u4efb\u52a12: \u7b2c\u4e8c\u4e2a\u4efb\u52a1"
    )
    created = client.post("/api/v1/ingestions/text", json={"text": source})
    assert created.status_code == 201, created.text
    draft = created.json()
    assert draft["status"] == "needs_review"
    assert draft["source_sha256"] == hashlib.sha256(source.encode("utf-8")).hexdigest()
    assert draft["course_id"] is None
    assert draft["curriculum"]["datasets"] == ["FabriD"]
    assert len(draft["curriculum"]["projects"]) == 1

    detail = client.get(f"/api/v1/ingestions/{draft['id']}")
    assert detail.status_code == 200
    assert detail.json()["source_text"] == source
    source_download = client.get(f"/api/v1/ingestions/{draft['id']}/source")
    assert source_download.status_code == 200
    assert source_download.content == source.encode("utf-8")
    curriculum = detail.json()["curriculum"]
    source_references = (
        curriculum["source_references"]
        + [
            reference
            for project in curriculum["projects"]
            for reference in project["source_references"]
        ]
        + [
            reference
            for project in curriculum["projects"]
            for task in project["tasks"]
            for reference in task["source_references"]
        ]
    )
    assert source_references, "the parser should provide provenance for this source"
    source_top_level_references = list(curriculum["source_references"])
    source_title = curriculum["title_zh"]
    reviewed_title = f"  {source_title}\u3000\uff08USB/OpenCV\uff09  "
    reviewed_project_title = "  \u4e00\u4f53\u5316\u5de5\u4e1a\u89c6\u89c9\uff1aProject A/B  "
    reviewed_task_title = "  \u4efb\u52a1\u4e00\uff08OpenCV\uff09  "
    curriculum["title_zh"] = reviewed_title
    curriculum["description"] = "Reviewed integrated course"
    curriculum["source_references"].append(
        {"line_start": 9000, "line_end": 9000, "excerpt": "fabricated source"}
    )
    curriculum["projects"][0]["title_zh"] = reviewed_project_title
    curriculum["projects"][0]["tasks"][0]["title_zh"] = reviewed_task_title
    reviewed = client.patch(
        f"/api/v1/ingestions/{draft['id']}/review",
        json={"expected_revision": draft["revision"], "curriculum": curriculum},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "ready_for_confirmation"
    assert all(
        reference["line_start"] < 9000
        for reference in reviewed.json()["curriculum"]["source_references"]
    )
    reviewed_source_references = reviewed.json()["curriculum"]["source_references"]
    assert reviewed_source_references == source_top_level_references
    reviewed_all_references = (
        reviewed.json()["curriculum"]["source_references"]
        + [
            reference
            for project in reviewed.json()["curriculum"]["projects"]
            for reference in project["source_references"]
        ]
        + [
            reference
            for project in reviewed.json()["curriculum"]["projects"]
            for task in project["tasks"]
            for reference in task["source_references"]
        ]
    )
    assert reviewed_all_references == source_references
    assert reviewed.json()["source_curriculum"]["title_zh"] == source_title
    assert any(
        change["path"] == "/title_zh"
        and change["source_value"] == source_title
        and change["reviewed_value"] == reviewed_title
        for change in reviewed.json()["review_changes"]
    )
    stale = client.patch(
        f"/api/v1/ingestions/{draft['id']}/review",
        json={"expected_revision": draft["revision"], "curriculum": curriculum},
    )
    assert stale.status_code == 409

    confirmed = client.post(
        f"/api/v1/ingestions/{draft['id']}/confirm",
        json={"expected_revision": reviewed.json()["revision"]},
    )
    assert confirmed.status_code == 201, confirmed.text
    result = confirmed.json()
    course_id = result["course"]["id"]
    assert result["already_confirmed"] is False
    assert result["course"]["title_zh"] == reviewed_title
    assert result["course"]["original_outline"] == source

    curriculum_response = client.get(f"/api/v1/courses/{course_id}/curriculum")
    assert curriculum_response.status_code == 200
    persisted = curriculum_response.json()
    assert len(persisted["projects"]) == 1
    assert len(persisted["projects"][0]["tasks"]) == 2
    assert persisted["projects"][0]["title_zh"] == reviewed_project_title
    assert persisted["projects"][0]["tasks"][0]["title_zh"] == reviewed_task_title
    assert [task["position"] for task in persisted["projects"][0]["tasks"]] == [0, 1]
    assert all(task["teaching_hours"] is None for task in persisted["projects"][0]["tasks"])
    assert persisted["course"]["total_teaching_hours"] == "64.00"
    assert persisted["course"]["practical_teaching_hours"] == "32.00"
    context = client.get(f"/api/v1/courses/{course_id}/technical-context").json()
    assert context["datasets"] == ["FabriD"]

    repeated = client.post(
        f"/api/v1/ingestions/{draft['id']}/confirm",
        json={"expected_revision": 1},
    )
    assert repeated.status_code == 200
    assert repeated.json()["already_confirmed"] is True
    assert repeated.json()["course"]["id"] == course_id

    from sqlalchemy import text

    try:
        with TestClient(
            create_app(Settings(_env_file=None, database_url=TEST_DATABASE_URL))
        ) as restarted:
            assert (
                restarted.get(f"/api/v1/ingestions/{draft['id']}").json()["course_id"] == course_id
            )
            assert restarted.get(f"/api/v1/courses/{course_id}/curriculum").status_code == 200
    finally:
        session.execute(text("DELETE FROM course_ingestions WHERE id = :id"), {"id": draft["id"]})
        cleanup_course(session, course_id)


def test_ingestion_upload_preserves_original_file_and_rejects_unsafe_names(postgres_client):
    import hashlib

    client, session = postgres_client
    payload = "\u8bfe\u7a0b\n\u9879\u76ee1: \u89c6\u89c9\n\u4efb\u52a11: \u5bfc\u5165".encode()
    malicious = client.post(
        "/api/v1/ingestions/file",
        params={"filename": "../../escape.txt"},
        content=payload,
        headers={"Content-Type": "text/plain"},
    )
    assert malicious.status_code == 201, malicious.text
    record = malicious.json()
    assert record["original_filename"] == "escape.txt"
    assert record["source_sha256"] == hashlib.sha256(payload).hexdigest()
    downloaded = client.get(f"/api/v1/ingestions/{record['id']}/source")
    assert downloaded.status_code == 200
    assert downloaded.content == payload
    detail = client.get(f"/api/v1/ingestions/{record['id']}").json()
    source_path = client.app.state.settings.ingestion_root / detail["source_file_reference"]
    recorded_hash = record["source_sha256"]
    source_path.write_bytes(payload + b"altered")
    corrupted = client.get(f"/api/v1/ingestions/{record['id']}/source")
    assert corrupted.status_code == 409
    assert corrupted.json()["error"]["code"] == "source_integrity_error"
    assert client.get(f"/api/v1/ingestions/{record['id']}").json()["source_sha256"] == recorded_hash
    source_path.unlink()
    missing = client.get(f"/api/v1/ingestions/{record['id']}/source")
    assert missing.status_code == 400
    assert "ingestion_sources" not in missing.text
    unsupported = client.post(
        "/api/v1/ingestions/file",
        params={"filename": "bad.doc"},
        content=payload,
    )
    assert unsupported.status_code == 400
    assert (
        client.post(
            f"/api/v1/ingestions/{record['id']}/cancel",
            json={"expected_revision": record["revision"]},
        ).json()["status"]
        == "cancelled"
    )
    from sqlalchemy import text

    session.execute(text("DELETE FROM course_ingestions WHERE id = :id"), {"id": record["id"]})
    session.commit()


def test_ingestion_confirmation_rolls_back_course_when_task_insert_fails(
    postgres_client, monkeypatch
):
    from app.models import Course, CourseIngestion, Task
    from sqlalchemy import event, select, text
    from sqlalchemy.orm import Session as SQLAlchemySession

    client, session = postgres_client
    created = client.post(
        "/api/v1/ingestions/text",
        json={
            "text": (
                "\u8bfe\u7a0b\u540d\u79f0:\u56de\u6eda\u8bfe\u7a0b\n"
                "\u9879\u76ee1:\u9879\u76ee\n\u4efb\u52a11:\u4efb\u52a1"
            )
        },
    )
    assert created.status_code == 201
    draft = created.json()
    reviewed = client.patch(
        f"/api/v1/ingestions/{draft['id']}/review",
        json={
            "expected_revision": draft["revision"],
            "curriculum": draft["curriculum"],
        },
    )
    assert reviewed.status_code == 200

    def fail_on_task_flush(session_arg, flush_context, instances):
        if any(isinstance(item, Task) for item in session_arg.new):
            raise RuntimeError("simulated task persistence failure")

    event.listen(SQLAlchemySession, "before_flush", fail_on_task_flush)
    try:
        failed = client.post(
            f"/api/v1/ingestions/{draft['id']}/confirm",
            json={"expected_revision": reviewed.json()["revision"]},
        )
    finally:
        event.remove(SQLAlchemySession, "before_flush", fail_on_task_flush)
    assert failed.status_code == 500
    assert (
        session.scalar(
            select(CourseIngestion).where(CourseIngestion.id == UUID(draft["id"]))
        ).status
        == "ready_for_confirmation"
    )
    assert (
        session.scalar(select(Course).where(Course.title_zh == "\u56de\u6eda\u8bfe\u7a0b")) is None
    )
    session.execute(text("DELETE FROM course_ingestions WHERE id = :id"), {"id": draft["id"]})
    session.commit()


def test_concurrent_ingestion_confirmation_returns_one_course(postgres_client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from sqlalchemy import text

    client, session = postgres_client
    created = client.post(
        "/api/v1/ingestions/text",
        json={
            "text": "\u8bfe\u7a0b\u540d\u79f0:\u5e76\u53d1\u8bfe\u7a0b\n\u9879\u76ee1:\u9879\u76ee\n\u4efb\u52a11:\u4efb\u52a1"
        },
    )
    assert created.status_code == 201
    draft = created.json()
    reviewed = client.patch(
        f"/api/v1/ingestions/{draft['id']}/review",
        json={"expected_revision": draft["revision"], "curriculum": draft["curriculum"]},
    )
    assert reviewed.status_code == 200
    barrier = Barrier(2)

    def confirm():
        barrier.wait(timeout=5)
        return client.post(
            f"/api/v1/ingestions/{draft['id']}/confirm",
            json={"expected_revision": reviewed.json()["revision"]},
        )

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: confirm(), range(2)))
        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["course"]["id"] for response in responses}) == 1
        assert sum(response.json()["already_confirmed"] for response in responses) == 1
    finally:
        course_id = responses[0].json()["course"]["id"]
        session.execute(text("DELETE FROM course_ingestions WHERE id = :id"), {"id": draft["id"]})
        cleanup_course(session, course_id)


def test_failed_extraction_cannot_be_promoted_by_review_or_confirmation(postgres_client):
    client, session = postgres_client
    failed = client.post(
        "/api/v1/ingestions/file",
        params={"filename": "corrupt.docx"},
        content=b"not a docx archive",
    )
    assert failed.status_code == 201
    draft = failed.json()
    assert draft["status"] == "failed"
    review = client.patch(
        f"/api/v1/ingestions/{draft['id']}/review",
        json={"expected_revision": draft["revision"], "curriculum": draft["curriculum"]},
    )
    assert review.status_code == 409
    confirm = client.post(
        f"/api/v1/ingestions/{draft['id']}/confirm",
        json={"expected_revision": draft["revision"]},
    )
    assert confirm.status_code == 409
    from sqlalchemy import text

    session.execute(text("DELETE FROM course_ingestions WHERE id = :id"), {"id": draft["id"]})
    session.commit()


def test_health_stays_responsive_while_upload_extraction_is_in_progress(
    postgres_client, monkeypatch
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    import app.services_ingestion as ingestion_module
    from app.ingestion.extractors import ExtractedSource

    client, session = postgres_client
    extraction_started = Event()
    release_extraction = Event()

    def delayed_extraction(source_type, payload, **kwargs):
        extraction_started.set()
        assert release_extraction.wait(timeout=5)
        return ExtractedSource(
            source_type, "\u8bfe\u7a0b\n\u9879\u76ee1:\u9879\u76ee\n\u4efb\u52a11:\u4efb\u52a1"
        )

    monkeypatch.setattr(ingestion_module, "extract_source_isolated", delayed_extraction)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            upload = pool.submit(
                client.post,
                "/api/v1/ingestions/file?filename=course.txt",
                content=b"course outline",
                headers={"Content-Type": "text/plain"},
            )
            assert extraction_started.wait(timeout=5)
            assert client.get("/api/v1/health").status_code == 200
            release_extraction.set()
            response = upload.result(timeout=5)
        assert response.status_code == 201
    finally:
        release_extraction.set()
        from sqlalchemy import text

        session.execute(
            text("DELETE FROM course_ingestions WHERE original_filename = 'course.txt'")
        )
        session.commit()


def test_demonstration_ingestion_persists_seven_projects_and_twenty_two_tasks(postgres_client):
    from sqlalchemy import text

    client, session = postgres_client
    outline = (Path(__file__).parent / "fixtures" / "cf003_demonstration_outline.md").read_text(
        encoding="utf-8"
    )
    expected_title = (
        Path(__file__).parent / "fixtures" / "cf003_official_course_title.txt"
    ).read_text(encoding="utf-8")
    draft = client.post("/api/v1/ingestions/text", json={"text": outline})
    assert draft.status_code == 201, draft.text
    ingestion = draft.json()
    assert ingestion["curriculum"]["title_zh"] == expected_title
    assert len(ingestion["curriculum"]["projects"]) == 7
    assert sum(len(project["tasks"]) for project in ingestion["curriculum"]["projects"]) == 22
    reviewed = client.patch(
        f"/api/v1/ingestions/{ingestion['id']}/review",
        json={
            "expected_revision": ingestion["revision"],
            "curriculum": ingestion["curriculum"],
        },
    )
    assert reviewed.status_code == 200, reviewed.text
    confirmed = client.post(
        f"/api/v1/ingestions/{ingestion['id']}/confirm",
        json={"expected_revision": reviewed.json()["revision"]},
    )
    assert confirmed.status_code == 201, confirmed.text
    course_id = confirmed.json()["course"]["id"]
    curriculum = client.get(f"/api/v1/courses/{course_id}/curriculum").json()
    assert [len(project["tasks"]) for project in curriculum["projects"]] == [4, 3, 3, 3, 3, 3, 3]
    assert sum(len(project["tasks"]) for project in curriculum["projects"]) == 22
    assert curriculum["course"]["title_zh"] == expected_title
    assert curriculum["course"]["total_teaching_hours_requirement"] == "minimum"
    assert curriculum["course"]["practical_teaching_hours_requirement"] == "minimum"
    assert all(project["teaching_hours"] is None for project in curriculum["projects"])
    assert all(
        task["teaching_hours"] is None
        for project in curriculum["projects"]
        for task in project["tasks"]
    )
    assert client.get(f"/api/v1/courses/{course_id}/technical-context").json()["datasets"] == [
        "FabriD"
    ]
    session.execute(text("DELETE FROM course_ingestions WHERE id = :id"), {"id": ingestion["id"]})
    cleanup_course(session, course_id)


def test_legacy_course_hour_qualifier_migrates_to_both_independent_fields(postgres_client):
    client, session = postgres_client
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    migration = Config(str(Path(__file__).resolve().parents[1] / "backend" / "alembic.ini"))
    # Recreate the applied CF-002 schema before inserting a row with its legacy
    # shared qualifier. The disposable database normally starts at migration 0002.
    command.downgrade(migration, "20261213_0001")

    course_id = uuid4()
    session.execute(
        text(
            "INSERT INTO courses (id, title_zh, learning_objectives, teaching_hours_requirement) "
            "VALUES (:id, :title, '[]'::jsonb, 'minimum')"
        ),
        {"id": course_id, "title": "\u65e7\u7248\u8981\u6c42\u8bfe\u7a0b"},
    )
    session.commit()
    try:
        command.upgrade(migration, "head")
        result = session.execute(
            text(
                "SELECT total_teaching_hours_requirement, practical_teaching_hours_requirement "
                "FROM courses WHERE id = :id"
            ),
            {"id": course_id},
        ).one()
        assert result == ("minimum", "minimum")
        response = client.get(f"/api/v1/courses/{course_id}")
        assert response.status_code == 200
        assert response.json()["total_teaching_hours_requirement"] == "minimum"
        assert response.json()["practical_teaching_hours_requirement"] == "minimum"
    finally:
        session.execute(text("DELETE FROM courses WHERE id = :id"), {"id": course_id})
        session.commit()
