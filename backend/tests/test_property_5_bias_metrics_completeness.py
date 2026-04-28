# Feature: viveka, Property 5: Bias metrics completeness
"""
Property 5: Bias metrics completeness.

For any valid dataset with N protected attributes where all groups have
sufficient sample sizes (≥ 30 samples per group), the analysis response must
contain exactly N AttributeMetrics entries, each with non-null values for
disparate_impact_ratio, statistical_parity_difference, and
equal_opportunity_difference.

Validates: Requirements 3.1, 3.2, 3.3
"""

import io
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# CSV builder
# ---------------------------------------------------------------------------

def _build_csv_with_protected_attrs(
    n_protected: int,
    n_rows_per_group: int = 40,
) -> tuple[bytes, list[str], str]:
    """
    Build a CSV with N binary protected attribute columns and one binary label
    column. Each group in every protected attribute has exactly n_rows_per_group
    samples, ensuring all groups meet the ≥ 30 threshold.

    Returns
    -------
    (csv_bytes, protected_attr_names, label_column_name)
    """
    protected_attrs = [f"attr_{i}" for i in range(n_protected)]
    label_col = "outcome"

    rows = []
    # For each protected attribute, alternate between group 0 and group 1.
    # We build n_rows_per_group rows for each group value (0 and 1) so every
    # group has exactly n_rows_per_group samples — well above the 30-sample
    # minimum required for metric computation.
    total_rows = n_rows_per_group * 2

    for row_idx in range(total_rows):
        row = {}
        for attr in protected_attrs:
            # Alternate group membership: first half → group 0, second half → group 1
            row[attr] = 0 if row_idx < n_rows_per_group else 1
        # Binary label: alternate 0/1 to ensure both label values are present
        row[label_col] = row_idx % 2
        rows.append(row)

    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode(), protected_attrs, label_col


def _upload_csv(csv_bytes: bytes) -> str:
    """Upload CSV bytes and return the dataset_id."""
    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert response.status_code == 200, (
        f"Upload failed with {response.status_code}: {response.text}"
    )
    dataset_id = response.json()["dataset_id"]
    assert dataset_id
    return dataset_id


def _analyze(dataset_id: str, protected_attrs: list[str], label_col: str) -> dict:
    """Call POST /analyze and return the parsed JSON body."""
    payload = {
        "dataset_id": dataset_id,
        "protected_attributes": protected_attrs,
        "label_column": label_col,
        "domain": "hiring",
    }
    response = client.post("/analyze", json=payload)
    assert response.status_code == 200, (
        f"Analyze failed with {response.status_code}: {response.text}"
    )
    return response.json()


# ---------------------------------------------------------------------------
# Property tests
# ---------------------------------------------------------------------------

@given(n_protected=st.integers(min_value=1, max_value=4))
@settings(max_examples=20, deadline=None)
def test_metrics_count_equals_protected_attribute_count(n_protected: int):
    """
    Property 5 — metrics count:
    The analysis response must contain exactly N AttributeMetrics entries
    when N protected attributes are submitted, all with sufficient group sizes.
    """
    csv_bytes, protected_attrs, label_col = _build_csv_with_protected_attrs(n_protected)
    dataset_id = _upload_csv(csv_bytes)
    body = _analyze(dataset_id, protected_attrs, label_col)

    metrics = body.get("metrics", [])
    assert len(metrics) == n_protected, (
        f"Expected {n_protected} AttributeMetrics entries, got {len(metrics)}"
    )


@given(n_protected=st.integers(min_value=1, max_value=4))
@settings(max_examples=20, deadline=None)
def test_all_metric_fields_are_non_null(n_protected: int):
    """
    Property 5 — non-null metric values:
    When all groups have ≥ 30 samples, disparate_impact_ratio,
    statistical_parity_difference, and equal_opportunity_difference must all
    be non-null for every AttributeMetrics entry.
    """
    csv_bytes, protected_attrs, label_col = _build_csv_with_protected_attrs(n_protected)
    dataset_id = _upload_csv(csv_bytes)
    body = _analyze(dataset_id, protected_attrs, label_col)

    for entry in body.get("metrics", []):
        attr = entry.get("attribute")
        assert entry.get("disparate_impact_ratio") is not None, (
            f"disparate_impact_ratio is null for attribute '{attr}' "
            f"despite sufficient group sizes"
        )
        assert entry.get("statistical_parity_difference") is not None, (
            f"statistical_parity_difference is null for attribute '{attr}' "
            f"despite sufficient group sizes"
        )
        assert entry.get("equal_opportunity_difference") is not None, (
            f"equal_opportunity_difference is null for attribute '{attr}' "
            f"despite sufficient group sizes"
        )


@given(n_protected=st.integers(min_value=1, max_value=4))
@settings(max_examples=20, deadline=None)
def test_no_warning_when_groups_are_sufficient(n_protected: int):
    """
    Property 5 — no spurious warnings:
    When all groups have ≥ 30 samples, the `warning` field must be null for
    every AttributeMetrics entry.
    """
    csv_bytes, protected_attrs, label_col = _build_csv_with_protected_attrs(n_protected)
    dataset_id = _upload_csv(csv_bytes)
    body = _analyze(dataset_id, protected_attrs, label_col)

    for entry in body.get("metrics", []):
        attr = entry.get("attribute")
        assert entry.get("warning") is None, (
            f"Unexpected warning for attribute '{attr}' with sufficient group sizes: "
            f"'{entry.get('warning')}'"
        )


@given(n_protected=st.integers(min_value=1, max_value=4))
@settings(max_examples=20, deadline=None)
def test_attribute_names_match_request(n_protected: int):
    """
    Property 5 — attribute name fidelity:
    The `attribute` field in each returned AttributeMetrics must exactly match
    one of the protected attribute names submitted in the request.
    """
    csv_bytes, protected_attrs, label_col = _build_csv_with_protected_attrs(n_protected)
    dataset_id = _upload_csv(csv_bytes)
    body = _analyze(dataset_id, protected_attrs, label_col)

    returned_attrs = {entry["attribute"] for entry in body.get("metrics", [])}
    expected_attrs = set(protected_attrs)

    assert returned_attrs == expected_attrs, (
        f"Returned attribute names {returned_attrs} do not match "
        f"requested attributes {expected_attrs}"
    )


def test_single_protected_attribute_returns_one_entry():
    """
    Deterministic sanity check: a single protected attribute must produce
    exactly one AttributeMetrics entry with all three metric fields non-null.
    """
    csv_bytes, protected_attrs, label_col = _build_csv_with_protected_attrs(1)
    dataset_id = _upload_csv(csv_bytes)
    body = _analyze(dataset_id, protected_attrs, label_col)

    metrics = body.get("metrics", [])
    assert len(metrics) == 1, f"Expected 1 metric entry, got {len(metrics)}"

    entry = metrics[0]
    assert entry["disparate_impact_ratio"] is not None
    assert entry["statistical_parity_difference"] is not None
    assert entry["equal_opportunity_difference"] is not None
    assert entry["warning"] is None
