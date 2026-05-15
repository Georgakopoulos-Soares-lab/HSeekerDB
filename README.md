# hdnadb

High-diversity DNA database and API.

Quick start

- Backend: see `app/backend` (FastAPI). Use the environment in `app/environment.yml`.
- Frontend: prebuilt static site in `app/frontend/dist` — served by any static host or by the backend.

Repository notes

- Sensitive credentials and runtime files are ignored in `.gitignore` (e.g. `cloudflare/tunnel-token`, `app/data/`, `logs/`, `run/`).

How to push changes

```bash
export PATH="/home/kimopro/miniconda3/envs/tools/bin:$PATH"
cd /home/kimopro/hdnadb-prod
git add .
git commit -m "Your message"
git push
```
