"""
Tests for building a DuckDB database from the new HSeeker extraction export.

These tests use tiny compressed fixtures and never touch the full production
extraction file.
"""

from __future__ import annotations

import gzip
import io
import tarfile
import textwrap
from pathlib import Path

import duckdb
import pytest

from pipeline.build_extractions_duckdb import BuildConfig, build_database


EXTRACTION_TSV = textwrap.dedent("""\
    accession_id\tstart\tend\tarm_length\tspacer_length\ttotal_length\tga_pct\tct_pct\tmirror_identity\tis_perfect\tleft_arm\tspacer\tright_arm\tfull_sequence\tseq_id
    /scratch/files/GCF_000007185.1_ASM718v1_genomic.fna.gz\t100\t119\t10\t0\t20\t100.0\t0.0\t100.0\tTrue\taaaaaaaaaa\t.\taaaaaaaaaa\taaaaaaaaaaaaaaaaaaaa\tNC_003551.1
    /scratch/files/GCA_000001405.29_GRCh38_genomic.fna.gz\t200\t222\t10\t3\t23\t50.0\t25.0\t90.0\tFalse\tacgtacgtac\ttt\tcatgcatgca\tacgtacgtactttcatgcatgca\tNC_000001.11
""")


@pytest.fixture()
def extraction_tsv_gz(tmp_path: Path) -> Path:
    path = tmp_path / "extract.tsv.gz"
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        handle.write(EXTRACTION_TSV)
    return path


@pytest.fixture()
def metadata_db(tmp_path: Path) -> Path:
    path = tmp_path / "metadata.duckdb"
    conn = duckdb.connect(str(path))
    try:
        conn.execute("""
            CREATE TABLE assemblies (
                accession VARCHAR PRIMARY KEY,
                refseq_accession VARCHAR,
                assembly_name VARCHAR,
                organism_name VARCHAR,
                common_name VARCHAR,
                tax_id INTEGER,
                species_tax_id INTEGER,
                assembly_level VARCHAR,
                assembly_status VARCHAR,
                release_date DATE,
                seq_rel_date DATE,
                bioproject VARCHAR,
                biosample VARCHAR,
                infraspecific_name VARCHAR,
                total_length BIGINT,
                ungapped_length BIGINT,
                num_chromosomes INTEGER,
                num_scaffolds INTEGER,
                num_contigs INTEGER,
                scaffold_n50 INTEGER,
                scaffold_l50 INTEGER,
                contig_n50 INTEGER,
                contig_l50 INTEGER,
                gc_percent FLOAT,
                annotation_source VARCHAR,
                gene_count_total INTEGER,
                gene_count_protein INTEGER,
                fetched_at TIMESTAMP DEFAULT now()
            )
        """)
        conn.execute("""
            INSERT INTO assemblies (accession, assembly_name, organism_name, common_name, tax_id)
            VALUES ('GCF_000007185.1', 'ASM718v1', 'Synthetic metadata organism', 'meta', 123)
        """)
        conn.execute("""
            CREATE TABLE chromosomes (
                seq_id VARCHAR NOT NULL,
                assembly_acc VARCHAR NOT NULL,
                ucsc_name VARCHAR,
                ensembl_name VARCHAR,
                chromosome_role VARCHAR,
                length BIGINT
            )
        """)
        conn.execute("""
            INSERT INTO chromosomes
            VALUES ('NC_003551.1', 'GCF_000007185.1', 'chrMeta', 'meta1', 'assembled-molecule', 123456)
        """)
    finally:
        conn.close()
    return path


def build_fixture_db(tmp_path: Path, input_path: Path, metadata_db: Path | None = None) -> Path:
    output = tmp_path / "hdnadb_extractions.duckdb"
    result = build_database(
        BuildConfig(
            input_path=input_path,
            output_path=output,
            metadata_db=metadata_db,
            force=True,
        )
    )
    assert result.row_count == 2
    assert result.source_row_count == 2
    assert result.validation_status == "passed"
    return output


