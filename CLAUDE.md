# HDNAdb — Claude Code Reference

## Project Overview

HDNAdb (public name **HSeekerDB**) is a genomic database and web app for exploring H-DNA (triplex DNA) mirror-repeat sites. The current dataset (Oct-2026 export) holds **622,480,159 sites** across **173,551 assemblies** (NCBI GCA/GCF), 2.85M sequences, with per-assembly and global pre-aggregated cache tables. The stack: DuckDB 0.10.3 (OLAP backend) + FastAPI + React 19 + Vite.

**Production URL:** `https://hdnadb.com` (Cloudflare tunnel → local uvicorn on port 8000)

---

## Critical: Active Code Location

**The active code is at the repo ROOT — not in `app/`.**

`git status` shows `app/backend/` and `app/frontend/` as deleted and the root `backend/`/`frontend/` as untracked. Ignore this. Always work in:
- `backend/` — FastAPI app
- `frontend/` — Vite + React + TypeScript
- `pipeline/` — DuckDB ingest/enrichment scripts
- `data/db/hdnadb.duckdb` — the live database (gitignored, never commit)

---

## Dev Commands

```bash
# Backend (FastAPI, port 8000)
uvicorn backend.main:app --reload            # from repo root

# Frontend dev server (port 5173, proxies /api → port 8000)
cd frontend && npm run dev

# Frontend production build
cd frontend && npm run build                 # output: frontend/dist/

# Run tests
pytest                                       # from repo root

# Pipeline: full ingest from TSV
uv run --python 3.11 --with 'duckdb==0.10.3' python pipeline/ingest_hdna_2026.py build   # current dataset build (see pipeline/ingest_hdna_2026.py docstring)
python -m pipeline.enrich_assemblies        # NCBI metadata
```

Frontend preview server config: `.claude/launch.json` → `npm --prefix frontend run dev`

Backend serves the compiled frontend at all non-API routes (catch-all `/{full_path:path}` in `backend/main.py:74`). No StaticFiles mount — the dist/ check is per-request.

---

## Database Schema

Live DB: `hdnadb_extractions.duckdb` (path from `DUCKDB_PATH`; prod `/data/hdnadb_extractions.duckdb` on the Railway volume). Read-only in the API; written only by the pipeline, with **duckdb==0.10.3** (a newer DuckDB writes a format 0.10.3 cannot open).
Current DDL: [`pipeline/schema_current.sql`](pipeline/schema_current.sql) (generated from the live file). `pipeline/schema.sql` is the **legacy** pre-June-2026 model (`is_hdna`, `arm_sequence`, …) kept only for `pipeline/ingest.py` — do not use it to reason about the deployed DB.

### `hdna_sites` — 622,480,159 rows (core table; every row is a mirror repeat)

| Column | Type | Notes |
|---|---|---|
| `id` | UINTEGER | Dense 1..N row number (cursor-pagination key; no PK constraint) |
| `assembly_acc` | VARCHAR | e.g. `GCA_000003025.7`; rows are **clustered by assembly** → `assembly_acc = ?` prunes via zone maps |
| `seq_id` | VARCHAR | NCBI sequence accession, e.g. `CM000812.6` |
| `start` / `end` | UINTEGER | **RESERVED WORDS: always quote `"start"`, `"end"`** |
| `left_arm` / `right_arm` | VARCHAR | Arm sequences (stored lowercase) |
| `arm_length` | USMALLINT | 10–2000 bp |
| `spacer_sequence` | VARCHAR | NULL when the source value was `.` |
| `spacer_length` | UTINYINT | 0–10 |
| `full_sequence` | VARCHAR | Complete site sequence |
| `total_length` | USMALLINT | Total site length |
| `ga_pct` / `ct_pct` | FLOAT | Composition, **0–100** |
| `mirror_identity` | FLOAT | % identity between arms |
| `is_perfect` | BOOLEAN | 100%-identity mirror repeat (12,687 rows) |

### Other tables
- `assembly_metadata` — 195,246 rows: NCBI metadata + 8 taxonomic ranks (`domain`…`species`; `class`/`order` are reserved → quote). **Contains ~21.7K assemblies with no sites in the current data (orphans).**
- `assembly_stats_cache` — 173,551 rows: per-assembly `total_sites`, `perfect_sites`, `unique_chromosomes`. This is the authoritative list of assemblies that *have* sites.
- `assemblies` (accession list), `global_stats_cache` (1 row), `arm_length_dist_cache`, `spacer_length_dist_cache`, `proportion_dist_cache`.
- There is **no** `hdna_density_windows` / `chromosomes` table and **no** `is_hdna` column in the current DB.

