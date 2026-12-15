-- =============================================================
-- HDNAdb DuckDB Schema  —  *** LEGACY (pre-June-2026 model) ***
--
-- This is the OLD is_hdna / arm_sequence / ga_proportion schema. It is kept only
-- because the legacy `pipeline/ingest.py` still loads it. It does NOT describe the
-- deployed database. The current schema (left_arm/right_arm, is_perfect,
-- mirror_identity, ga_pct/ct_pct, UINTEGER ids, taxonomy columns, cache tables)
-- is documented in `pipeline/schema_current.sql` and built by
-- `pipeline/ingest_hdna_2026.py`.
--
-- Run via: duckdb data/db/hdnadb.duckdb < pipeline/schema.sql
-- =============================================================

-- -----------------------------------------------
-- 1. Primary table: hdna_sites
-- -----------------------------------------------
CREATE SEQUENCE IF NOT EXISTS hdna_sites_seq START 1;

CREATE TABLE IF NOT EXISTS hdna_sites (
    id              BIGINT NOT NULL DEFAULT nextval('hdna_sites_seq'),
    seq_id          VARCHAR NOT NULL,
    start           INTEGER NOT NULL,
    "end"           INTEGER NOT NULL,
    arm_sequence    VARCHAR NOT NULL,
    arm_length      SMALLINT NOT NULL,
    spacer_sequence VARCHAR,           -- NULL when original value is '.'
    spacer_length   TINYINT NOT NULL DEFAULT 0,
    full_sequence   VARCHAR NOT NULL,
    sequence_length SMALLINT NOT NULL,
    assembly_acc    VARCHAR NOT NULL,
    is_run          BOOLEAN NOT NULL DEFAULT FALSE,
    ga_proportion   FLOAT NOT NULL,
    gt_proportion   FLOAT NOT NULL,
    at_proportion   FLOAT NOT NULL,
    is_hdna         TINYINT NOT NULL,
    PRIMARY KEY (id)
);

-- -----------------------------------------------
-- 2. Assembly metadata (populated by enrich_assemblies.py)
-- -----------------------------------------------
CREATE TABLE IF NOT EXISTS assemblies (
    accession           VARCHAR PRIMARY KEY,
    refseq_accession    VARCHAR,
    assembly_name       VARCHAR,
    organism_name       VARCHAR,
    common_name         VARCHAR,
    tax_id              INTEGER,
    species_tax_id      INTEGER,
    assembly_level      VARCHAR,
    assembly_status     VARCHAR,
    release_date        DATE,
    seq_rel_date        DATE,
    bioproject          VARCHAR,
    biosample           VARCHAR,
    infraspecific_name  VARCHAR,
    total_length        BIGINT,
    ungapped_length     BIGINT,
    num_chromosomes     INTEGER,
    num_scaffolds       INTEGER,
    num_contigs         INTEGER,
    scaffold_n50        INTEGER,
    scaffold_l50        INTEGER,
    contig_n50          INTEGER,
    contig_l50          INTEGER,
    gc_percent          FLOAT,
    annotation_source   VARCHAR,
    gene_count_total    INTEGER,
    gene_count_protein  INTEGER,
    fetched_at          TIMESTAMP DEFAULT now()
);

-- -----------------------------------------------
-- 3. Chromosome name mapping (seq_id <-> chr name)
-- -----------------------------------------------
CREATE TABLE IF NOT EXISTS chromosomes (
    seq_id          VARCHAR NOT NULL,
    assembly_acc    VARCHAR NOT NULL,
    ucsc_name       VARCHAR,
    ensembl_name    VARCHAR,
    chromosome_role VARCHAR,
    length          BIGINT,
    PRIMARY KEY (seq_id, assembly_acc)
);

-- -----------------------------------------------
-- 4. Pre-computed density windows (populated by build_indexes.py)
-- -----------------------------------------------
CREATE TABLE IF NOT EXISTS hdna_density_windows (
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
);

-- -----------------------------------------------
-- 5. Indexes (created after ingest for speed)
-- -----------------------------------------------
-- NOTE: run pipeline/build_indexes.py to create these after full ingest
