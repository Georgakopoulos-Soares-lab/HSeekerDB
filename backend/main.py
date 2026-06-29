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

# OpenAPI tag groups — ordered as they appear in Swagger UI / ReDoc, each with a
# description so the interactive docs are self-explanatory for external users.
TAGS_METADATA = [
    {
        "name": "stats",
        "description": (
            "Global and aggregate analytics: dataset-wide counts, arm/spacer-length "
            "distributions, GA/CT composition bins, and per-domain coverage statistics."
        ),
    },
    {
        "name": "assemblies",
        "description": (
            "Genome assembly metadata, taxonomy, and per-assembly site statistics. "
            "Includes cascading taxonomy lookups (`/taxonomy/values`, `/taxonomy/summary`, "
            "`/taxonomy/tree`) powering the taxonomic browser and drill-down treemap."
        ),
    },
    {
        "name": "regions",
        "description": (
            "Retrieve individual H-DNA candidate sites (mirror repeats) by assembly, "
            "sequence, and coordinate range. Cursor-paginated for stable streaming over "
            "the full 1.08-billion-row table."
        ),
    },
    {
        "name": "sequences",
        "description": (
            "Sequence-level analysis: motif-frequency ranking, position weight matrices "
            "for sequence logos, and per-field motif search with streaming export."
        ),
    },
    {
        "name": "search",
        "description": (
            "Multi-field advanced search across all sites with include/exclude filters "
            "and taxonomy constraints, plus streaming bulk export "
            "(TSV / BED / BED6 / FASTA / GFF3, optional gzip)."
        ),
    },
    {
        "name": "scoring",
        "description": (
            "On-demand triplex re-scoring of result sets with three independent engines "
            "(HSeeker, Triplexator, and the Bioconductor *triplex* package) for "
            "cross-tool validation of predicted H-DNA potential."
        ),
    },
    {"name": "health", "description": "Liveness probe for monitoring and load balancers."},
]

DESCRIPTION = """
**HSeekerDB** is a free, open-access database for systematic exploration of
**H-DNA-forming sequences** (intramolecular triplex DNA) across organismal genomes.

H-DNA forms when a homopurine/homopyrimidine **mirror repeat** folds into an
intramolecular triplex via Hoogsteen base pairing. HSeekerDB catalogs predicted
mirror-repeat loci genome-wide across the tree of life and distinguishes sequences
with strong H-DNA-forming potential (**perfect repeats**) from the broader mirror-repeat
class.

### Using this API
* All endpoints are read-only `GET` (search/scoring use `POST` for structured bodies).
* Base path: **`/api/v1`**. Responses are JSON unless an export format is requested.
* List endpoints use `limit`/`offset`; site rows use **keyset (cursor) pagination**
  (`cursor` = last `id` seen) so full-table scans stream without offset blow-up.
* Bulk export streams TSV / BED / BED6 / FASTA / GFF3 with optional gzip.

### Data model
Each site is a mirror repeat described by its left/right arms, an optional spacer,
the full sequence, arm/total lengths, base composition (`ga_pct`, `ct_pct`), and a
`mirror_identity` score (90–100); `is_perfect` flags 100%-identity repeats. Every
assembly carries full NCBI taxonomic lineage (domain → species).

### License
Data and content are released under **CC BY-SA 4.0**.
""".strip()

app = FastAPI(
    title="HSeekerDB API",
    version="1.0.0",
    summary="REST API for the HSeekerDB H-DNA / mirror-repeat genomic database.",
    description=DESCRIPTION,
    openapi_tags=TAGS_METADATA,
    contact={
        "name": "Georgakopoulos-Soares Lab, University of Texas at Austin",
        "url": "https://www.georgakopoulos-soares-lab.com/",
    },
    license_info={
        "name": "CC BY-SA 4.0",
        "url": "https://creativecommons.org/licenses/by-sa/4.0/",
    },
    servers=[
        {"url": "https://hdnadb.com", "description": "Production"},
        {"url": "http://127.0.0.1:8000", "description": "Local development"},
    ],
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
