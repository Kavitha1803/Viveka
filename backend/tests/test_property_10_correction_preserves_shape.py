# Feature: viveka, Property 10: Correction preserves dataset shape
"""
Property 10: Correction preserves dataset shape.

For any valid dataset and any supported correction algorithm, the corrected
CSV must:
  - Have the same number of rows as the original dataset.
  - Contain all original column names (Reweighing adds a `_weight` column,
    but all original columns must still be present).

Validates: Requirements 6.5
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
# Dependency check — DisparateImpactRemover requires BlackBoxAuditing
# ---------------------------------------------------------------------------

try:
    import BlackBoxAuditing  # noqa: F401
    _DIR_AVAILABLE = True
except ImportError:
    _DIR_AVAILABLE = False

_skip_dir = pytest.mark.skipif(
    not _DIR_AVAILABLE,
    reason="BlackBoxAuditing not installed; DisparateImpactRemover unavailable",
)

# ---------------------------------------------------------------------------
# Strategies / CSV builders
# ---------------------------------------------------------------------------


def _build_dataset(
    n_rows_per_group: int,
    n_extra_features: int,
) -> tuple[bytes, list[str], str]:
    """
    Build a CSV with:
      - one binary protected attribute ("protected", values 0/1)
      - one binary label column ("label", values 0/1)
      - n_extra_features numeric feature columns ("feat_0", "feat_1", ...)

    Each group (0 and 1) has exactly n_rows_per_group rows, ensuring the
    >= 30 sample minimum required by both correction algorithms.

    Returns (csv_bytes, protected_attrs, label_column).
    """
    rows = []
    for group in (0, 1):
        for i in range(n_rows_per_group):
            row = {"protected": group, "label": i % 2}
            for f in range(n_extra_features):
                row[f"feat_{f}"] = float(group * 10 + i + f)
            rows.append(row)

    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode(), ["protected"], "label"


def _upload(csv_bytes: bytes) -> str:
    """Upload CSV and return dataset_id."""
    resp = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert resp.status_code == 200, f"Upload failed: {resp.status_code} {resp.text}"
    return resp.json()["dataset_id"]


def _correct(dataset_id: str, algorithm: str, protected_attrs: list[str], label_col: str) -> dict:
    """Call POST /correct and return the parsed JSON body."""
    resp = client.post(
        "/correct",
        json={
            "dataset_id": dataset_id,
            "algorithm": algorithm,
            "protected_attributes": protected_attrs,
            "label_column": label_col,
        },
    )
    assert resp.status_code == 200, f"Correct failed: {resp.status_code} {resp.text}"
    return resp.json()


def _download_corrected_csv(dataset_id: str, algorithm: str) -> pd.DataFrame:
    """Download the corrected CSV via GET /report/csv/{dataset_id} and parse it."""
    resp = client.get(f"/report/csv/{dataset_id}", params={"algorithm": algorithm})
    assert resp.status_code == 200, (
        f"CSV download failed: {resp.status_code} {resp.text}"
    )
    return pd.read_csv(io.StringIO(resp.content.decode()))


# ---------------------------------------------------------------------------
# Property 10 — row count is preserved (reweighing)
# ---------------------------------------------------------------------------

@given(
    n_rows_per_group=st.integers(min_value=30, max_value=60),
    n_extra_features=st.integers(min_value=1, max_value=3),
)
@settings(max_examples=20, deadline=None)
def test_reweighing_preserves_row_count(
    n_rows_per_group: int,
    n_extra_features: int,
):
    """
    Property 10 — row count preserved (reweighing):
    The corrected CSV produced by Reweighing must contain the same number of
    rows as the original dataset.

    **Validates: Requirements 6.5**
    """
    csv_bytes, protected_attrs, label_col = _build_dataset(n_rows_per_group, n_extra_features)
    original_row_count = n_rows_per_group * 2  # two groups

    dataset_id = _upload(csv_bytes)
    _correct(dataset_id, "reweighing", protected_attrs, label_col)
    corrected_df = _download_corrected_csv(dataset_id, "reweighing")

    assert len(corrected_df) == original_row_count, (
        f"Reweighing: expected {original_row_count} rows, got {len(corrected_df)}"
    )


# ---------------------------------------------------------------------------
# Property 10 — all original columns are present (reweighing)
# ---------------------------------------------------------------------------

@given(
    n_rows_per_group=st.integers(min_value=30, max_value=60),
    n_extra_features=st.integers(min_value=1, max_value=3),
)
@settings(max_examples=20, deadline=None)
def test_reweighing_contains_all_original_columns(
    n_rows_per_group: int,
    n_extra_features: int,
):
    """
    Property 10 — original columns preserved (reweighing):
    The corrected CSV produced by Reweighing must contain every column that
    was present in the original dataset. Reweighing adds a `_weight` column
    but must not remove any original column.

    **Validates: Requirements 6.5**
    """
    csv_bytes, protected_attrs, label_col = _build_dataset(n_rows_per_group, n_extra_features)
    original_cols = set(pd.read_csv(io.StringIO(csv_bytes.decode())).columns)

    dataset_id = _upload(csv_bytes)
    _correct(dataset_id, "reweighing", protected_attrs, label_col)
    corrected_df = _download_corrected_csv(dataset_id, "reweighing")

    missing_cols = original_cols - set(corrected_df.columns)
    assert not missing_cols, (
        f"Reweighing: original columns missing from corrected dataset: {missing_cols}"
    )


# ---------------------------------------------------------------------------
# Property 10 — row count is preserved (disparate_impact_remover)
# ---------------------------------------------------------------------------

@_skip_dir
@given(
    n_rows_per_group=st.integers(min_value=30, max_value=60),
    n_extra_features=st.integers(min_value=1, max_value=3),
)
@settings(max_examples=20, deadline=None)
def test_dir_preserves_row_count(
    n_rows_per_group: int,
    n_extra_features: int,
):
    """
    Property 10 — row count preserved (disparate_impact_remover):
    The corrected CSV produced by Disparate Impact Remover must contain the
    same number of rows as the original dataset.

    **Validates: Requirements 6.5**
    """
    csv_bytes, protected_attrs, label_col = _build_dataset(n_rows_per_group, n_extra_features)
    original_row_count = n_rows_per_group * 2

    dataset_id = _upload(csv_bytes)
    _correct(dataset_id, "disparate_impact_remover", protected_attrs, label_col)
    corrected_df = _download_corrected_csv(dataset_id, "disparate_impact_remover")

    assert len(corrected_df) == original_row_count, (
        f"DisparateImpactRemover: expected {original_row_count} rows, got {len(corrected_df)}"
    )


# ---------------------------------------------------------------------------
# Property 10 — all original columns are present (disparate_impact_remover)
# ---------------------------------------------------------------------------

@_skip_dir
@given(
    n_rows_per_group=st.integers(min_value=30, max_value=60),
    n_extra_features=st.integers(min_value=1, max_value=3),
)
@settings(max_examples=20, deadline=None)
def test_dir_contains_all_original_columns(
    n_rows_per_group: int,
    n_extra_features: int,
):
    """
    Property 10 — original columns preserved (disparate_impact_remover):
    The corrected CSV produced by Disparate Impact Remover must contain every
    column that was present in the original dataset, with no additions or
    removals.

    **Validates: Requirements 6.5**
    """
    csv_bytes, protected_attrs, label_col = _build_dataset(n_rows_per_group, n_extra_features)
    original_cols = set(pd.read_csv(io.StringIO(csv_bytes.decode())).columns)

    dataset_id = _upload(csv_bytes)
    _correct(dataset_id, "disparate_impact_remover", protected_attrs, label_col)
    corrected_df = _download_corrected_csv(dataset_id, "disparate_impact_remover")

    corrected_cols = set(corrected_df.columns)
    missing_cols = original_cols - corrected_cols
    assert not missing_cols, (
        f"DisparateImpactRemover: original columns missing from corrected dataset: {missing_cols}"
    )


# ---------------------------------------------------------------------------
# Deterministic boundary checks
# ---------------------------------------------------------------------------

def test_reweighing_adds_weight_column_but_keeps_originals():
    """
    Reweighing must add a `_weight` column while preserving all original columns.
    """
    csv_bytes, protected_attrs, label_col = _build_dataset(
        n_rows_per_group=30, n_extra_features=2
    )
    original_cols = set(pd.read_csv(io.StringIO(csv_bytes.decode())).columns)

    dataset_id = _upload(csv_bytes)
    _correct(dataset_id, "reweighing", protected_attrs, label_col)
    corrected_df = _download_corrected_csv(dataset_id, "reweighing")

    corrected_cols = set(corrected_df.columns)

    # All original columns must be present
    assert original_cols.issubset(corrected_cols), (
        f"Reweighing dropped original columns: {original_cols - corrected_cols}"
    )
    # The _weight column must have been added
    assert "_weight" in corrected_cols, (
        "Reweighing must add a '_weight' column"
    )


def test_reweighing_row_count_at_minimum_group_size():
    """
    Boundary check: with exactly 30 rows per group (the minimum), Reweighing
    must still preserve the row count.
    """
    csv_bytes, protected_attrs, label_col = _build_dataset(
        n_rows_per_group=30, n_extra_features=1
    )
    expected_rows = 60  # 30 per group × 2 groups

    dataset_id = _upload(csv_bytes)
    _correct(dataset_id, "reweighing", protected_attrs, label_col)
    corrected_df = _download_corrected_csv(dataset_id, "reweighing")

    assert len(corrected_df) == expected_rows, (
        f"Reweighing: expected {expected_rows} rows at minimum group size, "
        f"got {len(corrected_df)}"
    )


@_skip_dir
def test_dir_does_not_add_extra_columns():
    """
    Disparate Impact Remover must not add any new columns — it only modifies
    existing feature values.
    """
    csv_bytes, protected_attrs, label_col = _build_dataset(
        n_rows_per_group=30, n_extra_features=2
    )
    original_cols = set(pd.read_csv(io.StringIO(csv_bytes.decode())).columns)

    dataset_id = _upload(csv_bytes)
    _correct(dataset_id, "disparate_impact_remover", protected_attrs, label_col)
    corrected_df = _download_corrected_csv(dataset_id, "disparate_impact_remover")

    corrected_cols = set(corrected_df.columns)
    assert corrected_cols == original_cols, (
        f"DisparateImpactRemover changed column set. "
        f"Added: {corrected_cols - original_cols}, "
        f"Removed: {original_cols - corrected_cols}"
    )
