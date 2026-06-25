"""
tests/test_pipeline.py
=======================
Tests for the ingest and build_indexes pipeline steps.

These tests use a small synthetic TSV fixture — they do NOT touch the 12 GB source file.

Reproducibility:
    conda run -n hdnadb pytest tests/test_pipeline.py -v

Each test is self-contained: creates a temp TSV, ingests it, and validates output.
"""
import textwrap
from pathlib import Path

import duckdb
import pytest

from pipeline.ingest import run_schema, ingest_tsv, seed_assemblies_stub, get_connection
from pipeline.build_indexes import create_indexes, build_density_windows


# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture()
def sample_tsv(tmp_path) -> Path:
    """Write a minimal TSV matching the production schema into a temp file."""
    content = textwrap.dedent("""\
        seqID\tstart\tend\tsequence_of_arm\tarm_length\tsequence_of_spacer\tspacer_length\tsequence\tsequence_length\t#assembly_accession\tis_run\tga_proportion\tgt_proportion\tat_proportion\tis_HDNA
        CM000812.6\t10837\t10858\taataaagaaa\t10\tt\t1\taataaagaaataaagaaataa\t21\tGCA_000003025.7\tFalse\t0.9\t0.2\t0.9\t0
        CM000812.6\t88807\t88831\tgccccccccccc\t12\t.\t0\tgccccccccccccccccccccccg\t24\tGCA_000003025.7\tFalse\t0.083\t0.083\t0.0\t1
        CM000812.6\t141023\t141049\tggcggggggg\t10\tcagggg\t6\tggcgggggggcagggggggggggcgg\t26\tGCA_000003025.7\tFalse\t0.9\t0.9\t0.0\t1
        CM000812.6\t214104\t214131\tggagagagagag\t12\tgga\t3\tggagagagagagggagagagagagagg\t27\tGCA_000003025.7\tFalse\t1.0\t0.583\t0.417\t1
        NC_000001.11\t5000\t5025\tgcgcgcgcgc\t10\tt\t1\tgcgcgcgcgctgcgcgcgcgc\t22\tGCA_000001405.29\tFalse\t0.5\t0.5\t0.0\t1
        NC_000001.11\t6000\t6020\taaaaaaaaaa\t10\t.\t0\taaaaaaaaaaaaaaaaaaaa\t20\tGCA_000001405.29\tFalse\t1.0\t0.0\t1.0\t0
    """)
    tsv = tmp_path / "test_data.tsv"
    tsv.write_text(content)
    return tsv


@pytest.fixture()
def fresh_db(tmp_path) -> duckdb.DuckDBPyConnection:
    """Return an open connection to a fresh DuckDB file."""
    db_path = str(tmp_path / "test_ingest.duckdb")
    conn = get_connection(db_path)
    yield conn
    conn.close()


# ── Schema tests ─────────────────────────────────────────────────────────────


class TestSchema:
    """SPEC-01: DuckDB schema is created correctly."""

    def test_all_tables_created(self, fresh_db):
        """All four tables defined in schema.sql must exist after run_schema()."""
        run_schema(fresh_db)
        tables = {
            row[0]
            for row in fresh_db.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
            ).fetchall()
        }
        assert "assemblies" in tables, "assemblies table missing"
        assert "chromosomes" in tables, "chromosomes table missing"
        assert "hdna_density_windows" in tables, "hdna_density_windows table missing"

    def test_schema_is_idempotent(self, fresh_db):
        """Running run_schema() twice must not raise an error (IF NOT EXISTS)."""
        run_schema(fresh_db)
        run_schema(fresh_db)  # second call — should not fail

    def test_assemblies_columns(self, fresh_db):
        """assemblies table must contain gc_percent and scaffold_n50 columns."""
        run_schema(fresh_db)
        # DuckDB information_schema.columns gives column_name in position 3
        cols = {
            row[0]
            for row in fresh_db.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'assemblies'"
            ).fetchall()
        }
        assert "gc_percent" in cols
        assert "scaffold_n50" in cols
        assert "organism_name" in cols


# ── Ingest tests ─────────────────────────────────────────────────────────────


