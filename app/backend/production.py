"""
Production ASGI entry point.

This wraps the API app and serves the compiled Vite frontend from
frontend/dist when that directory is present.
"""
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.main import app


DIST_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"
ASSETS_DIR = DIST_DIR / "assets"

if ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def serve_frontend(path: str):
    if not DIST_DIR.exists():
        raise HTTPException(status_code=404)

    requested = (DIST_DIR / path).resolve()
    if requested.is_file() and DIST_DIR in requested.parents:
        return FileResponse(requested)

    index = DIST_DIR / "index.html"
    if index.exists():
        return FileResponse(index)

    raise HTTPException(status_code=404)
