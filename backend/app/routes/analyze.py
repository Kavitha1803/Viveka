"""
Analyze route — exposes POST /analyze to the outside world.

Why this file exists
--------------------
Like all route modules in Viveka, this file's only job is the HTTP layer:
- Declare the route path and HTTP method.
- Validate the incoming request (here: check that protected_attributes is
  non-empty, since Pydantic's `list[str]` allows empty lists by default).
- Delegate all business logic to BiasDetectionService.
- Return the response.

Keeping routes thin and services fat means:
1. The service can be tested independently of HTTP.
2. The route is easy to read — it tells you *what* happens, not *how*.

Where this fits in the Viveka workflow
--------------------------------------
  POST /upload  →  POST /analyze  →  POST /explain  →  POST /correct  →  GET /report/*

The frontend calls this endpoint after the user has uploaded a CSV and
selected their protected attributes and label column. The response drives
the Dashboard: the gauge chart, the bar chart, and the alert banners.
"""

from fastapi import APIRouter, HTTPException

from app.models.schemas import AnalyzeRequest, AnalyzeResponse
from app.services.bias_detection import BiasDetectionService

router = APIRouter(tags=["analyze"])


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze_dataset(request: AnalyzeRequest) -> AnalyzeResponse:
    """
    Compute bias metrics for the uploaded dataset.

    Accepts an AnalyzeRequest JSON body specifying which dataset to analyze,
    which columns are protected attributes, which column is the label, and
    the domain context. Returns an AnalyzeResponse with per-attribute metrics
    and an overall severity score.

    The route performs one validation that Pydantic cannot express in the
    schema alone: protected_attributes must contain at least one entry. All
    other validation (column existence, binary label, sample sizes) is
    handled by BiasDetectionService, which raises HTTPExceptions that FastAPI
    propagates directly to the client.

    Parameters
    ----------
    request : AnalyzeRequest
        JSON body with dataset_id, protected_attributes, label_column, domain.

    Returns
    -------
    AnalyzeResponse
        Per-attribute AttributeMetrics and overall_severity_score.

    Raises
    ------
    HTTPException(400)  If protected_attributes is empty.
    HTTPException(404)  If the dataset_id is not found in temp storage.
    HTTPException(400)  If a specified column does not exist in the dataset.
    HTTPException(500)  If AIF360 fails unexpectedly.
    """
    # Validate that at least one protected attribute was designated.
    # Requirement 2.3: the user must select at least one protected attribute
    # before analysis can proceed.
    if not request.protected_attributes:
        raise HTTPException(
            status_code=400,
            detail="At least one protected attribute must be designated.",
        )

    service = BiasDetectionService()
    return service.analyze(request)
