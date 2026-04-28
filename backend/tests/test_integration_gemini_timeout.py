"""
Integration test: Gemini API timeout/error → fallback explanation.

Validates: Requirements 5.4
"""

from __future__ import annotations

import io
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_csv(n_rows_per_group: int = 15) -> bytes:
    """Build a minimal valid CSV with two balanced groups."""
    rows = []
    for group in (0, 1):
        for i in range(n_rows_per_group):
            rows.append({"protected": group, "feature": float(group * 10 + i), "label": i % 2})
    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


def _upload_and_analyze(csv_bytes: bytes) -> tuple[str, list]:
    """Upload a CSV, run analysis, and return (dataset_id, metrics)."""
    upload_resp = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert upload_resp.status_code == 200, f"Upload failed: {upload_resp.text}"
    dataset_id = upload_resp.json()["dataset_id"]

    analyze_resp = client.post(
        "/analyze",
        json={
            "dataset_id": dataset_id,
            "protected_attributes": ["protected"],
            "label_column": "label",
            "domain": "hiring",
        },
    )
    assert analyze_resp.status_code == 200, f"Analyze failed: {analyze_resp.text}"
    metrics = analyze_resp.json()["metrics"]
    return dataset_id, metrics


# ---------------------------------------------------------------------------
# Timeout / error tests
# ---------------------------------------------------------------------------

def test_gemini_timeout_returns_fallback_explanation():
    """
    When the Gemini API raises an exception (simulating a timeout or network
    error), POST /explain must still return 200 with is_fallback=True on every
    explanation.

    Validates: Requirements 5.4
    """
    csv_bytes = _build_csv()
    dataset_id, metrics = _upload_and_analyze(csv_bytes)

    with patch(
        "google.generativeai.GenerativeModel.generate_content",
        side_effect=Exception("Simulated Gemini timeout"),
    ):
        explain_resp = client.post(
            "/explain",
            json={
                "dataset_id": dataset_id,
                "metrics": metrics,
                "domain": "hiring",
            },
        )

    assert explain_resp.status_code == 200, (
        f"Expected 200 even on Gemini failure, got {explain_resp.status_code}: {explain_resp.text}"
    )
    body = explain_resp.json()
    assert "explanations" in body
    assert isinstance(body["explanations"], list)

    # Every explanation for non-warned attributes must be a fallback
    non_warned_metrics = [m for m in metrics if m.get("warning") is None]
    if non_warned_metrics:
        assert len(body["explanations"]) > 0, "Expected at least one explanation"
        for exp in body["explanations"]:
            assert exp["is_fallback"] is True, (
                f"Expected is_fallback=True for attribute '{exp['attribute']}' "
                f"when Gemini is unavailable"
            )


def test_gemini_connection_error_returns_fallback():
    """
    When the Gemini API raises a ConnectionError, the service must fall back
    gracefully and return is_fallback=True.

    Validates: Requirements 5.4
    """
    csv_bytes = _build_csv()
    dataset_id, metrics = _upload_and_analyze(csv_bytes)

    with patch(
        "google.generativeai.GenerativeModel.generate_content",
        side_effect=ConnectionError("Simulated connection error"),
    ):
        explain_resp = client.post(
            "/explain",
            json={
                "dataset_id": dataset_id,
                "metrics": metrics,
                "domain": "hiring",
            },
        )

    assert explain_resp.status_code == 200
    body = explain_resp.json()
    for exp in body["explanations"]:
        assert exp["is_fallback"] is True


def test_fallback_explanation_has_required_fields():
    """
    Fallback explanations must contain all required ExplanationResult fields
    with non-empty string values.

    Validates: Requirements 5.4
    """
    csv_bytes = _build_csv()
    dataset_id, metrics = _upload_and_analyze(csv_bytes)

    with patch(
        "google.generativeai.GenerativeModel.generate_content",
        side_effect=RuntimeError("API unavailable"),
    ):
        explain_resp = client.post(
            "/explain",
            json={
                "dataset_id": dataset_id,
                "metrics": metrics,
                "domain": "lending",
            },
        )

    assert explain_resp.status_code == 200
    body = explain_resp.json()
    for exp in body["explanations"]:
        assert exp.get("attribute"), "attribute must be non-empty"
        assert exp.get("explanation"), "explanation must be non-empty"
        assert exp.get("disadvantaged_group"), "disadvantaged_group must be non-empty"
        assert exp.get("real_world_impact"), "real_world_impact must be non-empty"
        assert exp["is_fallback"] is True
