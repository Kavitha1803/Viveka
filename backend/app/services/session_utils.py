"""
Shared session path validation utility for Viveka services.

Provides `_validate_session_path` which:
1. Constructs the path `os.path.join(TEMP_DIR, dataset_id)`
2. Resolves it with `os.path.realpath()` to eliminate `../` traversal
3. Checks the resolved path starts with `os.path.realpath(TEMP_DIR)`
4. Raises HTTPException 404 if the directory doesn't exist
5. Returns the validated, resolved path
"""

import os

from fastapi import HTTPException

from app.core.config import TEMP_DIR

_REAL_TEMP_DIR = os.path.realpath(TEMP_DIR)


def validate_session_path(dataset_id: str) -> str:
    """
    Validate that `dataset_id` maps to an existing session directory under
    TEMP_DIR, with protection against path traversal attacks.

    Parameters
    ----------
    dataset_id : str
        The session identifier (expected to be a UUID4 string).

    Returns
    -------
    str
        The resolved, validated absolute path to the session directory.

    Raises
    ------
    HTTPException(404)
        If the resolved path escapes TEMP_DIR (path traversal attempt) or
        if the session directory does not exist.
    """
    candidate = os.path.join(TEMP_DIR, dataset_id)
    resolved = os.path.realpath(candidate)

    # Guard against path traversal: the resolved path must be a child of TEMP_DIR.
    if not resolved.startswith(_REAL_TEMP_DIR + os.sep) and resolved != _REAL_TEMP_DIR:
        raise HTTPException(
            status_code=404,
            detail=f"Dataset '{dataset_id}' not found. Please re-upload your file.",
        )

    if not os.path.isdir(resolved):
        raise HTTPException(
            status_code=404,
            detail=f"Dataset '{dataset_id}' not found. Please re-upload your file.",
        )

    return resolved
