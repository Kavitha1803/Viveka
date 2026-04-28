"""
Integration test: full upload → analyze → explain → correct → export workflow.

Validates: Requirements 1.6, 3.4, 5.1, 6.3, 8.1
"""

from __future__ import annotations

import io

import pandas as pd
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_workflow_csv() -> bytes:
    """
    Build a CSV suitable for the full workflow:
      - 2 groups of 30 rows each (protected = 0 or 1), 60 rows total
      - binary label column
      - one numeric feature column

    Note: the correction step (reweighing) requires >= 30 samples per group,
    so we use 30 per group. The upload and analysis steps work with any size
    >= 10 rows; this CSV satisfies all steps in the workflow.
    """
    rows = []
    for group in (0, 1):
        for i in range(30):
            rows.append({"protected": group, "feature": float(group * 10 + i), "label": i % 2})
    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


# ---------------------------------------------------------------------------
# Full workflow test
# ---------------------------------------------------------------------------

def test_full_workflow_upload_to_csv_export():
    """
    Walk through the complete Viveka workflow with a real 10-row CSV:
      1. POST /upload          → 200, UploadResponse shape
      2. POST /analyze         → 200, AnalyzeResponse shape
      3. POST /explain         → 200, ExplainResponse shape
      4. POST /correct         → 200, CorrectResponse shape
      5. GET  /report/csv/{id} → 200, text/csv content

    Validates: Requirements 1.6, 3.4, 5.1, 6.3, 8.1
    """
    csv_bytes = _build_workflow_csv()

    # ------------------------------------------------------------------
    # Step 1: Upload
    # ------------------------------------------------------------------
    upload_resp = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert upload_resp.status_code == 200, (
        f"Upload failed: {upload_resp.status_code} {upload_resp.text}"
    )
    upload_body = upload_resp.json()
    assert "dataset_id" in upload_body
    assert "columns" in upload_body
    assert "row_count" in upload_body
    assert "col_count" in upload_body
    assert upload_body["row_count"] == 60
    assert upload_body["col_count"] == 3

    dataset_id = upload_body["dataset_id"]
    assert dataset_id  # non-empty string

    # ------------------------------------------------------------------
    # Step 2: Analyze
    # ------------------------------------------------------------------
    analyze_resp = client.post(
        "/analyze",
        json={
            "dataset_id": dataset_id,
            "protected_attributes": ["protected"],
            "label_column": "label",
            "domain": "hiring",
        },
    )
    assert analyze_resp.status_code == 200, (
        f"Analyze failed: {analyze_resp.status_code} {analyze_resp.text}"
    )
    analyze_body = analyze_resp.json()
    assert "dataset_id" in analyze_body
    assert "metrics" in analyze_body
    assert "overall_severity_score" in analyze_body
    assert isinstance(analyze_body["metrics"], list)
    assert len(analyze_body["metrics"]) >= 1

    # Each metric entry must have the expected fields
    metric = analyze_body["metrics"][0]
    assert "attribute" in metric
    assert "flagged" in metric

    # ------------------------------------------------------------------
    # Step 3: Explain
    # ------------------------------------------------------------------
    explain_resp = client.post(
        "/explain",
        json={
            "dataset_id": dataset_id,
            "metrics": analyze_body["metrics"],
            "domain": "hiring",
        },
    )
    assert explain_resp.status_code == 200, (
        f"Explain failed: {explain_resp.status_code} {explain_resp.text}"
    )
    explain_body = explain_resp.json()
    assert "explanations" in explain_body
    assert isinstance(explain_body["explanations"], list)

    # Each explanation must have the required fields
    for exp in explain_body["explanations"]:
        assert "attribute" in exp
        assert "explanation" in exp
        assert "disadvantaged_group" in exp
        assert "real_world_impact" in exp
        assert "is_fallback" in exp

    # ------------------------------------------------------------------
    # Step 4: Correct
    # ------------------------------------------------------------------
    correct_resp = client.post(
        "/correct",
        json={
            "dataset_id": dataset_id,
            "algorithm": "reweighing",
            "protected_attributes": ["protected"],
            "label_column": "label",
        },
    )
    assert correct_resp.status_code == 200, (
        f"Correct failed: {correct_resp.status_code} {correct_resp.text}"
    )
    correct_body = correct_resp.json()
    assert "corrected_dataset_id" in correct_body
    assert "algorithm_applied" in correct_body
    assert "original_metrics" in correct_body
    assert "corrected_metrics" in correct_body
    assert "metric_deltas" in correct_body
    assert correct_body["algorithm_applied"] == "reweighing"

    corrected_dataset_id = correct_body["corrected_dataset_id"]
    assert corrected_dataset_id

    # ------------------------------------------------------------------
    # Step 5: Export CSV
    # ------------------------------------------------------------------
    csv_resp = client.get(
        f"/report/csv/{dataset_id}",
        params={"algorithm": "reweighing"},
    )
    assert csv_resp.status_code == 200, (
        f"CSV export failed: {csv_resp.status_code} {csv_resp.text}"
    )
    content_type = csv_resp.headers.get("content-type", "")
    assert "text/csv" in content_type, (
        f"Expected text/csv content-type, got: {content_type}"
    )
    # Verify the response body is parseable as CSV
    downloaded_df = pd.read_csv(io.StringIO(csv_resp.content.decode()))
    assert len(downloaded_df) == 60, (
        f"Expected 60 rows in exported CSV, got {len(downloaded_df)}"
    )
