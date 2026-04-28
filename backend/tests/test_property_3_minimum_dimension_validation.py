# Feature: viveka, Property 3: Minimum dimension validation
"""
Property 3: Minimum dimension validation.

For any CSV with < 2 columns or < 10 rows, the upload service must reject it
with HTTP 400. Files meeting both minimums (≥ 2 columns AND ≥ 10 rows) must
be accepted with HTTP 200.

Validates: Requirements 1.5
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

def _build_csv(n_rows: int, n_cols: int) -> bytes:
    """Build a CSV with exactly n_rows data rows and n_cols columns."""
    header = ",".join(f"col_{i}" for i in range(n_cols))
    rows = [",".join(str(i * n_cols + j) for j in range(n_cols)) for i in range(n_rows)]
    return "\n".join([header] + rows).encode()


# ---------------------------------------------------------------------------
# Property tests
# ---------------------------------------------------------------------------

@given(n_rows=st.integers(10, 15), n_cols=st.integers(1, 1))
@settings(max_examples=20)
def test_too_few_columns_rejected(n_rows: int, n_cols: int):
    """
    Property 3 — too few columns:
    A CSV with n_cols < 2 must be rejected with HTTP 400, regardless of row count.
    """
    content = _build_csv(n_rows, n_cols)
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 400, (
        f"Expected 400 for {n_rows} rows, {n_cols} cols; got {response.status_code}"
    )


@given(n_rows=st.integers(1, 9), n_cols=st.integers(2, 5))
@settings(max_examples=20)
def test_too_few_rows_rejected(n_rows: int, n_cols: int):
    """
    Property 3 — too few rows:
    A CSV with n_rows < 10 must be rejected with HTTP 400, regardless of column count.
    """
    content = _build_csv(n_rows, n_cols)
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 400, (
        f"Expected 400 for {n_rows} rows, {n_cols} cols; got {response.status_code}"
    )


@given(n_rows=st.integers(1, 9), n_cols=st.integers(1, 1))
@settings(max_examples=20)
def test_both_below_minimum_rejected(n_rows: int, n_cols: int):
    """
    Property 3 — both below minimum:
    A CSV with n_rows < 10 AND n_cols < 2 must be rejected with HTTP 400.
    """
    content = _build_csv(n_rows, n_cols)
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 400, (
        f"Expected 400 for {n_rows} rows, {n_cols} cols; got {response.status_code}"
    )


@given(n_rows=st.integers(10, 15), n_cols=st.integers(2, 5))
@settings(max_examples=20)
def test_minimum_dimensions_accepted(n_rows: int, n_cols: int):
    """
    Property 3 — meets minimums:
    A CSV with n_rows >= 10 AND n_cols >= 2 must be accepted with HTTP 200.
    """
    content = _build_csv(n_rows, n_cols)
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 200, (
        f"Expected 200 for {n_rows} rows, {n_cols} cols; got {response.status_code}: "
        f"{response.text}"
    )


def test_boundary_exactly_at_minimum():
    """
    Deterministic boundary check: exactly 10 rows and 2 columns must be accepted.
    """
    content = _build_csv(10, 2)
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 200, (
        f"Expected 200 for exactly 10 rows, 2 cols; got {response.status_code}: "
        f"{response.text}"
    )


@given(n_rows=st.integers(10, 15), n_cols=st.integers(1, 1))
@settings(max_examples=20)
def test_error_message_mentions_columns(n_rows: int, n_cols: int):
    """
    Property 3 — error message quality (columns):
    When rejected due to too few columns, the error detail must mention "column".
    """
    content = _build_csv(n_rows, n_cols)
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 400
    detail = response.json().get("detail", "")
    assert "column" in detail.lower(), (
        f"Error detail for too-few-columns should mention 'column': '{detail}'"
    )


@given(n_rows=st.integers(1, 9), n_cols=st.integers(2, 5))
@settings(max_examples=20)
def test_error_message_mentions_rows(n_rows: int, n_cols: int):
    """
    Property 3 — error message quality (rows):
    When rejected due to too few rows, the error detail must mention "row".
    """
    content = _build_csv(n_rows, n_cols)
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 400
    detail = response.json().get("detail", "")
    assert "row" in detail.lower(), (
        f"Error detail for too-few-rows should mention 'row': '{detail}'"
    )
