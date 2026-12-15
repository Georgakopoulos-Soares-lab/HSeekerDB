"""
backend/db.py
=============
DuckDB connection management.

Strategy: one read-only connection per thread (thread-local storage).
FastAPI + uvicorn workers each maintain their own connection.
The DB file is written once by the pipeline, then opened read-only here.
"""
from __future__ import annotations

import os
import tempfile
import threading
import logging
from contextlib import contextmanager
from pathlib import Path

import duckdb

from backend.config import settings

log = logging.getLogger(__name__)

_local = threading.local()
_limits_logged = False


def _db_path() -> str:
    return settings.duckdb_path


def _container_memory_bytes() -> int | None:
    """Memory limit of the enclosing container (cgroup v2, then v1), or None."""
    for f in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            raw = Path(f).read_text().strip()
        except OSError:
            continue
        if raw.isdigit():
            n = int(raw)
            # cgroup v1 reports a huge sentinel (~2^63) when unlimited.
            if 0 < n < (1 << 50):
                return n
    return None


def _resource_settings() -> tuple[str | None, int | None]:
    """(memory_limit, threads) to apply to DuckDB, or None to keep its default."""
    mem = settings.duckdb_memory_limit.strip() or None
    threads = settings.duckdb_threads or None
    cg = _container_memory_bytes()
    if cg is not None:
        if mem is None:
            mem = f"{max(256, int(cg * 0.6) // (1024 * 1024))}MB"
        if threads is None:
            threads = min(4, os.cpu_count() or 4)
    return mem, threads


def _apply_resource_limits(conn: duckdb.DuckDBPyConnection) -> None:
    """Cap DuckDB's memory/threads so a heavy query fails with a clean error
    (or spills to disk) instead of getting the whole container OOM-killed.

    These are instance-wide settings, so repeating them per thread-local
    connection is harmless. Each knob is applied on its own so one bad value
    (e.g. a typo in DUCKDB_MEMORY_LIMIT) does not silently drop the others.
    """
    global _limits_logged
    mem, threads = _resource_settings()
    temp = settings.duckdb_temp_dir or str(Path(tempfile.gettempdir()) / "hdnadb_duckdb_tmp")

    def _try(name: str, fn) -> None:
        try:
            fn()
        except Exception as exc:  # never block startup on a tuning knob
            log.warning("Could not apply DuckDB %s: %s", name, exc)

    if mem:
        _try("memory_limit", lambda: conn.execute(f"SET memory_limit='{mem}'"))
    if threads:
        _try("threads", lambda: conn.execute(f"SET threads={int(threads)}"))

    def _set_temp() -> None:
        # DuckDB refuses to change temp_directory (even to the same value) once
        # it has spilled, so only set it when it differs.
        if conn.execute("SELECT current_setting('temp_directory')").fetchone()[0] == temp:
            return
        Path(temp).mkdir(parents=True, exist_ok=True)
        conn.execute("SET temp_directory='{}'".format(temp.replace("'", "''")))

    _try("temp_directory", _set_temp)

    if not _limits_logged:   # one line per process, not one per worker thread
        _limits_logged = True
        log.info("DuckDB limits: memory_limit=%s threads=%s temp=%s",
                 mem or "default", threads or "default", temp)


def get_conn() -> duckdb.DuckDBPyConnection:
    """Return a thread-local read-only DuckDB connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        path = _db_path()
        if not Path(path).exists():
            raise RuntimeError(f"DuckDB file not found: {path}. Run the pipeline first.")
        _local.conn = duckdb.connect(path, read_only=True)
        _apply_resource_limits(_local.conn)
        log.debug("Opened DuckDB read-only connection (thread %s)", threading.current_thread().name)
    return _local.conn


@contextmanager
def query_ctx():
    """Context manager yielding a read-only connection."""
    conn = get_conn()
    yield conn


def close_conn() -> None:
    """Close the thread-local connection (called on worker shutdown)."""
    if hasattr(_local, "conn") and _local.conn is not None:
        _local.conn.close()
        _local.conn = None
