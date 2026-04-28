"""
Re-exports error-related response schemas for convenient import in route files.

Why this file exists
--------------------
Route files deal with two kinds of schemas: domain-specific ones (e.g.
UploadResponse, AnalyzeResponse) and the generic ErrorResponse that every
route can return. Importing ErrorResponse directly from schemas.py works
fine, but having a dedicated responses.py module makes the intent clearer:
"this is the error contract for the HTTP layer." Route files can then do:

    from app.models.responses import ErrorResponse

instead of reaching into the full schemas module for a single class.
"""

from app.models.schemas import ErrorResponse  # noqa: F401 — re-exported intentionally

__all__ = ["ErrorResponse"]
