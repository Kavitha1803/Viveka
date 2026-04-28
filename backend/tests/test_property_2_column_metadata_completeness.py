# Feature: viveka, Property 2: Column metadata completeness
"""
Property 2: Column metadata completeness.

For any valid CSV file with N columns (N from 2 to 20), the upload response
must contain exactly N ColumnInfo entries, each with a non-empty `name` and
a non-empty `dtype`.

Validates: Requirements 1.4
"""

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

# Column name strategy: printable ASCII, no commas/newlines (CSV-safe).
_col_name = st.text(
    alphabet=st.characters(
        whitelist_categories=("Lu", "Ll", "Nd"),
        whitelist_characters="_",
    ),
    min_size=1,
    max_size=16,
)


def _unique_col_names(n: int):
    """Return a strategy that draws exactly n distinct column names."""
    return st.lists(_col_name, min_size=n, max_size=n, unique=True)


def _build_csv(col_names: list[str]) -> bytes:
    """
    Build a minimal valid CSV with the given column names.
    Uses 10 rows of integer data so the upload service accepts it.
    """
    data = {col: list(range(10)) for col in col_names}
    df = pd.DataFrame(data)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


# ---------------------------------------------------------------------------
# Property test
# ---------------------------------------------------------------------------

@given(n_cols=st.integers(min_value=2, max_value=20))
@settings(max_examples=20)
def test_column_metadata_completeness(n_cols: int):
    """
    Property 2 — column count:
    Uploading a valid CSV with N columns must return exactly N ColumnInfo
    entries in the response.
    """
    col_names = [f"col_{i}" for i in range(n_cols)]
    csv_bytes = _build_csv(col_names)

    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )

    assert response.status_code == 200, (
        f"Expected 200 for {n_cols}-column CSV, got {response.status_code}: "
        f"{response.text}"
    )

    body = response.json()
    columns = body.get("columns", [])

    assert len(columns) == n_cols, (
        f"Expected {n_cols} ColumnInfo entries, got {len(columns)}"
    )


@given(n_cols=st.integers(min_value=2, max_value=20))
@settings(max_examples=20)
def test_column_metadata_names_and_dtypes_are_non_empty(n_cols: int):
    """
    Property 2 — field completeness:
    Every ColumnInfo entry must have a non-empty `name` and a non-empty `dtype`.
    """
    col_names = [f"col_{i}" for i in range(n_cols)]
    csv_bytes = _build_csv(col_names)

    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )

    assert response.status_code == 200
    columns = response.json().get("columns", [])

    for entry in columns:
        assert entry.get("name"), (
            f"ColumnInfo has empty or missing 'name': {entry}"
        )
        assert entry.get("dtype"), (
            f"ColumnInfo has empty or missing 'dtype': {entry}"
        )


@given(
    n_cols=st.integers(min_value=2, max_value=20),
    col_names=st.lists(_col_name, min_size=2, max_size=20, unique=True).filter(
        lambda names: len(names) >= 2
    ),
)
@settings(max_examples=20)
def test_column_names_match_csv_headers(n_cols, col_names):
    """
    Property 2 — name fidelity:
    The `name` field in each ColumnInfo must exactly match the corresponding
    column header in the uploaded CSV.
    """
    # Clamp col_names to n_cols length (Hypothesis may draw more than needed).
    col_names = col_names[:n_cols]
    if len(col_names) < 2:
        return  # skip if not enough unique names were drawn

    csv_bytes = _build_csv(col_names)

    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )

    assert response.status_code == 200
    returned_names = [c["name"] for c in response.json().get("columns", [])]

    assert returned_names == col_names, (
        f"Returned column names {returned_names} do not match uploaded headers {col_names}"
    )


def test_col_count_field_matches_columns_list():
    """
    Sanity check: the top-level `col_count` field must equal the length of
    the `columns` list for a known input.
    """
    n = 5
    col_names = [f"feature_{i}" for i in range(n)]
    csv_bytes = _build_csv(col_names)

    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["col_count"] == n
    assert len(body["columns"]) == n
