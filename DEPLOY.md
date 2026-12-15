# Deploying HDNAdb to Railway

The app is one container: a FastAPI backend that also serves the compiled React
SPA. The only heavy piece is the **~26 GB DuckDB file** (Oct-2026 dataset), which lives on a
Railway **Volume** — it is never baked into the image or committed to git. It gets there
either by being fetched from object storage on first boot (`DB_DOWNLOAD_URL`) or by being
uploaded straight to the volume (see *Refreshing the dataset*).

## Architecture

```
Browser ──HTTPS──> Railway service (this Docker image)
                     ├─ FastAPI  /api/v1/*           (DuckDB, read-only)
                     ├─ /health                      (no DB — healthcheck)
                     └─ catch-all → frontend/dist    (Vite SPA)
                   Volume mounted at /data
                     ├─ hdnadb_extractions.duckdb     (~26 GB, the live DB)
                     ├─ taxonomy_tree.json / coverage_stats.json   (caches — go stale on a DB swap)
                     └─ hdnadb_extractions.duckdb.old              (optional rollback copy)
```

- **Build:** `Dockerfile` (multi-stage: node builds the SPA → python serves).
- **DB version lock:** `requirements.txt` pins `duckdb==0.10.3` — the exact
  version that wrote the storage file. Do not bump without re-verifying the file opens.
- **Single replica:** a Railway volume attaches to one instance, so `numReplicas: 1`
  (`railway.json`). DuckDB is opened read-only.

## One-time setup

### 1. Put the DB in object storage
Upload `data/db/hdnadb_extractions.duckdb` to a bucket (Cloudflare R2, AWS S3,
Backblaze B2, …) and get a direct download URL (presigned or public-read).

Optional but recommended: gzip it first to roughly halve transfer
(`gzip -k hdnadb_extractions.duckdb` → upload the `.gz`). The entrypoint
auto-decompresses any URL ending in `.gz` (the volume must transiently hold both
the `.gz` and the decompressed file).

### 2. Create the Railway service
```bash
railway init                 # or create via dashboard, link this repo
```
Railway auto-detects `railway.json` and builds with the Dockerfile.

### 3. Add a Volume
Dashboard → service → **Volumes** → New Volume.
- Mount path: **`/data`**
- Size: **≥ 40 GB** for a single DB (26 GB + headroom). To refresh the dataset while keeping the
  previous DB as a rollback copy you need room for both (the production volume is 74 GB);
  ≥ 55 GB if using a `.gz` source, since decompression needs both files briefly.

### 4. Set environment variables
| Variable | Value | Notes |
|---|---|---|
| `DB_DOWNLOAD_URL` | `https://…/hdnadb_extractions.duckdb` (or `.gz`) | **Required.** Where the entrypoint fetches the DB. |
| `DUCKDB_PATH` | `/data/hdnadb_extractions.duckdb` | Already the image default; matches the volume mount. |
| `CORS_ORIGINS` | `https://yourdomain.com` | Optional. Extra origins (comma-separated). Same-origin needs none. |
| `DUCKDB_MEMORY_LIMIT` | e.g. `1200MB` | Optional. Default **auto**: 60% of the container's cgroup memory limit (see Notes). |
| `DUCKDB_THREADS` | e.g. `4` | Optional. Default auto (≤ 4 in a memory-limited container). |
| `DUCKDB_TEMP_DIR` | e.g. `/tmp/hdnadb_duckdb_tmp` | Optional. Spill dir for queries over the memory limit; default is under the system temp dir (never the data volume). |
| `PORT` | *(injected by Railway)* | Do not set manually. |

`NCBI_API_KEY` / `NCBI_EMAIL` are pipeline-only — not needed at serve time.

### 5. Deploy
```bash
railway up        # or push to the linked branch
```

## First boot

`entrypoint.sh`:
1. If `/data/hdnadb_extractions.duckdb` is **absent**, downloads it from
   `DB_DOWNLOAD_URL` (with retries; `.gz` auto-decompressed). A ~26 GB cold
   download can take 10–40 min depending on bandwidth — `healthcheckTimeout` is
   set to 3600 s to allow it.
2. If **present** (warm volume / redeploy), skips the download and starts in seconds.
3. Launches `uvicorn backend.main:app` on `$PORT`.

