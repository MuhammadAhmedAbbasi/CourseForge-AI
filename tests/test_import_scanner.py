import hashlib

import pytest
from app.importing.scanner import SafeScanError, ScanLimits, inspect_file, safe_path, scan_directory


def test_scan_classifies_hashes_dependencies_and_duplicates(tmp_path):
    root = tmp_path / "approved"
    project = root / "project"
    project.mkdir(parents=True)
    source = project / "preprocess.py"
    source.write_text("import cv2\n\ndef resize(image):\n    return image\n", encoding="utf-8")
    (project / "copy.py").write_bytes(source.read_bytes())
    (root / "requirements.txt").write_text("numpy>=1.26\nopencv-python==4.10\n", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "ignored.py").write_text("import requests", encoding="utf-8")

    rows = scan_directory(root, ".", ScanLimits())
    by_path = {row["relative_path"]: row for row in rows}

    assert set(by_path) == {
        "project/preprocess.py",
        "project/copy.py",
        "requirements.txt",
        "node_modules",
    }
    assert by_path["node_modules"]["status"] == "skipped"
    assert by_path["node_modules"]["category"] == "excluded_directory"
    assert by_path["requirements.txt"]["category"] == "dependency_manifest"
    assert by_path["requirements.txt"]["metadata"]["facts"] == [
        {
            "key": "dependencies",
            "value": [
                {"name": "numpy", "constraint": ">=1.26"},
                {"name": "opencv-python", "constraint": "==4.10"},
            ],
        }
    ]
    assert (
        by_path["project/preprocess.py"]["sha256"]
        == hashlib.sha256(source.read_bytes()).hexdigest()
    )
    assert by_path["project/preprocess.py"]["metadata"]["facts"] == [
        {"key": "module", "value": "preprocess"},
        {"key": "imports", "value": ["cv2"]},
        {"key": "functions", "value": ["resize"]},
        {"key": "classes", "value": []},
    ]
    assert by_path["project/preprocess.py"]["duplicate_of"] == "project/copy.py"


def test_python_static_analysis_does_not_execute_source(tmp_path):
    marker = tmp_path / "executed.txt"
    source = tmp_path / "untrusted.py"
    source.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\n", encoding="utf-8"
    )
    result = inspect_file(source, "untrusted.py", ScanLimits())
    assert result["status"] == "inspected"
    assert not marker.exists()


def test_notebook_yaml_and_json_metadata_are_declared_not_execution_evidence(tmp_path):
    notebook = tmp_path / "training.ipynb"
    notebook.write_text(
        '{"metadata":{"kernelspec":{"name":"python3"}},"cells":['
        '{"cell_type":"markdown","source":["# Data preparation"]},'
        '{"cell_type":"code","source":"import numpy as np","outputs":'
        '[{"text":"unverified output"}]}]}',
        encoding="utf-8",
    )
    config = tmp_path / "model.yaml"
    config.write_text("model: yolov8n\ndataset: FabriD\nimgsz: 640\n", encoding="utf-8")
    metadata = inspect_file(notebook, "training.ipynb", ScanLimits())["metadata"]
    facts = {fact["key"]: fact["value"] for fact in metadata["facts"]}
    config_facts = {
        fact["key"]: fact["value"]
        for fact in inspect_file(config, "model.yaml", ScanLimits())["metadata"]["facts"]
    }
    assert facts == {
        "kernel": "python3",
        "cell_count": 2,
        "code_cell_count": 1,
        "headings": ["Data preparation"],
        "imports": ["numpy"],
    }
    assert "unverified output" not in repr(metadata)
    assert config_facts == {"model": "yolov8n", "dataset": "FabriD", "imgsz": "640"}
    assert metadata["declared_only"] is True


def test_secret_named_and_secret_content_files_are_excluded(tmp_path):
    secret_file = tmp_path / ".env"
    secret_file.write_text("TOKEN=synthetic-secret-value", encoding="utf-8")
    config = tmp_path / "settings.json"
    config.write_text('{"dataset":"FabriD","api_key":"synthetic-super-secret"}', encoding="utf-8")

    named_result = inspect_file(secret_file, ".env", ScanLimits())
    content_result = inspect_file(config, "settings.json", ScanLimits())

    assert named_result["status"] == "skipped" and named_result["sha256"] is None
    assert content_result["status"] == "skipped"
    assert "synthetic-secret-value" not in repr(named_result)
    assert "synthetic-super-secret" not in repr(content_result)
    assert content_result["metadata"] == {"facts": []}


