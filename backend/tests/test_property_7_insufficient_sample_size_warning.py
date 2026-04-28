# Feature: viveka, Property 7: Insufficient sample size warning
"""
Property 7: Insufficient sample size warning.

When at least one protected group in an attribute has fewer than 30 samples,
the analysis response for that attribute must:
  - Have a non-null `warning` field
  - Have null values for `disparate_impact_ratio`, `statistical_parity_difference`,
    and `equal_opportunity_difference`

Validates: Requirements 3.6
"""

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app

client = TestClient(app, raise_server_exceptions=False)

# Minimum threshold enforced by BiasDetectionService
MIN_SAMPLE_SIZE = 30


# ---------------------------------------------------------------------------
# CSV builders
# ---------------------------------------------------------------------------

def _build_csv_with_small_group(
    small_group_size: int,
    large_group_size: int,
) -> tuple[bytes, str, str]:
    """
    Build a CSV with one protected attribute where:
      - group 0 has `small_group_size` rows  (< 30, triggers warning)
      - group 1 has `large_group_size` rows  (≥ 30, sufficient)

    Returns (csv_bytes, protected_attr_name, label_column_name).
    """
    rows = []

    # Small group (group 0) — below threshold
    for i in range(small_group_size):
        rows.append({"protected": 0, "outcome": i % 2})

    # Large group (group 1) — above threshold
    for i in range(large_group_size):
        rows.append({"protected": 1, "outcome": i % 2})

    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode(), "protected", "outcome"


def _build_csv_with_two_attrs_one_small(
    small_group_size: int,
    large_group_size: int,
) -> tuple[bytes, list[str], str]:
    """
    Build a CSV with two protected attributes:
      - `attr_small`: one group has `small_group_size` rows (< 30), the other
        has `large_group_size` rows (≥ 30)
      - `attr_sufficient`: both groups have exactly `large_group_size` rows (≥ 30)

    The two attributes are independent: attr_sufficient is constructed
    separately so its group sizes are always exactly large_group_size each,
    regardless of small_group_size.

    Returns (csv_bytes, [attr_small, attr_sufficient], label_column_name).
    """
    rows = []

    # Build attr_small: group 0 has small_group_size rows, group 1 has large_group_size rows
    # Build attr_sufficient independently: group 0 has large_group_size rows,
    # group 1 has large_group_size rows.
    # Total rows = small_group_size + large_group_size (driven by attr_small).
    # For attr_sufficient we assign group membership by row index so that
    # the first large_group_size rows are group 0 and the rest are group 1.
    # But total rows = small_group_size + large_group_size, which may be less
    # than 2 * large_group_size. To guarantee both groups of attr_sufficient
    # have >= large_group_size rows we need 2 * large_group_size total rows.
    # We therefore pad with extra rows that belong to attr_small group 1.

    total_rows = 2 * large_group_size  # ensures attr_sufficient has enough rows

    for i in range(total_rows):
        # attr_small: first small_group_size rows → group 0, rest → group 1
        attr_small_val = 0 if i < small_group_size else 1
        # attr_sufficient: first large_group_size rows → group 0, rest → group 1
        attr_sufficient_val = 0 if i < large_group_size else 1
        rows.append({
            "attr_small": attr_small_val,
            "attr_sufficient": attr_sufficient_val,
            "outcome": i % 2,
        })

    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode(), ["attr_small", "attr_sufficient"], "outcome"


def _upload_and_analyze(
    csv_bytes: bytes,
    protected_attrs: list[str],
    label_col: str,
) -> dict:
    """Upload a CSV and call POST /analyze; return the parsed JSON body."""
    upload_resp = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert upload_resp.status_code == 200, (
        f"Upload failed: {upload_resp.status_code} {upload_resp.text}"
    )
    dataset_id = upload_resp.json()["dataset_id"]

    analyze_resp = client.post(
        "/analyze",
        json={
            "dataset_id": dataset_id,
            "protected_attributes": protected_attrs,
            "label_column": label_col,
            "domain": "hiring",
        },
    )
    assert analyze_resp.status_code == 200, (
        f"Analyze failed: {analyze_resp.status_code} {analyze_resp.text}"
    )
    return analyze_resp.json()


# ---------------------------------------------------------------------------
# Property 7 — warning is non-null when a group is below threshold
# ---------------------------------------------------------------------------

@given(
    small_group_size=st.integers(min_value=5, max_value=MIN_SAMPLE_SIZE - 1),
    large_group_size=st.integers(min_value=MIN_SAMPLE_SIZE, max_value=80),
)
@settings(max_examples=20, deadline=None)
def test_warning_is_non_null_when_group_below_threshold(
    small_group_size: int,
    large_group_size: int,
):
    """
    Property 7 — warning present:
    When one protected group has fewer than 30 samples, the `warning` field
    for that attribute must be non-null.

    **Validates: Requirements 3.6**
    """
    csv_bytes, attr, label = _build_csv_with_small_group(small_group_size, large_group_size)
    body = _upload_and_analyze(csv_bytes, [attr], label)

    metrics = body.get("metrics", [])
    assert len(metrics) == 1, f"Expected 1 metric entry, got {len(metrics)}"

    entry = metrics[0]
    warning = entry.get("warning")

    assert warning is not None, (
        f"Expected non-null warning for attribute with group size {small_group_size} "
        f"(< {MIN_SAMPLE_SIZE}), but warning was null"
    )


# ---------------------------------------------------------------------------
# Property 7 — all metric fields are null when warning is present
# ---------------------------------------------------------------------------

