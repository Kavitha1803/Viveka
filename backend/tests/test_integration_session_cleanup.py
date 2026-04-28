"""
Integration test: DELETE /session/{id} removes all session data and causes
all subsequent requests for that session to return 404.

Validates: Requirements 9.2
"""

from __future__ import annotations

import io
import uuid

import pandas as pd
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_csv(n_rows_per_group: int = 10) -> bytes:
    """Build a minimal valid CSV with two balanced groups."""
    rows = []
    for group in (0, 1):
        for i in range(n_rows_per_group):
            rows.append({"protected": group, "feature": float(group * 10 + i), "label": i % 2})
    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


def _upload(csv_bytes: bytes) -> str:
    """Upload a CSV and return the dataset_id."""
    resp = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert resp.status_code == 200, f"Upload failed: {resp.status_code} {resp.text}"
    dataset_id = resp.json()["dataset_id"]
    assert dataset_id
    return dataset_id


def _delete_session(dataset_id: str) -> int:
    return client.delete(f"/session/{dataset_id}").status_code


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_delete_session_returns_204():
    """
    DELETE /session/{dataset_id} must return 204 for an existing session.

    Validates: Requirements 9.2
    """
    dataset_id = _upload(_build_csv())
    status = _delete_session(dataset_id)
    assert status == 204, f"Expected 204, got {status}"


def test_analyze_returns_404_after_deletion():
    """
    POST /analyze must return 404 after the session has been deleted.

    Validates: Requirements 9.2
    """
    dataset_id = _upload(_build_csv())
    assert _delete_session(dataset_id) == 204

    resp = client.post(
        "/analyze",
        json={
            "dataset_id": dataset_id,
            "protected_attributes": ["protected"],
            "label_column": "label",
            "domain": "hiring",
        },
    )
    assert resp.status_code == 404, (
        f"POST /analyze should return 404 after deletion, got {resp.status_code}"
    )


def test_explain_returns_404_after_deletion():
    """
    POST /explain must return 404 after the session has been deleted.

    Validates: Requirements 9.2
    """
    dataset_id = _upload(_build_csv())
    assert _delete_session(dataset_id) == 204

    resp = client.post(
        "/explain",
        json={
            "dataset_id": dataset_id,
            "metrics": [],
            "domain": "hiring",
        },
    )
    assert resp.status_code == 404, (
        f"POST /explain should return 404 after deletion, got {resp.status_code}"
    )


def test_correct_returns_404_after_deletion():
    """
    POST /correct must return 404 after the session has been deleted.

    Validates: Requirements 9.2
    """
    dataset_id = _upload(_build_csv())
    assert _delete_session(dataset_id) == 204

    resp = client.post(
        "/correct",
        json={
            "dataset_id": dataset_id,
            "algorithm": "reweighing",
            "protected_attributes": ["protected"],
            "label_column": "label",
        },
    )
    assert resp.status_code == 404, (
        f"POST /correct should return 404 after deletion, got {resp.status_code}"
    )


def test_report_csv_returns_404_after_deletion():
    """
    GET /report/csv/{dataset_id} must return 404 after the session has been deleted.

    Validates: Requirements 9.2
    """
    dataset_id = _upload(_build_csv())
    assert _delete_session(dataset_id) == 204

    resp = client.get(f"/report/csv/{dataset_id}")
    assert resp.status_code == 404, (
        f"GET /report/csv should return 404 after deletion, got {resp.status_code}"
    )


def test_report_pdf_returns_404_after_deletion():
    """
    GET /report/pdf/{dataset_id} must return 404 after the session has been deleted.

    Validates: Requirements 9.2
    """
    dataset_id = _upload(_build_csv())
    assert _delete_session(dataset_id) == 204

    resp = client.get(f"/report/pdf/{dataset_id}")
    assert resp.status_code == 404, (
        f"GET /report/pdf should return 404 after deletion, got {resp.status_code}"
    )


def test_delete_nonexistent_session_returns_404():
    """
    DELETE /session/{dataset_id} must return 404 when the session does not exist.

    Validates: Requirements 9.2
    """
    fake_id = str(uuid.uuid4())
    status = _delete_session(fake_id)
    assert status == 404, f"Expected 404 for unknown session, got {status}"


def test_all_endpoints_return_404_after_deletion():
    """
    Comprehensive check: every endpoint that accepts a dataset_id returns 404
    after the session is deleted.

    Validates: Requirements 9.2
    """
    dataset_id = _upload(_build_csv())
    assert _delete_session(dataset_id) == 204

    endpoints_and_statuses = [
        client.post("/analyze", json={
            "dataset_id": dataset_id,
            "protected_attributes": ["protected"],
            "label_column": "label",
            "domain": "hiring",
        }).status_code,
        client.post("/explain", json={
            "dataset_id": dataset_id,
            "metrics": [],
            "domain": "hiring",
        }).status_code,
        client.post("/correct", json={
            "dataset_id": dataset_id,
            "algorithm": "reweighing",
            "protected_attributes": ["protected"],
            "label_column": "label",
        }).status_code,
        client.get(f"/report/csv/{dataset_id}").status_code,
        client.get(f"/report/pdf/{dataset_id}").status_code,
    ]

    for status in endpoints_and_statuses:
        assert status == 404, (
            f"All endpoints should return 404 after deletion; got statuses: {endpoints_and_statuses}"
        )
