# HDNAdb — Claude Code Reference

## Project Overview

HDNAdb is a genomic database and web app for exploring H-DNA (triplex DNA) mirror-repeat sites. It holds **89M genomic sites** across **144K assemblies** (NCBI GCA format), with pre-computed density windows across 52M rows. The stack: DuckDB (OLAP backend) + FastAPI + React 19 + Vite.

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
python -m pipeline.ingest                    # ~4–8 min for 89M rows
python -m pipeline.enrich_assemblies        # NCBI metadata
```

Frontend preview server config: `.claude/launch.json` → `npm --prefix frontend run dev`

Backend serves the compiled frontend at all non-API routes (catch-all `/{full_path:path}` in `backend/main.py:74`). No StaticFiles mount — the dist/ check is per-request.

---

## Database Schema

DB file: `data/db/hdnadb.duckdb` (read-only in API, written only by pipeline)
Schema SQL: `pipeline/schema.sql`

### `hdna_sites` — 89M rows (core table)

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | Synthetic row ID for cursor pagination |
| `seq_id` | VARCHAR | NCBI sequence accession, e.g. `CM000812.6` |
| `start` | INTEGER | 0-based — **RESERVED WORD: always quote `"start"`** |
| `end` | INTEGER | **RESERVED WORD: always quote `"end"`** |
| `arm_sequence` | VARCHAR | DNA sequence of one mirror-repeat arm |
| `arm_length` | SMALLINT | Range 10–13216, avg ≈ 14.6 bp |
| `spacer_sequence` | VARCHAR | NULL when original value was `.` |
| `spacer_length` | TINYINT | Range 0–7 |
| `full_sequence` | VARCHAR | Complete site sequence |
| `sequence_length` | SMALLINT | Total site length |
| `assembly_acc` | VARCHAR | FK → `assemblies.accession` e.g. `GCA_000003025.7` |
| `is_run` | BOOLEAN | Homopolymer run flag (all False in current dataset) |
| `ga_proportion` | FLOAT | G+A fraction (0.0–1.0) |
| `gt_proportion` | FLOAT | G+T fraction |
| `at_proportion` | FLOAT | A+T fraction |
| `is_hdna` | TINYINT | **1 = H-DNA site, 0 = non-H-DNA**; ~13.6M of 89M are 1 |

### `assemblies` — 144K rows

Key columns: `accession` (PK), `refseq_accession`, `assembly_name`, `organism_name`, `common_name`, `tax_id`, `species_tax_id`, `assembly_level`, `assembly_status`, `release_date`, `total_length`, `ungapped_length`, `num_chromosomes`, `num_scaffolds`, `num_contigs`, `scaffold_n50`, `scaffold_l50`, `contig_n50`, `contig_l50`, `gc_percent`, `annotation_source`, `gene_count_total`, `gene_count_protein`, `bioproject`, `biosample`, `infraspecific_name`, `fetched_at`

### `hdna_density_windows` — 52M rows (pre-aggregated)

Key columns: `assembly_acc`, `seq_id`, `window_start`, `window_end`, `window_size` (PK together), `total_sites`, `hdna_sites`, `hdna_density`, `avg_ga_prop`, `avg_gt_prop`, `avg_at_prop`

Window sizes: **1000, 100000, 1000000** — always filter by `window_size`.

### `chromosomes` — sparse (populated per assembly by enrich script)

Columns: `seq_id` (PK), `assembly_acc` (PK), `ucsc_name`, `ensembl_name`, `chromosome_role`, `length`

---

## Critical SQL Patterns

**`start` and `end` are DuckDB reserved words — ALWAYS double-quote them:**
```sql
SELECT id, seq_id, "start", "end" FROM hdna_sites WHERE assembly_acc = ?
```

**Cursor-based pagination only (never OFFSET on 89M rows):**
```sql
WHERE id > ?  -- cursor value
ORDER BY id
LIMIT 1000
```

**Parameterized queries only — never f-string user input into SQL:**
```python
conn.execute(sql, [param1, param2])   # correct
conn.execute(f"... WHERE x = {val}")  # NEVER do this
```

**H-DNA only filter:** `WHERE is_hdna = 1`

**Case-insensitive search:** `WHERE organism_name ILIKE ?` with `'%term%'` placeholder

**Join sites → assemblies:**
```sql
FROM hdna_sites h LEFT JOIN assemblies a ON h.assembly_acc = a.accession
```

**Aggregate per assembly:**
```sql
SELECT h.assembly_acc,
       SUM(h.is_hdna)::INTEGER AS hdna_count,
       COUNT(*) AS total_sites,
       ROUND(SUM(h.is_hdna) * 100.0 / COUNT(*), 4) AS hdna_prevalence
FROM hdna_sites h GROUP BY h.assembly_acc
```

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
- `duckdb_path` (default: `data/db/hdnadb.duckdb`)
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
| GET | `/assemblies/` | List assemblies; `search`, `limit`, `offset` params |
| GET | `/assemblies/levels` | Distinct assembly levels with counts |
| GET | `/assemblies/{accession}` | Full metadata + HDNA stats |
| GET | `/assemblies/{accession}/chromosomes` | Per-chromosome HDNA stats |
| GET | `/regions/` | Paginated sites; `assembly`, `seq_id`, `start`, `end`, `is_hdna`, `min_arm`, `max_arm`, `min_spacer`, `max_spacer`, `min_ga/gt/at`, `max_ga/gt/at`, `limit`, `cursor` |
| GET | `/regions/{id}` | Single site by ID |
| GET | `/regions/density/windows` | Density windows; `assembly`, `seq_id`, `window_size` |
| GET | `/regions/by-chromosome/summary` | Per-chromosome aggregate; `assembly` |
| GET | `/stats/global` | Global counts, HDNA prevalence, arm/spacer stats |
| GET | `/stats/by-arm-length` | Arm-length histogram; `assembly`, `bin_size` |
| GET | `/stats/by-spacer-length` | Spacer-length distribution |
| GET | `/stats/proportions` | GA/GT/AT bins split by H-DNA class; `proportion` |
| GET | `/stats/chromosome-profile` | Per-chromosome HDNA stats; `assembly` |
| GET | `/stats/enrichment-progress` | NCBI enrichment status `{total, enriched, pct}` |
| GET | `/stats/ks-test` | KS test (D-statistic, p-value) for metric distributions |
| GET | `/sequences/motif-frequency` | Top-N arm motifs by HDNA fraction; `top_n` |
| GET | `/sequences/search-motif` | Substring/regex motif search; `pattern`, `mode`, `cursor`, `limit` |
| GET | `/sequences/search-motif/export` | Stream motif search results; `fmt`, `gz` |
| GET | `/sequences/motif-logo` | PWM for sequence logo; `arm_length`, `hdna_only`, `max_seqs` |
| POST | `/search/advanced` | Multi-field search (body: `AdvancedSearchRequest`) |
| POST | `/search/export` | Stream filtered export; `fmt` (tsv/bed/bed6/fasta/gff3), `gz` (bool) |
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
- `pipeline/ingest.py` — TSV → DuckDB import (12 GB TSV, DuckDB parallel CSV reader, ~4–8 min)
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
