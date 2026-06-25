"""
tests/conftest.py
==================
Shared pytest fixtures that build an in-memory DuckDB with representative test data.

All tests use this fixture instead of the production database.
This makes tests fast, isolated, and fully reproducible without the 12 GB source file.
"""
import os
import pytest
import duckdb
from pathlib import Path

# Point the backend at the in-memory fixture DB during tests
TEST_DB = ":memory:"


@pytest.fixture(scope="session")
def test_db_path(tmp_path_factory) -> str:
    """
    Create a temporary DuckDB file seeded with representative test data.
    Returned path is used by all tests in the session.
    """
    db_dir = tmp_path_factory.mktemp("db")
    db_path = str(db_dir / "test_hdnadb.duckdb")
    conn = duckdb.connect(db_path)
    _seed_db(conn)
    conn.close()
    return db_path


def _seed_db(conn: duckdb.DuckDBPyConnection) -> None:
    """Create tables and insert representative rows matching the production schema."""

    # ── Schema ──────────────────────────────────────────────────────────
    conn.execute("CREATE SEQUENCE hdna_sites_seq START 1")
    conn.execute("""
        CREATE TABLE hdna_sites (
            id              BIGINT PRIMARY KEY DEFAULT nextval('hdna_sites_seq'),
            seq_id          VARCHAR NOT NULL,
            start           INTEGER NOT NULL,
            "end"           INTEGER NOT NULL,
            arm_sequence    VARCHAR NOT NULL,
            arm_length      SMALLINT NOT NULL,
            spacer_sequence VARCHAR,
            spacer_length   TINYINT NOT NULL DEFAULT 0,
            full_sequence   VARCHAR NOT NULL,
            sequence_length SMALLINT NOT NULL,
            assembly_acc    VARCHAR NOT NULL,
            is_run          BOOLEAN NOT NULL DEFAULT FALSE,
            ga_proportion   FLOAT NOT NULL,
            gt_proportion   FLOAT NOT NULL,
            at_proportion   FLOAT NOT NULL,
            is_hdna         TINYINT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE assemblies (
            accession        VARCHAR PRIMARY KEY,
            refseq_accession VARCHAR,
            assembly_name    VARCHAR,
            organism_name    VARCHAR,
            common_name      VARCHAR,
            tax_id           INTEGER,
            species_tax_id   INTEGER,
            assembly_level   VARCHAR,
            assembly_status  VARCHAR,
            release_date     DATE,
            seq_rel_date     DATE,
            bioproject       VARCHAR,
            biosample        VARCHAR,
            infraspecific_name VARCHAR,
            total_length     BIGINT,
            ungapped_length  BIGINT,
            num_chromosomes  INTEGER,
            num_scaffolds    INTEGER,
            num_contigs      INTEGER,
            scaffold_n50     INTEGER,
            scaffold_l50     INTEGER,
            contig_n50       INTEGER,
            contig_l50       INTEGER,
            gc_percent       FLOAT,
            annotation_source VARCHAR,
            gene_count_total INTEGER,
            gene_count_protein INTEGER,
            fetched_at       TIMESTAMP DEFAULT now()
        )
    """)

    conn.execute("""
        CREATE TABLE chromosomes (
            seq_id          VARCHAR NOT NULL,
            assembly_acc    VARCHAR NOT NULL,
            ucsc_name       VARCHAR,
            ensembl_name    VARCHAR,
            chromosome_role VARCHAR,
            length          BIGINT,
            PRIMARY KEY (seq_id, assembly_acc)
        )
    """)

    conn.execute("""
        CREATE TABLE hdna_density_windows (
            assembly_acc    VARCHAR NOT NULL,
            seq_id          VARCHAR NOT NULL,
            window_start    INTEGER NOT NULL,
            window_end      INTEGER NOT NULL,
            window_size     INTEGER NOT NULL,
            total_sites     INTEGER NOT NULL,
            hdna_sites      INTEGER NOT NULL,
            hdna_density    FLOAT NOT NULL,
            avg_ga_prop     FLOAT,
            avg_gt_prop     FLOAT,
            avg_at_prop     FLOAT,
            PRIMARY KEY (assembly_acc, seq_id, window_start, window_size)
        )
    """)

    # ── Seed data ────────────────────────────────────────────────────────
    # Assembly metadata
    conn.execute("""
        INSERT INTO assemblies (accession, assembly_name, organism_name, common_name,
            tax_id, assembly_level, total_length, scaffold_n50, gc_percent)
        VALUES
            ('GCA_000003025.7', 'Sscrofa11.1', 'Sus scrofa', 'pig',
             9823, 'Chromosome', 2501912388, 68718059, 42.46),
            ('GCA_000001405.29', 'GRCh38.p14', 'Homo sapiens', 'human',
             9606, 'Chromosome', 3099441038, 67794873, 38.87)
    """)

    # Chromosome mappings
    conn.execute("""
        INSERT INTO chromosomes (seq_id, assembly_acc, ucsc_name, ensembl_name, chromosome_role, length)
        VALUES
            ('CM000812.6', 'GCA_000003025.7', 'chr1', '1', 'assembled-molecule', 274330532),
            ('CM000813.6', 'GCA_000003025.7', 'chr2', '2', 'assembled-molecule', 151935994),
            ('NC_000001.11', 'GCA_000001405.29', 'chr1', '1', 'assembled-molecule', 248956422)
    """)

    # HDNA sites: 12 rows — mix of is_hdna 0 and 1, two assemblies, two chromosomes
    rows = [
        # (seq_id, start, end, arm_seq, arm_len, sp_seq, sp_len, full_seq, seq_len, acc, is_run, ga, gt, at, is_hdna)
        ("CM000812.6", 10837, 10858, "aataaagaaa",     10, "t",       1, "aataaagaaataaagaaataa",     21, "GCA_000003025.7", False, 0.9,  0.2,  0.9,  0),
        ("CM000812.6", 23936, 23959, "aaaaacaaaaa",    11, "c",       1, "aaaaacaaaaacaaaaacaaaaa",   23, "GCA_000003025.7", False, 0.909,0.0,  0.909,0),
        ("CM000812.6", 88807, 88831, "gccccccccccc",   12, None,      0, "gccccccccccccccccccccccg",  24, "GCA_000003025.7", False, 0.083,0.083,0.0,  1),
        ("CM000812.6",141023,141049, "ggcggggggg",     10, "cagggg",  6, "ggcgggggggcagggggggggggcgg",26, "GCA_000003025.7", False, 0.9,  0.9,  0.0,  1),
        ("CM000812.6",214104,214131, "ggagagagagag",   12, "gga",     3, "ggagagagagagggagagagagagagg",27,"GCA_000003025.7", False, 1.0,  0.583,0.417,1),
        ("CM000812.6",214113,214134, "gagggagaga",     10, "g",       1, "gagggagagagagagagggag",     21, "GCA_000003025.7", False, 1.0,  0.6,  0.4,  1),
        ("CM000813.6", 50000, 50025, "aaaaaaaaaa",     10, None,      0, "aaaaaaaaaaaaaaaaaaaa",      20, "GCA_000003025.7", False, 1.0,  0.0,  1.0,  0),
        ("CM000813.6",100000,100030, "gtgtgtgtgt",     10, "g",       1, "gtgtgtgtgtggtgtgtgtgtg",    22, "GCA_000003025.7", False, 0.5,  1.0,  0.5,  0),
        # Human assembly rows
        ("NC_000001.11",5000,  5025, "gcgcgcgcgc",    10, "t",       1, "gcgcgcgcgctgcgcgcgcgc",    22, "GCA_000001405.29",False, 0.5, 0.5, 0.0,  1),
        ("NC_000001.11",6000,  6020, "aaaaaaaaaa",     10, None,      0, "aaaaaaaaaaaaaaaaaaaa",      20, "GCA_000001405.29",False, 1.0,  0.0,  1.0,  0),
        ("NC_000001.11",7000,  7022, "tttttttttt",     10, "a",       1, "ttttttttttatttttttttt",     22, "GCA_000001405.29",False, 0.0,  0.9,  0.9,  0),
        ("NC_000001.11",8000,  8030, "gccccccccc",     10, None,      0, "gcccccccccccccccccccg",     22, "GCA_000001405.29",False, 0.1,  0.1,  0.0,  1),
    ]
    conn.executemany("""
        INSERT INTO hdna_sites
            (seq_id, start, "end", arm_sequence, arm_length, spacer_sequence, spacer_length,
             full_sequence, sequence_length, assembly_acc, is_run,
             ga_proportion, gt_proportion, at_proportion, is_hdna)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)

    # Pre-computed density windows (1kb resolution for test data)
    conn.execute("""
        INSERT INTO hdna_density_windows
            (assembly_acc, seq_id, window_start, window_end, window_size,
             total_sites, hdna_sites, hdna_density, avg_ga_prop, avg_gt_prop, avg_at_prop)
        VALUES
            ('GCA_000003025.7', 'CM000812.6',      0, 999,      1000, 2, 0, 0.0, 0.9, 0.1, 0.9),
            ('GCA_000003025.7', 'CM000812.6',  88000, 88999,    1000, 1, 1, 1000.0, 0.083, 0.083, 0.0),
            ('GCA_000003025.7', 'CM000812.6', 141000, 141999,   1000, 1, 1, 1000.0, 0.9, 0.9, 0.0),
            ('GCA_000003025.7', 'CM000812.6', 214000, 214999,   1000, 2, 2, 2000.0, 1.0, 0.592, 0.408),
            ('GCA_000003025.7', 'CM000813.6',  50000, 50999,    1000, 1, 0, 0.0, 1.0, 0.0, 1.0),
            ('GCA_000001405.29','NC_000001.11', 5000,  5999,    1000, 1, 1, 1000.0, 0.5, 0.5, 0.0)
    """)


@pytest.fixture(autouse=True)
def patch_db_path(test_db_path, monkeypatch):
    """
    Automatically patch backend settings so every test uses the temp DB.
    Applies to all tests in the session automatically (autouse=True).
    """
    monkeypatch.setenv("DUCKDB_PATH", test_db_path)
    # Force re-import of settings with patched env
    import importlib
    import backend.config as cfg_mod
    monkeypatch.setattr(cfg_mod.settings, "duckdb_path", test_db_path)
    import backend.db as db_mod
    # Reset thread-local so a fresh connection is opened against test DB
    if hasattr(db_mod._local, "conn") and db_mod._local.conn:
        db_mod._local.conn.close()
        db_mod._local.conn = None
