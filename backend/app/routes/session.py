import shutil

from fastapi import APIRouter
from fastapi.responses import Response

from app.services.session_utils import validate_session_path

router = APIRouter()


@router.delete("/session/{dataset_id}", status_code=204)
def delete_session(dataset_id: str):
    # validate_session_path raises 404 if the directory doesn't exist or if
    # the dataset_id contains path traversal sequences (e.g. "../").
    session_dir = validate_session_path(dataset_id)
    shutil.rmtree(session_dir)
    return Response(status_code=204)