### Cache files beside the DB (keyed on the directory, NOT the DB file)
`<db dir>/taxonomy_tree.json` and `<db dir>/coverage_stats.json`. They go stale after a DB swap — regenerate (see DEPLOY.md "Refreshing the dataset").

---

## Critical SQL Patterns

**`start` and `end` are DuckDB reserved words — ALWAYS double-quote them:**
```sql
SELECT id, seq_id, "start", "end" FROM hdna_sites WHERE assembly_acc = ?
```

**Use `col = ?`, never `col IN (?)`, for a single value on `hdna_sites`.** DuckDB 0.10.x does not zone-map-prune `IN (single_param)`: `assembly_acc IN (?)` scans all ~620M rows (20–50 s, 4–14 GB RAM → OOM-kills the 2 GB prod container) while `assembly_acc = ?` takes ~0.05 s / ~0.1 GB. `backend/routers/search.py::_match_any` encodes this; reuse it.

**Cursor-based pagination only (never OFFSET on ~620M rows):**
```sql
WHERE id > ?  -- cursor value
ORDER BY id
LIMIT 1000
```
(`/search/advanced` deliberately omits ORDER BY and sorts the small page in Python. Taxonomy filters are first resolved to assemblies (`search.py::_taxonomy_accessions`) so the site scan skips the metadata join, which loses scan order and, on a pruned single assembly, builds its hash table on the site rows. Only a broad taxonomy-only search keeps the join, and it re-reads the page bounded by `id <= max(page ids)` with ORDER BY.)

**Parameterized queries only — never f-string user input into SQL:**
```python
conn.execute(sql, [param1, param2])   # correct
conn.execute(f"... WHERE x = {val}")  # NEVER do this
```

**Perfect repeats only:** `WHERE is_perfect`

**Case-insensitive search:** `WHERE organism_name ILIKE ?` with `'%term%'` placeholder

**Taxonomy aggregates count assemblies that HAVE sites** — INNER JOIN the stats cache (a LEFT JOIN would count the orphan metadata rows):
```sql
FROM assembly_metadata m JOIN assembly_stats_cache s ON s.assembly_acc = m.accession
```

**Join sites → metadata:**
```sql
FROM hdna_sites h LEFT JOIN assembly_metadata m ON h.assembly_acc = m.accession
```

**Resource limits:** `backend/db.py` caps DuckDB memory/threads and sets a local spill dir. In a container with a cgroup memory limit it auto-uses 60% of that limit and ≤4 threads (DuckDB itself sizes from the *host* RAM and would otherwise get the container OOM-killed). Override with `DUCKDB_MEMORY_LIMIT` / `DUCKDB_THREADS` / `DUCKDB_TEMP_DIR`. Do not add scans that need the whole table in memory.

---

## Backend Conventions

**Entry point:** `backend/main.py` — FastAPI app, CORS, router registration, catch-all frontend route

**DB access — always use `query_ctx()`:**
```python
from backend.db import query_ctx
with query_ctx() as conn:
    rows = conn.execute(sql, params).fetchall()
```
Never open a DuckDB connection directly. All connections are read-only thread-local (`backend/db.py`).

**Config:** `backend/config.py` — pydantic-settings, reads `.env`. Key settings:
- `duckdb_path` (env `DUCKDB_PATH`)
- `duckdb_memory_limit`, `duckdb_threads`, `duckdb_temp_dir` (empty/0 = auto; see Resource limits)
- `ncbi_api_key`, `ncbi_email`
- `default_page_size=1000`, `max_page_size=5000`, `export_chunk_size=10_000`

**Router pattern** — each feature gets its own file in `backend/routers/`, registered in `main.py`:
```python
app.include_router(router, prefix="/api/v1/resource_name")
```

**Pydantic models** live in `backend/models/`:
- `backend/models/hdna.py` — `GlobalStats`, `ArmLengthBin`, `SpacerLengthBin`, `ProportionBin`, `ChromosomeSummary`, `HDNASite`, `PaginatedSites`
- `backend/models/assembly.py` — `AssemblyMetadata`, `AssemblyListItem`, `ChromosomeDetail`

All fields that can be NULL → `Optional[T] = None`. Use `from __future__ import annotations`.

