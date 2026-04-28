# Feature: viveka, Property 6: Bias flagging threshold invariant
"""
Property 6: Bias flagging threshold invariant.

For any computed disparate_impact_ratio value:
  - flagged=True  when DIR < 0.8 or DIR > 1.25
  - flagged=False when DIR in [0.8, 1.25]

This property is tested at two levels:
  1. Pure logic — the flagging rule itself, independent of AIF360.
  2. API level — the /analyze endpoint returns the correct flagged value
     for datasets engineered to produce a known DIR range.

Validates: Requirements 3.5
"""

import io
import math

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Pure-logic helpers
# ---------------------------------------------------------------------------

def _flagging_rule(dir_value: float) -> bool:
    """Mirror of the production flagging rule in BiasDetectionService."""
    return dir_value < 0.8 or dir_value > 1.25


# ---------------------------------------------------------------------------
# Property 6a — pure logic (no I/O, very fast)
# ---------------------------------------------------------------------------

@given(dir_value=st.floats(min_value=0.0, max_value=2.0))
@settings(max_examples=20)
def test_flagging_rule_below_lower_threshold(dir_value: float):
    """
    Property 6 — lower threshold:
    Any DIR strictly below 0.8 must produce flagged=True.
    """
    assume(not math.isnan(dir_value))
    assume(dir_value < 0.8)

    assert _flagging_rule(dir_value) is True, (
        f"Expected flagged=True for DIR={dir_value} (< 0.8), got False"
    )


@given(dir_value=st.floats(min_value=0.0, max_value=2.0))
@settings(max_examples=20)
def test_flagging_rule_above_upper_threshold(dir_value: float):
    """
    Property 6 — upper threshold:
    Any DIR strictly above 1.25 must produce flagged=True.
    """
    assume(not math.isnan(dir_value))
    assume(dir_value > 1.25)

    assert _flagging_rule(dir_value) is True, (
        f"Expected flagged=True for DIR={dir_value} (> 1.25), got False"
    )


@given(dir_value=st.floats(min_value=0.8, max_value=1.25))
@settings(max_examples=20)
def test_flagging_rule_within_fair_range(dir_value: float):
    """
    Property 6 — fair range:
    Any DIR in the closed interval [0.8, 1.25] must produce flagged=False.
    """
    assume(not math.isnan(dir_value))

    assert _flagging_rule(dir_value) is False, (
        f"Expected flagged=False for DIR={dir_value} (in [0.8, 1.25]), got True"
    )


# ---------------------------------------------------------------------------
# Deterministic boundary checks
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dir_value,expected_flagged", [
    (0.0,   True),   # well below lower bound
    (0.799, True),   # just below lower bound
    (0.8,   False),  # exactly at lower bound — fair
    (1.0,   False),  # midpoint — fair
    (1.25,  False),  # exactly at upper bound — fair
    (1.251, True),   # just above upper bound
    (2.0,   True),   # well above upper bound
])
def test_flagging_boundary_values(dir_value: float, expected_flagged: bool):
    """
    Deterministic boundary checks for the flagging rule at and around the
    thresholds 0.8 and 1.25.
    """
    result = _flagging_rule(dir_value)
    assert result == expected_flagged, (
        f"DIR={dir_value}: expected flagged={expected_flagged}, got {result}"
    )


# ---------------------------------------------------------------------------
# CSV builder for API-level tests
# ---------------------------------------------------------------------------

def _build_biased_csv(n_rows: int = 100) -> tuple[bytes, str, str]:
    """
    Build a CSV engineered to produce a DIR well below 0.8 (biased dataset).

    Strategy: privileged group (attr=1) receives the favorable label (1) at a
    much higher rate than the unprivileged group (attr=0).

    Returns (csv_bytes, protected_attr_name, label_column_name).
    """
    rows = []
    half = n_rows // 2

    # Privileged group: 90 % favorable outcome
    for i in range(half):
        rows.append({"protected": 1, "outcome": 1 if i < int(half * 0.9) else 0})

    # Unprivileged group: 10 % favorable outcome → DIR ≈ 0.11 (well below 0.8)
    for i in range(half):
        rows.append({"protected": 0, "outcome": 1 if i < int(half * 0.1) else 0})

    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode(), "protected", "outcome"


