"""
tests/test_db_limits.py
========================
DuckDB resource limits (backend/db.py).

DuckDB sizes its memory/threads from the *host*, ignoring the container's cgroup
limit, so on a 2 GB Railway container one large scan got the process OOM-killed.
backend.db now caps memory/threads (auto-derived from the cgroup limit, or set
via DUCKDB_MEMORY_LIMIT / DUCKDB_THREADS) and points spill files at local temp.
"""
import duckdb
import pytest

import backend.db as db_mod
from backend.config import settings

GIB = 1024 ** 3


def _setting(conn, name: str) -> str:
    return str(conn.execute(f"SELECT current_setting('{name}')").fetchone()[0])


def _reference(memory: str) -> str:
    ref = duckdb.connect()
    ref.execute(f"SET memory_limit='{memory}'")
    return _setting(ref, "memory_limit")


@pytest.fixture
def no_overrides(monkeypatch):
    monkeypatch.setattr(settings, "duckdb_memory_limit", "")
    monkeypatch.setattr(settings, "duckdb_threads", 0)


class TestResourceSettings:
    def test_unconstrained_host_keeps_duckdb_defaults(self, monkeypatch, no_overrides):
        monkeypatch.setattr(db_mod, "_container_memory_bytes", lambda: None)
        assert db_mod._resource_settings() == (None, None)

    def test_container_limit_derives_cap_and_threads(self, monkeypatch, no_overrides):
        monkeypatch.setattr(db_mod, "_container_memory_bytes", lambda: 2 * GIB)
        mem, threads = db_mod._resource_settings()
        assert mem == f"{int(2 * GIB * 0.6) // (1024 * 1024)}MB"      # ≈ 1228 MB
        assert 1 <= threads <= 4

    def test_tiny_container_has_floor(self, monkeypatch, no_overrides):
        monkeypatch.setattr(db_mod, "_container_memory_bytes", lambda: 100 * 1024 * 1024)
        assert db_mod._resource_settings()[0] == "256MB"

    def test_explicit_settings_win_over_container(self, monkeypatch):
        monkeypatch.setattr(db_mod, "_container_memory_bytes", lambda: 2 * GIB)
        monkeypatch.setattr(settings, "duckdb_memory_limit", "900MB")
        monkeypatch.setattr(settings, "duckdb_threads", 2)
        assert db_mod._resource_settings() == ("900MB", 2)

    def test_explicit_settings_apply_without_container(self, monkeypatch):
        monkeypatch.setattr(db_mod, "_container_memory_bytes", lambda: None)
        monkeypatch.setattr(settings, "duckdb_memory_limit", "700MB")
        monkeypatch.setattr(settings, "duckdb_threads", 3)
        assert db_mod._resource_settings() == ("700MB", 3)


class TestCgroupDetection:
    def _patch_files(self, monkeypatch, files: dict):
        real = db_mod.Path

        class FakePath(type(real("/"))):
            def read_text(self, *a, **k):
                key = str(self)
                if key in files:
                    return files[key]
                raise FileNotFoundError(key)

        monkeypatch.setattr(db_mod, "Path", FakePath)

    def test_cgroup_v2_limit(self, monkeypatch):
        self._patch_files(monkeypatch, {"/sys/fs/cgroup/memory.max": "2147483648\n"})
        assert db_mod._container_memory_bytes() == 2 * GIB

    def test_cgroup_v2_unlimited(self, monkeypatch):
        self._patch_files(monkeypatch, {"/sys/fs/cgroup/memory.max": "max\n"})
        assert db_mod._container_memory_bytes() is None

    def test_cgroup_v1_limit_and_sentinel(self, monkeypatch):
        v1 = "/sys/fs/cgroup/memory/memory.limit_in_bytes"
        self._patch_files(monkeypatch, {v1: "4294967296"})
        assert db_mod._container_memory_bytes() == 4 * GIB
        self._patch_files(monkeypatch, {v1: "9223372036854771712"})   # v1 "unlimited" sentinel
        assert db_mod._container_memory_bytes() is None

    def test_no_cgroup_files(self, monkeypatch):
        self._patch_files(monkeypatch, {})
        assert db_mod._container_memory_bytes() is None


class TestAppliedToConnection:
    def test_limits_applied_on_new_connection(self, monkeypatch, tmp_path):
        monkeypatch.setattr(settings, "duckdb_memory_limit", "512MB")
        monkeypatch.setattr(settings, "duckdb_threads", 2)
        monkeypatch.setattr(settings, "duckdb_temp_dir", str(tmp_path / "spill"))
        conn = db_mod.get_conn()
        assert _setting(conn, "memory_limit") == _reference("512MB")
        assert _setting(conn, "threads") == "2"
        assert _setting(conn, "temp_directory") == str(tmp_path / "spill")
        assert (tmp_path / "spill").is_dir()

    def test_bad_limit_never_breaks_connection(self, monkeypatch):
        monkeypatch.setattr(settings, "duckdb_memory_limit", "not-a-size")
        conn = db_mod.get_conn()          # must not raise
        assert conn.execute("SELECT count(*) FROM hdna_sites").fetchone()[0] == 12

    def test_bad_memory_limit_does_not_drop_other_knobs(self, monkeypatch, tmp_path):
        monkeypatch.setattr(settings, "duckdb_memory_limit", "not-a-size")
        monkeypatch.setattr(settings, "duckdb_threads", 3)
        monkeypatch.setattr(settings, "duckdb_temp_dir", str(tmp_path / "spill2"))
        conn = db_mod.get_conn()
        assert _setting(conn, "threads") == "3"
        assert _setting(conn, "temp_directory") == str(tmp_path / "spill2")

    def test_unchanged_temp_dir_is_not_reset(self, monkeypatch, tmp_path):
        # DuckDB rejects any SET temp_directory once it has spilled, so a new
        # worker-thread connection must skip the SET when the value is unchanged.
        monkeypatch.setattr(settings, "duckdb_temp_dir", str(tmp_path / "spill3"))
        conn = db_mod.get_conn()
        calls = []

        class Spy:
            def execute(self, sql, *a):
                calls.append(sql)
                return conn.execute(sql, *a)

        db_mod._apply_resource_limits(Spy())
        assert not any(c.startswith("SET temp_directory") for c in calls)

    def test_default_temp_dir_is_not_beside_data_volume(self, monkeypatch, no_overrides):
        monkeypatch.setattr(settings, "duckdb_temp_dir", "")
        monkeypatch.setattr(db_mod, "_container_memory_bytes", lambda: None)
        conn = db_mod.get_conn()
        temp = _setting(conn, "temp_directory")
        assert temp.endswith("hdnadb_duckdb_tmp")
        assert not temp.startswith(str(db_mod.Path(settings.duckdb_path).parent))
