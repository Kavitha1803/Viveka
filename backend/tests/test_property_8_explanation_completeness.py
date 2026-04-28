# Feature: viveka, Property 8: Explanation completeness
"""
Property 8: Explanation completeness.

For any ExplainRequest containing N AttributeMetrics entries where all
entries have non-null metric values (warning is None), the explanation
response must contain exactly N ExplanationResult entries.

Attributes with a non-null warning are skipped by GeminiService, so only
non-warned attributes contribute to the explanation count.

Validates: Requirements 5.1
"""

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app
from app.models.schemas import AttributeMetrics

client = TestClient(app, raise_server_exceptions=False)

# Valid domain values accepted by ExplainRequest
_DOMAINS = ["hiring", "lending", "healthcare", "public_services"]


def _upload_session() -> str:
    """Upload a minimal valid CSV and return the real dataset_id."""
    rows = [{"a": i % 2, "b": i % 2} for i in range(10)]
    buf = io.StringIO()
    pd.DataFrame(rows).to_csv(buf, index=False)
    resp = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(buf.getvalue().encode()), "text/csv")},
    )
    assert resp.status_code == 200, f"Upload failed: {resp.text}"
    return resp.json()["dataset_id"]


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

def _attribute_metrics_strategy(index: int) -> AttributeMetrics:
    """
    Build a single non-warned AttributeMetrics entry with a unique attribute name.
    All metric fields are non-null so GeminiService will generate an explanation.
    """
    return AttributeMetrics(
        attribute=f"attr_{index}",
        disparate_impact_ratio=0.75,
        statistical_parity_difference=-0.15,
        equal_opportunity_difference=-0.10,
        flagged=True,
        warning=None,
    )


@st.composite
def non_warned_metrics_list(draw) -> list[AttributeMetrics]:
    """
    Draw a list of 1–5 non-warned AttributeMetrics entries with distinct names.
    """
    n = draw(st.integers(min_value=1, max_value=5))
    return [_attribute_metrics_strategy(i) for i in range(n)]


# ---------------------------------------------------------------------------
# Property 8 — explanation count equals non-warned attribute count
# ---------------------------------------------------------------------------

@given(
    metrics=non_warned_metrics_list(),
    domain=st.sampled_from(_DOMAINS),
)
@settings(max_examples=20, deadline=None)
def test_explanation_count_equals_non_warned_attribute_count(
    metrics: list[AttributeMetrics],
    domain: str,
):
    """
    Property 8 — explanation completeness:
    The explanation response must contain exactly N ExplanationResult entries
    when N non-warned AttributeMetrics entries are submitted.

    Since GEMINI_API_KEY is not set in the test environment, GeminiService
    falls back to pre-written templates — the count property still holds.

    **Validates: Requirements 5.1**
    """
    # Use a unique dataset_id per call to avoid cache collisions between runs
    dataset_id = _upload_session()
    n = len(metrics)

    payload = {
        "dataset_id": dataset_id,
        "metrics": [m.model_dump() for m in metrics],
        "domain": domain,
    }

    response = client.post("/explain", json=payload)
    assert response.status_code == 200, (
        f"POST /explain returned {response.status_code}: {response.text}"
    )

    body = response.json()
    explanations = body.get("explanations", [])

    assert len(explanations) == n, (
        f"Expected {n} ExplanationResult entries for {n} non-warned attributes "
        f"(domain={domain}), got {len(explanations)}"
    )


# ---------------------------------------------------------------------------
# Property 8 — warned attributes are excluded from explanation count
# ---------------------------------------------------------------------------