def _build_fair_csv(n_rows: int = 100) -> tuple[bytes, str, str]:
    """
    Build a CSV engineered to produce a DIR close to 1.0 (fair dataset).

    Strategy: both groups receive the favorable label at the same rate (50 %).

    Returns (csv_bytes, protected_attr_name, label_column_name).
    """
    rows = []
    half = n_rows // 2

    for i in range(half):
        rows.append({"protected": 1, "outcome": i % 2})

    for i in range(half):
        rows.append({"protected": 0, "outcome": i % 2})

    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode(), "protected", "outcome"


def _upload_and_analyze(csv_bytes: bytes, protected_attr: str, label_col: str) -> dict:
    """Upload a CSV and run /analyze; return the parsed JSON body."""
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
            "protected_attributes": [protected_attr],
            "label_column": label_col,
            "domain": "hiring",
        },
    )
    assert analyze_resp.status_code == 200, (
        f"Analyze failed: {analyze_resp.status_code} {analyze_resp.text}"
    )
    return analyze_resp.json()


# ---------------------------------------------------------------------------
# Property 6b — API level
# ---------------------------------------------------------------------------

def test_api_returns_flagged_true_for_biased_dataset():
    """
    Property 6 — API (biased):
    A dataset engineered to produce DIR well below 0.8 must return flagged=True
    from the /analyze endpoint.
    """
    csv_bytes, attr, label = _build_biased_csv(n_rows=100)
    body = _upload_and_analyze(csv_bytes, attr, label)

    metrics = body.get("metrics", [])
    assert len(metrics) == 1, f"Expected 1 metric entry, got {len(metrics)}"

    entry = metrics[0]
    dir_value = entry.get("disparate_impact_ratio")
    flagged = entry.get("flagged")

    assert dir_value is not None, "disparate_impact_ratio should not be None"
    assert dir_value < 0.8, (
        f"Expected DIR < 0.8 for biased dataset, got DIR={dir_value}"
    )
    assert flagged is True, (
        f"Expected flagged=True for DIR={dir_value}, got flagged={flagged}"
    )


def test_api_returns_flagged_false_for_fair_dataset():
    """
    Property 6 — API (fair):
    A dataset engineered to produce DIR ≈ 1.0 must return flagged=False
    from the /analyze endpoint.
    """
    csv_bytes, attr, label = _build_fair_csv(n_rows=100)
    body = _upload_and_analyze(csv_bytes, attr, label)

    metrics = body.get("metrics", [])
    assert len(metrics) == 1, f"Expected 1 metric entry, got {len(metrics)}"

    entry = metrics[0]
    dir_value = entry.get("disparate_impact_ratio")
    flagged = entry.get("flagged")

    assert dir_value is not None, "disparate_impact_ratio should not be None"
    assert 0.8 <= dir_value <= 1.25, (
        f"Expected DIR in [0.8, 1.25] for fair dataset, got DIR={dir_value}"
    )
    assert flagged is False, (
        f"Expected flagged=False for DIR={dir_value}, got flagged={flagged}"
    )


@given(dir_value=st.floats(min_value=0.0, max_value=2.0))
@settings(max_examples=20)
def test_flagging_rule_is_consistent_with_thresholds(dir_value: float):
    """
    Property 6 — consistency:
    The flagging rule must be the exclusive disjunction of the two threshold
    conditions: (DIR < 0.8) OR (DIR > 1.25). No other outcome is valid.
    """
    assume(not math.isnan(dir_value))

    result = _flagging_rule(dir_value)
    expected = (dir_value < 0.8) or (dir_value > 1.25)

    assert result == expected, (
        f"Flagging rule inconsistency for DIR={dir_value}: "
        f"rule returned {result}, expected {expected}"
    )
