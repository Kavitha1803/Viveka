"""
Explain route — exposes POST /explain to the outside world.

Why this file exists
--------------------
Like all route modules in Viveka, this file's only job is the HTTP layer:
- Declare the route path and HTTP method.
- Delegate all business logic to GeminiService.
- Return the response.

Keeping routes thin and services fat means the service can be tested
independently of HTTP, and the route is easy to read at a glance.

Where this fits in the Viveka workflow
--------------------------------------
  POST /upload  →  POST /analyze  →  POST /explain  →  POST /correct  →  GET /report/*

The frontend calls this endpoint after the user has reviewed the bias metrics
on the Dashboard. The response drives the Explanation page: one
BiasExplanationCard per non-warned protected attribute, showing the
plain-language explanation, the disadvantaged group, and the real-world impact.

The Gemini API key is never accepted from the request body — it is read
exclusively from the server's environment inside GeminiService.
"""

from fastapi import APIRouter

from app.models.schemas import ExplainRequest, ExplainResponse
from app.services.gemini_service import GeminiService
from app.services.session_utils import validate_session_path

router = APIRouter(tags=["explain"])


@router.post("/explain", response_model=ExplainResponse)
def explain_bias(request: ExplainRequest) -> ExplainResponse:
    """
    Generate plain-language explanations for bias findings.

    Accepts an ExplainRequest JSON body containing the dataset_id, the list
    of AttributeMetrics from the analysis step, and the domain context.
    Returns an ExplainResponse with one ExplanationResult per non-warned
    protected attribute.

    Attributes whose warning field is non-null (i.e., those with insufficient
    sample sizes) are silently skipped — they have no metric values to explain.

    Results are cached server-side so repeated calls for the same session are
    served from disk without hitting the Gemini API again.

    On Gemini API timeout (> 15 s) or any API error, the service falls back to
    pre-written domain- and severity-specific templates and sets is_fallback=True
    on the affected ExplanationResult. The route always returns 200 — fallback
    explanations are a graceful degradation, not an error condition.

    Parameters
    ----------
    request : ExplainRequest
        JSON body with dataset_id, metrics (list of AttributeMetrics), and domain.

    Returns
    -------
    ExplainResponse
        One ExplanationResult per non-warned protected attribute.
    """
    validate_session_path(request.dataset_id)
    service = GeminiService()
    return service.explain(request)
