"""
Pydantic schemas for the Viveka API.

What is Pydantic and why do we use it?
---------------------------------------
Pydantic is a data validation library that uses Python type hints to define
the shape of data. In FastAPI, every request body and response body is
described by a Pydantic model. When a request arrives, FastAPI automatically
parses the JSON, validates it against the schema, and hands your route handler
a fully-typed Python object. If the data doesn't match, FastAPI returns a
clear 422 error before your code even runs.

How these schemas fit into Viveka's architecture
-------------------------------------------------
Viveka follows a linear workflow:
  Upload → Analyze → Explain → Correct → Export

Each step has a Request schema (what the frontend sends) and a Response schema
(what the backend returns). Keeping them in one file makes it easy to see the
full data contract at a glance and import from a single location.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Upload schemas
# ---------------------------------------------------------------------------

class ColumnInfo(BaseModel):
    """
    Describes a single column in the uploaded CSV.

    Why it exists: After a CSV is uploaded, the frontend needs to show the
    user a list of columns so they can pick which ones are "protected
    attributes" (e.g. gender, race) and which one is the prediction label
    (e.g. hired / not hired). This model carries the column name and its
    inferred pandas dtype so the UI can display helpful type information.

    Fields:
        name  – The column header exactly as it appears in the CSV.
        dtype – The pandas dtype string inferred during upload, e.g.
                "int64", "float64", "object" (strings/mixed), or "bool".
    """

    name: str
    dtype: str  # pandas dtype string: "int64", "float64", "object", "bool"


class UploadResponse(BaseModel):
    """
    Returned by POST /upload after a CSV is successfully stored.

    Why it exists: The frontend needs three things immediately after upload:
    (1) a stable identifier to reference this dataset in all future requests,
    (2) the list of columns so the user can configure the analysis, and
    (3) basic size information for display purposes.

    Fields:
        dataset_id – UUID string that identifies this session's dataset.
                     All subsequent API calls reference this ID.
        columns    – One ColumnInfo entry per column in the CSV.
        row_count  – Total number of data rows (excluding the header).
        col_count  – Total number of columns.
    """

    dataset_id: str
    columns: list[ColumnInfo]
    row_count: int
    col_count: int


# ---------------------------------------------------------------------------
# Analysis schemas
# ---------------------------------------------------------------------------

class AnalyzeRequest(BaseModel):
    """
    Sent by the frontend to POST /analyze to trigger bias metric computation.

    Why it exists: The bias detection service needs to know *which* columns
    to treat as protected attributes, *which* column is the prediction label,
    and *what domain* the dataset belongs to. The domain context influences
    how results are interpreted and explained later.

    Fields:
        dataset_id           – References the previously uploaded CSV.
        protected_attributes – One or more column names to analyse for bias
                               (e.g. ["gender", "race"]). Must have at least
                               one entry.
        label_column         – The binary outcome column (e.g. "hired").
        domain               – Business context; one of "hiring", "lending",
                               "healthcare", or "public_services". Used to
                               tailor explanations and thresholds.
    """

    dataset_id: str
    protected_attributes: list[str]  # min length 1
    label_column: str
    domain: Literal["hiring", "lending", "healthcare", "public_services"]


class AttributeMetrics(BaseModel):
    """
    Bias metrics computed for a single protected attribute.

    Why it exists: AIF360 produces several fairness metrics per attribute.
    This model bundles them together so the frontend can render a bar chart
    and flag problematic attributes. When a group is too small to measure
    reliably, all metric fields are None and a human-readable warning is
    provided instead.

    Fields:
        attribute                      – The column name being measured.
        disparate_impact_ratio         – DIR = P(positive | unprivileged) /
                                         P(positive | privileged). A value of
                                         1.0 is perfectly fair; < 0.8 or
                                         > 1.25 triggers a flag. None when
                                         sample size is insufficient.
        statistical_parity_difference  – SPD = P(positive | unprivileged) -
                                         P(positive | privileged). 0.0 is
                                         fair. None when insufficient data.
        equal_opportunity_difference   – EOD = TPR(unprivileged) -
                                         TPR(privileged). 0.0 is fair. None
                                         when insufficient data.
        flagged                        – True when DIR < 0.8 or DIR > 1.25,
                                         indicating potential bias.
        warning                        – Human-readable message when metrics
                                         could not be computed (e.g. a group
                                         has fewer than 30 samples). None
                                         when metrics are available.
    """

    attribute: str
    disparate_impact_ratio: float | None
    statistical_parity_difference: float | None
    equal_opportunity_difference: float | None
    flagged: bool
    warning: str | None


class AnalyzeResponse(BaseModel):
    """
    Returned by POST /analyze with bias metrics for all protected attributes.

    Why it exists: The frontend's dashboard page needs a single response that
    contains per-attribute metrics (for the bar chart and alert banners) and
    an overall score (for the gauge chart).

    Fields:
        dataset_id            – Echoes back the dataset being analysed.
        metrics               – One AttributeMetrics entry per protected
                                attribute supplied in the request.
        overall_severity_score – Normalised fairness score in [0.0, 1.0].
                                 1.0 means all attributes are perfectly fair;
                                 values near 0 indicate severe bias. Computed
                                 as the minimum DIR across non-warned
                                 attributes, clamped to [0, 1].
    """

    dataset_id: str
    metrics: list[AttributeMetrics]
    overall_severity_score: float  # 0.0 (most biased) to 1.0 (fair)


# ---------------------------------------------------------------------------
# Explanation schemas
# ---------------------------------------------------------------------------

class ExplainRequest(BaseModel):
    """
    Sent by the frontend to POST /explain to request plain-language
    explanations from the Gemini API.

    Why it exists: The explanation service needs the computed metrics (so it
    can describe *how bad* the bias is) and the domain (so it can frame the
    explanation in terms the audience understands — e.g. "loan applicants"
    rather than "data points").

    Fields:
        dataset_id – References the session.
        metrics    – The AttributeMetrics list from the analysis step.
                     Passing them in the request avoids a round-trip to
                     re-read the cached metrics file.
        domain     – Business context for the explanation.
    """

    dataset_id: str
    metrics: list[AttributeMetrics]
    domain: Literal["hiring", "lending", "healthcare", "public_services"]


class ExplanationResult(BaseModel):
    """
    A plain-language explanation for a single protected attribute.

    Why it exists: Raw metric numbers (DIR = 0.72) are meaningless to
    non-technical stakeholders. This model wraps the Gemini-generated
    explanation alongside structured fields that the UI can render in a
    readable card format.

    Fields:
        attribute          – The column name this explanation covers.
        explanation        – Plain-language description of the bias found.
        disadvantaged_group – The group that receives worse outcomes
                              (e.g. "women", "applicants over 40").
        real_world_impact  – Concrete consequences in the given domain
                             (e.g. "qualified female candidates may be
                             systematically passed over").
        is_fallback        – True when the Gemini API was unavailable and
                             a pre-written template was used instead.
    """

    attribute: str
    explanation: str
    disadvantaged_group: str
    real_world_impact: str
    is_fallback: bool


class ExplainResponse(BaseModel):
    """
    Returned by POST /explain with one explanation per analysed attribute.

    Why it exists: Wraps the list of ExplanationResult objects in a
    consistent envelope so the frontend can iterate over them and render
    one BiasExplanationCard per attribute.

    Fields:
        explanations – One ExplanationResult per non-warned protected
                       attribute from the analysis step.
    """

    explanations: list[ExplanationResult]


# ---------------------------------------------------------------------------
# Correction schemas
# ---------------------------------------------------------------------------

class CorrectRequest(BaseModel):
    """
    Sent by the frontend to POST /correct to apply a bias correction algorithm.

    Why it exists: The correction service needs to know which algorithm to
    apply, which attributes to target, and which column is the label so it
    can reconstruct the AIF360 dataset correctly.

    Fields:
        dataset_id           – References the session's original CSV.
        algorithm            – "reweighing" assigns sample weights to balance
                               group representation. "disparate_impact_remover"
                               modifies feature distributions directly.
        protected_attributes – Columns to correct bias for.
        label_column         – The binary outcome column.
    """

    dataset_id: str
    algorithm: Literal["reweighing", "disparate_impact_remover"]
    protected_attributes: list[str]
    label_column: str


class MetricDelta(BaseModel):
    """
    The change in bias metrics for one attribute after correction.

    Why it exists: The comparison page needs to show users *how much* each
    metric improved (or worsened) after applying the correction algorithm.
    Deltas are expressed as absolute differences so they are easy to read.

    Fields:
        attribute                          – The column name.
        disparate_impact_ratio_delta       – Corrected DIR minus original DIR.
                                             Positive means improvement toward
                                             fairness. None if either value
                                             was unavailable.
        statistical_parity_difference_delta – Corrected SPD minus original SPD.
        equal_opportunity_difference_delta  – Corrected EOD minus original EOD.
    """

    attribute: str
    disparate_impact_ratio_delta: float | None
    statistical_parity_difference_delta: float | None
    equal_opportunity_difference_delta: float | None


class CorrectResponse(BaseModel):
    """
    Returned by POST /correct with the corrected dataset ID and metric comparison.

    Why it exists: After correction the frontend needs to navigate to the
    comparison page and display a side-by-side view of original vs. corrected
    metrics. This response bundles everything needed for that view.

    Fields:
        corrected_dataset_id – UUID for the corrected CSV stored in temp
                               storage. Used by the export endpoints.
        algorithm_applied    – Name of the algorithm that was run, echoed
                               back for display in the PDF report.
        original_metrics     – AttributeMetrics from before correction.
        corrected_metrics    – AttributeMetrics recomputed on the corrected
                               dataset.
        metric_deltas        – Per-attribute delta values for the comparison
                               cards.
    """

    corrected_dataset_id: str
    algorithm_applied: str
    original_metrics: list[AttributeMetrics]
    corrected_metrics: list[AttributeMetrics]
    metric_deltas: list[MetricDelta]


# ---------------------------------------------------------------------------
# Error schema
# ---------------------------------------------------------------------------

class ErrorResponse(BaseModel):
    """
    Standard error envelope returned by all routes on failure.

    Why it exists: Having a single, predictable error shape means the
    frontend only needs one error-handling path. The optional fields allow
    routes to provide extra context without breaking the contract.

    Fields:
        error              – Short, human-readable error message.
        detail             – Optional longer description or technical detail.
                             None when not applicable.
        suggested_algorithm – Populated only when a correction algorithm is
                              incompatible with the dataset; suggests an
                              alternative the user can try instead.
    """

    error: str
    detail: str | None = None
    suggested_algorithm: str | None = None  # for correction incompatibility errors
