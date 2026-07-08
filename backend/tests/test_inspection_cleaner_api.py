import csv
import io
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from app.database import Base, get_db
    from app.main import app
    from app.settings import settings

    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True)
    monkeypatch.setattr(settings, "storage_root", storage_root)
    monkeypatch.setattr(settings, "database_path", storage_root / "test.db")

    engine = create_engine(
        f"sqlite:///{settings.database_path}",
        connect_args={"check_same_thread": False},
    )
    testing_session_local = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    test_client = TestClient(app)

    yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _csv_bytes(rows: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def _create_project(client: TestClient, name: str = "Line A inspection") -> str:
    response = client.post("/projects", json={"name": name})
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == name
    assert body["current_version"] == 0
    return body["id"]


def _upload_csvs(client: TestClient, project_id: str) -> None:
    alpha = _csv_bytes(
        [
            {
                "Serial Number": "A1",
                "Part Number": "P-100",
                "Test Item": "Length",
                "Measurement": "5.0",
                "UOM": "mm",
                "LSL": "4.0",
                "USL": "6.0",
                "Status": "PASS",
                "Timestamp": "2026-07-01T10:00:00",
            },
            {
                "Serial Number": "A1",
                "Part Number": "P-100",
                "Test Item": "Length",
                "Measurement": "5.7",
                "UOM": "mm",
                "LSL": "4.0",
                "USL": "6.0",
                "Status": "PASS",
                "Timestamp": "2026-07-01T11:00:00",
            },
            {
                "Serial Number": "B2",
                "Part Number": "P-100",
                "Test Item": "Length",
                "Measurement": "8.2",
                "UOM": "mm",
                "LSL": "4.0",
                "USL": "6.0",
                "Status": "PASS",
                "Timestamp": "2026-07-01T12:00:00",
            },
        ]
    )
    beta = _csv_bytes(
        [
            {
                "Serial Number": "C3",
                "Part Number": "P-200",
                "Test Item": "Width",
                "Measurement": "3.2",
                "UOM": "mm",
                "LSL": "2.5",
                "USL": "3.5",
                "Status": "PASS",
                "Timestamp": "2026-07-02T08:00:00",
            }
        ]
    )

    response = client.post(
        f"/projects/{project_id}/files",
        files=[
            ("files", ("alpha.csv", io.BytesIO(alpha), "text/csv")),
            ("files", ("beta.csv", io.BytesIO(beta), "text/csv")),
        ],
    )

    assert response.status_code == 200
    uploaded = response.json()
    assert [
        (record["original_filename"], record["sheet_name"], record["row_count"])
        for record in uploaded
    ] == [("alpha.csv", None, 3), ("beta.csv", None, 1)]


def test_upload_xlsx_without_pyarrow_dependency(client: TestClient) -> None:
    project_id = _create_project(client)
    workbook = io.BytesIO()
    with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"Serial Number": "X1", "Measurement": "1.2"},
                {"Serial Number": None, "Measurement": None},
                {"Serial Number": "X2", "Measurement": "2.4"},
            ]
        ).to_excel(writer, sheet_name="Sheet A", index=False)
    workbook.seek(0)

    response = client.post(
        f"/projects/{project_id}/files",
        files=[
            (
                "files",
                (
                    "inspection.xlsx",
                    workbook,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            )
        ],
    )

    assert response.status_code == 200
    assert response.json()[0]["sheet_name"] == "Sheet A"
    assert response.json()[0]["row_count"] == 2

    response = client.get(f"/projects/{project_id}/datasets/current")
    assert response.status_code == 200
    dataset = response.json()
    assert dataset["total_rows"] == 2
    assert dataset["rows"][0]["Serial Number"] == "X1"
    assert dataset["rows"][1]["Serial Number"] == "X2"
    assert dataset["rows"][0]["source_sheet"] == "Sheet A"


def test_xls_upload_missing_reader_dependency_returns_bad_request(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import importer

    project_id = _create_project(client)

    def missing_xlrd(*args, **kwargs):
        raise ImportError("Missing optional dependency 'xlrd'")

    monkeypatch.setattr(importer.pd, "read_excel", missing_xlrd)

    response = client.post(
        f"/projects/{project_id}/files",
        files=[("files", ("legacy.xls", io.BytesIO(b"not-real-xls"), "application/vnd.ms-excel"))],
    )

    assert response.status_code == 400
    assert "xlrd" in response.json()["detail"]


def _saved_mapping(client: TestClient, project_id: str) -> dict[str, str]:
    expected_subset = {
        "Serial Number": "sn",
        "Part Number": "part_no",
        "Test Item": "inspection_item",
        "Measurement": "measured_value",
        "UOM": "unit",
        "LSL": "lower_limit",
        "USL": "upper_limit",
        "Status": "result",
        "Timestamp": "test_time",
        "source_file": "source_file",
        "source_sheet": "source_sheet",
        "source_row": "source_row",
    }

    response = client.get(f"/projects/{project_id}/field-mapping/suggestions")
    assert response.status_code == 200
    suggestions = response.json()
    assert expected_subset.items() <= suggestions["mapping"].items()
    assert "measured_value" in suggestions["standard_fields"]

    response = client.post(
        f"/projects/{project_id}/field-mapping",
        json={"mapping": expected_subset},
    )
    assert response.status_code == 200
    assert response.json()["mapping"] == expected_subset

    response = client.get(f"/projects/{project_id}")
    assert response.status_code == 200
    assert response.json()["field_mapping"] == expected_subset
    return expected_subset


def _cleaning_rules() -> list[dict]:
    return [
        {
            "id": "standardize",
            "rule_type": "standardize_fields",
            "enabled": True,
            "order": 1,
        },
        {
            "id": "dedupe",
            "rule_type": "deduplicate",
            "enabled": True,
            "order": 2,
            "target_columns": ["sn", "inspection_item"],
            "options": {"strategy": "keep_latest", "time_column": "test_time"},
        },
        {
            "id": "limits",
            "rule_type": "spec_limit_check",
            "enabled": True,
            "order": 3,
        },
        {
            "id": "anomalies",
            "rule_type": "anomaly_marking",
            "enabled": True,
            "order": 4,
            "options": {"z_score_threshold": 10},
        },
    ]


def _preview_by_rule(response_body: dict) -> dict[str, dict]:
    return {preview["rule_type"]: preview for preview in response_body["rule_previews"]}


def test_tool_registry_and_local_inspection_session(client: TestClient) -> None:
    response = client.get("/tools")
    assert response.status_code == 200
    tools = response.json()
    assert tools[0]["id"] == "inspection-cleaner"
    assert tools[0]["status"] == "available"

    response = client.post("/tools/inspection-cleaner/sessions")
    assert response.status_code == 200
    session = response.json()
    assert session["name"] == "本地检验清洗任务"
    assert session["current_version"] == 0
    assert session["field_mapping"] == {}


def test_upload_merges_csvs_with_source_fields_and_persists_mapping(
    client: TestClient,
) -> None:
    project_id = _create_project(client)
    _upload_csvs(client, project_id)

    response = client.get(f"/projects/{project_id}/datasets/current")
    assert response.status_code == 200
    dataset = response.json()
    assert dataset["version"] == 1
    assert dataset["total_rows"] == 4
    assert {"source_file", "source_sheet", "source_row"} <= set(dataset["columns"])
    assert [row["source_file"] for row in dataset["rows"]] == [
        "alpha.csv",
        "alpha.csv",
        "alpha.csv",
        "beta.csv",
    ]
    assert [row["source_row"] for row in dataset["rows"]] == [2, 3, 4, 2]

    _saved_mapping(client, project_id)


def test_rule_preview_apply_current_dataset_and_export_creation(
    client: TestClient,
) -> None:
    project_id = _create_project(client)
    _upload_csvs(client, project_id)
    _saved_mapping(client, project_id)

    rules = _cleaning_rules()
    response = client.post(f"/projects/{project_id}/rules/preview", json={"rules": rules})
    assert response.status_code == 200
    preview = response.json()
    previews = _preview_by_rule(preview)

    assert preview["current_rows"] == 4
    assert preview["preview_rows"] == 3
    assert previews["standardize_fields"]["summary"] == {"renamed_columns": 9}
    assert previews["deduplicate"]["summary"]["duplicate_rows"] == 2
    assert previews["deduplicate"]["summary"]["removed_rows"] == 1
    assert previews["spec_limit_check"]["summary"] == {
        "limit_violations": 1,
        "result_conflicts": 1,
    }
    assert previews["anomaly_marking"]["summary"]["anomaly_rows"] == 1

    preview_rows_by_sn = {row["sn"]: row for row in preview["sample_rows"]}
    assert set(preview_rows_by_sn) == {"A1", "B2", "C3"}
    assert preview_rows_by_sn["A1"]["measured_value"] == 5.7
    assert preview_rows_by_sn["B2"]["computed_result"] == "FAIL"
    assert preview_rows_by_sn["B2"]["limit_violation"] is True
    assert preview_rows_by_sn["B2"]["result_conflict"] is True
    assert preview_rows_by_sn["B2"]["has_anomaly"] is True
    assert "spec_violation" in preview_rows_by_sn["B2"]["anomaly_flags"]

    response = client.get(f"/projects/{project_id}/datasets/current")
    assert response.status_code == 200
    unchanged_dataset = response.json()
    assert unchanged_dataset["version"] == 1
    assert unchanged_dataset["total_rows"] == 4
    assert "Serial Number" in unchanged_dataset["columns"]
    assert "sn" not in unchanged_dataset["columns"]

    response = client.post(f"/projects/{project_id}/rules/apply", json={"rules": rules})
    assert response.status_code == 200
    applied = response.json()
    assert applied["version"] == 2
    assert applied["rollback_version"] == 1
    assert applied["total_rows"] == 3
    assert len(applied["rule_runs"]) == 4

    response = client.get(f"/projects/{project_id}/datasets/current")
    assert response.status_code == 200
    current = response.json()
    assert current["version"] == 2
    assert current["total_rows"] == 3
    assert "sn" in current["columns"]
    assert "Serial Number" not in current["columns"]
    assert {"computed_result", "limit_violation", "result_conflict", "has_anomaly"} <= set(
        current["columns"]
    )
    current_rows_by_sn = {row["sn"]: row for row in current["rows"]}
    assert current_rows_by_sn["A1"]["measured_value"] == 5.7
    assert current_rows_by_sn["B2"]["has_anomaly"] is True
    assert current_rows_by_sn["B2"]["source_file"] == "alpha.csv"

    response = client.post(f"/projects/{project_id}/exports")
    assert response.status_code == 200
    export = response.json()
    assert export["summary"] == {
        "project_id": project_id,
        "project_name": "Line A inspection",
        "version": 2,
        "total_rows": 3,
        "anomaly_rows": 1,
        "duplicate_rows": 0,
        "rule_runs": 4,
    }
    assert set(export["files"]) == {"csv", "xlsx", "html"}

    response = client.get(export["files"]["csv"])
    assert response.status_code == 200
    assert "sn,part_no" in response.text
    assert "B2,P-100" in response.text
    assert "True" in response.text

    response = client.get(export["files"]["html"])
    assert response.status_code == 200
    assert "Inspection Data Cleaning Report" in response.text
    assert "spec_limit_check" in response.text

    response = client.get(export["files"]["xlsx"])
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