### Faster first deploy (recommended): pre-seed the volume
Avoid the cold-download window by loading the volume once via a one-off shell:
```bash
railway run sh -c 'curl -fSL -o /data/hdnadb_extractions.duckdb "$DB_DOWNLOAD_URL"'
```
Subsequent deploys reuse the file and boot immediately.

## Verify
```bash
curl https://<your-app>.up.railway.app/health
# {"status":"ok","version":"1.0.0"}
curl "https://<your-app>.up.railway.app/api/v1/stats/global"
```
Open the root URL — the SPA loads and the dashboard populates from the cached
global-stats table.

## Notes / gotchas
- **Memory:** DuckDB sizes itself from the *host's* RAM and ignores the container's cgroup
  limit, so on a small container (prod is ~2 GB) any large scan used to get the process
  OOM-killed (~30 s outage, restart policy ON_FAILURE). `backend/db.py` now detects the cgroup limit
  and caps DuckDB at 60% of it (≤ 4 threads, spill to local temp) so an oversized query fails
  cleanly instead of killing the container. Raise the Railway plan's memory for more headroom, or
  set `DUCKDB_MEMORY_LIMIT` explicitly.
- **Query shape matters on DuckDB 0.10.x:** filter `hdna_sites` with `assembly_acc = ?`, never
  `assembly_acc IN (?)` — the latter is not zone-map pruned and scans all ~620M rows
  (see `backend/routers/search.py::_match_any`).
- **Volume is single-attach** → keep `numReplicas: 1`.
- **Never commit the DB** — `.gitignore` excludes `data/` and `*.duckdb`.
- **DuckDB pin** — if you rebuild the DB with a newer DuckDB, bump
  `requirements.txt` to match and re-test that the file opens read-only.

## Refreshing the dataset (swap in a new DB, keep the old one for rollback)

Everything below was used for the Oct-2026 refresh (42 GB → 26 GB DB, 622M sites).

1. **Build locally** with duckdb **0.10.3** (`pipeline/ingest_hdna_2026.py`: `build` → `caches` → `verify`;
   then enrich/taxonomy as needed). `verify` checks column *and* constraint parity with the live DB.
2. **Upload next to the live file under a different name**, never over it, e.g.
   `/data/hdnadb_extractions_2026.duckdb`. `railway volume files … upload` hangs on files this big; the
   reliable method was a chunked, resumable, parallel `dd | xz | railway ssh` uploader that md5-verifies
   every chunk (Railway SSH allows ~10 concurrent sessions). Confirm the exact byte size matches the local
   file before continuing.
3. **Swap atomically**, keeping the previous DB as a hard link (no extra disk):
   ```bash
   railway ssh -- 'cd /data && ln hdnadb_extractions.duckdb hdnadb_extractions.duckdb.old && mv -f hdnadb_extractions_2026.duckdb hdnadb_extractions.duckdb'
   railway redeploy --yes        # rebuilds the image from GitHub (~3.5 min) and restarts
   ```
4. **Regenerate the caches** — `taxonomy_tree.json` and `coverage_stats.json` sit beside the DB and are
   keyed on the directory, not the file, so they keep serving the *old* numbers after a swap. Rebuild the tree
   with `GET /api/v1/assemblies/taxonomy/tree?rebuild=1` (instant). For `coverage_stats.json`,
   `GET /api/v1/stats/coverage?rebuild=1` works under the memory guard (~4 s, ~1.3 GB peak) but is best done
   off-peak on a 2 GB container; alternatively compute the per-domain `AVG(arm_length)` locally and upload the JSON.
5. **Verify**: `/health`, `/api/v1/stats/global` (site/assembly counts), a single-assembly Advanced Search
   (should return in well under a second), and the dashboard.
6. **Rollback**: `railway ssh -- 'cd /data && mv hdnadb_extractions.duckdb hdnadb_extractions_2026.duckdb && mv hdnadb_extractions.duckdb.old hdnadb_extractions.duckdb'`,
   `railway redeploy --yes`, then regenerate the caches again.
7. **Reclaim space** once happy: delete `hdnadb_extractions.duckdb.old` (the Railway CLI refuses file
   deletes from automated agents, so run `railway volume files --volume <name> delete /hdnadb_extractions.duckdb.old` yourself).
