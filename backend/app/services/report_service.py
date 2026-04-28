"""
ReportService — CSV and PDF export for Viveka bias reports.

Provides two streaming endpoints:
  - stream_csv: streams the corrected CSV file for a given dataset/algorithm
  - stream_pdf: generates a ReportLab PDF report and streams it

Only built-in ReportLab fonts (Helvetica, Helvetica-Bold) are used.
No TTFont or system font discovery is performed.
"""

from __future__ import annotations

import io
import json
import logging
import os
from datetime import datetime, timezone

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.config import TEMP_DIR
from app.services.session_utils import validate_session_path

logger = logging.getLogger(__name__)


class ReportService:
    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------

    def stream_csv(self, dataset_id: str, algorithm: str) -> StreamingResponse:
        """
        Stream the corrected CSV for the given dataset and algorithm.

        Tries the exact algorithm filename first, then falls back to the two
        known algorithm names before raising 404.
        """
        session_dir = validate_session_path(dataset_id)

        candidates = [
            os.path.join(session_dir, f"corrected_{algorithm}.csv"),
            os.path.join(session_dir, "corrected_reweighing.csv"),
            os.path.join(session_dir, "corrected_disparate_impact_remover.csv"),
        ]

        csv_path: str | None = None
        for candidate in candidates:
            if os.path.isfile(candidate):
                csv_path = candidate
                break

        if csv_path is None:
            raise HTTPException(
                status_code=404,
                detail=f"Corrected CSV for dataset '{dataset_id}' not found. "
                       "Please run bias correction first.",
            )

        def _iter_file():
            with open(csv_path, "rb") as fh:
                while chunk := fh.read(65536):
                    yield chunk

        return StreamingResponse(
            _iter_file(),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=corrected_{dataset_id}.csv"
            },
        )

    # ------------------------------------------------------------------
    # PDF export
    # ------------------------------------------------------------------

    def stream_pdf(self, dataset_id: str) -> StreamingResponse:
        """
        Generate a ReportLab PDF bias report and stream it.

        Reads metrics.json and explanations.json from the session directory.
        Falls back to empty dicts/lists if either file is missing.
        On any ReportLab failure raises HTTP 500 without deleting temp files.
        """
        session_dir = validate_session_path(dataset_id)

        # Load cached data (graceful fallback if files are absent)
        metrics_data: dict = {}
        explanations_data: list = []

        metrics_path = os.path.join(session_dir, "metrics.json")
        if os.path.isfile(metrics_path):
            try:
                with open(metrics_path, "r", encoding="utf-8") as fh:
                    metrics_data = json.load(fh)
            except Exception:
                logger.warning("Could not read metrics.json for dataset %s", dataset_id)

        explanations_path = os.path.join(session_dir, "explanations.json")
        if os.path.isfile(explanations_path):
            try:
                with open(explanations_path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                    # explanations.json may be {"explanations": [...]} or [...]
                    if isinstance(raw, dict):
                        explanations_data = raw.get("explanations", [])
                    elif isinstance(raw, list):
                        explanations_data = raw
            except Exception:
                logger.warning(
                    "Could not read explanations.json for dataset %s", dataset_id
                )

        try:
            pdf_bytes = self._build_pdf(dataset_id, metrics_data, explanations_data)
        except Exception as exc:
            logger.exception(
                "ReportLab PDF generation failed for dataset %s: %s", dataset_id, exc
            )
            raise HTTPException(
                status_code=500,
                detail=(
                    "Report generation failed. Your data is still available "
                    "— please try again."
                ),
            )

        return StreamingResponse(
            iter([pdf_bytes]),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename=report_{dataset_id}.pdf"
            },
        )

    # ------------------------------------------------------------------
    # Internal PDF builder
    # ------------------------------------------------------------------

    def _build_pdf(
        self,
        dataset_id: str,
        metrics_data: dict,
        explanations_data: list,
    ) -> bytes:
        """Build the PDF in memory and return raw bytes."""
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=2 * cm,
            rightMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm,
        )

        styles = getSampleStyleSheet()

        # Override all built-in styles to use Helvetica (no system fonts)
        for style in styles.byName.values():
            style.fontName = "Helvetica"

        # Convenience style builders
        def _h1(text: str) -> Paragraph:
            s = styles["Heading1"]
            s.fontName = "Helvetica-Bold"
            return Paragraph(text, s)

        def _h2(text: str) -> Paragraph:
            s = styles["Heading2"]
            s.fontName = "Helvetica-Bold"
            return Paragraph(text, s)

        def _body(text: str) -> Paragraph:
            s = styles["Normal"]
            s.fontName = "Helvetica"
            return Paragraph(text, s)

        story = []

        # ---- Title -------------------------------------------------------
        story.append(_h1("Viveka Bias Report"))
        story.append(Spacer(1, 0.4 * cm))

        # ---- Metadata table ----------------------------------------------
        domain_label = metrics_data.get("domain", "N/A")
        algorithm_applied = metrics_data.get("algorithm_applied", "N/A")
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        meta_rows = [
            ["Dataset ID", dataset_id],
            ["Domain", domain_label],
            ["Algorithm Applied", algorithm_applied],
            ["Generated At", timestamp],
        ]
        meta_table = Table(meta_rows, colWidths=[5 * cm, 12 * cm])
        meta_table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("BACKGROUND", (0, 0), (0, -1), colors.lightgrey),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(meta_table)
        story.append(Spacer(1, 0.6 * cm))

        # ---- Bias metrics table ------------------------------------------
        story.append(_h2("Bias Metrics"))
        story.append(Spacer(1, 0.2 * cm))

        metrics_list: list[dict] = metrics_data.get("metrics", [])

        if metrics_list:
            header = [
                "Attribute",
                "DIR (orig)",
                "SPD (orig)",
                "EOD (orig)",
                "DIR (corr)",
                "SPD (corr)",
                "EOD (corr)",
                "Flagged",
            ]
            corrected_metrics: list[dict] = metrics_data.get("corrected_metrics", [])
            corr_by_attr = {m.get("attribute"): m for m in corrected_metrics}

            rows = [header]
            for m in metrics_list:
                attr = m.get("attribute", "")
                corr = corr_by_attr.get(attr, {})

                def _fmt(val) -> str:
                    if val is None:
                        return "N/A"
                    try:
                        return f"{float(val):.4f}"
                    except (TypeError, ValueError):
                        return str(val)

                rows.append(
                    [
                        attr,
                        _fmt(m.get("disparate_impact_ratio")),
                        _fmt(m.get("statistical_parity_difference")),
                        _fmt(m.get("equal_opportunity_difference")),
                        _fmt(corr.get("disparate_impact_ratio")),
                        _fmt(corr.get("statistical_parity_difference")),
                        _fmt(corr.get("equal_opportunity_difference")),
                        "Yes" if m.get("flagged") else "No",
                    ]
                )

            col_widths = [3.5 * cm] + [2.2 * cm] * 7
            metrics_table = Table(rows, colWidths=col_widths)
            metrics_table.setStyle(
                TableStyle(
                    [
                        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4A90D9")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F4FA")]),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]
                )
            )
            story.append(metrics_table)
        else:
            story.append(_body("No bias metrics available."))

        story.append(Spacer(1, 0.6 * cm))

        # ---- Plain-language explanations ---------------------------------
        if explanations_data:
            story.append(_h2("Plain-Language Explanations"))
            story.append(Spacer(1, 0.2 * cm))

            for exp in explanations_data:
                attr = exp.get("attribute", "Unknown attribute")
                story.append(_body(f"<b>Attribute: {attr}</b>"))

                disadvantaged = exp.get("disadvantaged_group", "")
                if disadvantaged:
                    story.append(_body(f"<i>Disadvantaged group:</i> {disadvantaged}"))

                explanation_text = exp.get("explanation", "")
                if explanation_text:
                    story.append(_body(explanation_text))

                impact = exp.get("real_world_impact", "")
                if impact:
                    story.append(_body(f"<i>Real-world impact:</i> {impact}"))

                if exp.get("is_fallback"):
                    story.append(
                        _body(
                            "<i>(This explanation was generated from a template "
                            "because the AI service was unavailable.)</i>"
                        )
                    )

                story.append(Spacer(1, 0.3 * cm))

        # ---- Build PDF ---------------------------------------------------
        doc.build(story)
        return buf.getvalue()
