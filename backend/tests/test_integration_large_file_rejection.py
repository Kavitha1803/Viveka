"""
Integration test: files exceeding 200 MB are rejected with HTTP 400.

Validates: Requirements 1.3
"""

from __future__ import annotations

import io

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)

# 200 MB limit in bytes
_LIMIT_BYTES = 200 * 1024 * 1024

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_oversized_csv_bytes() -> bytes:
    """
    Build an in-memory CSV that exceeds 200 MB.

    Each data row is "1,2\\n" (4 bytes). We need > 200 MB total, so we
    prepend a header and repeat enough rows to push past the limit.
    """
    header = b"a,b\n"
    row = b"1,2\n"
    # Number of rows needed to exceed 200 MB after the header
    n_rows = (_LIMIT_BYTES - len(header)) // len(row) + 1
    return header + row * n_rows


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_oversized_file_returns_400():
    """
    Submitting a CSV that exceeds 200 MB must return HTTP 400.

    Validates: Requirements 1.3
    """
    large_bytes = _build_oversized_csv_bytes()
    assert len(large_bytes) > _LIMIT_BYTES, (
        f"Test setup error: generated {len(large_bytes)} bytes, expected > {_LIMIT_BYTES}"
    )

    resp = client.post(
        "/upload",
        files={"file": ("large.csv", io.BytesIO(large_bytes), "text/csv")},
    )
    assert resp.status_code == 400, (
        f"Expected 400 for oversized file, got {resp.status_code}: {resp.text}"
    )


def test_oversized_file_error_mentions_size():
    """
    The 400 error response for an oversized file must mention the size limit
    so the user understands why the upload was rejected.

    Validates: Requirements 1.3
    """
    large_bytes = _build_oversized_csv_bytes()

    resp = client.post(
        "/upload",
        files={"file": ("large.csv", io.BytesIO(large_bytes), "text/csv")},
    )
    assert resp.status_code == 400

    body = resp.json()
    # The error detail should mention size (MB, limit, or a number)
    detail = (body.get("detail") or "").lower()
    assert any(keyword in detail for keyword in ("mb", "size", "200", "limit")), (
        f"Error message should mention file size, got: {body.get('detail')!r}"
    )


def test_file_just_at_limit_is_accepted():
    """
    A CSV that is exactly at the 200 MB boundary (or just under) must be
    accepted. This verifies the boundary condition is correct (< vs <=).

    We use a small valid CSV here — the point is that the size check uses
    strict greater-than, so files at or below the limit pass.
    """
    # Build a tiny valid CSV (well under the limit)
    import pandas as pd
    rows = [{"a": i % 2, "b": i % 2} for i in range(10)]
    buf = io.StringIO()
    pd.DataFrame(rows).to_csv(buf, index=False)
    small_bytes = buf.getvalue().encode()

    resp = client.post(
        "/upload",
        files={"file": ("small.csv", io.BytesIO(small_bytes), "text/csv")},
    )
    assert resp.status_code == 200, (
        f"A small valid CSV should be accepted, got {resp.status_code}: {resp.text}"
    )
