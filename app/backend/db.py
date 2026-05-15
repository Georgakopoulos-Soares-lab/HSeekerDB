"""
backend/db.py
=============
DuckDB connection management.

Strategy: one read-only connection per thread (thread-local storage).
FastAPI + uvicorn workers each maintain their own connection.
The DB file is written once by the pipeline, then opened read-only here.
"""
import threading
import logging
from contextlib import contextmanager
from pathlib import Path

import duckdb

from backend.config import settings

log = logging.getLogger(__name__)

_local = threading.local()


def _db_path() -> str:
    return settings.duckdb_path


def get_conn() -> duckdb.DuckDBPyConnection:
    """Return a thread-local read-only DuckDB connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        path = _db_path()
        if not Path(path).exists():
            raise RuntimeError(f"DuckDB file not found: {path}. Run the pipeline first.")
        _local.conn = duckdb.connect(path, read_only=True)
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
