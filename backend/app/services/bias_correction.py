"""
BiasCorrectionService — applies AIF360 bias correction algorithms to a CSV dataset.

What is bias correction and why does it matter?
-----------------------------------------------
Bias detection tells us *that* a dataset is unfair; bias correction tries to
fix it. Viveka supports two pre-processing correction algorithms from AIF360:

1. **Reweighing**
   Assigns a sample weight to each row so that, after weighting, the
   positive-outcome rate is equal across privileged and unprivileged groups.
   The original data is unchanged; only a `_weight` column is added. This is
   the gentlest intervention — it does not alter any feature values.

2. **Disparate Impact Remover (DIR)**
   Modifies the values of non-protected features so that their distributions
   become more similar across groups. This is a more aggressive intervention
   that changes the actual feature values but preserves the row count and
   column structure.

Both algorithms are pre-processing methods: they operate on the raw dataset
before any model is trained, making them applicable even when no model exists.

How this service fits into the Viveka workflow
----------------------------------------------
  Upload → Analyze → Explain
         → Correct → [BiasCorrectionService applies algorithm, saves corrected CSV,
                       recomputes metrics, returns CorrectResponse]
         → Export

The service reuses BiasDetectionService for metric recomputation so that the
same metric logic is applied consistently to both the original and corrected
datasets.
"""

import os

import pandas as pd
from fastapi import HTTPException

from app.core.config import TEMP_DIR
from app.models.schemas import (
    AnalyzeRequest,
    AttributeMetrics,
    CorrectRequest,
    CorrectResponse,
    MetricDelta,
)
from app.services.bias_detection import BiasDetectionService
from app.services.session_utils import validate_session_path

# Minimum group size required to apply correction algorithms reliably.
_MIN_GROUP_SIZE = 30