@given(
    n_non_warned=st.integers(min_value=1, max_value=4),
    n_warned=st.integers(min_value=1, max_value=4),
    domain=st.sampled_from(_DOMAINS),
)
@settings(max_examples=20, deadline=None)
def test_warned_attributes_excluded_from_explanations(
    n_non_warned: int,
    n_warned: int,
    domain: str,
):
    """
    Property 8 — warned attributes skipped:
    When a mix of warned and non-warned AttributeMetrics entries are submitted,
    only the N non-warned entries produce ExplanationResult entries.
    The warned entries (warning is non-null) must be silently skipped.

    **Validates: Requirements 5.1**
    """
    dataset_id = _upload_session()

    # Build non-warned entries
    non_warned = [
        AttributeMetrics(
            attribute=f"attr_{i}",
            disparate_impact_ratio=0.75,
            statistical_parity_difference=-0.15,
            equal_opportunity_difference=-0.10,
            flagged=True,
            warning=None,
        )
        for i in range(n_non_warned)
    ]

    # Build warned entries (all metric fields null, warning non-null)
    warned = [
        AttributeMetrics(
            attribute=f"warned_attr_{i}",
            disparate_impact_ratio=None,
            statistical_parity_difference=None,
            equal_opportunity_difference=None,
            flagged=False,
            warning="Insufficient sample size: group has fewer than 30 samples.",
        )
        for i in range(n_warned)
    ]

    all_metrics = non_warned + warned

    payload = {
        "dataset_id": dataset_id,
        "metrics": [m.model_dump() for m in all_metrics],
        "domain": domain,
    }

    response = client.post("/explain", json=payload)
    assert response.status_code == 200, (
        f"POST /explain returned {response.status_code}: {response.text}"
    )

    body = response.json()
    explanations = body.get("explanations", [])

    assert len(explanations) == n_non_warned, (
        f"Expected {n_non_warned} ExplanationResult entries (skipping {n_warned} warned), "
        f"got {len(explanations)}"
    )


# ---------------------------------------------------------------------------
# Deterministic sanity checks
# ---------------------------------------------------------------------------

def test_single_non_warned_attribute_returns_one_explanation():
    """
    Sanity check: a single non-warned attribute must produce exactly one
    ExplanationResult entry.
    """
    dataset_id = _upload_session()
    payload = {
        "dataset_id": dataset_id,
        "metrics": [
            {
                "attribute": "gender",
                "disparate_impact_ratio": 0.72,
                "statistical_parity_difference": -0.18,
                "equal_opportunity_difference": -0.12,
                "flagged": True,
                "warning": None,
            }
        ],
        "domain": "hiring",
    }

    response = client.post("/explain", json=payload)
    assert response.status_code == 200
    body = response.json()
    explanations = body.get("explanations", [])
    assert len(explanations) == 1, f"Expected 1 explanation, got {len(explanations)}"


def test_all_warned_attributes_returns_empty_explanations():
    """
    Edge case: when all submitted attributes have warnings, the response
    must contain zero ExplanationResult entries.
    """
    dataset_id = _upload_session()
    payload = {
        "dataset_id": dataset_id,
        "metrics": [
            {
                "attribute": "race",
                "disparate_impact_ratio": None,
                "statistical_parity_difference": None,
                "equal_opportunity_difference": None,
                "flagged": False,
                "warning": "Insufficient sample size.",
            },
            {
                "attribute": "age",
                "disparate_impact_ratio": None,
                "statistical_parity_difference": None,
                "equal_opportunity_difference": None,
                "flagged": False,
                "warning": "Insufficient sample size.",
            },
        ],
        "domain": "lending",
    }

    response = client.post("/explain", json=payload)
    assert response.status_code == 200
    body = response.json()
    explanations = body.get("explanations", [])
    assert len(explanations) == 0, (
        f"Expected 0 explanations for all-warned attributes, got {len(explanations)}"
    )


def test_explanation_attributes_match_non_warned_input():
    """
    Sanity check: the attribute names in the explanation response must match
    the non-warned attribute names from the request.
    """
    dataset_id = _upload_session()
    payload = {
        "dataset_id": dataset_id,
        "metrics": [
            {
                "attribute": "gender",
                "disparate_impact_ratio": 0.72,
                "statistical_parity_difference": -0.18,
                "equal_opportunity_difference": -0.12,
                "flagged": True,
                "warning": None,
            },
            {
                "attribute": "age",
                "disparate_impact_ratio": None,
                "statistical_parity_difference": None,
                "equal_opportunity_difference": None,
                "flagged": False,
                "warning": "Insufficient sample size.",
            },
            {
                "attribute": "race",
                "disparate_impact_ratio": 0.65,
                "statistical_parity_difference": -0.20,
                "equal_opportunity_difference": -0.15,
                "flagged": True,
                "warning": None,
            },
        ],
        "domain": "hiring",
    }

    response = client.post("/explain", json=payload)
    assert response.status_code == 200
    body = response.json()
    explanations = body.get("explanations", [])

    assert len(explanations) == 2, f"Expected 2 explanations, got {len(explanations)}"

    returned_attrs = {e["attribute"] for e in explanations}
    assert returned_attrs == {"gender", "race"}, (
        f"Expected attributes {{'gender', 'race'}}, got {returned_attrs}"
    )
