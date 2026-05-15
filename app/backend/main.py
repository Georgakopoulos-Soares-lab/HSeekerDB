"""
backend/main.py
================
FastAPI application entry point.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routers import regions, assemblies, stats, sequences, search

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

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",   # Vite dev server
        "http://localhost:3000",   # alternate dev port
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(regions.router,    prefix="/api/v1/regions")
app.include_router(assemblies.router, prefix="/api/v1/assemblies")
app.include_router(stats.router,      prefix="/api/v1/stats")
app.include_router(sequences.router,  prefix="/api/v1/sequences")
app.include_router(search.router,     prefix="/api/v1/search")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "version": "1.0.0"}
