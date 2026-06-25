# Deploying HDNAdb to Railway

The app is one container: a FastAPI backend that also serves the compiled React
SPA. The only heavy piece is the **42 GB DuckDB file**, which lives on a Railway
**Volume** and is fetched from object storage on first boot — it is never baked
into the image or committed to git.

## Architecture

```
Browser ──HTTPS──> Railway service (this Docker image)
                     ├─ FastAPI  /api/v1/*           (DuckDB, read-only)
                     ├─ /health                      (no DB — healthcheck)
                     └─ catch-all → frontend/dist    (Vite SPA)
                   Volume mounted at /data
                     └─ hdnadb_extractions.duckdb     (42 GB, downloaded on boot)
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
- Size: **≥ 50 GB** (the 42 GB DB + headroom; ≥ 90 GB if using a `.gz` source,
  since decompression needs both files briefly).

### 4. Set environment variables
| Variable | Value | Notes |
|---|---|---|
| `DB_DOWNLOAD_URL` | `https://…/hdnadb_extractions.duckdb` (or `.gz`) | **Required.** Where the entrypoint fetches the DB. |
| `DUCKDB_PATH` | `/data/hdnadb_extractions.duckdb` | Already the image default; matches the volume mount. |
| `CORS_ORIGINS` | `https://yourdomain.com` | Optional. Extra origins (comma-separated). Same-origin needs none. |
| `PORT` | *(injected by Railway)* | Do not set manually. |

`NCBI_API_KEY` / `NCBI_EMAIL` are pipeline-only — not needed at serve time.

### 5. Deploy
```bash
railway up        # or push to the linked branch
```

## First boot

`entrypoint.sh`:
1. If `/data/hdnadb_extractions.duckdb` is **absent**, downloads it from
   `DB_DOWNLOAD_URL` (with retries; `.gz` auto-decompressed). A 42 GB cold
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
- **Memory:** DuckDB needs a few GB of RAM for large scans. Use a plan with
  enough memory (≥ 4 GB recommended); the heaviest path (unfiltered sequence
  scan) streams but still benefits from RAM.
- **Volume is single-attach** → keep `numReplicas: 1`.
- **Never commit the DB** — `.gitignore` excludes `data/` and `*.duckdb`.
- **DuckDB pin** — if you rebuild the DB with a newer DuckDB, bump
  `requirements.txt` to match and re-test that the file opens read-only.
