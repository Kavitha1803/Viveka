"""
Upload route — exposes POST /upload to the outside world.

Why this file exists
--------------------
In FastAPI, an `APIRouter` is a mini-application that groups related routes.
We define one router per feature area (upload, analyze, explain, correct,
report, session) and register them all in main.py. This keeps main.py clean
and makes it easy to find the code for any given endpoint.

This module's only responsibility is the HTTP layer:
- Declare the route path and HTTP method.
- Describe the expected request shape (multipart file upload).
- Declare the response model so FastAPI can validate and document it.
- Delegate all business logic to UploadService.

The UploadService raises HTTPException on any validation failure, and FastAPI
automatically converts those into the correct HTTP error responses — so this
route doesn't need any try/except blocks.
"""

from fastapi import APIRouter, File, UploadFile

from app.models.schemas import UploadResponse
from app.services.upload_service import UploadService

# APIRouter is FastAPI's way of grouping routes. Think of it like a Blueprint
# in Flask. The prefix and tags are optional here because /upload is a
# top-level path, but tags make the auto-generated API docs (at /docs) easier
# to navigate.
router = APIRouter(tags=["upload"])


@router.post("/upload", response_model=UploadResponse)
async def upload_file(file: UploadFile = File(...)) -> UploadResponse:
    """
    Accept a CSV file upload and return column metadata for the dataset.

    This is the entry point for the entire Viveka workflow. The frontend
    sends a multipart/form-data POST request with the CSV file attached as
    the `file` field. FastAPI automatically parses the multipart body and
    provides an `UploadFile` object.

    The route delegates all validation and storage to `UploadService`. On
    success it returns an `UploadResponse` containing:
    - `dataset_id`: a UUID string the frontend must pass to all subsequent
      API calls to identify this session.
    - `columns`: a list of column names and their inferred pandas dtypes,
      used by the frontend to populate the protected-attribute selector.
    - `row_count` / `col_count`: basic size information for display.

    On failure, `UploadService` raises an `HTTPException(400)` which FastAPI
    propagates directly to the client — no extra error handling needed here.
    """
    service = UploadService()
    return await service.process_upload(file)
