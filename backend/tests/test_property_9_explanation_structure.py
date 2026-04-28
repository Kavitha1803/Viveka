# Feature: viveka, Property 9: Explanation structure
"""
Property 9: Explanation structure.

For any ExplainRequest, every ExplanationResult in the response must have
non-empty strings for `explanation`, `disadvantaged_group`, and
`real_world_impact`. This guarantee must hold for both Gemini-generated
results and fallback template results (is_fallback=True).

Validates: Requirements 5.2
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

@st.composite
def attribute_metrics_strategy(draw) -> AttributeMetrics:
    """
    Draw a single non-warned AttributeMetrics entry.
    Metric values are drawn from realistic ranges so severity varies,
    exercising different fallback template branches.
    """
    index = draw(st.integers(min_value=0, max_value=999))
    dir_value = draw(st.floats(min_value=0.3, max_value=1.5, allow_nan=False))
    spd_value = draw(st.floats(min_value=-0.5, max_value=0.5, allow_nan=False))
    eod_value = draw(st.floats(min_value=-0.5, max_value=0.5, allow_nan=False))
    flagged = dir_value < 0.8 or dir_value > 1.25

    return AttributeMetrics(
        attribute=f"attr_{index}",
        disparate_impact_ratio=dir_value,
        statistical_parity_difference=spd_value,
        equal_opportunity_difference=eod_value,
        flagged=flagged,
        warning=None,
    )


@st.composite
def metrics_list_strategy(draw) -> list[AttributeMetrics]:
    """
    Draw a list of 1–5 non-warned AttributeMetrics entries with distinct names.
    """
    n = draw(st.integers(min_value=1, max_value=5))
    base_metrics = draw(st.lists(attribute_metrics_strategy(), min_size=n, max_size=n))
    # Ensure unique attribute names
    seen: set[str] = set()
    unique: list[AttributeMetrics] = []
    for i, m in enumerate(base_metrics):
        name = f"attr_{i}"
        if name not in seen:
            seen.add(name)
            unique.append(m.model_copy(update={"attribute": name}))
    return unique


# ---------------------------------------------------------------------------
# Property 9 — explanation structure: all string fields are non-empty
# ---------------------------------------------------------------------------

@given(
    metrics=metrics_list_strategy(),
    domain=st.sampled_from(_DOMAINS),
)
@settings(max_examples=20, deadline=None)
def test_explanation_fields_are_non_empty_strings(
    metrics: list[AttributeMetrics],
    domain: str,
):
    """
    Property 9 — explanation structure:
    Every ExplanationResult must have non-empty `explanation`,
    `disadvantaged_group`, and `real_world_impact` strings.

    Since GEMINI_API_KEY is not set in the test environment, GeminiService
    falls back to pre-written templates — the structural guarantee still holds.

    **Validates: Requirements 5.2**
    """
    dataset_id = _upload_session()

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

    for result in explanations:
        attr = result.get("attribute", "<unknown>")

        explanation = result.get("explanation", "")
        assert isinstance(explanation, str) and len(explanation) > 0, (
            f"ExplanationResult for '{attr}' has empty or missing 'explanation' "
            f"(domain={domain})"
        )

        disadvantaged_group = result.get("disadvantaged_group", "")
        assert isinstance(disadvantaged_group, str) and len(disadvantaged_group) > 0, (
            f"ExplanationResult for '{attr}' has empty or missing 'disadvantaged_group' "
            f"(domain={domain})"
        )

        real_world_impact = result.get("real_world_impact", "")
        assert isinstance(real_world_impact, str) and len(real_world_impact) > 0, (
            f"ExplanationResult for '{attr}' has empty or missing 'real_world_impact' "
            f"(domain={domain})"
        )


# ---------------------------------------------------------------------------
# Property 9 — fallback path: is_fallback=True results also have non-empty fields
# ---------------------------------------------------------------------------

@given(
    domain=st.sampled_from(_DOMAINS),
    dir_value=st.floats(min_value=0.3, max_value=1.5, allow_nan=False),
)
@settings(max_examples=20, deadline=None)
def test_fallback_explanation_fields_are_non_empty(
    domain: str,
    dir_value: float,
):
    """
    Property 9 — fallback structure:
    When the fallback path is triggered (no GEMINI_API_KEY), the resulting
    ExplanationResult must still have non-empty `explanation`,
    `disadvantaged_group`, and `real_world_impact`, and is_fallback must be True.

    **Validates: Requirements 5.2**
    """
    dataset_id = _upload_session()
    flagged = dir_value < 0.8 or dir_value > 1.25

    payload = {
        "dataset_id": dataset_id,
        "metrics": [
            {
                "attribute": "test_attribute",
                "disparate_impact_ratio": dir_value,
                "statistical_parity_difference": -0.10,
                "equal_opportunity_difference": -0.05,
                "flagged": flagged,
                "warning": None,
            }
        ],
        "domain": domain,
    }

    response = client.post("/explain", json=payload)
    assert response.status_code == 200, (
        f"POST /explain returned {response.status_code}: {response.text}"
    )

    body = response.json()
    explanations = body.get("explanations", [])
    assert len(explanations) == 1, (
        f"Expected 1 explanation, got {len(explanations)}"
    )

    result = explanations[0]

    # In test environment (no API key), all results must be fallbacks
    assert result.get("is_fallback") is True, (
        "Expected is_fallback=True when GEMINI_API_KEY is not set"
    )

    for field in ("explanation", "disadvantaged_group", "real_world_impact"):
        value = result.get(field, "")
        assert isinstance(value, str) and len(value) > 0, (
            f"Fallback ExplanationResult field '{field}' is empty or missing "
            f"(domain={domain}, dir={dir_value:.3f})"
        )


# ---------------------------------------------------------------------------
# Deterministic sanity checks
# ---------------------------------------------------------------------------

def test_single_attribute_explanation_has_all_required_fields():
    """
    Sanity check: a single attribute explanation must contain all required
    non-empty string fields.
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
    assert len(explanations) == 1

    result = explanations[0]
    assert isinstance(result.get("explanation"), str) and len(result["explanation"]) > 0
    assert isinstance(result.get("disadvantaged_group"), str) and len(result["disadvantaged_group"]) > 0
    assert isinstance(result.get("real_world_impact"), str) and len(result["real_world_impact"]) > 0


def test_all_domains_produce_non_empty_explanation_fields():
    """
    Sanity check: all four valid domains must produce non-empty explanation fields.
    """
    for domain in _DOMAINS:
        dataset_id = _upload_session()
        payload = {
            "dataset_id": dataset_id,
            "metrics": [
                {
                    "attribute": "race",
                    "disparate_impact_ratio": 0.65,
                    "statistical_parity_difference": -0.20,
                    "equal_opportunity_difference": -0.15,
                    "flagged": True,
                    "warning": None,
                }
            ],
            "domain": domain,
        }

        response = client.post("/explain", json=payload)
        assert response.status_code == 200, f"Failed for domain={domain}"
        body = response.json()
        explanations = body.get("explanations", [])
        assert len(explanations) == 1, f"Expected 1 explanation for domain={domain}"

        result = explanations[0]
        for field in ("explanation", "disadvantaged_group", "real_world_impact"):
            value = result.get(field, "")
            assert isinstance(value, str) and len(value) > 0, (
                f"Field '{field}' is empty for domain={domain}"
            )
