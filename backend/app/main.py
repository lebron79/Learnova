from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.leaderboard_service import seed_canonical_topics_if_empty
from app.routers import auth as auth_router
from app.routers import documents as documents_router
from app.routers import repositories as repositories_router
from app.routers import search as search_router
from app.routers import concepts as concepts_router
from app.routers import study as study_router
from app.routers import exams as exams_router
from app.routers import leaderboards as leaderboards_router
from app.routers import performance as performance_router
from app.routers import admin as admin_router

_log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from app.services.pipeline_status import probe_pdf_pipeline_status

        pipe = probe_pdf_pipeline_status()
        surya_on = pipe.get("surya_layout_enabled") and pipe.get("surya_importable")
        _log.info(
            "PDF pipeline: OCR=%s (%s) | Surya=%s | bitmap_fallback=on",
            "ready" if pipe["ocr_ready"] else "off",
            pipe["ocr_engine"],
            "on" if surya_on else "off (disabled or unavailable)",
        )
        for note in pipe.get("notes", []):
            _log.info("PDF pipeline note: %s", note)
    except Exception as exc:
        _log.warning("PDF pipeline status check failed: %s", exc)

    try:
        async with AsyncSessionLocal() as session:
            n = await seed_canonical_topics_if_empty(session)
            if n:
                await session.commit()
    except Exception as exc:
        _log.warning("Canonical topic startup seed skipped: %s", exc)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# ── CORS ───────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(auth_router.router, prefix="/api/v1")
app.include_router(documents_router.router, prefix="/api/v1")
app.include_router(repositories_router.router, prefix="/api/v1")
app.include_router(search_router.router, prefix="/api/v1")
app.include_router(concepts_router.router, prefix="/api/v1")
app.include_router(study_router.router, prefix="/api/v1")
app.include_router(exams_router.router, prefix="/api/v1")
app.include_router(leaderboards_router.router, prefix="/api/v1")
app.include_router(performance_router.router, prefix="/api/v1")
app.include_router(admin_router.router, prefix="/api/v1")


@app.get("/api/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "version": settings.APP_VERSION}


def _cors_headers_for_request(request: Request) -> dict[str, str]:
    origin = request.headers.get("origin")
    if origin and origin in settings.ALLOWED_ORIGINS:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return {}


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers={**_cors_headers_for_request(request), **(exc.headers or {})},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
        headers=_cors_headers_for_request(request),
    )


# ── Global exception handler (ensures CORS headers on 500 errors) ──────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    _log.exception("Unhandled error on %s %s", request.method, request.url.path)
    detail = str(exc) if settings.DEBUG else "Internal server error"
    return JSONResponse(
        status_code=500,
        content={"detail": detail},
        headers=_cors_headers_for_request(request),
    )
