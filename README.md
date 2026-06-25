# HDNAdb

Genomic database and web explorer for **H-DNA (triplex DNA) mirror-repeat sites**.

- **89 M** genomic sites across **144 K** assemblies (NCBI GCA format)
- Pre-computed density windows (1 kb / 100 kb / 1 Mb) across 52 M rows
- Full-text motif search with per-field filters, sequence logo, density heatmaps

Live: **[hdnadb.com](https://hdnadb.com)**

## Stack

| Layer | Tech |
|---|---|
| Storage | DuckDB 0.10.3 (`~42 GB` file, gitignored) |
| Backend | FastAPI + uvicorn, Python 3.11 |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query v5, Recharts, D3 |
| Deployment | Docker → Railway (Cloudflare tunnel for local prod) |

## Quick start (dev)

```bash
# 1. Python env
conda env create -f environment.yml && conda activate hdnadb
# or: python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

# 2. Place the DB
# data/db/hdnadb_extractions.duckdb  (gitignored, ~42 GB)

# 3. Backend  (port 8000)
uvicorn backend.main:app --reload

# 4. Frontend dev server  (port 5173, proxies /api → 8000)
cd frontend && npm install && npm run dev
```

Copy `.env.example` → `.env` and set `DUCKDB_PATH`:
```
DUCKDB_PATH=data/db/hdnadb_extractions.duckdb
NCBI_API_KEY=...   # pipeline only
NCBI_EMAIL=...     # pipeline only
```

## Tests

```bash
pytest              # from repo root
pytest tests/test_api.py -v
```

## Database schema

See [`pipeline/schema.sql`](pipeline/schema.sql) for canonical DDL.

| Table | Rows | Notes |
|---|---|---|
| `hdna_sites` | 89 M | Core sites — `start`/`end` are reserved words, always double-quoted |
| `assemblies` | 144 K | NCBI assembly metadata stub |
| `assembly_metadata` | 144 K | Full metadata (organism, level, N50, …) |
| `hdna_density_windows` | 52 M | Pre-aggregated windows (1 k / 100 k / 1 M bp) |
| `chromosomes` | sparse | Per-assembly chromosome names (UCSC/Ensembl) |

Key SQL rules:
- `"start"` and `"end"` must be double-quoted (DuckDB reserved words)
- Cursor-based pagination only — never `OFFSET` on 89 M rows
- `ORDER BY id LIMIT N` forces full materialize (84 s); omit `ORDER BY` for streaming (0.03 s)
- All DB access via `query_ctx()` in `backend/db.py` (thread-local read-only connections)

## API

All endpoints prefixed `/api/v1/`. See [`CLAUDE.md`](CLAUDE.md#api-endpoints-all-prefixed-apiv1) for full reference.

Key endpoints:

| Method | Path | Description |
|---|---|---|
| GET | `/assemblies/` | List + search assemblies |
| GET | `/assemblies/autocomplete` | Typeahead (accession or organism name) |
| GET | `/assemblies/{accession}` | Full metadata + H-DNA stats |
| GET | `/regions/` | Paginated sites with 12+ filter params |
| GET | `/regions/density/windows` | Density windows |
| POST | `/search/advanced` | Multi-field search |
| POST | `/search/export` | Streaming export (TSV/BED/BED6/FASTA/GFF3, optional gzip) |
| GET | `/sequences/search-motif` | Per-field motif search (contains/starts/ends/regex + NOT) |
| GET | `/stats/global` | Global counts, H-DNA prevalence |
| GET | `/health` | `{"status":"ok"}` |

## Pipeline

Runs once to build the database. Requires the raw TSV (12 GB, gitignored).

```bash
python -m pipeline.ingest                # TSV → DuckDB  (~4–8 min)
python -m pipeline.enrich_assemblies     # NCBI metadata v2
python -m pipeline.enrich_metadata       # extended metadata (old DB + NCBI)
python -m pipeline.enrich_metadata_ena   # ENA fallback (phage/microbial)
```

## Deployment (Railway)

See **[`DEPLOY.md`](DEPLOY.md)** for the full runbook.

Short version:
1. Upload `hdnadb_extractions.duckdb` to object storage (R2/S3/B2)
2. `railway up` — Docker image builds (368 MB, DB not included)
3. Add Railway Volume at `/data` (≥ 50 GB)
4. Set `DB_DOWNLOAD_URL` env var → entrypoint downloads DB on first boot

> **DuckDB version lock:** `requirements.txt` pins `duckdb==0.10.3`. Do not bump without verifying the DB file still opens read-only.

## Project structure

```
backend/          FastAPI app (routers/, models/, db.py, config.py)
frontend/         Vite + React SPA (src/components/, src/api/)
pipeline/         DuckDB ingest + NCBI/ENA enrichment scripts
tests/            pytest suite
data/             gitignored — raw TSV + DuckDB file live here
Dockerfile        Multi-stage production image
entrypoint.sh     Boot: download DB if absent → uvicorn
railway.json      Railway build + deploy config
DEPLOY.md         Full deployment guide
CLAUDE.md         Codebase reference for AI-assisted development
```

## License

Data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) — NCBI/INSDC sources.  
Code: MIT.
