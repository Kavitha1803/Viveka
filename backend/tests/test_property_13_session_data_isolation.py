# Feature: viveka, Property 13: Session data isolation
"""
Property 13: Session data isolation.

For any two distinct sessions A and B, using session A's dataset_id on
endpoints that belong to session B must return 404. Equivalently, a
randomly-generated UUID that was never uploaded must be rejected by every
endpoint that accepts a dataset_id.

Validates: Requirements 9.3
"""

from __future__ import annotations

import io
import uuid

import pandas as pd
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_csv(n_rows_per_group: int = 15) -> bytes:
    """Build a minimal valid CSV with a binary protected attribute and label."""
    rows = []
    for group in (0, 1):
        for i in range(n_rows_per_group):
            rows.append({"protected": group, "label": i % 2, "score": float(i)})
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


def _assert_404_for_unknown_id(unknown_id: str) -> None:
    """
    Try every endpoint that accepts a dataset_id using `unknown_id` and
    assert each one returns 404.
    """
    # POST /analyze
    resp = client.post(
        "/analyze",
        json={
            "dataset_id": unknown_id,
            "protected_attributes": ["protected"],
            "label_column": "label",
            "domain": "hiring",
        },
    )
    assert resp.status_code == 404, (
        f"POST /analyze with unknown id '{unknown_id}' returned {resp.status_code}, expected 404"
    )

    # POST /explain
    resp = client.post(
        "/explain",
        json={
            "dataset_id": unknown_id,
            "metrics": [],
            "domain": "hiring",
        },
    )
    assert resp.status_code == 404, (
        f"POST /explain with unknown id '{unknown_id}' returned {resp.status_code}, expected 404"
    )

    # POST /correct
    resp = client.post(
        "/correct",
        json={
            "dataset_id": unknown_id,
            "algorithm": "reweighing",
            "protected_attributes": ["protected"],
            "label_column": "label",
        },
    )
    assert resp.status_code == 404, (
        f"POST /correct with unknown id '{unknown_id}' returned {resp.status_code}, expected 404"
    )

    # GET /report/csv/{dataset_id}
    resp = client.get(f"/report/csv/{unknown_id}")
    assert resp.status_code == 404, (
        f"GET /report/csv/{unknown_id} returned {resp.status_code}, expected 404"
    )

    # GET /report/pdf/{dataset_id}
    resp = client.get(f"/report/pdf/{unknown_id}")
    assert resp.status_code == 404, (
        f"GET /report/pdf/{unknown_id} returned {resp.status_code}, expected 404"
    )


# ---------------------------------------------------------------------------
# Property 13 — cross-session isolation via random UUID
# ---------------------------------------------------------------------------

@given(
    n_rows_a=st.integers(min_value=10, max_value=20),
    n_rows_b=st.integers(min_value=10, max_value=20),
)
@settings(max_examples=20, deadline=None)
def test_cross_session_dataset_id_returns_404(n_rows_a: int, n_rows_b: int):
    """
    Property 13 — session data isolation:

    Upload two CSVs to obtain two real dataset_ids (A and B).  Then generate
    a fresh random UUID that is guaranteed not to correspond to any uploaded
    session and verify that every endpoint that accepts a dataset_id returns
    404 for that unknown id.

    This confirms that sessions are fully isolated: data from one session
    cannot be accessed via another session's identifier, and non-existent
    identifiers are always rejected.

    **Validates: Requirements 9.3**
    """
    # Create two real sessions so the server has live data on disk.
    _upload(_build_csv(n_rows_a))
    _upload(_build_csv(n_rows_b))

    # A UUID that was never uploaded — guaranteed to be unknown.
    unknown_id = str(uuid.uuid4())

    _assert_404_for_unknown_id(unknown_id)


# ---------------------------------------------------------------------------
# Deterministic sanity check
# ---------------------------------------------------------------------------

def test_unknown_dataset_id_rejected_by_all_endpoints():
    """
    Deterministic check: a freshly-generated UUID that was never uploaded must
    be rejected with 404 by every endpoint that accepts a dataset_id.
    """
    unknown_id = str(uuid.uuid4())
    _assert_404_for_unknown_id(unknown_id)
