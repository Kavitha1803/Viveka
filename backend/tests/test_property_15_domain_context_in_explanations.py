# Feature: viveka, Property 15: Domain context in explanations
"""
Property 15: Domain context in explanations.

For each domain in {hiring, lending, healthcare, public_services}, explanation
text must contain at least one domain-specific term:
  - hiring       → "candidate", "job", or "employment"
  - lending      → "loan", "credit", or "approval"
  - healthcare   → "patient", "treatment", or "care"
  - public_services → "benefit", "service", or "eligibility"

Validates: Requirements 10.2
"""

import io
import uuid

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app
from app.models.schemas import AttributeMetrics

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Domain-specific term requirements
# ---------------------------------------------------------------------------

_DOMAIN_TERMS: dict[str, list[str]] = {
    "hiring": ["candidate", "job", "employment"],
    "lending": ["loan", "credit", "approval"],
    "healthcare": ["patient", "treatment", "care"],
    "public_services": ["benefit", "service", "eligibility"],
}

_DOMAINS = list(_DOMAIN_TERMS.keys())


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
    """Draw a single non-warned AttributeMetrics entry with varying severity."""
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


# ---------------------------------------------------------------------------
# Property 15 — domain context in explanations
# ---------------------------------------------------------------------------

@given(
    domain=st.sampled_from(_DOMAINS),
    metrics=attribute_metrics_strategy(),
)
@settings(max_examples=20, deadline=None)
def test_explanation_contains_domain_specific_terms(
    domain: str,
    metrics: AttributeMetrics,
):
    """
    Property 15 — domain context in explanations:
    The `explanation` field of every ExplanationResult must contain at least
    one term that is specific to the requested domain.

    Since GEMINI_API_KEY is not set in the test environment, GeminiService
    uses fallback templates — those templates must embed domain-specific
    language so non-technical stakeholders can understand the context.

    **Validates: Requirements 10.2**
    """
    dataset_id = _upload_session()
    # Ensure unique attribute name per request
    metrics = metrics.model_copy(update={"attribute": f"attr_{uuid.uuid4().hex[:8]}"})

    payload = {
        "dataset_id": dataset_id,
        "metrics": [metrics.model_dump()],
        "domain": domain,
    }

    response = client.post("/explain", json=payload)
    assert response.status_code == 200, (
        f"POST /explain returned {response.status_code}: {response.text}"
    )

    body = response.json()
    explanations = body.get("explanations", [])
    assert len(explanations) == 1, (
        f"Expected 1 explanation for domain={domain}, got {len(explanations)}"
    )

    result = explanations[0]
    explanation_text = result.get("explanation", "").lower()

    expected_terms = _DOMAIN_TERMS[domain]
    assert any(term in explanation_text for term in expected_terms), (
        f"Explanation for domain='{domain}' does not contain any of the expected "
        f"domain-specific terms {expected_terms}.\n"
        f"Explanation text: {result.get('explanation', '')!r}"
    )


# ---------------------------------------------------------------------------
# Deterministic sanity checks — one per domain
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("domain,expected_terms", list(_DOMAIN_TERMS.items()))
def test_domain_terms_present_for_each_domain(domain: str, expected_terms: list[str]):
    """
    Sanity check: each domain produces an explanation containing at least one
    of its required domain-specific terms.
    """
    dataset_id = _upload_session()
    payload = {
        "dataset_id": dataset_id,
        "metrics": [
            {
                "attribute": "protected_attr",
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
    assert response.status_code == 200, (
        f"POST /explain returned {response.status_code} for domain={domain}"
    )

    body = response.json()
    explanations = body.get("explanations", [])
    assert len(explanations) == 1, (
        f"Expected 1 explanation for domain={domain}, got {len(explanations)}"
    )

    explanation_text = explanations[0].get("explanation", "").lower()
    assert any(term in explanation_text for term in expected_terms), (
        f"Explanation for domain='{domain}' missing domain-specific terms {expected_terms}.\n"
        f"Explanation text: {explanations[0].get('explanation', '')!r}"
    )
