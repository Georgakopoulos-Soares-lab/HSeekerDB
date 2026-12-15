"""
backend/config.py
=================
Application settings loaded from environment / .env file.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    duckdb_path: str = "/Users/kap4722/Desktop/hdnadb/data/db/hdnadb_extractions.duckdb"
    ncbi_api_key: str = ""
    ncbi_email: str = ""

    # Deployment: where the entrypoint fetches the .duckdb file from on first boot
    # (e.g. an R2/S3/Backblaze object URL). Empty in local dev.
    db_download_url: str = ""
    # Extra CORS origins (comma-separated) appended to the built-in defaults.
    cors_origins: str = ""

    # DuckDB resource limits. DuckDB sizes itself from the *host's* RAM/cores and
    # ignores container (cgroup) limits, so on a small container one big scan gets
    # the process OOM-killed. Empty / 0 = auto: when a cgroup memory limit is
    # detected, use ~60% of it and at most 4 threads; otherwise leave DuckDB's
    # defaults (local dev on a big machine). Override with DUCKDB_MEMORY_LIMIT
    # (e.g. "1500MB") / DUCKDB_THREADS.
    duckdb_memory_limit: str = ""
    duckdb_threads: int = 0
    # Where DuckDB spills when a query exceeds duckdb_memory_limit. Empty = a
    # directory under the system temp dir (container-local disk, never the
    # persistent data volume).
    duckdb_temp_dir: str = ""

    # API tunables
    default_page_size: int = 1000
    max_page_size: int = 5000
    export_chunk_size: int = 10_000

    # ── Sequence scoring tools (annotation feature) ──────────────────────────
    # Path to the compiled triplexator binary. Empty → auto-detect under
    # <repo>/tools/triplexator/bin/triplexator.
    triplexator_bin: str = ""
    # Command used to launch Rscript for the Bioconductor `triplex` package.
    # Empty → auto-detect `conda run -n rtriplex Rscript`. Override in prod.
    rscript_cmd: str = ""
    # Max sequences accepted in a single /scoring/annotate request (current page).
    scoring_max_batch: int = 2000

    @property
    def extra_cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
