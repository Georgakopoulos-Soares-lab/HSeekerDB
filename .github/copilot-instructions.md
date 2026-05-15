# HDNAdb Project Guidelines

## Architecture

- **Backend**: FastAPI app in `app/backend/`. Entry point for dev is `backend.main:app`; production entry is `backend.production:app` (also mounts the compiled frontend).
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

## Conventions

- Backend routes live in `app/backend/routers/`. Each router has its own file and is registered in `main.py`.
- Pydantic models for request/response are in `app/backend/models/`.
- All API routes are prefixed with `/api/v1/`.
- Frontend `dist/` is gitignored — it is built locally by the watcher (`watch-frontend.sh`). Never commit `dist/`.
- Raw data (`app/data/raw/`) and the DuckDB file are gitignored and must never be committed.
- `node_modules/` is gitignored; run `npm install` in `app/frontend/` after cloning.
- The conda environment is defined in `app/environment.yml`; the venv lives at `.venv/`.
- Cloudflare credentials (`cloudflare/tunnel-token`) are gitignored — never commit them.
