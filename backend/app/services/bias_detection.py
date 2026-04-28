"""
BiasDetectionService — computes fairness metrics for a CSV dataset using AIF360.

What are bias metrics and why do they matter?
---------------------------------------------
When an ML model (or even a raw dataset) produces different outcomes for
different demographic groups, that disparity is called *bias*. Bias metrics
are mathematical tools that quantify how large that disparity is.

Viveka computes three standard metrics from the algorithmic fairness
literature:

1. **Disparate Impact Ratio (DIR)**
   DIR = P(positive outcome | unprivileged group) / P(positive outcome | privileged group)
   A value of 1.0 means both groups receive positive outcomes at the same
   rate — perfectly fair. The "80% rule" (from US employment law) flags
   values below 0.8 as potentially discriminatory. Values above 1.25
   indicate the unprivileged group is *over-represented*, which can also
   signal a data problem.

2. **Statistical Parity Difference (SPD)**
   SPD = P(positive | unprivileged) − P(positive | privileged)
   Zero means equal positive-outcome rates. Negative values mean the
   unprivileged group receives fewer positive outcomes.

3. **Equal Opportunity Difference (EOD)**
   EOD = TPR(unprivileged) − TPR(privileged)
   where TPR = True Positive Rate (recall). Zero means both groups are
   correctly identified as positive at the same rate. This metric focuses
   on whether the *truly positive* members of each group are treated equally.

These metrics matter because they make invisible disparities visible. A
dataset that "looks fine" to a human reviewer may systematically
disadvantage a protected group in ways that only become apparent when you
compute these numbers.

What is AIF360 and why does Viveka use it?
------------------------------------------
AIF360 (AI Fairness 360) is an open-source toolkit from IBM Research that
provides a unified API for computing fairness metrics and applying bias
correction algorithms. Viveka uses it because:

- It implements the industry-standard metric definitions correctly.
- It provides both detection (metrics) and correction (Reweighing,
  Disparate Impact Remover) in one library, keeping the codebase consistent.
- It is well-tested, peer-reviewed, and widely used in academic and
  production fairness work.

AIF360 works with its own `BinaryLabelDataset` object, which wraps a pandas
DataFrame and adds metadata about which columns are protected attributes and
which column is the label. We convert our CSV into this format before
computing metrics.

How this service fits into the Viveka workflow
----------------------------------------------
  Upload → [UploadService stores original.csv]
         → Analyze → [BiasDetectionService reads CSV, computes metrics, caches metrics.json]
         → Explain → Correct → Export

BiasDetectionService is the computational heart of Viveka. Every downstream
step (explanations, corrections, the PDF report) depends on the metrics this
service produces. Results are cached to `metrics.json` so that the explain
and report routes can read them without re-running the analysis.
"""

import json
import os

import pandas as pd
from fastapi import HTTPException

from app.core.config import TEMP_DIR
from app.models.schemas import AnalyzeRequest, AnalyzeResponse, AttributeMetrics
from app.services.session_utils import validate_session_path