def test_build_from_tsv_gz_maps_new_schema(tmp_path: Path, extraction_tsv_gz: Path, metadata_db: Path):
    db_path = build_fixture_db(tmp_path, extraction_tsv_gz, metadata_db)
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info('hdna_sites')").fetchall()
        }
        assert "left_arm" in cols
        assert "right_arm" in cols
        assert "ct_pct" in cols
        assert "ct_proportion" in cols
        assert "mirror_identity" in cols
        assert "is_perfect" in cols
        assert "arm_sequence" in cols
        assert "sequence_length" in cols
        assert "gt_proportion" not in cols
        assert "at_proportion" not in cols
        assert "is_run" not in cols

        row = conn.execute("""
            SELECT assembly_acc, spacer_sequence, is_perfect, is_hdna, arm_sequence,
                   left_arm, right_arm, total_length, sequence_length,
                   ga_pct, ct_pct, ga_proportion, ct_proportion, mirror_identity
            FROM hdna_sites
            WHERE source_accession_id LIKE '%GCF_000007185.1%'
        """).fetchone()
        assert row == (
            "GCF_000007185.1",
            None,
            True,
            1,
            "aaaaaaaaaa",
            "aaaaaaaaaa",
            "aaaaaaaaaa",
            20,
            20,
            100.0,
            0.0,
            1.0,
            0.0,
            100.0,
        )
    finally:
        conn.close()


def test_metadata_and_validation_tables_are_populated(tmp_path: Path, extraction_tsv_gz: Path, metadata_db: Path):
    db_path = build_fixture_db(tmp_path, extraction_tsv_gz, metadata_db)
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        organism = conn.execute("""
            SELECT organism_name FROM assemblies WHERE accession = 'GCF_000007185.1'
        """).fetchone()[0]
        assert organism == "Synthetic metadata organism"

        stub = conn.execute("""
            SELECT organism_name FROM assemblies WHERE accession = 'GCA_000001405.29'
        """).fetchone()[0]
        assert stub is None

        chromosome = conn.execute("""
            SELECT ucsc_name, length FROM chromosomes
            WHERE assembly_acc = 'GCF_000007185.1' AND seq_id = 'NC_003551.1'
        """).fetchone()
        assert chromosome == ("chrMeta", 123456)

        metadata = dict(conn.execute("SELECT key, value FROM build_metadata").fetchall())
        assert metadata["validation_status"] == "passed"
        assert metadata["row_count"] == "2"
        assert metadata["source_row_count"] == "2"
        assert "accession_id" in metadata["input_header_json"]
    finally:
        conn.close()


def test_default_density_table_is_empty_unless_requested(tmp_path: Path, extraction_tsv_gz: Path):
    db_path = build_fixture_db(tmp_path, extraction_tsv_gz)
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        count = conn.execute("SELECT COUNT(*) FROM hdna_density_windows").fetchone()[0]
        assert count == 0
        cols = {row[1] for row in conn.execute("PRAGMA table_info('hdna_density_windows')").fetchall()}
        assert "avg_ct_prop" in cols
        assert "avg_mirror_identity" in cols
        assert "avg_gt_prop" not in cols
        assert "avg_at_prop" not in cols
    finally:
        conn.close()


def test_skip_indexes_omits_hdna_site_indexes(tmp_path: Path, extraction_tsv_gz: Path):
    output = tmp_path / "hdnadb_extractions.duckdb"
    build_database(
        BuildConfig(
            input_path=extraction_tsv_gz,
            output_path=output,
            metadata_db=None,
            force=True,
            skip_indexes=True,
        )
    )
    conn = duckdb.connect(str(output), read_only=True)
    try:
        metadata = dict(conn.execute("SELECT key, value FROM build_metadata").fetchall())
        assert metadata["indexes_created"] == "false"
        index_count = conn.execute("""
            SELECT COUNT(*) FROM duckdb_indexes()
            WHERE table_name = 'hdna_sites'
        """).fetchone()[0]
        assert index_count == 0
    finally:
        conn.close()


def test_tar_gz_input_streams_without_extracting(tmp_path: Path):
    tar_path = tmp_path / "extracts.tar.gz"
    payload = EXTRACTION_TSV.encode("utf-8")
    info = tarfile.TarInfo("nested/extract.tsv")
    info.size = len(payload)
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.addfile(info, io.BytesIO(payload))

    db_path = build_fixture_db(tmp_path, tar_path)
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        assert conn.execute("SELECT COUNT(*) FROM hdna_sites").fetchone()[0] == 2
        selected = dict(conn.execute("SELECT key, value FROM build_metadata").fetchall())["selected_tar_member"]
        assert selected == "nested/extract.tsv"
    finally:
        conn.close()
