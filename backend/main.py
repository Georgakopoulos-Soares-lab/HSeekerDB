"""
backend/main.py
================
FastAPI application entry point.

Serves the REST API on /api/v1/* and (when frontend/dist/ exists) serves the
compiled Vite frontend for all other routes. This single app works for both
development and production — use `backend.main:app` or `backend.production:app`
(production re-exports the same app).

Frontend serving design:
  - A single catch-all GET route handles ALL non-API requests.
  - If the frontend has been built (dist/ exists), it serves static assets
    (JS, CSS, favicon, etc.) by exact file match, then falls back to index.html
    for SPA client-side routing.
  - No StaticFiles mount at import time — avoids race conditions where the
    frontend build finishes after the backend starts.
  - The path check happens per-request, so the frontend can be (re)built at
    any time without restarting the backend.
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend.config import settings
from backend.routers import regions, assemblies, stats, sequences, search, scoring

app = FastAPI(
    title="HDNAdb API",
    version="1.0.0",
    description=(
        "REST API for querying the H-DNA mirror repeat genomic sites database. "
        "89M+ sites across multiple assemblies."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

# Same-origin in production (backend serves the SPA), so CORS mainly matters for
# the Vite dev server. Extra prod origins can be added via the CORS_ORIGINS env var.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",   # Vite dev server
        "http://localhost:3000",   # alternate dev port
        "https://hdnadb.com",      # production
        *settings.extra_cors_origins,
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(regions.router,    prefix="/api/v1/regions")
app.include_router(assemblies.router, prefix="/api/v1/assemblies")
app.include_router(stats.router,      prefix="/api/v1/stats")
app.include_router(sequences.router,  prefix="/api/v1/sequences")
app.include_router(search.router,     prefix="/api/v1/search")
app.include_router(scoring.router,    prefix="/api/v1/scoring")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "version": "1.0.0"}


# ── Frontend static file serving (compiled Vite build) ──────────────────────
# Single catch-all route for the entire SPA. API routes (/api/v1/*, /health,
# /docs, /redoc, /openapi.json) are registered above and take priority.
# This route handles:
#   - Static assets: /assets/*.js, /assets/*.css, /favicon.svg, /icons.svg
#   - SPA fallback: everything else → index.html
# No StaticFiles mount — avoids import-time race with frontend build.

_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


@app.get("/{full_path:path}", include_in_schema=False)
def serve_frontend(full_path: str):
    if not _DIST.exists():
        raise HTTPException(status_code=404, detail="Frontend not built — run `npm run build` in app/frontend/")

    # 1. Try exact file match (e.g. /assets/index-abc123.js, /favicon.svg)
    requested = (_DIST / full_path).resolve()
    try:
        requested.relative_to(_DIST)
    except ValueError:
        raise HTTPException(status_code=404)
    if requested.is_file():
        return FileResponse(str(requested), headers={"Cache-Control": "public, max-age=31536000, immutable"})

    # 2. SPA fallback — everything else serves index.html
    index = _DIST / "index.html"
    if index.exists():
        return FileResponse(str(index))

    raise HTTPException(status_code=404, detail="Frontend not built")