class BiasCorrectionService:
    """
    Applies Reweighing or Disparate Impact Remover to a stored CSV dataset.

    Usage
    -----
    service = BiasCorrectionService()
    response = service.correct(request)

    The service is stateless — all session data lives on disk under TEMP_DIR.
    """

    def correct(self, request: CorrectRequest) -> CorrectResponse:
        """
        Load the original CSV, validate algorithm applicability, apply the
        selected algorithm, save the corrected CSV, recompute metrics, and
        return a CorrectResponse.

        Parameters
        ----------
        request : CorrectRequest
            Contains dataset_id, algorithm, protected_attributes, label_column.

        Returns
        -------
        CorrectResponse
            Original metrics, corrected metrics, and per-metric deltas.

        Raises
        ------
        HTTPException(404)  Dataset not found in temp storage.
        HTTPException(422)  Algorithm incompatible with this dataset.
        HTTPException(500)  Unexpected AIF360 failure.
        """
        # ------------------------------------------------------------------
        # Step 1: Load the original CSV
        # ------------------------------------------------------------------
        session_dir = validate_session_path(request.dataset_id)
        csv_path = os.path.join(session_dir, "original.csv")
        if not os.path.exists(csv_path):
            raise HTTPException(
                status_code=404,
                detail=f"Dataset '{request.dataset_id}' not found. Please re-upload your file.",
            )

        df = pd.read_csv(csv_path)

        # ------------------------------------------------------------------
        # Step 2: Validate label and protected attribute columns exist
        # ------------------------------------------------------------------
        label_col = request.label_column
        if label_col not in df.columns:
            raise HTTPException(
                status_code=400,
                detail=f"Column '{label_col}' not found in dataset.",
            )

        for attr in request.protected_attributes:
            if attr not in df.columns:
                raise HTTPException(
                    status_code=400,
                    detail=f"Column '{attr}' not found in dataset.",
                )

        # ------------------------------------------------------------------
        # Step 3: Validate algorithm applicability
        # ------------------------------------------------------------------
        self._validate_applicability(df, request)

        # ------------------------------------------------------------------
        # Step 4: Compute original metrics (before correction)
        # ------------------------------------------------------------------
        detection_service = BiasDetectionService()
        analyze_request = AnalyzeRequest(
            dataset_id=request.dataset_id,
            protected_attributes=request.protected_attributes,
            label_column=request.label_column,
            domain="hiring",  # domain doesn't affect metric computation
        )
        original_response = detection_service.analyze(analyze_request)
        original_metrics = original_response.metrics

        # ------------------------------------------------------------------
        # Step 5: Apply the correction algorithm
        # ------------------------------------------------------------------
        if request.algorithm == "reweighing":
            corrected_df = self._apply_reweighing(df, request)
        else:
            corrected_df = self._apply_disparate_impact_remover(df, request)

        # ------------------------------------------------------------------
        # Step 6: Save corrected CSV
        # ------------------------------------------------------------------
        output_path = os.path.join(
            session_dir,
            f"corrected_{request.algorithm}.csv",
        )
        corrected_df.to_csv(output_path, index=False)

        # ------------------------------------------------------------------
        # Step 7: Recompute metrics on corrected dataset
        # ------------------------------------------------------------------
        # We write the corrected CSV to a temporary location under the same
        # dataset_id directory so BiasDetectionService can find it.
        # We temporarily swap original.csv with the corrected version,
        # run analysis, then restore. To avoid file manipulation, we instead
        # compute metrics directly on the corrected DataFrame.
        corrected_metrics = self._compute_metrics_on_df(corrected_df, request)

        # ------------------------------------------------------------------
        # Step 8: Compute metric deltas
        # ------------------------------------------------------------------
        metric_deltas = self._compute_deltas(original_metrics, corrected_metrics)

        return CorrectResponse(
            corrected_dataset_id=request.dataset_id,
            algorithm_applied=request.algorithm,
            original_metrics=original_metrics,
            corrected_metrics=corrected_metrics,
            metric_deltas=metric_deltas,
        )

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def _validate_applicability(self, df: pd.DataFrame, request: CorrectRequest) -> None:
        """
        Check that the selected algorithm can be applied to this dataset.

        Raises HTTPException(422) with a descriptive message and
        suggested_algorithm if the check fails.
        """
        label_col = request.label_column
        algorithm = request.algorithm

        # Reweighing requires a binary label column.
        if algorithm == "reweighing":
            unique_labels = df[label_col].dropna().unique()
            if len(unique_labels) != 2:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Reweighing requires a binary label column. "
                        f"Column '{label_col}' has {len(unique_labels)} unique values. "
                        f"Consider using Disparate Impact Remover instead."
                    ),
                )

        # Both algorithms require sufficient group sizes.
        alternative = (
            "Disparate Impact Remover"
            if algorithm == "reweighing"
            else "Reweighing"
        )
        for attr in request.protected_attributes:
            group_counts = df[attr].value_counts()
            for group_value, count in group_counts.items():
                if count < _MIN_GROUP_SIZE:
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"Cannot apply {algorithm}: group '{group_value}' in attribute "
                            f"'{attr}' has only {count} samples. "
                            f"Consider using {alternative} instead."
                        ),
                    )

    # ------------------------------------------------------------------
    # Reweighing
    # ------------------------------------------------------------------

    def _apply_reweighing(self, df: pd.DataFrame, request: CorrectRequest) -> pd.DataFrame:
        """
        Apply AIF360 Reweighing to the dataset.

        Reweighing computes a sample weight for each (group, label) combination
        such that the weighted positive-outcome rate is equal across groups.
        We add these weights as a `_weight` column and preserve all original
        columns and rows.
        """
        from aif360.algorithms.preprocessing import Reweighing
        from aif360.datasets import BinaryLabelDataset

        label_col = request.label_column

        # Determine favorable label (most common value). Encode strings to 1.0/0.0.
        label_counts = df[label_col].value_counts()
        raw_favorable = label_counts.index[0]
        raw_unfavorable = label_counts.index[1]
        if df[label_col].dtype == object or not pd.api.types.is_numeric_dtype(df[label_col]):
            df = df.copy()
            df[label_col] = df[label_col].map({raw_favorable: 1.0, raw_unfavorable: 0.0})
        favorable_label = 1.0

        # We process each protected attribute independently and average weights
        # when multiple attributes are present. For a single attribute this is
        # straightforward.
        all_weights = []

        for attr in request.protected_attributes:
            privileged_value = df[attr].value_counts().index[0]

            # Build a numeric working copy for AIF360.
            work_df = df[[attr, label_col]].copy()
            work_df[attr] = (work_df[attr] == privileged_value).astype(float)
            work_df[label_col] = (work_df[label_col] == favorable_label).astype(float)

            privileged_groups = [{attr: 1.0}]
            unprivileged_groups = [{attr: 0.0}]

            dataset = BinaryLabelDataset(
                df=work_df,
                label_names=[label_col],
                protected_attribute_names=[attr],
                favorable_label=1.0,
                unfavorable_label=0.0,
            )

            rw = Reweighing(
                unprivileged_groups=unprivileged_groups,
                privileged_groups=privileged_groups,
            )
            rw.fit(dataset)
            transformed = rw.transform(dataset)

            all_weights.append(transformed.instance_weights)

        # Average weights across all protected attributes.
        import numpy as np
        weights = np.mean(all_weights, axis=0) if len(all_weights) > 1 else all_weights[0]

        # Build the output DataFrame: all original columns + _weight column.
        result_df = df.copy()
        result_df["_weight"] = weights

        return result_df

    # ------------------------------------------------------------------
    # Disparate Impact Remover
    # ------------------------------------------------------------------

    def _apply_disparate_impact_remover(
        self, df: pd.DataFrame, request: CorrectRequest
    ) -> pd.DataFrame:
        """
        Apply AIF360 Disparate Impact Remover to the dataset.

        DIR modifies the distributions of non-protected, non-label features
        to reduce correlation with the protected attributes. All original
        columns and rows are preserved; only feature values are changed.
        """
        from aif360.algorithms.preprocessing import DisparateImpactRemover
        from aif360.datasets import BinaryLabelDataset

        label_col = request.label_column

        # Determine favorable label. Encode strings to 1.0/0.0.
        label_counts = df[label_col].value_counts()
        raw_favorable = label_counts.index[0]
        raw_unfavorable = label_counts.index[1]
        if df[label_col].dtype == object or not pd.api.types.is_numeric_dtype(df[label_col]):
            df = df.copy()
            df[label_col] = df[label_col].map({raw_favorable: 1.0, raw_unfavorable: 0.0})
        favorable_label = 1.0

        # Use the first protected attribute as the primary one for AIF360.
        # AIF360's DisparateImpactRemover works with one protected attribute
        # at a time; we apply it sequentially for multiple attributes.
        result_df = df.copy()

        for attr in request.protected_attributes:
            privileged_value = result_df[attr].value_counts().index[0]

            # Identify numeric feature columns (exclude label and protected attrs).
            feature_cols = [
                c for c in result_df.columns
                if c != label_col
                and c not in request.protected_attributes
                and pd.api.types.is_numeric_dtype(result_df[c])
            ]

            if not feature_cols:
                # No numeric features to repair — skip DIR for this attribute.
                continue

            # Build working DataFrame with numeric protected attribute encoding.
            work_cols = feature_cols + [attr, label_col]
            work_df = result_df[work_cols].copy()
            work_df[attr] = (work_df[attr] == privileged_value).astype(float)
            work_df[label_col] = (work_df[label_col] == favorable_label).astype(float)

            privileged_groups = [{attr: 1.0}]
            unprivileged_groups = [{attr: 0.0}]

            dataset = BinaryLabelDataset(
                df=work_df,
                label_names=[label_col],
                protected_attribute_names=[attr],
                favorable_label=1.0,
                unfavorable_label=0.0,
            )

            dir_algo = DisparateImpactRemover(repair_level=1.0, sensitive_attribute=attr)
            transformed = dir_algo.fit_transform(dataset)

            # Extract the repaired feature values back into result_df.
            transformed_df, _ = transformed.convert_to_dataframe()
            for col in feature_cols:
                if col in transformed_df.columns:
                    result_df[col] = transformed_df[col].values

        return result_df

    # ------------------------------------------------------------------
    # Metric recomputation on an in-memory DataFrame
    # ------------------------------------------------------------------

    def _compute_metrics_on_df(
        self, df: pd.DataFrame, request: CorrectRequest
    ) -> list[AttributeMetrics]:
        """
        Recompute bias metrics directly on a DataFrame without writing to disk.

        We reuse BiasDetectionService's internal helpers by temporarily saving
        the corrected DataFrame to a scratch path, running analysis, then
        cleaning up.
        """
        import tempfile
        import uuid

        # Write corrected data to a temporary session directory.
        scratch_id = str(uuid.uuid4())
        scratch_dir = os.path.join(TEMP_DIR, scratch_id)
        os.makedirs(scratch_dir, exist_ok=True)
        scratch_csv = os.path.join(scratch_dir, "original.csv")

        try:
            df.to_csv(scratch_csv, index=False)

            detection_service = BiasDetectionService()
            analyze_request = AnalyzeRequest(
                dataset_id=scratch_id,
                protected_attributes=request.protected_attributes,
                label_column=request.label_column,
                domain="hiring",
            )
            response = detection_service.analyze(analyze_request)
            return response.metrics
        finally:
            # Clean up scratch directory.
            import shutil
            shutil.rmtree(scratch_dir, ignore_errors=True)

    # ------------------------------------------------------------------
    # Delta computation
    # ------------------------------------------------------------------

    def _compute_deltas(
        self,
        original_metrics: list[AttributeMetrics],
        corrected_metrics: list[AttributeMetrics],
    ) -> list[MetricDelta]:
        """
        Compute percentage change for each metric:
            delta = (v_corr - v_orig) / |v_orig| * 100  (rounded to 2 dp)

        When v_orig == 0, the delta is set to None to avoid division by zero.
        When either value is None (insufficient data), the delta is also None.
        """
        # Build a lookup from attribute name to corrected metrics.
        corrected_by_attr = {m.attribute: m for m in corrected_metrics}

        deltas: list[MetricDelta] = []

        for orig in original_metrics:
            corr = corrected_by_attr.get(orig.attribute)

            deltas.append(
                MetricDelta(
                    attribute=orig.attribute,
                    disparate_impact_ratio_delta=self._pct_delta(
                        orig.disparate_impact_ratio,
                        corr.disparate_impact_ratio if corr else None,
                    ),
                    statistical_parity_difference_delta=self._pct_delta(
                        orig.statistical_parity_difference,
                        corr.statistical_parity_difference if corr else None,
                    ),
                    equal_opportunity_difference_delta=self._pct_delta(
                        orig.equal_opportunity_difference,
                        corr.equal_opportunity_difference if corr else None,
                    ),
                )
            )

        return deltas

    @staticmethod
    def _pct_delta(v_orig: float | None, v_corr: float | None) -> float | None:
        """
        Compute (v_corr - v_orig) / |v_orig| * 100, rounded to 2 decimal places.

        Returns None if either value is None or if v_orig == 0.
        """
        if v_orig is None or v_corr is None:
            return None
        if v_orig == 0.0:
            return None
        return round((v_corr - v_orig) / abs(v_orig) * 100, 2)
