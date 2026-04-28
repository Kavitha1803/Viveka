"""
UploadService — validates, parses, and stores an uploaded CSV file.

Why this service exists
-----------------------
In Viveka's architecture, every piece of business logic lives in a *service*
class, not in the route handler. The route's only job is to accept an HTTP
request and return an HTTP response. The service's job is to do the actual
work: validate the file, parse it, persist it, and return structured data.

This separation matters for two reasons:
1. **Testability** — you can unit-test UploadService directly without spinning
   up an HTTP server. Just pass it a mock UploadFile and assert on the result.
2. **Reusability** — if a future route (e.g. a batch-upload endpoint) needs the
   same validation logic, it can import and call UploadService without
   duplicating code.

What this service does, step by step
-------------------------------------
1. Validates the file extension and MIME type (must be CSV).
2. Reads the raw bytes and checks the file size (≤ 200 MB).
3. Parses the bytes with pandas to confirm the file is a valid CSV.
4. Validates minimum dataset dimensions (≥ 2 columns, ≥ 10 rows).
5. Generates a UUID to uniquely identify this upload session.
6. Persists the file to a session-scoped temp directory.
7. Returns an UploadResponse with column metadata and row/column counts.

Where it fits in the Viveka workflow
--------------------------------------
  Upload → [UploadService stores original.csv] → Analyze → Explain → Correct → Export

All subsequent services (BiasDetectionService, BiasCorrectionService, etc.)
read from the session directory that UploadService creates here.
"""

import io
import os
import uuid

import pandas as pd
from fastapi import HTTPException, UploadFile

from app.core.config import TEMP_DIR
from app.models.schemas import ColumnInfo, UploadResponse

_REAL_TEMP_DIR = os.path.realpath(TEMP_DIR)

# Maximum allowed file size: 200 MB expressed in bytes.
MAX_FILE_SIZE = 200 * 1024 * 1024

# Accepted MIME types and file extensions.
ALLOWED_CONTENT_TYPES = {"text/csv", "application/csv", "application/vnd.ms-excel"}
ALLOWED_EXTENSION = ".csv"


class UploadService:
    """Handles validation, parsing, and storage of an uploaded CSV file."""

    async def process_upload(self, file: UploadFile) -> UploadResponse:
        """
        Validate, parse, and persist an uploaded CSV file.

        Parameters
        ----------
        file : UploadFile
            The multipart file object provided by FastAPI from the POST /upload
            request. Contains the filename, content_type, and an async read()
            method to stream the raw bytes.

        Returns
        -------
        UploadResponse
            A Pydantic model containing the session's dataset_id, a list of
            ColumnInfo entries (one per column), and the row/column counts.

        Raises
        ------
        HTTPException(400)
            On any validation failure: wrong file type, file too large,
            unparseable CSV, or insufficient rows/columns.
        """
        # ------------------------------------------------------------------
        # Step 1: Validate file extension and MIME type
        # ------------------------------------------------------------------
        # We check both the extension (from the filename) and the MIME type
        # (from the Content-Type header). Checking only one is not enough —
        # a user could rename a .jpg to .csv, or a browser might send the
        # wrong Content-Type for a valid CSV.
        filename = file.filename or ""
        ext = os.path.splitext(filename)[1].lower()

        content_type = (file.content_type or "").lower().split(";")[0].strip()

        if ext != ALLOWED_EXTENSION or content_type not in ALLOWED_CONTENT_TYPES:
            # Use the extension in the error message so the user knows exactly
            # what was wrong with their file.
            display_ext = ext if ext else "(no extension)"
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file format '{display_ext}'. Please upload a CSV file.",
            )

        # ------------------------------------------------------------------
        # Step 2: Read bytes and validate file size
        # ------------------------------------------------------------------
        # We read the entire file into memory here. For a 200 MB limit this is
        # acceptable; a production system might use streaming chunked reads, but
        # for Viveka's MVP the simplicity of in-memory processing is preferred.
        raw_bytes = await file.read()
        size_bytes = len(raw_bytes)

        if size_bytes > MAX_FILE_SIZE:
            size_mb = size_bytes / (1024 * 1024)
            raise HTTPException(
                status_code=400,
                detail=f"File size {size_mb:.1f} MB exceeds the 200 MB limit.",
            )

        # ------------------------------------------------------------------
        # Step 3: Parse with pandas
        # ------------------------------------------------------------------
        # io.BytesIO wraps the raw bytes in a file-like object so pandas can
        # read them without writing anything to disk first. If the file is not
        # a valid CSV (e.g. it's a binary file with a .csv extension), pandas
        # will raise an exception which we catch and convert to a 400 error.
        try:
            df = pd.read_csv(io.BytesIO(raw_bytes))
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Could not parse CSV file. Please check the file format.",
            )

        # ------------------------------------------------------------------
        # Step 4: Validate minimum dimensions
        # ------------------------------------------------------------------
        # Viveka's bias analysis requires at least one protected attribute
        # column and one label column (hence ≥ 2 columns), and AIF360 needs
        # enough rows to compute meaningful statistics (hence ≥ 10 rows).
        n_cols = len(df.columns)
        if n_cols < 2:
            raise HTTPException(
                status_code=400,
                detail=f"Dataset must have at least 2 columns. Found {n_cols}.",
            )

        n_rows = len(df)
        if n_rows < 10:
            raise HTTPException(
                status_code=400,
                detail=f"Dataset must have at least 10 rows. Found {n_rows}.",
            )

        # ------------------------------------------------------------------
        # Step 5: Generate a unique session ID
        # ------------------------------------------------------------------
        # UUID4 is randomly generated, making collisions astronomically
        # unlikely. This ID is the key that ties together all artifacts for
        # this upload session: the original CSV, cached metrics, corrected
        # datasets, and the final PDF report.
        dataset_id = str(uuid.uuid4())

        # ------------------------------------------------------------------
        # Step 6: Persist the file to session-scoped temp storage
        # ------------------------------------------------------------------
        # Each session gets its own subdirectory under TEMP_DIR. This isolation
        # ensures that two concurrent uploads never interfere with each other,
        # and makes session cleanup trivial (just delete the directory).
        # We also verify the resolved path stays within TEMP_DIR as a defence-
        # in-depth measure (UUID4 values are safe, but belt-and-suspenders).
        session_dir = os.path.join(TEMP_DIR, dataset_id)
        resolved_dir = os.path.realpath(session_dir)
        if not resolved_dir.startswith(_REAL_TEMP_DIR + os.sep):
            raise HTTPException(status_code=400, detail="Invalid dataset identifier.")
        os.makedirs(resolved_dir, exist_ok=True)

        output_path = os.path.join(resolved_dir, "original.csv")
        with open(output_path, "wb") as f:
            f.write(raw_bytes)

        # ------------------------------------------------------------------
        # Step 7: Build and return the response
        # ------------------------------------------------------------------
        # pandas infers a dtype for each column during read_csv. We convert
        # that dtype to a string (e.g. "int64", "float64", "object") so it
        # can be serialised to JSON and displayed in the frontend's column
        # picker. The frontend uses this to give users a hint about each
        # column's data type when selecting protected attributes.
        columns = [
            ColumnInfo(name=col, dtype=str(df[col].dtype))
            for col in df.columns
        ]

        return UploadResponse(
            dataset_id=dataset_id,
            columns=columns,
            row_count=n_rows,
            col_count=n_cols,
        )