**Error handling:** `raise HTTPException(status_code=404, detail="Not found")`

**Pagination:** `limit: int = Query(100, ge=1, le=5000)` + `offset: int = Query(0, ge=0)` for list endpoints; cursor (`id > ?`) for site rows.

---

## API Endpoints (all prefixed `/api/v1/`)

| Method | Path | Description |
|---|---|---|
| GET | `/assemblies/` | List assemblies (assemblies with sites); `search`, taxonomy filters (`domain`…`species`), `limit`, `offset` |
| GET | `/assemblies/levels` | Distinct assembly levels with counts |
| GET | `/assemblies/autocomplete` | Accession / organism typeahead; `q` |
| GET | `/assemblies/chromosomes-autocomplete` | Scoped seq_id typeahead; `assembly` (repeatable), `q` |
| GET | `/assemblies/taxonomy/values` · `/summary` · `/hierarchy` · `/tree` | Taxonomy dropdowns / aggregates / nested tree (`/tree?rebuild=1` regenerates the cache file) |
| GET | `/assemblies/{accession}` | Full metadata + site stats (404 if the assembly has no sites) |
| GET | `/assemblies/{accession}/chromosomes` | Per-chromosome stats |
| GET | `/regions/` | Paginated sites; `assembly` (required), `seq_id`, `start`, `end`, `is_perfect`, `min_arm`, `max_arm`, `min_spacer`, `max_spacer`, `min_ga/ct`, `max_ga/ct`, `min_identity`, `max_identity`, `limit`, `cursor` |
| GET | `/regions/{id}` | Single site by ID |
| GET | `/regions/density/windows` · `/regions/by-chromosome/summary` | Density windows / per-chromosome aggregate; `assembly` |
| GET | `/stats/global` | Global counts and arm/spacer statistics (from `global_stats_cache`) |
| GET | `/stats/coverage` | Per-domain coverage table (`?rebuild=1` recomputes the cached arm-length means — heavy full scan) |
| GET | `/stats/by-arm-length` · `/by-spacer-length` · `/proportions` | Histograms (global ones served from cache tables) |
| GET | `/stats/by-assembly-level` · `/chromosome-profile` · `/enrichment-progress` | Level breakdown / per-chromosome profile / enrichment status |
| GET | `/sequences/motif-frequency` | Top-N arm motifs (`assembly` is required when the dataset is > 50M sites; not called by the UI) |
| GET | `/sequences/search-motif` · `/search-motif/export` | Substring/regex motif search (cursor-paginated) / streamed export |
| GET | `/sequences/motif-logo` | PWM for the sequence logo |
| POST | `/search/advanced` | Multi-field search (body: `AdvancedSearchRequest`; ≥1 filter required) |
| POST | `/search/export` | Stream filtered export; `fmt` (tsv/bed/bed6/fasta/gff3), `gz` (bool) |
| GET | `/scoring/tools` · POST `/scoring/annotate` | Triplex scoring tools / annotate a page of sequences |
| GET | `/health` | Returns `{"status": "ok"}` |

---

## Frontend Conventions

**Stack:** React 19, TypeScript, Vite, Tailwind CSS v4 (`@tailwindcss/vite`), TanStack Query v5, Recharts, D3, lucide-react, axios

**Dev proxy:** `vite.config.ts` proxies `/api` → `http://127.0.0.1:8000` in dev mode.

**API layer:**
- `frontend/src/api/client.ts` — axios instance (base URL `/api/v1`)
- `frontend/src/api/queries.ts` — all fetcher functions (one per endpoint)
- `frontend/src/api/types.ts` — TypeScript interfaces for all API responses
- `frontend/src/api/download.ts` — blob download helpers

Add new fetchers to `queries.ts`, new types to `types.ts`.

**Components:** `frontend/src/components/` — one file per component. Small helpers defined locally (not exported).

**Active tabs / pages (defined in `App.tsx`):**
- `stats` → `StatsDashboard.tsx` — global stat cards, arm-length histogram, spacer distribution, KS test cards
- `assembly` → `AssemblyProfile.tsx` — assembly search/table, metadata grid, chromosome density heatmap sub-tab, site rows sub-tab
- `sequences` → `SequenceAnalyzer.tsx` — motif frequency chart, sequence logo (PWM), motif substring search
- `search` → `AdvancedSearch.tsx` — 12-field form, cursor-paginated results
- `export` → `DataExport.tsx` — format selector (TSV/BED/BED6/FASTA/GFF3), gz checkbox, streaming download
- `about` → `About.tsx` — project/lab info
- `policy` → `PrivacyPolicy.tsx` — privacy policy + CC BY-SA 4.0 license

