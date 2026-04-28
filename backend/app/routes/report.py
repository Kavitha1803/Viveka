"""
Report routes — exposes GET /report/csv/{dataset_id} and GET /report/pdf/{dataset_id}.

Both endpoints delegate to ReportService and return a StreamingResponse so
file transfer begins immediately without buffering the entire file in memory.
A 404 is returned if the dataset is not found (raised by the service).
"""

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.services.report_service import ReportService

router = APIRouter(tags=["report"])


@router.get("/report/csv/{dataset_id}")
def download_csv(dataset_id: str, algorithm: str = "reweighing") -> StreamingResponse:
    """
    Stream the corrected CSV for the given dataset.

    Query parameter:
        algorithm: bias correction algorithm used (default: "reweighing").
                   Accepted values: "reweighing", "disparate_impact_remover".

    Returns 404 if the dataset or corrected CSV is not found.
    """
    service = ReportService()
    return service.stream_csv(dataset_id, algorithm)


@router.get("/report/pdf/{dataset_id}")
def download_pdf(dataset_id: str) -> StreamingResponse:
    """
    Generate and stream a PDF bias report for the given dataset.

    Returns 404 if the dataset is not found.
    Returns 500 if PDF generation fails (temp files are preserved).
    """
    service = ReportService()
    return service.stream_pdf(dataset_id)
