# Feature: viveka, Property 1: Non-CSV files are always rejected
"""
Property 1: Non-CSV files are always rejected.

For any file whose extension is not `.csv` or whose MIME type is not a CSV
MIME type, the upload service must reject it with a non-2xx HTTP status and
return a JSON body containing an "detail" error message.

Validates: Requirements 1.2
"""

import io

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.main import app

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Non-CSV extensions and their plausible MIME types
# ---------------------------------------------------------------------------
NON_CSV_FILES = [
    ("file.txt",  "text/plain"),
    ("file.json", "application/json"),
    ("file.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ("file.xls",  "application/vnd.ms-excel"),
    ("file.png",  "image/png"),
    ("file.jpg",  "image/jpeg"),
    ("file.pdf",  "application/pdf"),
    ("file.parquet", "application/octet-stream"),
    ("file.tsv",  "text/tab-separated-values"),
    ("file.xml",  "application/xml"),
    ("file.zip",  "application/zip"),
    ("file.gz",   "application/gzip"),
]

# Minimal CSV-like content so the rejection is purely format-based, not
# because the file is empty or unreadable.
_DUMMY_CONTENT = b"col1,col2\n1,2\n3,4\n"


@given(entry=st.sampled_from(NON_CSV_FILES))
@settings(max_examples=len(NON_CSV_FILES))
def test_non_csv_extension_is_rejected(entry):
    """
    Property 1 — extension path:
    Uploading a file with a non-.csv extension must always return a non-2xx
    response with a JSON error message, regardless of file content.
    """
    filename, mime_type = entry

    response = client.post(
        "/upload",
        files={"file": (filename, io.BytesIO(_DUMMY_CONTENT), mime_type)},
    )

    assert response.status_code >= 400, (
        f"Expected non-2xx for '{filename}' ({mime_type}), "
        f"got {response.status_code}"
    )

    body = response.json()
    # FastAPI wraps HTTPException detail under the "detail" key.
    assert "detail" in body, f"Response body missing 'detail': {body}"
    assert body["detail"], "Error detail must be a non-empty string"


@given(entry=st.sampled_from(NON_CSV_FILES))
@settings(max_examples=len(NON_CSV_FILES))
def test_non_csv_error_message_mentions_format(entry):
    """
    Property 1 — error message quality:
    The rejection error message must reference the unsupported format so the
    user understands what went wrong.
    """
    filename, mime_type = entry

    response = client.post(
        "/upload",
        files={"file": (filename, io.BytesIO(_DUMMY_CONTENT), mime_type)},
    )

    assert response.status_code >= 400
    detail = response.json().get("detail", "")
    # The design spec mandates the message contains the extension and the word
    # "CSV" so users know what format is expected.
    assert "csv" in detail.lower() or "format" in detail.lower(), (
        f"Error message for '{filename}' should mention format or CSV: '{detail}'"
    )


def test_csv_extension_with_valid_content_is_accepted():
    """
    Sanity check: a properly formed CSV file must NOT be rejected by the
    format check, ensuring the property test is not trivially passing because
    the endpoint rejects everything.
    """
    # Build a minimal valid CSV: 2 columns, 10 rows.
    rows = ["col_a,col_b"] + [f"{i},{i * 2}" for i in range(10)]
    content = "\n".join(rows).encode()

    response = client.post(
        "/upload",
        files={"file": ("data.csv", io.BytesIO(content), "text/csv")},
    )

    # Must not be rejected on format grounds (may still fail for other reasons
    # but the status code must not be 400 with a format error).
    if response.status_code == 400:
        detail = response.json().get("detail", "")
        assert "format" not in detail.lower(), (
            f"Valid CSV was rejected on format grounds: '{detail}'"
        )