**Styling:** Tailwind utility classes only — no inline styles, no CSS modules. Accent: `indigo-600`.

**Charts:** Recharts (`ResponsiveContainer` wrapping) for standard charts. D3 for custom layouts (sequence logo SVG, heatmaps).

**Error/loading UI pattern:**
```tsx
if (isLoading) return <div>...</div>
if (isError) return <AlertCircle ... /> + retry button (RefreshCw from lucide-react)
```

**Data fetching:**
```tsx
const { data, isLoading, isError, refetch } = useQuery({
  queryKey: ['resource', param],
  queryFn: () => fetchResource(param),
})
```

---

## Frontend Component Key Facts

**`AssemblyProfile.tsx`** — most complex component. Has sub-tabs for metadata, sequences (paginated sites with 9 filter types), and density heatmap. Assembly search via combobox, table + chart toggle.

**`DensityHeatmap.tsx`** — inside Assembly Browser. Tile heatmap (color gradient) + Manhattan area chart + per-chromosome overview bar chart. Window sizes: 1 kb / 100 kb / 1 Mb.

**`SequenceAnalyzer.tsx`** — custom SVG sequence logo using PWM (Shannon IC, 0–2 bits). Arm-length selector (3–30 bp). Motif search with cursor pagination.

**`FilterBar.tsx`** / **`ResultsToolbar.tsx`** — reusable filter/results UI pieces.

**`Combobox.tsx`** — reusable searchable dropdown.

**`EnrichmentBanner`** (inline in `App.tsx`) — polls `/stats/enrichment-progress` every 30s, shows progress if `pct < 100`.

---

## Pipeline

`pipeline/` — runs once to build the database:
- `pipeline/ingest_hdna_2026.py` — **current** build: reads `data/HDNA_database_10_18_2026_updated.tsv.gz` directly (no decompression), writes a schema-identical DB; commands `sample|build|caches|verify` (needs duckdb==0.10.3)
- `pipeline/ingest.py` — LEGACY TSV → DuckDB import for the pre-June-2026 `is_hdna` model (uses `schema.sql`)
- `pipeline/enrich_assemblies.py` — NCBI Datasets API v2 → populates `assemblies` and `chromosomes` tables (rate-limited, uses `.env` for `NCBI_API_KEY`)
- `pipeline/ingest_extractions.py` — alternate ingest path
- `pipeline/schema.sql` — canonical table definitions
- `pipeline/run_pipeline.sh` — orchestrates full pipeline

Raw data: `data/raw/` (gitignored). DB file: `data/db/hdnadb.duckdb` (gitignored, ~4–7 GB).

---

## Deployment

- **Backend:** `uvicorn backend.main:app` on port 8000. Use `backend.main:app` or `backend.production:app` (same app re-exported).
- **Frontend:** served by backend catch-all from `frontend/dist/`. Build first with `npm run build`.
- **Tunnel:** Cloudflare tunnel exposes port 8000 publicly at `hdnadb.com`.
- **No Docker, no cloud** — runs on local machine.

**Troubleshooting `hdnadb.com` returning 404/502:**
1. `curl http://localhost:8000/health` → should return `{"status":"ok"}`
2. `ls frontend/dist/index.html` → must exist (rebuild if missing: `cd frontend && npm run build`)
3. `ps aux | grep cloudflared` → if not running, restart tunnel

---

## Environment

```
.env (gitignored):
  DUCKDB_PATH=data/db/hdnadb.duckdb
  NCBI_API_KEY=...
  NCBI_EMAIL=...

Python env: .venv/ (activated with conda env hdnadb or virtualenv)
  Key packages: duckdb, fastapi, uvicorn, pydantic-settings, httpx, scipy, structlog

Node: frontend/node_modules/ (run `npm install` in frontend/)
```

---

## Testing

```bash
pytest                    # from repo root, runs tests/
pytest tests/test_api.py  # API endpoint tests
```

Test files: `tests/test_api.py`, `tests/test_pipeline.py`, `tests/test_enrich.py`, `tests/test_extractions_ingest.py`

Config: `pyproject.toml` → `[tool.pytest.ini_options]` (asyncio_mode=auto)

**Do not run tests against `https://hdnadb.com/`** — test against local server only.

---

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
