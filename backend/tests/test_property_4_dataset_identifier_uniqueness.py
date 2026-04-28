# Feature: viveka, Property 4: Dataset identifier uniqueness
"""
Property 4: Dataset identifier uniqueness.

For any two distinct valid CSV uploads within the same server instance, the
returned `dataset_id` values must be different.

Validates: Requirements 1.6
"""

import io

from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _build_csv(n_rows: int = 10, n_cols: int = 2, seed: int = 0) -> bytes:
    """Build a minimal valid CSV with deterministic but varied content."""
    header = ",".join(f"col_{i}" for i in range(n_cols))
    rows = [
        ",".join(str(seed * 1000 + i * n_cols + j) for j in range(n_cols))
        for i in range(n_rows)
    ]
    return "\n".join([header] + rows).encode()


def _upload_csv(content: bytes) -> str:
    """Upload a CSV and return the dataset_id. Asserts a 200 response."""
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 200, (
        f"Upload failed with {response.status_code}: {response.text}"
    )
    dataset_id = response.json().get("dataset_id")
    assert dataset_id, "Response missing dataset_id"
    return dataset_id


# ---------------------------------------------------------------------------
# Property tests
# ---------------------------------------------------------------------------

@given(
    n_rows_a=st.integers(min_value=10, max_value=20),
    n_cols_a=st.integers(min_value=2, max_value=5),
    n_rows_b=st.integers(min_value=10, max_value=20),
    n_cols_b=st.integers(min_value=2, max_value=5),
)
@settings(max_examples=20)
def test_two_uploads_produce_distinct_dataset_ids(
    n_rows_a: int, n_cols_a: int, n_rows_b: int, n_cols_b: int
):
    """
    Property 4 — uniqueness across pairs:
    Uploading two valid CSVs (even with identical content) must always return
    two different dataset_id values.
    """
    csv_a = _build_csv(n_rows_a, n_cols_a, seed=1)
    csv_b = _build_csv(n_rows_b, n_cols_b, seed=2)

    id_a = _upload_csv(csv_a)
    id_b = _upload_csv(csv_b)

    assert id_a != id_b, (
        f"Two distinct uploads returned the same dataset_id: '{id_a}'"
    )


@given(n=st.integers(min_value=2, max_value=10))
@settings(max_examples=15)
def test_n_uploads_all_produce_distinct_ids(n: int):
    """
    Property 4 — uniqueness across N uploads:
    Uploading N valid CSVs must produce N distinct dataset_id values with no
    duplicates.
    """
    csv_content = _build_csv(n_rows=10, n_cols=2)

    ids = [_upload_csv(csv_content) for _ in range(n)]

    assert len(ids) == len(set(ids)), (
        f"Duplicate dataset_id found among {n} uploads: {ids}"
    )


def test_identical_content_uploads_get_different_ids():
    """
    Deterministic check: uploading the exact same CSV bytes twice must still
    produce two different dataset_id values, confirming IDs are not derived
    from file content.
    """
    content = _build_csv(n_rows=10, n_cols=3)

    id_first = _upload_csv(content)
    id_second = _upload_csv(content)

    assert id_first != id_second, (
        f"Identical uploads returned the same dataset_id: '{id_first}'"
    )


def test_dataset_id_is_non_empty_string():
    """
    Sanity check: the dataset_id must be a non-empty string (UUID format).
    """
    content = _build_csv()
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 200
    dataset_id = response.json().get("dataset_id", "")
    assert isinstance(dataset_id, str) and len(dataset_id) > 0, (
        f"dataset_id must be a non-empty string, got: {dataset_id!r}"
    )
