<div align="center">

# 🧬 HSeekerDB

### A database of H-DNA sequences across organismal genomes

[![Live](https://img.shields.io/badge/web-hdnadb.com-4f46e5)](https://hdnadb.com)
[![API Docs](https://img.shields.io/badge/API-OpenAPI%20%2F%20Swagger-22c55e)](https://hdnadb.com/docs)
[![License](https://img.shields.io/badge/data-CC%20BY--SA%204.0-f59e0b)](https://creativecommons.org/licenses/by-sa/4.0/)
[![HSeeker](https://img.shields.io/badge/engine-HSeeker-ef4444)](https://github.com/Georgakopoulos-Soares-lab/HSeeker)

**Genome-scale discovery and comparative analysis of H-DNA–forming mirror repeats — across the entire tree of life.**

[Explore the database »](https://hdnadb.com) · [API reference »](https://hdnadb.com/docs) · [Examples »](examples/)

</div>

---

## What is HSeekerDB?

**H-DNA** (intramolecular triplex DNA) is a non-B DNA structure that forms when a
homopurine/homopyrimidine **mirror repeat** folds back and pairs into the major groove
of the adjacent duplex via Hoogsteen bonds. H-DNA is implicated in transcription,
replication, DNA repair, genome instability, and human disease.

HSeekerDB is the first resource to **identify, annotate, and compare** putative
H-DNA–forming loci genome-wide, at scale, with a consistent algorithm applied across
organisms from every domain of life.

| | |
|---|---:|
| **Mirror-repeat sites** | 622,480,159 |
| **Perfect repeats** (100% mirror identity) | 12,687 |
| **Genome assemblies** (NCBI GCA/GCF) | 173,551 |
| **Unique sequences** (chromosomes/scaffolds) | 2,853,006 |
| **Domains of life** | Bacteria · Viruses · Eukaryota · Archaea |

> HSeekerDB transforms H-DNA prediction from a custom computational task into a
> standardized, searchable, programmatically accessible resource.

---

## The HSeeker ecosystem

HSeekerDB is part of a family of tools for H-DNA discovery built by the
[Georgakopoulos-Soares Lab](https://www.georgakopoulos-soares-lab.com/):

| Resource | What it is | Link |
|---|---|---|
| 🌐 **HSeekerDB** (this repo) | Web app + REST API over the precomputed genome-wide H-DNA database | [hdnadb.com](https://hdnadb.com) · [repo](https://github.com/Georgakopoulos-Soares-lab/HSeekerDB) |
| 🔬 **HSeeker** (web app) | Interactive H-DNA detection on your own sequences | [hseeker-production.up.railway.app](https://hseeker-production.up.railway.app/) |
| 🧰 **HSeeker** (engine) | The H-DNA / mirror-repeat detection algorithm | [github.com/…/HSeeker](https://github.com/Georgakopoulos-Soares-lab/HSeeker) |
| 🐍 **`hseeker`** (PyPI) | `pip install hseeker` — run detection in Python | [pypi.org/project/hseeker](https://pypi.org/project/hseeker/) |

```bash
# Detect H-DNA in your own FASTA with the HSeeker package:
pip install hseeker
```

---

## Features

- **Genome-scale discovery** — query any of 174K assemblies for mirror-repeat loci with
  sequence-level features: arm architecture, motif length, spacer, and GA/CT composition.
- **Comparative analysis** — distributions across organisms, taxonomic groups, and
  assemblies, with a drill-down taxonomic treemap (domain → genus).
- **Three triplex-scoring engines** — re-score any result set on demand with
  **HSeeker**, **Triplexator**, and the Bioconductor **triplex** package for cross-tool validation.
- **Documented REST API** — OpenAPI/Swagger at [`/docs`](https://hdnadb.com/docs),
  cursor pagination, and streaming bulk export (TSV/BED/BED6/FASTA/GFF3, optional gzip).
- **FAIR** — NCBI cross-references (Assembly, RefSeq, BioProject, BioSample, Taxonomy),
  per-domain bulk downloads, and CC BY-SA 4.0 licensing.

---

## API quick reference

Base URL: **`https://hdnadb.com/api/v1`** · Interactive docs: **[`/docs`](https://hdnadb.com/docs)**

| Method | Path | Description |
|---|---|---|
| GET | `/stats/global` | Dataset-wide counts and means |
| GET | `/stats/coverage` | Per-domain assemblies / sites / perfect / mean arm length |
| GET | `/assemblies/` | List + search assemblies; filter by `domain…species` |
| GET | `/assemblies/autocomplete?q=` | Typeahead (accession or organism) |
| GET | `/assemblies/{accession}` | Full metadata + H-DNA stats + NCBI cross-refs |
| GET | `/assemblies/taxonomy/tree` | Nested domain→genus tree (treemap) |
| GET | `/regions/?assembly=` | Paginated sites (cursor) with 12+ filters |
| GET | `/regions/{id}` | A single site by id |
| GET | `/sequences/search-motif` | Per-field motif search (contains/starts/ends/regex + NOT) |
| GET | `/sequences/motif-frequency` | Top arm motifs by frequency (`assembly` required on the full dataset) |
| POST | `/search/advanced` | Multi-field search (JSON body) |
| POST | `/search/export` | Streaming export (TSV/BED/BED6/FASTA/GFF3, `gz=true`) |
| GET | `/scoring/tools` | Available triplex-scoring engines |
| POST | `/scoring/annotate` | Re-score a set of sites with one engine |
| GET | `/health` | Liveness probe |

### Try it (curl)

```bash
# Dataset-wide stats
curl https://hdnadb.com/api/v1/stats/global

# Per-domain coverage table
curl https://hdnadb.com/api/v1/stats/coverage

# First 5 Bacteria assemblies by site count
curl "https://hdnadb.com/api/v1/assemblies/?domain=Bacteria&limit=5"

# H-DNA sites in a mouse assembly, perfect repeats only, arm length ≥ 20
curl "https://hdnadb.com/api/v1/regions/?assembly=GCA_050437135.1&is_perfect=true&min_arm=20&limit=10"

# Stream a gzipped BED of every Archaea site
curl -X POST "https://hdnadb.com/api/v1/search/export?fmt=bed&gz=true" \
  -H "Content-Type: application/json" \
  -d '{"taxonomy":[{"rank":"domain","value":"Archaea","negate":false}]}' \
  -o archaea_hdna.bed.gz
```

More runnable examples — including a paginated Python client and a full export
workflow — live in **[`examples/`](examples/)**.

---

## Quick start (development)

```bash
# 1. Python env
conda env create -f environment.yml && conda activate hdnadb
# or: python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

# 2. Place the DB at data/db/hdnadb_extractions.duckdb  (gitignored, ~26 GB)

# 3. Backend  (port 8000)
uvicorn backend.main:app --reload

# 4. Frontend  (port 5173, proxies /api → 8000)
cd frontend && npm install && npm run dev
```

`.env` (copy from `.env.example`):

```ini
DUCKDB_PATH=data/db/hdnadb_extractions.duckdb
NCBI_API_KEY=...   # pipeline only
NCBI_EMAIL=...     # pipeline only
```

Tests: `pytest` (from repo root) — 100 tests.

---

## Tech stack

| Layer | Tech |
|---|---|
| Storage | DuckDB 0.10.3 (~26 GB OLAP file, gitignored) |
| Backend | FastAPI + uvicorn, Python 3.11 |
| Frontend | React 19 · TypeScript · Vite · Tailwind CSS v4 · TanStack Query v5 · Recharts |
| Scoring | HSeeker (PyPI) · Triplexator (C++) · Bioconductor `triplex` (R) |
| Deploy | Docker → Railway (volume-mounted DB downloaded at boot) |

---

## Database schema

Current DDL: [`pipeline/schema_current.sql`](pipeline/schema_current.sql) (generated from the live DB; `pipeline/schema.sql` is the legacy pre-2026 model).

| Table | Rows | Notes |
|---|---:|---|
| `hdna_sites` | 622 M | Core sites. `start`/`end` are DuckDB reserved words → always double-quote |
| `assembly_metadata` | 195 K | NCBI metadata + 8 taxonomic ranks (domain→species); includes ~21.7 K assemblies absent from the current dataset |
| `assembly_stats_cache` | 174 K | Per-assembly site/perfect counts (instant aggregates) |
| `global_stats_cache` | 1 | Precomputed dataset-wide aggregates |

Each site: `left_arm` / `right_arm`, optional `spacer_sequence`, `full_sequence`,
`arm_length` / `total_length`, base composition `ga_pct` / `ct_pct` (0–100),
`mirror_identity` (90–100), and `is_perfect` (exact mirror repeat that is also 100% purine or pyrimidine).

**SQL rules:** quote `"start"`/`"end"`; use cursor pagination (`WHERE id > ? LIMIT N`),
never `OFFSET` on hundreds of millions of rows; omit `ORDER BY` on full scans (streaming is ~1000× faster);
all DB access through `query_ctx()` (thread-local, read-only).

---

## Deployment

Production runs on Railway via the multi-stage [`Dockerfile`](Dockerfile); the ~26 GB
DuckDB file is **not** in the image — [`entrypoint.sh`](entrypoint.sh) downloads it onto a
mounted volume on first boot, then runs the taxonomy migration in the background while
uvicorn serves immediately. Full runbook: **[`DEPLOY.md`](DEPLOY.md)**.

> **DuckDB version lock:** `requirements.txt` pins `duckdb==0.10.3` — do not bump without
> verifying the DB file still opens.

---

## Project structure

```
backend/        FastAPI app (routers/, models/, scoring/, db.py, config.py)
frontend/       Vite + React SPA (src/components/, src/api/)
pipeline/       DuckDB ingest + NCBI/ENA enrichment + migrations/
examples/       Runnable API usage examples (curl + Python)
tests/          pytest suite (100 tests)
Dockerfile      Multi-stage production image
entrypoint.sh   Boot: download DB + background migration → uvicorn
DEPLOY.md       Deployment runbook   ·   CLAUDE.md  AI-assist codebase reference
```

---

## Citation

If you use HSeekerDB in your research, please cite:

> Georgakopoulos-Soares Lab, University of Texas at Austin (2026).
> *HSeekerDB — a database of H-DNA sequences across organismal genomes.*

---

## License

- **Data & content:** [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) (NCBI/INSDC sources)
- **Code:** MIT — see [LICENSE](LICENSE)

Developed and maintained by the [Georgakopoulos-Soares Lab](https://www.georgakopoulos-soares-lab.com/).