class BiasDetectionService:
    """
    Computes AIF360 fairness metrics for each protected attribute in a dataset.

    Usage
    -----
    service = BiasDetectionService()
    response = service.analyze(request)

    The service is stateless — all session data lives on disk under TEMP_DIR.
    A new instance can be created per request without any setup cost.
    """

    def analyze(self, request: AnalyzeRequest) -> AnalyzeResponse:
        """
        Load the dataset, compute bias metrics for each protected attribute,
        cache the results, and return an AnalyzeResponse.

        Parameters
        ----------
        request : AnalyzeRequest
            Contains dataset_id, protected_attributes, label_column, domain.

        Returns
        -------
        AnalyzeResponse
            Per-attribute metrics and an overall severity score.

        Raises
        ------
        HTTPException(404)  Dataset not found in temp storage.
        HTTPException(400)  Column not found, or label is not binary.
        HTTPException(500)  Unexpected AIF360 failure.
        """
        # ------------------------------------------------------------------
        # Step 1: Load the CSV from temp storage
        # ------------------------------------------------------------------
        # Each upload session gets its own subdirectory under TEMP_DIR.
        # validate_session_path checks existence and guards against traversal.
        session_dir = validate_session_path(request.dataset_id)
        csv_path = os.path.join(session_dir, "original.csv")
        if not os.path.exists(csv_path):
            raise HTTPException(
                status_code=404,
                detail=f"Dataset '{request.dataset_id}' not found. Please re-upload your file.",
            )

        df = pd.read_csv(csv_path)

        # ------------------------------------------------------------------
        # Step 2: Validate label column
        # ------------------------------------------------------------------
        # The label column is the outcome variable (e.g. "hired", "approved").
        # AIF360 requires it to be binary (exactly 2 unique values). We check
        # this before touching any protected attribute so the error message is
        # specific and actionable.
        label_col = request.label_column
        if label_col not in df.columns:
            raise HTTPException(
                status_code=400,
                detail=f"Column '{label_col}' not found in dataset.",
            )

        unique_labels = df[label_col].dropna().unique()
        if len(unique_labels) != 2:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Label column '{label_col}' must be binary (2 unique values). "
                    f"Found {len(unique_labels)}."
                ),
            )

        # ------------------------------------------------------------------
        # Step 3: Validate protected attribute columns
        # ------------------------------------------------------------------
        for attr in request.protected_attributes:
            if attr not in df.columns:
                raise HTTPException(
                    status_code=400,
                    detail=f"Column '{attr}' not found in dataset.",
                )

        # ------------------------------------------------------------------
        # Step 4: Determine favorable/unfavorable label values
        # ------------------------------------------------------------------
        # AIF360 requires numeric labels. If the label column contains strings
        # (e.g. "Win"/"Loss", "Yes"/"No"), encode them to 1.0/0.0.
        # The most frequent value becomes the "favorable" (positive) label.
        label_counts = df[label_col].value_counts()
        raw_favorable = label_counts.index[0]
        raw_unfavorable = label_counts.index[1]

        # Encode string labels to numeric if needed
        if df[label_col].dtype == object or not pd.api.types.is_numeric_dtype(df[label_col]):
            df = df.copy()
            df[label_col] = df[label_col].map({raw_favorable: 1.0, raw_unfavorable: 0.0})

        favorable_label = 1.0
        unfavorable_label = 0.0

        # ------------------------------------------------------------------
        # Step 5: Compute metrics for each protected attribute
        # ------------------------------------------------------------------
        metrics: list[AttributeMetrics] = []

        for attr in request.protected_attributes:
            attr_metrics = self._compute_attribute_metrics(
                df=df,
                attr=attr,
                label_col=label_col,
                favorable_label=favorable_label,
                unfavorable_label=unfavorable_label,
            )
            metrics.append(attr_metrics)

        # ------------------------------------------------------------------
        # Step 6: Compute overall severity score
        # ------------------------------------------------------------------
        # The severity score is the minimum DIR across all attributes that
        # had enough data to compute metrics (i.e., no warning). A lower DIR
        # means more bias, so the minimum represents the worst-case attribute.
        # We clamp to [0, 1] because DIR can theoretically exceed 1.0.
        # If every attribute had a warning (no valid DIR), we default to 1.0
        # (assume fair) since we have no evidence of bias.
        valid_dirs = [
            m.disparate_impact_ratio
            for m in metrics
            if m.disparate_impact_ratio is not None
        ]

        if valid_dirs:
            raw_score = min(valid_dirs)
            overall_severity_score = float(max(0.0, min(1.0, raw_score)))
        else:
            overall_severity_score = 1.0

        # ------------------------------------------------------------------
        # Step 7: Build response and cache to metrics.json
        # ------------------------------------------------------------------
        response = AnalyzeResponse(
            dataset_id=request.dataset_id,
            metrics=metrics,
            overall_severity_score=overall_severity_score,
        )

        cache_path = os.path.join(session_dir, "metrics.json")
        with open(cache_path, "w") as f:
            json.dump(response.model_dump(), f, indent=2)

        return response

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _compute_attribute_metrics(
        self,
        df: pd.DataFrame,
        attr: str,
        label_col: str,
        favorable_label: float,
        unfavorable_label: float,
    ) -> AttributeMetrics:
        """
        Compute DIR, SPD, and EOD for a single protected attribute.

        If any group in the attribute has fewer than 30 samples, we cannot
        compute reliable statistics. In that case we return an AttributeMetrics
        with all metric fields as None and a human-readable warning.

        For valid data we:
        1. Identify the privileged group (most common value in the attribute).
        2. Build an AIF360 BinaryLabelDataset.
        3. Compute metrics via AIF360's metric classes.
        """
        # Check group sample sizes before doing any AIF360 work.
        group_counts = df[attr].value_counts()
        for group_value, count in group_counts.items():
            if count < 30:
                return AttributeMetrics(
                    attribute=attr,
                    disparate_impact_ratio=None,
                    statistical_parity_difference=None,
                    equal_opportunity_difference=None,
                    flagged=False,
                    warning=(
                        f"Insufficient sample size: group '{group_value}' has only "
                        f"{count} samples (minimum 30 required)"
                    ),
                )

        # Identify privileged group: the most common value in the attribute.
        # AIF360 uses "privileged" to mean the reference group against which
        # all other groups are compared. Using the majority group as the
        # reference is the standard convention in fairness literature.
        privileged_value = group_counts.index[0]

        try:
            dir_value, spd_value, eod_value = self._run_aif360(
                df=df,
                attr=attr,
                label_col=label_col,
                favorable_label=favorable_label,
                unfavorable_label=unfavorable_label,
                privileged_value=privileged_value,
            )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"AIF360 failed to compute metrics for attribute '{attr}': {exc}",
            ) from exc

        # Apply the flagging rule: DIR < 0.8 or DIR > 1.25 signals bias.
        flagged = dir_value < 0.8 or dir_value > 1.25

        return AttributeMetrics(
            attribute=attr,
            disparate_impact_ratio=dir_value,
            statistical_parity_difference=spd_value,
            equal_opportunity_difference=eod_value,
            flagged=flagged,
            warning=None,
        )

    def _run_aif360(
        self,
        df: pd.DataFrame,
        attr: str,
        label_col: str,
        favorable_label: float,
        unfavorable_label: float,
        privileged_value,
    ) -> tuple[float, float, float]:
        """
        Build AIF360 datasets and compute DIR, SPD, and EOD.

        AIF360 requires numeric values for protected attributes and labels.
        We encode the privileged group as 1 and all others as 0, and ensure
        the label column is numeric (0.0 / 1.0).

        Returns
        -------
        (disparate_impact_ratio, statistical_parity_difference,
         equal_opportunity_difference)
        """
        # Import AIF360 here (not at module level) so that import errors
        # surface as 500s with a clear message rather than crashing startup.
        from aif360.datasets import BinaryLabelDataset
        from aif360.metrics import BinaryLabelDatasetMetric, ClassificationMetric

        # Build a working copy with numeric columns only.
        # Guard: if attr == label_col, AIF360 would see duplicate columns.
        if attr == label_col:
            raise HTTPException(
                status_code=400,
                detail=f"Protected attribute '{attr}' cannot be the same as the label column.",
            )
        # Use loc to avoid duplicate columns if the df has repeated column names.
        work_df = df[[attr, label_col]].copy()
        # Deduplicate columns just in case
        work_df = work_df.loc[:, ~work_df.columns.duplicated()]

        # Encode the protected attribute: privileged group → 1, others → 0.
        work_df[attr] = (work_df[attr] == privileged_value).astype(float)

        # Encode the label: favorable → 1.0, unfavorable → 0.0.
        work_df[label_col] = (work_df[label_col] == favorable_label).astype(float)

        # AIF360 privileged/unprivileged group descriptors.
        # Each descriptor is a dict mapping the attribute name to its value.
        privileged_groups = [{attr: 1.0}]
        unprivileged_groups = [{attr: 0.0}]

        # Build the BinaryLabelDataset.
        # - df: the pandas DataFrame with numeric columns
        # - label_names: list containing the label column name
        # - protected_attribute_names: list containing this attribute's name
        # - favorable_label / unfavorable_label: the numeric values we just set
        dataset = BinaryLabelDataset(
            df=work_df,
            label_names=[label_col],
            protected_attribute_names=[attr],
            favorable_label=1.0,
            unfavorable_label=0.0,
        )

        # BinaryLabelDatasetMetric computes metrics that only need the dataset
        # (no model predictions required): DIR and SPD.
        metric = BinaryLabelDatasetMetric(
            dataset,
            unprivileged_groups=unprivileged_groups,
            privileged_groups=privileged_groups,
        )

        dir_value = float(metric.disparate_impact())
        spd_value = float(metric.statistical_parity_difference())

        # ClassificationMetric computes metrics that compare a "ground truth"
        # dataset to a "predicted" dataset. For EOD on raw data (no model),
        # we use the label column itself as both ground truth and prediction.
        # This measures representation disparity in the ground truth labels —
        # i.e., whether the truly positive members of each group are equally
        # represented in the dataset.
        classified_dataset = dataset.copy()

        class_metric = ClassificationMetric(
            dataset,
            classified_dataset,
            unprivileged_groups=unprivileged_groups,
            privileged_groups=privileged_groups,
        )

        eod_value = float(class_metric.equal_opportunity_difference())

        return dir_value, spd_value, eod_value