@given(
    small_group_size=st.integers(min_value=5, max_value=MIN_SAMPLE_SIZE - 1),
    large_group_size=st.integers(min_value=MIN_SAMPLE_SIZE, max_value=80),
)
@settings(max_examples=20, deadline=None)
def test_metric_fields_are_null_when_group_below_threshold(
    small_group_size: int,
    large_group_size: int,
):
    """
    Property 7 — null metrics:
    When one protected group has fewer than 30 samples, all three metric
    fields (disparate_impact_ratio, statistical_parity_difference,
    equal_opportunity_difference) must be null for that attribute.

    **Validates: Requirements 3.6**
    """
    csv_bytes, attr, label = _build_csv_with_small_group(small_group_size, large_group_size)
    body = _upload_and_analyze(csv_bytes, [attr], label)

    metrics = body.get("metrics", [])
    assert len(metrics) == 1, f"Expected 1 metric entry, got {len(metrics)}"

    entry = metrics[0]

    assert entry.get("disparate_impact_ratio") is None, (
        f"Expected null disparate_impact_ratio for group size {small_group_size}, "
        f"got {entry.get('disparate_impact_ratio')}"
    )
    assert entry.get("statistical_parity_difference") is None, (
        f"Expected null statistical_parity_difference for group size {small_group_size}, "
        f"got {entry.get('statistical_parity_difference')}"
    )
    assert entry.get("equal_opportunity_difference") is None, (
        f"Expected null equal_opportunity_difference for group size {small_group_size}, "
        f"got {entry.get('equal_opportunity_difference')}"
    )


# ---------------------------------------------------------------------------
# Property 7 — only the affected attribute gets a warning (not others)
# ---------------------------------------------------------------------------

@given(
    small_group_size=st.integers(min_value=5, max_value=MIN_SAMPLE_SIZE - 1),
    large_group_size=st.integers(min_value=MIN_SAMPLE_SIZE, max_value=80),
)
@settings(max_examples=20, deadline=None)
def test_warning_is_isolated_to_affected_attribute(
    small_group_size: int,
    large_group_size: int,
):
    """
    Property 7 — warning isolation:
    When only one of two protected attributes has a group below the threshold,
    only that attribute should have a non-null warning. The other attribute
    (with sufficient group sizes) must have a null warning and non-null metrics.

    **Validates: Requirements 3.6**
    """
    csv_bytes, attrs, label = _build_csv_with_two_attrs_one_small(
        small_group_size, large_group_size
    )
    body = _upload_and_analyze(csv_bytes, attrs, label)

    metrics = body.get("metrics", [])
    assert len(metrics) == 2, f"Expected 2 metric entries, got {len(metrics)}"

    metrics_by_attr = {entry["attribute"]: entry for entry in metrics}

    # attr_small should have a warning and null metrics
    small_entry = metrics_by_attr.get("attr_small")
    assert small_entry is not None, "Missing metrics for 'attr_small'"
    assert small_entry.get("warning") is not None, (
        f"Expected warning for 'attr_small' (group size {small_group_size}), got null"
    )
    assert small_entry.get("disparate_impact_ratio") is None, (
        "Expected null disparate_impact_ratio for 'attr_small'"
    )

    # attr_sufficient should have no warning and non-null metrics
    sufficient_entry = metrics_by_attr.get("attr_sufficient")
    assert sufficient_entry is not None, "Missing metrics for 'attr_sufficient'"
    assert sufficient_entry.get("warning") is None, (
        f"Expected null warning for 'attr_sufficient' (sufficient group sizes), "
        f"got '{sufficient_entry.get('warning')}'"
    )
    assert sufficient_entry.get("disparate_impact_ratio") is not None, (
        "Expected non-null disparate_impact_ratio for 'attr_sufficient'"
    )


# ---------------------------------------------------------------------------
# Deterministic boundary checks
# ---------------------------------------------------------------------------

def test_group_at_exactly_threshold_has_no_warning():
    """
    Boundary check: a group with exactly 30 samples must NOT trigger a warning.
    Metrics should be computed normally.
    """
    csv_bytes, attr, label = _build_csv_with_small_group(
        small_group_size=MIN_SAMPLE_SIZE,  # exactly at threshold — sufficient
        large_group_size=MIN_SAMPLE_SIZE,
    )
    body = _upload_and_analyze(csv_bytes, [attr], label)

    metrics = body.get("metrics", [])
    assert len(metrics) == 1

    entry = metrics[0]
    assert entry.get("warning") is None, (
        f"Expected no warning for group size exactly {MIN_SAMPLE_SIZE}, "
        f"got '{entry.get('warning')}'"
    )
    assert entry.get("disparate_impact_ratio") is not None, (
        "Expected non-null disparate_impact_ratio for group size exactly 30"
    )


def test_group_one_below_threshold_triggers_warning():
    """
    Boundary check: a group with exactly 29 samples (one below threshold)
    must trigger a warning with null metrics.
    """
    csv_bytes, attr, label = _build_csv_with_small_group(
        small_group_size=MIN_SAMPLE_SIZE - 1,  # 29 — just below threshold
        large_group_size=MIN_SAMPLE_SIZE,
    )
    body = _upload_and_analyze(csv_bytes, [attr], label)

    metrics = body.get("metrics", [])
    assert len(metrics) == 1

    entry = metrics[0]
    assert entry.get("warning") is not None, (
        f"Expected warning for group size {MIN_SAMPLE_SIZE - 1} (< {MIN_SAMPLE_SIZE})"
    )
    assert entry.get("disparate_impact_ratio") is None, (
        "Expected null disparate_impact_ratio for group size 29"
    )
    assert entry.get("statistical_parity_difference") is None, (
        "Expected null statistical_parity_difference for group size 29"
    )
    assert entry.get("equal_opportunity_difference") is None, (
        "Expected null equal_opportunity_difference for group size 29"
    )
