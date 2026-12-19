"""KrishiMitra - AI crop health assistant for small farmers.

Run locally:
    uvicorn app.main:app --reload
Then open http://localhost:8000  (API docs: http://localhost:8000/docs)
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import database
from app.config import settings
from app.routers import dashboard, meta, optimizer, predict, weather
from app.services.classifier import classifier

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("krishimitra")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Runs once at startup
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    database.init_db()
    classifier.load()
    log.info("KrishiMitra started. Model mode: %s", classifier.status()["mode"])
    yield


app = FastAPI(
    title="KrishiMitra API",
    description="Crop disease detection, treatment advice (English/Tamil), weather disease "
                "risk, water and fertilizer optimizer, and a farm dashboard.",
    version=settings.version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- Always serve the newest web app files ----------------------------------------
# Without this, browsers may reuse old CSS/JS from their cache after a new deploy,
# which mixes new HTML with old code. "no-cache" makes the browser check with the
# server first (a quick ETag check, so it stays fast).
@app.middleware("http")
async def no_stale_frontend(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith(("/api/", "/uploads/")):
        response.headers["Cache-Control"] = "no-cache"
    return response


# ---- Friendly, consistent error responses: {"detail": "..."} ---------------
@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    messages = []
    for err in exc.errors():
        field = ".".join(str(x) for x in err.get("loc", []) if x not in ("body", "query", "form"))
        messages.append(f"{field}: {err.get('msg')}" if field else str(err.get("msg")))
    return JSONResponse(status_code=422, content={"detail": "; ".join(messages)})


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception):
    log.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500,
                        content={"detail": "Something went wrong on the server. Please try again."})


# ---- API routes --------------------------------------------------------------
app.include_router(meta.router)
app.include_router(predict.router)
app.include_router(weather.router)
app.include_router(optimizer.router)
app.include_router(dashboard.router)

# ---- Static files: scan thumbnails + the web app -------------------------------
settings.upload_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")

if (settings.frontend_dir / "index.html").exists():
    # Mounted last so /api/* routes take priority
    app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
else:
    @app.get("/", include_in_schema=False)
    def root():
        return {"app": settings.app_name, "message": "API is running. Frontend not built yet.",
                "docs": "/docs"}