class TestIngest:
    """SPEC-02: TSV ingestion produces correct row counts and data types."""

    def test_row_count(self, fresh_db, sample_tsv):
        """Ingest of 6-row TSV must produce exactly 6 rows in hdna_sites."""
        run_schema(fresh_db)
        count = ingest_tsv(fresh_db, str(sample_tsv))
        assert count == 6

    def test_spacer_dot_becomes_null(self, fresh_db, sample_tsv):
        """Rows with sequence_of_spacer='.' must have spacer_sequence=NULL."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        null_rows = fresh_db.execute(
            "SELECT COUNT(*) FROM hdna_sites WHERE spacer_sequence IS NULL"
        ).fetchone()[0]
        assert null_rows == 2, f"Expected 2 NULL spacer rows, got {null_rows}"

    def test_is_run_cast_to_boolean(self, fresh_db, sample_tsv):
        """is_run='False' in TSV must be stored as BOOLEAN False (not string)."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        non_false = fresh_db.execute(
            "SELECT COUNT(*) FROM hdna_sites WHERE is_run = true"
        ).fetchone()[0]
        assert non_false == 0

    def test_is_hdna_values(self, fresh_db, sample_tsv):
        """is_hdna must be TINYINT with values 0 or 1 only."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        invalid = fresh_db.execute(
            "SELECT COUNT(*) FROM hdna_sites WHERE is_hdna NOT IN (0, 1)"
        ).fetchone()[0]
        assert invalid == 0

    def test_hdna_count_correct(self, fresh_db, sample_tsv):
        """TSV has 4 rows with is_HDNA=1 and 2 with is_HDNA=0."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        hdna = fresh_db.execute(
            "SELECT SUM(is_hdna) FROM hdna_sites"
        ).fetchone()[0]
        assert hdna == 4

    def test_assembly_accession_stripped(self, fresh_db, sample_tsv):
        """#assembly_accession column name must be stripped of '#' prefix."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        accs = {
            row[0]
            for row in fresh_db.execute(
                "SELECT DISTINCT assembly_acc FROM hdna_sites"
            ).fetchall()
        }
        assert "GCA_000003025.7" in accs
        assert "GCA_000001405.29" in accs

    def test_unique_ids_assigned(self, fresh_db, sample_tsv):
        """Each row must have a unique sequential id."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        total = fresh_db.execute("SELECT COUNT(*) FROM hdna_sites").fetchone()[0]
        distinct_ids = fresh_db.execute("SELECT COUNT(DISTINCT id) FROM hdna_sites").fetchone()[0]
        assert total == distinct_ids

    def test_seed_assemblies_stub(self, fresh_db, sample_tsv):
        """After seeding stubs, assemblies table contains one row per unique accession."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        seed_assemblies_stub(fresh_db)
        count = fresh_db.execute("SELECT COUNT(*) FROM assemblies").fetchone()[0]
        assert count == 2

    def test_ga_proportion_range(self, fresh_db, sample_tsv):
        """ga_proportion values must all be in [0.0, 1.0]."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        out_of_range = fresh_db.execute(
            "SELECT COUNT(*) FROM hdna_sites WHERE ga_proportion < 0.0 OR ga_proportion > 1.0"
        ).fetchone()[0]
        assert out_of_range == 0


# ── Index tests ───────────────────────────────────────────────────────────────


class TestIndexes:
    """SPEC-02: Post-ingest indexes are created correctly."""

    def test_indexes_created(self, fresh_db, sample_tsv):
        """All expected indexes must exist after create_indexes()."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        create_indexes(fresh_db)
        # DuckDB exposes indexes via pragma_indexes
        indexes = {
            row[0]
            for row in fresh_db.execute(
                "SELECT index_name FROM duckdb_indexes()"
            ).fetchall()
        }
        assert "idx_hdna_assembly" in indexes
        assert "idx_hdna_region" in indexes
        assert "idx_hdna_classification" in indexes

    def test_density_windows_built(self, fresh_db, sample_tsv):
        """Density windows must be built for all three window sizes."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        build_density_windows(fresh_db)
        for ws in [1_000, 100_000, 1_000_000]:
            count = fresh_db.execute(
                f"SELECT COUNT(*) FROM hdna_density_windows WHERE window_size = {ws}"
            ).fetchone()[0]
            assert count > 0, f"No density windows for window_size={ws}"

    def test_density_hdna_sites_le_total(self, fresh_db, sample_tsv):
        """In every density window, hdna_sites must be <= total_sites."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        build_density_windows(fresh_db)
        bad = fresh_db.execute(
            "SELECT COUNT(*) FROM hdna_density_windows WHERE hdna_sites > total_sites"
        ).fetchone()[0]
        assert bad == 0

    def test_density_non_negative(self, fresh_db, sample_tsv):
        """hdna_density must be >= 0 in all windows."""
        run_schema(fresh_db)
        ingest_tsv(fresh_db, str(sample_tsv))
        build_density_windows(fresh_db)
        bad = fresh_db.execute(
            "SELECT COUNT(*) FROM hdna_density_windows WHERE hdna_density < 0"
        ).fetchone()[0]
        assert bad == 0
