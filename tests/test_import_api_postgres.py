"""PostgreSQL integration tests for the bounded existing-course import workflow."""

import os
from collections.abc import Generator

import pytest
from app.core.config import Settings, get_settings
from app.db import get_db_session, get_engine
from app.dependencies import database_session
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

TEST_DATABASE_URL = os.getenv("CF_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason="Requires disposable PostgreSQL")


@pytest.fixture
def import_client(
    monkeypatch, tmp_path
) -> Generator[tuple[TestClient, Session, Settings], None, None]:
    assert TEST_DATABASE_URL
    monkeypatch.setenv("CF_DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    get_engine.cache_clear()
    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    factory = sessionmaker(engine, expire_on_commit=False)
    approved_root = tmp_path / "approved"
    approved_root.mkdir()
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=TEST_DATABASE_URL,
        artifact_root=tmp_path / "artifacts",
        import_roots=[approved_root],
    )
    app = create_app(settings)

    def database_session_override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = database_session_override
    app.dependency_overrides[database_session] = database_session_override
    cleanup = factory()
    with TestClient(app) as client:
        yield client, cleanup, settings
    cleanup.close()
    get_engine.cache_clear()
    get_settings.cache_clear()
    engine.dispose()


def _course(client: TestClient, title: str) -> dict:
    response = client.post("/api/v1/courses", json={"title_zh": title})
    assert response.status_code == 201, response.text
    return response.json()


def test_upload_review_confirm_persists_scoped_materials_and_context(import_client):
    client, cleanup, settings = import_client
    course = _course(client, "制造行业-数据驱动的工业视觉缺陷检测综合项目实训")
    course_id = course["id"]
    project = client.post(
        f"/api/v1/courses/{course_id}/projects", json={"title_zh": "Project 1"}
    ).json()
    task = client.post(
        f"/api/v1/courses/{course_id}/projects/{project['id']}/tasks",
        json={"title_zh": "Task 1"},
    ).json()
    context = client.patch(
        f"/api/v1/courses/{course_id}/technical-context",
        json={"expected_revision": 1, "datasets": ["FabriD"]},
    ).json()
    second_course = _course(client, "Unrelated course")
    foreign_project = client.post(
        f"/api/v1/courses/{second_course['id']}/projects", json={"title_zh": "Other project"}
    ).json()

    created = client.post(
        f"/api/v1/courses/{course_id}/imports",
        json={"source_type": "uploads", "source_label": "synthetic test fixture"},
    )
    assert created.status_code == 201, created.text
    draft = created.json()
    sources = {
        "src/p1t1_preprocess.py": b"import cv2\n\ndef resize_image(image):\n    return image\n",
        "requirements.txt": b"opencv-python==4.10\nnumpy>=1.26\n",
        "config/model.yaml": b"dataset: OtherSet\nmodel: yolov8n\nimgsz: 640\n",
        "secrets/.env.local": b"synthetic-secret-value",
    }
    for path, payload in sources.items():
        uploaded = client.post(
            f"/api/v1/courses/{course_id}/imports/{draft['id']}/files",
            params={"relative_path": path, "expected_revision": draft["revision"]},
            content=payload,
        )
        if path.endswith(".env.local"):
            assert uploaded.status_code == 400
            continue
        assert uploaded.status_code == 201, uploaded.text
        draft = uploaded.json()

    scanned_response = client.post(
        f"/api/v1/courses/{course_id}/imports/{draft['id']}/scan",
        json={"expected_revision": draft["revision"]},
    )
    assert scanned_response.status_code == 200, scanned_response.text
    scanned = scanned_response.json()
    assert scanned["status"] == "scanned"
    assert scanned["file_count"] == 3
    by_path = {item["relative_path"]: item for item in scanned["files"]}
    assert by_path["src/p1t1_preprocess.py"]["category"] == "source_code"
    assert by_path["requirements.txt"]["category"] == "dependency_manifest"
    assert by_path["config/model.yaml"]["category"] == "model_configuration"
    assert by_path["config/model.yaml"]["sha256"]
    facts = scanned["proposed_facts"]
    dataset = next(
        item for item in facts if item["key"] == "datasets" and item["value"] == "OtherSet"
    )
    assert dataset["conflict"] is True
    assert "synthetic-secret-value" not in scanned_response.text
    assert by_path["src/p1t1_preprocess.py"]["suggested_associations"][0]["task_id"] == task["id"]

    file_reviews = []
    for file in scanned["files"]:
        associations = []
        if file["relative_path"].endswith("preprocess.py"):
            associations = [{"scope": "task", "project_id": project["id"], "task_id": task["id"]}]
        if file["relative_path"] == "config/model.yaml":
            associations = [{"scope": "project", "project_id": project["id"]}]
        file_reviews.append({"id": file["id"], "action": "managed", "associations": associations})
    facts_review = [
        {
            "key": fact["key"],
            "value": fact["value"],
            "source_file_id": fact["source_file_id"],
            "origin": fact["origin"],
            "decision": "accept" if fact["value"] == "OtherSet" else "reject",
            "resolve_conflict": False,
        }
        for fact in facts
    ]
    review_url = f"/api/v1/courses/{course_id}/imports/{draft['id']}/review"
    review_payload = {
        "expected_revision": scanned["revision"],
        "expected_context_revision": context["revision"],
        "files": file_reviews,
        "facts": facts_review,
    }
    cross_course_payload = {
        **review_payload,
        "files": [
            {
                **item,
                "associations": [{"scope": "project", "project_id": foreign_project["id"]}],
            }
            if item["id"] == file_reviews[0]["id"]
            else item
            for item in file_reviews
        ],
    }
    cross_course = client.patch(review_url, json=cross_course_payload)
    assert cross_course.status_code == 400
    conflict = client.patch(review_url, json=review_payload)
    assert conflict.status_code == 409
    facts_review[0]["resolve_conflict"] = True
    facts_review = [
        {**item, "resolve_conflict": item["value"] == "OtherSet"} for item in facts_review
    ]
    review_payload["facts"] = facts_review
    reviewed_response = client.patch(review_url, json=review_payload)
    assert reviewed_response.status_code == 200, reviewed_response.text
    reviewed = reviewed_response.json()
    assert reviewed["status"] == "reviewed"
    reloaded = client.get(f"/api/v1/courses/{course_id}/imports/{draft['id']}").json()
    assert reloaded["files"][0]["associations"] or reloaded["files"][1]["associations"]

    confirmation_url = f"/api/v1/courses/{course_id}/imports/{draft['id']}/confirm"
    confirmed = client.post(confirmation_url, json={"expected_revision": reviewed["revision"]})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    repeated = client.post(confirmation_url, json={"expected_revision": reviewed["revision"]})
    assert repeated.status_code == 200
    assert client.get(f"/api/v1/courses/{course_id}/technical-context").json()["datasets"] == [
        "FabriD",
        "OtherSet",
    ]
    revision_rows = client.get(f"/api/v1/courses/{course_id}/technical-context/revisions").json()
    assert revision_rows["total"] == 1
    assert revision_rows["items"][0]["import_id"] == draft["id"]
    curriculum = client.get(f"/api/v1/courses/{course_id}/curriculum").json()
    assert curriculum["projects"][0]["tasks"][0]["status"] == "pending"

    imported = client.get(f"/api/v1/courses/{course_id}/imported-files").json()
    assert imported["total"] == 3
    preprocess = next(
        item for item in imported["items"] if item["relative_path"].endswith("preprocess.py")
    )
    content = client.get(f"/api/v1/courses/{course_id}/imported-files/{preprocess['id']}/content")
    assert content.status_code == 200
    assert content.content == sources["src/p1t1_preprocess.py"]
    assert (
        client.post(f"/api/v1/courses/{course_id}/imported-files/{preprocess['id']}/verify").json()[
            "integrity_status"
        ]
        == "verified"
    )
    assert (
        client.get(f"/api/v1/courses/{second_course['id']}/imports/{draft['id']}").status_code
        == 404
    )

    cleanup.execute(
        text("DELETE FROM courses WHERE id IN (:course_id, :other_id)"),
        {"course_id": course_id, "other_id": second_course["id"]},
    )
    cleanup.commit()


def test_local_import_uses_only_configured_relative_roots_and_detects_changes(import_client):
    client, cleanup, settings = import_client
    course = _course(client, "Local source course")
    source_dir = settings.import_roots[0] / "existing"
    source_dir.mkdir()
    source = source_dir / "README.md"
    source.write_text("# Existing project\n", encoding="utf-8")
    rejected = client.post(
        f"/api/v1/courses/{course['id']}/imports",
        json={
            "source_type": "local",
            "source_label": "escape",
            "root_id": "root-0",
            "relative_directory": "../",
        },
    )
    assert rejected.status_code == 400
    created = client.post(
        f"/api/v1/courses/{course['id']}/imports",
        json={
            "source_type": "local",
            "source_label": "approved workspace",
            "root_id": "root-0",
            "relative_directory": "existing",
        },
    )
    assert created.status_code == 201, created.text
    scanned = client.post(
        f"/api/v1/courses/{course['id']}/imports/{created.json()['id']}/scan",
        json={"expected_revision": created.json()["revision"]},
    )
    assert scanned.status_code == 200
    file = scanned.json()["files"][0]
    source.write_text("# Changed after scanning\n", encoding="utf-8")
    review = client.patch(
        f"/api/v1/courses/{course['id']}/imports/{created.json()['id']}/review",
        json={
            "expected_revision": scanned.json()["revision"],
            "expected_context_revision": scanned.json()["expected_context_revision"],
            "files": [{"id": file["id"], "action": "managed", "associations": []}],
            "facts": [],
        },
    )
    assert review.status_code == 200
    confirm = client.post(
        f"/api/v1/courses/{course['id']}/imports/{created.json()['id']}/confirm",
        json={"expected_revision": review.json()["revision"]},
    )
    assert confirm.status_code == 409
    managed_dir = settings.artifact_root / "course_imports" / "managed"
    assert not list(managed_dir.rglob("*.md")) if managed_dir.exists() else True
    cleanup.execute(text("DELETE FROM courses WHERE id = :course_id"), {"course_id": course["id"]})
    cleanup.commit()


def test_confirmation_database_failure_rolls_back_managed_publication(import_client):
    client, cleanup, settings = import_client
    course = _course(client, "Rollback course")
    course_id = course["id"]
    project = client.post(
        f"/api/v1/courses/{course_id}/projects", json={"title_zh": "Will be removed"}
    ).json()
    created = client.post(
        f"/api/v1/courses/{course_id}/imports",
        json={"source_type": "uploads", "source_label": "rollback fixture"},
    ).json()
    upload = client.post(
        f"/api/v1/courses/{course_id}/imports/{created['id']}/files",
        params={"relative_path": "docs/manual.md", "expected_revision": created["revision"]},
        content=b"# Rollback fixture",
    )
    scanned = client.post(
        f"/api/v1/courses/{course_id}/imports/{created['id']}/scan",
        json={"expected_revision": upload.json()["revision"]},
    ).json()
    file = scanned["files"][0]
    review = client.patch(
        f"/api/v1/courses/{course_id}/imports/{created['id']}/review",
        json={
            "expected_revision": scanned["revision"],
            "expected_context_revision": scanned["expected_context_revision"],
            "files": [
                {
                    "id": file["id"],
                    "action": "managed",
                    "associations": [{"scope": "project", "project_id": project["id"]}],
                }
            ],
            "facts": [],
        },
    ).json()
    cleanup.execute(
        text("DELETE FROM projects WHERE id = :project_id"), {"project_id": project["id"]}
    )
    cleanup.commit()

    response = client.post(
        f"/api/v1/courses/{course_id}/imports/{created['id']}/confirm",
        json={"expected_revision": review["revision"]},
    )
    assert response.status_code == 503
    managed_dir = settings.artifact_root / "course_imports" / "managed"
    assert not list(managed_dir.rglob("manual.md")) if managed_dir.exists() else True
    assert (
        client.get(f"/api/v1/courses/{course_id}/imports/{created['id']}").json()["status"]
        == "reviewed"
    )
    cleanup.execute(text("DELETE FROM courses WHERE id = :course_id"), {"course_id": course_id})
    cleanup.commit()
