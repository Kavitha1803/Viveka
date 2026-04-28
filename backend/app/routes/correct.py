"""
Correct route — exposes POST /correct to the outside world.

Why this file exists
--------------------
Like all route modules in Viveka, this file's only job is the HTTP layer:
- Declare the route path and HTTP method.
- Accept the CorrectRequest JSON body.
- Delegate all business logic to BiasCorrectionService.
- Return CorrectResponse on success or ErrorResponse on failure.

Keeping routes thin and services fat means:
1. The service can be tested independently of HTTP.
2. The route is easy to read — it tells you *what* happens, not *how*.

Where this fits in the Viveka workflow
--------------------------------------
  POST /upload  →  POST /analyze  →  POST /explain  →  POST /correct  →  GET /report/*

The frontend calls this endpoint after the user has reviewed the bias
analysis and selected a correction algorithm. The response drives the
Comparison page: side-by-side original vs. corrected metrics with deltas.
"""

from fastapi import APIRouter, HTTPException

from app.models.schemas import CorrectRequest, CorrectResponse, ErrorResponse
from app.services.bias_correction import BiasCorrectionService

router = APIRouter(tags=["correct"])


@router.post(
    "/correct",
    response_model=CorrectResponse,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def correct_dataset(request: CorrectRequest) -> CorrectResponse:
    """
    Apply a bias correction algorithm to the uploaded dataset.

    Accepts a CorrectRequest JSON body specifying which dataset to correct,
    which algorithm to apply (reweighing or disparate_impact_remover), which
    columns are protected attributes, and which column is the label.

    Delegates all business logic to BiasCorrectionService, which:
    - Loads the original CSV from temp storage.
    - Validates algorithm applicability (data types, group sizes).
    - Applies the selected AIF360 correction algorithm.
    - Saves the corrected CSV to temp storage.
    - Recomputes bias metrics on the corrected dataset.
    - Returns original metrics, corrected metrics, and per-metric deltas.

    Parameters
    ----------
    request : CorrectRequest
        JSON body with dataset_id, algorithm, protected_attributes, label_column.

    Returns
    -------
    CorrectResponse
        corrected_dataset_id, algorithm_applied, original_metrics,
        corrected_metrics, and metric_deltas.

    Raises
    ------
    HTTPException(404)  If the dataset_id is not found in temp storage.
    HTTPException(400)  If a specified column does not exist in the dataset.
    HTTPException(422)  If the algorithm is incompatible with this dataset.
    HTTPException(500)  If AIF360 fails unexpectedly.
    """
    try:
        service = BiasCorrectionService()
        return service.correct(request)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc
