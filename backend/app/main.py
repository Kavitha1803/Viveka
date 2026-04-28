import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

app = FastAPI(title="Viveka", version="0.1.0")

# Allow all origins in development so the React dev server (port 3000)
# can reach the FastAPI backend (port 8000) without CORS errors.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler: log the full traceback server-side, return a safe
    generic message to the client so internal details are never exposed."""
    logger.exception("Unhandled exception on %s %s", request.method, request.url)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": None},
    )


# ---------------------------------------------------------------------------
# Route includes — uncomment each section as the corresponding module is built
# ---------------------------------------------------------------------------
from app.routes import upload
app.include_router(upload.router)

from app.routes import analyze
app.include_router(analyze.router)

from app.routes import explain
app.include_router(explain.router)

from app.routes import correct
app.include_router(correct.router)

from app.routes import report
app.include_router(report.router)

from app.routes import session
app.include_router(session.router)
