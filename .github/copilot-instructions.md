# HDNAdb Project Guidelines

## Architecture

- **Backend**: FastAPI app in `app/backend/`. Both `backend.main:app` and `backend.production:app` (which re-exports main) serve the REST API AND the compiled frontend.
- **Frontend serving**: `backend/main.py` serves the compiled Vite frontend via a single catch-all route `/{full_path:path}`. No StaticFiles mount — avoids import-time race with `watch-frontend.sh`. The route checks `dist/` existence per-request, so the frontend can be rebuilt anytime without restarting the backend.
  - API routes (`/api/v1/*`, `/health`, `/docs`) are registered before the catch-all and take priority.
  - Static assets (`/assets/*.js`, `/assets/*.css`, `/favicon.svg`) are served by exact file match from `dist/`.
  - All other paths return `dist/index.html` (SPA fallback).
- **Frontend**: React 19 + TypeScript + Vite in `app/frontend/`. API calls go through TanStack Query (`src/api/queries.ts`). Charts use Recharts and D3.
- **Database**: DuckDB at `app/data/db/hdnadb.duckdb` (gitignored). Never commit the database file. Access via `app/backend/db.py`.
- **Deployment**: uvicorn serves on port 8000, exposed publicly via Cloudflare tunnel. No Docker, no cloud hosting — the server is the local machine.

## Build and Run

```bash
# Start backend + frontend watcher
./run.sh

# Stop both
./stop.sh

# Frontend only (one-off build)
cd app/frontend && npm run build

# Backend only
./start.sh
```

## Troubleshooting: hdnadb.com returns bad gateway or JSON response

If visiting hdnadb.com shows a JSON error (`{"detail":"Not Found"}`) or a bad gateway:

1. **Check backend is running**: `curl http://localhost:8000/health` should return `{"status":"ok"}`
2. **Check frontend is built**: `ls app/frontend/dist/index.html` must exist
3. **Check Cloudflare tunnel**: `ps aux | grep cloudflared` — if not running, restart with `./cloudflare/start-cloudflare.sh`
4. **Restart everything** (if backend is down):
   ```bash
   cd /home/kimopro/hdnadb-prod
   npm run build  # in app/frontend/
   ./start.sh     # starts uvicorn
   ```
5. **Common causes**:
   - Backend process was killed (e.g. after testing) — restart with `./start.sh`
   - Frontend `dist/` is stale — rebuild with `npm run build` in `app/frontend/`
   - Cloudflare tunnel died — restart with `./cloudflare/start-cloudflare.sh`
   - The `backend.main:app` catch-all route always works; no StaticFiles mount to go stale

## Testing

- **Always verify frontend via `https://hdnadb.com/`**, not `localhost` — the Cloudflare tunnel and production entry point (`backend.production:app`) are the real deployment target.
- After any backend or frontend change: rebuild frontend (`npm run build` in `app/frontend/`), restart backend (`./start.sh`), and confirm the tunnel is up (`ps aux | grep cloudflared`). Then load `https://hdnadb.com/` and check the page renders without errors.

## Conventions

- Backend routes live in `app/backend/routers/`. Each router has its own file and is registered in `main.py`.
- Pydantic models for request/response are in `app/backend/models/`.
- All API routes are prefixed with `/api/v1/`.
- Frontend `dist/` is gitignored — it is built locally by the watcher (`watch-frontend.sh`). Never commit `dist/`.
- Raw data (`app/data/raw/`) and the DuckDB file are gitignored and must never be committed.
- `node_modules/` is gitignored; run `npm install` in `app/frontend/` after cloning.
- The conda environment is defined in `app/environment.yml`; the venv lives at `.venv/`.
- Cloudflare credentials (`cloudflare/tunnel-token`) are gitignored — never commit them.
