"""
GeminiService — translates raw bias metrics into plain-language explanations.

What Gemini is doing in Viveka
-------------------------------
AIF360 produces numbers: Disparate Impact Ratio = 0.72, Statistical Parity
Difference = -0.18. Those numbers are meaningful to data scientists but
opaque to HR managers, compliance officers, and NGO decision-makers. Gemini
bridges that gap: given the metric values and the domain context, it returns
a short, jargon-free explanation of *what the bias means*, *who is harmed*,
and *what the real-world consequence is*.

Why the API key must be server-side only
-----------------------------------------
The Gemini API key is a secret credential that grants billing access to a
Google Cloud project. If it were ever sent to the browser — even in a
response body — it could be extracted from network traffic or browser
developer tools and used to run up charges on the project owner's account.
Viveka therefore reads the key exclusively from the server's environment
(via app.core.config.GEMINI_API_KEY) and never accepts it from any request
body, query parameter, or header. The frontend never sees it.

Fallback strategy and why it matters
--------------------------------------
The Gemini API is an external dependency: it can be slow, rate-limited, or
temporarily unavailable. If every explanation request failed hard when the
API was down, the entire Viveka workflow would be blocked at step 5. Instead,
GeminiService maintains a library of pre-written fallback templates keyed by
(domain, severity). When the API call times out (> 15 s) or returns an error,
the service logs the failure server-side and silently substitutes the
appropriate template, setting is_fallback=True on the result. The user still
gets a useful explanation; the operator can investigate the API issue
separately. This makes Viveka resilient to transient external failures.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import google.generativeai as genai

from app.core.config import GEMINI_API_KEY, TEMP_DIR
from app.models.schemas import (
    AttributeMetrics,
    ExplainRequest,
    ExplainResponse,
    ExplanationResult,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Fallback templates — 4 domains × 3 severities = 12 entries
# ---------------------------------------------------------------------------
# Each template is a dict with the same three keys that Gemini returns.
# The placeholder {attribute} is replaced at runtime with the actual column name.

_FALLBACK_TEMPLATES: dict[tuple[str, str], dict[str, str]] = {
    # ---- hiring ----
    ("hiring", "severe"): {
        "explanation": (
            "The data shows a severe disparity in job outcomes for the '{attribute}' group. "
            "One group of candidates is significantly less likely to receive a positive employment "
            "decision than another, suggesting the dataset may reflect or reinforce systemic discrimination."
        ),
        "disadvantaged_group": "the less represented group in '{attribute}'",
        "real_world_impact": (
            "In a hiring context, this level of bias could result in qualified candidates "
            "from certain groups being systematically excluded from job opportunities."
        ),
    },
    ("hiring", "moderate"): {
        "explanation": (
            "The data reveals a moderate disparity linked to '{attribute}'. "
            "Candidates in one group are noticeably less likely to receive a job offer, "
            "which may reflect historical inequities embedded in the employment data."
        ),
        "disadvantaged_group": "the lower-outcome group in '{attribute}'",
        "real_world_impact": (
            "In a hiring context, this bias could mean that otherwise qualified candidates "
            "are passed over at a meaningful rate, reducing workforce diversity over time."
        ),
    },
    ("hiring", "mild"): {
        "explanation": (
            "The data shows a mild imbalance related to '{attribute}'. "
            "While the disparity is below the threshold for a severe flag, "
            "one group of candidates still receives slightly fewer positive employment outcomes than the other."
        ),
        "disadvantaged_group": "the slightly disadvantaged group in '{attribute}'",
        "real_world_impact": (
            "In a hiring context, even mild bias can compound over many hiring cycles, "
            "gradually reducing the representation of certain groups in the workforce."
        ),
    },
    # ---- lending ----
    ("lending", "severe"): {
        "explanation": (
            "The data shows a severe disparity in loan or credit outcomes for the '{attribute}' group. "
            "One group is far less likely to receive credit approval than another, "
            "pointing to potential systemic discrimination in the lending process."
        ),
        "disadvantaged_group": "the less approved group in '{attribute}'",
        "real_world_impact": (
            "In a lending context, this level of bias can deny entire communities access to "
            "credit, mortgages, or financial services, perpetuating economic inequality."
        ),
    },
    ("lending", "moderate"): {
        "explanation": (
            "The data reveals a moderate disparity in credit approval rates linked to '{attribute}'. "
            "Applicants in one group are less likely to have their loan approved, "
            "which may reflect biases in historical lending decisions."
        ),
        "disadvantaged_group": "the lower-approval group in '{attribute}'",
        "real_world_impact": (
            "In a lending context, this bias can limit access to mortgages and business loans "
            "for affected groups, restricting their economic mobility."
        ),
    },
    ("lending", "mild"): {
        "explanation": (
            "The data shows a mild imbalance in credit outcomes related to '{attribute}'. "
            "One group receives slightly fewer loan approvals, which, while not severe, "
            "still represents an unequal distribution of financial opportunity."
        ),
        "disadvantaged_group": "the slightly disadvantaged group in '{attribute}'",
        "real_world_impact": (
            "In a lending context, mild bias in approval rates can still affect individuals' "
            "ability to access credit for housing, education, or business investment."
        ),
    },
    # ---- healthcare ----
    ("healthcare", "severe"): {
        "explanation": (
            "The data shows a severe disparity in healthcare outcomes for the '{attribute}' group. "
            "One patient group is significantly less likely to receive a positive treatment outcome, "
            "suggesting deep inequities in how care is allocated or recorded."
        ),
        "disadvantaged_group": "the underserved patient group in '{attribute}'",
        "real_world_impact": (
            "In a healthcare context, this level of bias can mean that patients from certain "
            "groups receive less timely or less effective care, with serious consequences for health."
        ),
    },
    ("healthcare", "moderate"): {
        "explanation": (
            "The data reveals a moderate disparity in treatment outcomes linked to '{attribute}'. "
            "Patients in one group are less likely to receive a positive care outcome, "
            "which may reflect systemic gaps in healthcare access or delivery."
        ),
        "disadvantaged_group": "the lower-outcome patient group in '{attribute}'",
        "real_world_impact": (
            "In a healthcare context, this bias can translate to delayed diagnoses or "
            "reduced access to specialist care for affected patient groups."
        ),
    },
    ("healthcare", "mild"): {
        "explanation": (
            "The data shows a mild imbalance in care outcomes related to '{attribute}'. "
            "One patient group receives slightly fewer positive treatment outcomes, "
            "which may indicate subtle disparities in how care decisions are made."
        ),
        "disadvantaged_group": "the slightly disadvantaged patient group in '{attribute}'",
        "real_world_impact": (
            "In a healthcare context, even mild bias in treatment outcomes can affect "
            "patient trust and long-term health equity across communities."
        ),
    },
    # ---- public_services ----
    ("public_services", "severe"): {
        "explanation": (
            "The data shows a severe disparity in service eligibility outcomes for the '{attribute}' group. "
            "One group is far less likely to receive a benefit or qualify for a public service, "
            "suggesting the dataset may encode significant structural inequity."
        ),
        "disadvantaged_group": "the less eligible group in '{attribute}'",
        "real_world_impact": (
            "In a public services context, this level of bias can result in entire communities "
            "being denied access to essential benefits, housing support, or social services."
        ),
    },
    ("public_services", "moderate"): {
        "explanation": (
            "The data reveals a moderate disparity in benefit eligibility linked to '{attribute}'. "
            "Applicants in one group are less likely to be approved for a service or benefit, "
            "which may reflect inequities in how eligibility criteria are applied."
        ),
        "disadvantaged_group": "the lower-eligibility group in '{attribute}'",
        "real_world_impact": (
            "In a public services context, this bias can mean that vulnerable groups are "
            "less likely to receive the support they are entitled to."
        ),
    },
    ("public_services", "mild"): {
        "explanation": (
            "The data shows a mild imbalance in service outcomes related to '{attribute}'. "
            "One group receives slightly fewer positive eligibility decisions for public benefits, "
            "which may indicate subtle inconsistencies in how service criteria are applied."
        ),
        "disadvantaged_group": "the slightly disadvantaged group in '{attribute}'",
        "real_world_impact": (
            "In a public services context, even mild bias in eligibility decisions can "
            "erode trust in public institutions and reduce uptake of important services."
        ),
    },
}


def _get_severity(dir_value: float | None) -> str:
    """
    Map a Disparate Impact Ratio to a severity label.

    Parameters
    ----------
    dir_value : float | None
        The computed DIR, or None if unavailable.

    Returns
    -------
    str
        One of "severe", "moderate", or "mild".
    """
    if dir_value is None or dir_value < 0.6:
        return "severe"
    elif dir_value < 0.8:
        return "moderate"
    else:
        return "mild"


def _build_prompt(
    attribute: str,
    domain: str,
    metrics: AttributeMetrics,
) -> str:
    """
    Build the structured prompt sent to Gemini for a single attribute.

    Parameters
    ----------
    attribute : str
        The protected attribute column name.
    domain : str
        The business domain (hiring, lending, healthcare, public_services).
    metrics : AttributeMetrics
        The computed bias metrics for this attribute.

    Returns
    -------
    str
        A prompt string instructing Gemini to return a JSON object.
    """
    dir_value = metrics.disparate_impact_ratio or 0.0
    spd_value = metrics.statistical_parity_difference or 0.0
    eod_value = metrics.equal_opportunity_difference or 0.0

    return (
        "You are a bias analysis assistant. Analyze the following bias finding "
        "and respond with ONLY a JSON object (no markdown, no code blocks).\n\n"
        f"Dataset domain: {domain}\n"
        f"Protected attribute: {attribute}\n"
        f"Disparate Impact Ratio: {dir_value:.3f} (fair range: 0.8 to 1.25)\n"
        f"Statistical Parity Difference: {spd_value:.3f} (fair = 0.0)\n"
        f"Equal Opportunity Difference: {eod_value:.3f} (fair = 0.0)\n\n"
        "Respond with this exact JSON structure:\n"
        "{{\n"
        '  "explanation": "2-3 sentence plain-language explanation of what this bias means, '
        'avoiding statistical jargon",\n'
        '  "disadvantaged_group": "the specific group receiving worse outcomes",\n'
        f'  "real_world_impact": "1-2 sentences on the concrete real-world consequence in the {domain} domain"\n'
        "}}"
    )


def _apply_template(template: dict[str, str], attribute: str) -> dict[str, str]:
    """Replace the {attribute} placeholder in all template fields."""
    return {k: v.replace("{attribute}", attribute) for k, v in template.items()}


class GeminiService:
    """
    Service that calls the Gemini API to generate plain-language bias explanations.

    Why this class exists
    ----------------------
    Raw fairness metrics (DIR, SPD, EOD) are meaningful to data scientists but
    opaque to the non-technical stakeholders who most need to act on bias
    findings. GeminiService bridges that gap by constructing a structured prompt
    per attribute, calling the Gemini API, and returning a human-readable
    ExplanationResult. When the API is unavailable, it falls back to pre-written
    domain-specific templates so the workflow is never blocked.

    The API key is read exclusively from app.core.config.GEMINI_API_KEY (which
    reads from os.environ). It is never accepted from the request body.
    """

    def explain(self, request: ExplainRequest) -> ExplainResponse:
        """
        Generate plain-language explanations for all non-warned attributes.

        Only attributes with non-null metric values (i.e., warning is None)
        receive an explanation. Warned attributes are skipped entirely.

        Results are cached to {TEMP_DIR}/{dataset_id}/explanations.json so
        repeated calls for the same session are served from disk.

        Parameters
        ----------
        request : ExplainRequest
            Contains dataset_id, the list of AttributeMetrics, and the domain.

        Returns
        -------
        ExplainResponse
            One ExplanationResult per non-warned attribute.
        """
        cache_path = Path(TEMP_DIR) / request.dataset_id / "explanations.json"

        # Return cached results if available
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text())
                return ExplainResponse(
                    explanations=[ExplanationResult(**e) for e in cached]
                )
            except Exception:
                logger.warning(
                    "Failed to read explanations cache for %s; regenerating.",
                    request.dataset_id,
                )

        # Configure Gemini with the server-side API key
        if GEMINI_API_KEY:
            genai.configure(api_key=GEMINI_API_KEY)
            model = genai.GenerativeModel("gemini-1.5-flash")
        else:
            model = None
            logger.warning(
                "GEMINI_API_KEY is not set; all explanations will use fallback templates."
            )

        explanations: list[ExplanationResult] = []

        for metrics in request.metrics:
            # Skip attributes that could not be measured (insufficient sample size)
            if metrics.warning is not None:
                continue

            result = self._explain_attribute(
                attribute=metrics.attribute,
                domain=request.domain,
                metrics=metrics,
                model=model,
            )
            explanations.append(result)

        # Cache results to disk
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps([e.model_dump() for e in explanations], indent=2)
            )
        except Exception:
            logger.warning(
                "Failed to write explanations cache for %s.", request.dataset_id
            )

        return ExplainResponse(explanations=explanations)

    def _explain_attribute(
        self,
        attribute: str,
        domain: str,
        metrics: AttributeMetrics,
        model: genai.GenerativeModel | None,
    ) -> ExplanationResult:
        """
        Generate an explanation for a single attribute, with fallback on error.

        Parameters
        ----------
        attribute : str
            The protected attribute column name.
        domain : str
            The business domain.
        metrics : AttributeMetrics
            Computed bias metrics for this attribute.
        model : genai.GenerativeModel | None
            Configured Gemini model, or None if the API key is absent.

        Returns
        -------
        ExplanationResult
            Gemini-generated explanation, or a fallback template if the API
            call fails or times out.
        """
        if model is None:
            return self._fallback_result(attribute, domain, metrics, reason="no_api_key")

        prompt = _build_prompt(attribute, domain, metrics)

        try:
            response = model.generate_content(
                prompt,
                request_options={"timeout": 15},
            )
            text = response.text.strip()

            # Strip markdown code fences if Gemini wraps the JSON anyway
            if text.startswith("```"):
                lines = text.splitlines()
                text = "\n".join(
                    line for line in lines if not line.startswith("```")
                ).strip()

            parsed = json.loads(text)
            return ExplanationResult(
                attribute=attribute,
                explanation=parsed["explanation"],
                disadvantaged_group=parsed["disadvantaged_group"],
                real_world_impact=parsed["real_world_impact"],
                is_fallback=False,
            )

        except Exception as exc:
            logger.error(
                "Gemini API call failed for attribute '%s' (domain=%s): %s",
                attribute,
                domain,
                exc,
            )
            return self._fallback_result(attribute, domain, metrics, reason=str(exc))

    def _fallback_result(
        self,
        attribute: str,
        domain: str,
        metrics: AttributeMetrics,
        reason: str = "",
    ) -> ExplanationResult:
        """
        Build an ExplanationResult from the pre-written fallback templates.

        Parameters
        ----------
        attribute : str
            The protected attribute column name.
        domain : str
            The business domain.
        metrics : AttributeMetrics
            Used to determine severity for template selection.
        reason : str
            Short description of why the fallback was triggered (logged only).

        Returns
        -------
        ExplanationResult
            A domain- and severity-appropriate fallback explanation.
        """
        severity = _get_severity(metrics.disparate_impact_ratio)
        key = (domain, severity)
        template = _FALLBACK_TEMPLATES.get(key)

        if template is None:
            # Ultimate safety net: should never happen with valid domain values
            logger.error(
                "No fallback template found for key %s; using generic response.", key
            )
            template = {
                "explanation": f"Bias was detected in the '{attribute}' attribute.",
                "disadvantaged_group": f"a group within '{attribute}'",
                "real_world_impact": "This bias may affect outcomes in the given domain.",
            }

        filled = _apply_template(template, attribute)
        return ExplanationResult(
            attribute=attribute,
            explanation=filled["explanation"],
            disadvantaged_group=filled["disadvantaged_group"],
            real_world_impact=filled["real_world_impact"],
            is_fallback=True,
        )
