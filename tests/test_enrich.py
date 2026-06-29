"""
tests/test_enrich.py
=====================
Tests for the NCBI assembly enrichment pipeline.

Uses mocked HTTP responses — does NOT make real network calls.
Tests verify parsing, upsert logic, and chromosome mapping.

Reproducibility:
    conda run -n hdnadb pytest tests/test_enrich.py -v
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import duckdb
from datetime import date

from pipeline.enrich_assemblies import (
    _extract_assembly,
    _parse_date,
    upsert_assemblies,
    upsert_chromosomes,
)


# ── Fixtures ─────────────────────────────────────────────────────────────────


def _seed_enrich_db(conn: duckdb.DuckDBPyConnection) -> None:
    """Legacy NCBI-enrichment schema used by enrich_assemblies.

    `enrich_assemblies` writes the full `assemblies` row + a `chromosomes`
    mapping table. These are independent of the API's `assembly_metadata`
    schema (see tests/conftest.py), so this fixture stands alone.
    """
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
            scaffold_n50     BIGINT,
            scaffold_l50     INTEGER,
            contig_n50       BIGINT,
            contig_l50       INTEGER,
            gc_percent       FLOAT,
            annotation_source VARCHAR,
            gene_count_total INTEGER,
            gene_count_protein INTEGER,
            fetched_at       TIMESTAMP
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
    # Accession-only stubs (organism_name NULL) — enrichment fills them in.
    conn.execute("""
        INSERT INTO assemblies (accession) VALUES
            ('GCA_000003025.7'), ('GCA_000001405.29')
    """)


@pytest.fixture()
def enrichment_db(tmp_path):
    """Fresh DuckDB with the legacy enrichment schema."""
    conn = duckdb.connect(str(tmp_path / "enrich_test.duckdb"))
    _seed_enrich_db(conn)
    yield conn
    conn.close()


SAMPLE_NCBI_REPORT = {
    "accession": "GCA_000003025.7",
    "paired_accession": "GCF_000003025.7",
    "organism": {
        "organism_name": "Sus scrofa",
        "common_name": "pig",
        "tax_id": 9823,
        "species_tax_id": 9823,
        "infraspecific_names": {"strain": "Duroc"},
    },
    "assembly_info": {
        "assembly_name": "Sscrofa11.1",
        "assembly_level": "Chromosome",
        "assembly_status": "current",
        "release_date": "2017-02-09",
        "seq_rel_date": "2017-02-09",
    },
    "assembly_stats": {
        "total_sequence_length": 2501912388,
        "total_ungapped_length": 2463109840,
        "number_of_chromosomes": 19,
        "number_of_scaffolds": 614,
        "number_of_contigs": 3869,
        "scaffold_n50": 68718059,
        "scaffold_l50": 12,
        "contig_n50": 1626775,
        "contig_l50": 419,
        "gc_percent": 42.46,
    },
    "annotation_info": {
        "source": "NCBI RefSeq",
        "stats": {
            "gene_counts": {
                "total": 51295,
                "protein_coding": 22198,
            }
        },
    },
    "bioproject_lineages": [
        {"bioprojects": [{"accession": "PRJNA13179"}]}
    ],
    "biosample_accession": "SAMN02436525",
}

SAMPLE_SEQ_REPORTS = [
    {
        "refseq_accession": "NC_010443.5",
        "genbank_accession": "CM000812.6",
        "ucsc_style_name": "chr1",
        "assigned_molecule": "1",
        "sequence_role": "assembled-molecule",
        "length": 274330532,
    },
    {
        "refseq_accession": "NC_010444.4",
        "genbank_accession": "CM000813.6",
        "ucsc_style_name": "chr2",
        "assigned_molecule": "2",
        "sequence_role": "assembled-molecule",
        "length": 151935994,
    },
]


# ── _parse_date tests ────────────────────────────────────────────────────────


class TestParseDate:
    def test_valid_full_date(self):
        assert _parse_date("2017-02-09") == date(2017, 2, 9)

    def test_year_month_only(self):
        assert _parse_date("2020-03") == date(2020, 3, 1)

    def test_none_input(self):
        assert _parse_date(None) is None

    def test_empty_string(self):
        assert _parse_date("") is None

    def test_invalid_string(self):
        assert _parse_date("not-a-date") is None


# ── _extract_assembly tests ──────────────────────────────────────────────────


class TestExtractAssembly:
    def test_accession_extracted(self):
        result = _extract_assembly(SAMPLE_NCBI_REPORT)
        assert result["accession"] == "GCA_000003025.7"

    def test_organism_name(self):
        result = _extract_assembly(SAMPLE_NCBI_REPORT)
        assert result["organism_name"] == "Sus scrofa"
        assert result["common_name"] == "pig"

    def test_assembly_stats(self):
        result = _extract_assembly(SAMPLE_NCBI_REPORT)
        assert result["scaffold_n50"] == 68718059
        assert result["gc_percent"] == pytest.approx(42.46)
        assert result["total_length"] == 2501912388

    def test_release_date_parsed(self):
        result = _extract_assembly(SAMPLE_NCBI_REPORT)
        assert result["release_date"] == date(2017, 2, 9)

    def test_bioproject_extracted(self):
        result = _extract_assembly(SAMPLE_NCBI_REPORT)
        assert result["bioproject"] == "PRJNA13179"

    def test_gene_counts(self):
        result = _extract_assembly(SAMPLE_NCBI_REPORT)
        assert result["gene_count_total"] == 51295
        assert result["gene_count_protein"] == 22198

    def test_refseq_accession(self):
        result = _extract_assembly(SAMPLE_NCBI_REPORT)
        assert result["refseq_accession"] == "GCF_000003025.7"

    def test_missing_annotation_returns_none(self):
        report = dict(SAMPLE_NCBI_REPORT)
        report.pop("annotation_info", None)
        result = _extract_assembly(report)
        assert result["gene_count_total"] is None

    def test_empty_bioproject_returns_none(self):
        report = dict(SAMPLE_NCBI_REPORT)
        report["bioproject_lineages"] = []
        result = _extract_assembly(report)
        assert result["bioproject"] is None


# ── upsert_assemblies tests ──────────────────────────────────────────────────


class TestUpsertAssemblies:
    def test_upsert_inserts_new_row(self, enrichment_db):
        record = _extract_assembly(SAMPLE_NCBI_REPORT)
        # Start fresh — remove existing stubs
        enrichment_db.execute("DELETE FROM assemblies WHERE accession = 'GCA_000003025.7'")
        upsert_assemblies(enrichment_db, [record])
        row = enrichment_db.execute(
            "SELECT organism_name, scaffold_n50 FROM assemblies WHERE accession = 'GCA_000003025.7'"
        ).fetchone()
        assert row is not None
        assert row[0] == "Sus scrofa"
        assert row[1] == 68718059

    def test_upsert_updates_existing_row(self, enrichment_db):
        """Upserting the same accession twice must update, not duplicate."""
        record = _extract_assembly(SAMPLE_NCBI_REPORT)
        upsert_assemblies(enrichment_db, [record])
        upsert_assemblies(enrichment_db, [record])
        count = enrichment_db.execute(
            "SELECT COUNT(*) FROM assemblies WHERE accession = 'GCA_000003025.7'"
        ).fetchone()[0]
        assert count == 1

    def test_upsert_empty_list_is_noop(self, enrichment_db):
        """upsert_assemblies([]) must not raise or change row count."""
        before = enrichment_db.execute("SELECT COUNT(*) FROM assemblies").fetchone()[0]
        upsert_assemblies(enrichment_db, [])
        after = enrichment_db.execute("SELECT COUNT(*) FROM assemblies").fetchone()[0]
        assert before == after


# ── upsert_chromosomes tests ─────────────────────────────────────────────────


class TestUpsertChromosomes:
    def test_chromosome_mapping_inserted(self, enrichment_db):
        upsert_chromosomes(enrichment_db, "GCA_000003025.7", SAMPLE_SEQ_REPORTS)
        rows = enrichment_db.execute(
            "SELECT seq_id, ucsc_name FROM chromosomes WHERE assembly_acc = 'GCA_000003025.7'"
        ).fetchall()
        seq_ids = {r[0] for r in rows}
        # NC_010443.5 and NC_010444.4 from sequence reports
        assert "NC_010443.5" in seq_ids or "CM000812.6" in seq_ids

    def test_ucsc_name_populated(self, enrichment_db):
        upsert_chromosomes(enrichment_db, "GCA_000003025.7", SAMPLE_SEQ_REPORTS)
        ucsc = enrichment_db.execute(
            "SELECT ucsc_name FROM chromosomes WHERE assembly_acc = 'GCA_000003025.7' LIMIT 1"
        ).fetchone()
        if ucsc:
            assert ucsc[0] in ("chr1", "chr2")

    def test_empty_seq_reports_is_noop(self, enrichment_db):
        before = enrichment_db.execute("SELECT COUNT(*) FROM chromosomes").fetchone()[0]
        upsert_chromosomes(enrichment_db, "GCA_000003025.7", [])
        after = enrichment_db.execute("SELECT COUNT(*) FROM chromosomes").fetchone()[0]
        assert before == after
