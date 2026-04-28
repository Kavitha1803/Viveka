# Feature: viveka, Property 14: Session data deletion
"""
Property 14: Session data deletion.

Upload a dataset; call DELETE /session/{dataset_id}; attempt all subsequent
requests with that dataset_id and verify all return 404.

Validates: Requirements 9.2
"""

from __future__ import annotations

import io

import pandas as pd
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_csv(n_rows: int = 15, n_extra_cols: int = 1) -> bytes:
    """Build a minimal valid CSV with at least 10 rows and 2 columns."""
    rows = []
    for i in range(n_rows):
        row: dict = {"protected": i % 2, "label": i % 2}
        for c in range(n_extra_cols):
            row[f"col_{c}"] = float(i + c)
        rows.append(row)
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
    dataset_id = resp.json().get("dataset_id")
    assert dataset_id, "Response missing dataset_id"
    return dataset_id


def _delete_session(dataset_id: str) -> int:
    """Call DELETE /session/{dataset_id} and return the status code."""
    resp = client.delete(f"/session/{dataset_id}")
    return resp.status_code


def _assert_all_endpoints_return_404(dataset_id: str) -> None:
    """Assert every endpoint that accepts dataset_id returns 404."""
    # POST /analyze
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
        f"POST /analyze returned {resp.status_code} after deletion, expected 404"
    )

    # POST /explain
    resp = client.post(
        "/explain",
        json={
            "dataset_id": dataset_id,
            "metrics": [],
            "domain": "hiring",
        },
    )
    assert resp.status_code == 404, (
        f"POST /explain returned {resp.status_code} after deletion, expected 404"
    )

    # POST /correct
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
        f"POST /correct returned {resp.status_code} after deletion, expected 404"
    )

    # GET /report/csv/{dataset_id}
    resp = client.get(f"/report/csv/{dataset_id}")
    assert resp.status_code == 404, (
        f"GET /report/csv/{dataset_id} returned {resp.status_code} after deletion, expected 404"
    )

    # GET /report/pdf/{dataset_id}
    resp = client.get(f"/report/pdf/{dataset_id}")
    assert resp.status_code == 404, (
        f"GET /report/pdf/{dataset_id} returned {resp.status_code} after deletion, expected 404"
    )


# ---------------------------------------------------------------------------
# Property 14 — session data deletion
# ---------------------------------------------------------------------------

@given(
    n_rows=st.integers(min_value=10, max_value=30),
    n_extra_cols=st.integers(min_value=0, max_value=3),
)
@settings(max_examples=20, deadline=None)
def test_deleted_session_returns_404_on_all_endpoints(n_rows: int, n_extra_cols: int):
    """
    Property 14 — session data deletion:

    For any valid CSV (10+ rows, 2+ columns), after uploading and then calling
    DELETE /session/{dataset_id}, every subsequent request to any endpoint
    that accepts that dataset_id must return 404.

    **Validates: Requirements 9.2**
    """
    csv_bytes = _build_csv(n_rows=n_rows, n_extra_cols=n_extra_cols)
    dataset_id = _upload(csv_bytes)

    # Deletion must succeed with 204
    status = _delete_session(dataset_id)
    assert status == 204, f"DELETE /session/{dataset_id} returned {status}, expected 204"

    # All subsequent requests must return 404
    _assert_all_endpoints_return_404(dataset_id)


# ---------------------------------------------------------------------------
# Deterministic sanity checks
# ---------------------------------------------------------------------------

def test_delete_returns_204_for_existing_session():
    """DELETE /session/{dataset_id} returns 204 for a valid, existing session."""
    dataset_id = _upload(_build_csv())
    status = _delete_session(dataset_id)
    assert status == 204, f"Expected 204, got {status}"


def test_delete_returns_404_for_nonexistent_session():
    """DELETE /session/{dataset_id} returns 404 when the session does not exist."""
    import uuid
    fake_id = str(uuid.uuid4())
    status = _delete_session(fake_id)
    assert status == 404, f"Expected 404 for unknown id, got {status}"


def test_all_endpoints_return_404_after_deletion():
    """Deterministic check: all endpoints return 404 after session deletion."""
    dataset_id = _upload(_build_csv())
    assert _delete_session(dataset_id) == 204
    _assert_all_endpoints_return_404(dataset_id)