def test_large_model_files_are_hash_only_external_references(tmp_path):
    model = tmp_path / "weights.pt"
    model.write_bytes(b"model bytes are never deserialized")
    result = inspect_file(model, "weights.pt", ScanLimits(max_copy_bytes=1, max_metadata_bytes=2))
    assert result["status"] == "metadata_only"
    assert result["category"] == "model_weights"
    assert result["sha256"] == hashlib.sha256(model.read_bytes()).hexdigest()
    assert result["metadata"] == {"facts": []}


def test_file_count_and_total_byte_limits_are_enforced(tmp_path):
    root = tmp_path / "approved"
    root.mkdir()
    for filename in ("a.txt", "b.txt"):
        (root / filename).write_text(filename, encoding="utf-8")
    with pytest.raises(SafeScanError, match="file-count"):
        scan_directory(root, ".", ScanLimits(max_files=1))
    rows = scan_directory(root, ".", ScanLimits(max_total_bytes=5))
    assert [row["status"] for row in rows] == ["inspected", "rejected"]
    assert "total-byte" in rows[1]["warnings"][0]


def test_relative_paths_block_traversal_drive_paths_and_symlinks(tmp_path):
    root = tmp_path / "approved"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    (root / "inside.txt").write_text("inside", encoding="utf-8")
    with pytest.raises(SafeScanError):
        safe_path(root, "../outside.txt")
    with pytest.raises(SafeScanError):
        safe_path(root, r"C:\outside.txt")
    with pytest.raises(SafeScanError):
        safe_path(root, "missing.txt")
    for unsafe in ("config/setting.txt:credentials", "CON.txt", "folder/trailing."):
        with pytest.raises(SafeScanError):
            safe_path(root, unsafe)
    try:
        (root / "escape.txt").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable on this host")
    with pytest.raises(SafeScanError):
        safe_path(root, "escape.txt")


def test_depth_and_duration_limits_are_enforced(tmp_path, monkeypatch):
    root = tmp_path / "approved"
    deep = root / "a" / "b"
    deep.mkdir(parents=True)
    (deep / "source.py").write_text("import cv2", encoding="utf-8")
    rows = scan_directory(root, ".", ScanLimits(max_depth=1))
    assert len(rows) == 1
    assert rows[0]["category"] == "excluded_directory"
    assert rows[0]["status"] == "skipped"
    with pytest.raises(SafeScanError, match="time limit"):
        scan_directory(root, ".", ScanLimits(max_duration_seconds=0.000001))


def test_malformed_python_is_not_claimed_as_extracted_metadata(tmp_path):
    source = tmp_path / "broken.py"
    source.write_text("def bad(:\n", encoding="utf-8")
    result = inspect_file(source, "broken.py", ScanLimits())
    assert result["status"] == "inspected"
    assert result["category"] == "source_code"
    assert result["metadata"] == {"facts": []}
    assert result["warnings"]


def test_synthetic_existing_course_fixture_is_inventory_only_and_excludes_sensitive_material():
    from pathlib import Path

    fixture = Path(__file__).parent / "fixtures" / "cf004_existing_course"
    rows = scan_directory(fixture, ".", ScanLimits())
    by_path = {item["relative_path"]: item for item in rows}
    assert by_path["src/preprocess.py"]["category"] == "source_code"
    assert by_path["requirements.txt"]["category"] == "dependency_manifest"
    assert by_path["config/model.yaml"]["category"] == "model_configuration"
    assert by_path["dataset/dataset.yaml"]["category"] == "dataset_metadata"
    assert by_path["models/placeholder.pt"]["category"] == "model_weights"
    assert by_path["manuals/existing_manual.docx"]["category"] == "teaching_manual"
    assert by_path["screenshots/example.png"]["category"] == "screenshot_image"
    assert by_path["secrets/credentials.json"]["status"] == "skipped"
    assert all(item["status"] != "executed" for item in rows)
    assert "synthetic-not-a-real-credential" not in repr(rows)


def test_database_dumps_and_url_credentials_are_flagged_without_disclosing_values(tmp_path):
    dump = tmp_path / "course.sql"
    dump.write_text("CREATE USER course PASSWORD 'not-invented-example';", encoding="utf-8")
    config = tmp_path / "connection.ini"
    config.write_text("backup=https://user:synthetic-value@localhost/data", encoding="utf-8")
    dump_result = inspect_file(dump, "course.sql", ScanLimits())
    config_result = inspect_file(config, "connection.ini", ScanLimits())
    assert dump_result["status"] == "skipped"
    assert config_result["status"] == "skipped"
    assert "synthetic-value" not in repr(config_result)
