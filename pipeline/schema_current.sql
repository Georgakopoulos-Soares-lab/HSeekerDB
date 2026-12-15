-- =============================================================================
-- HSeekerDB — CURRENT DuckDB schema (Oct-2026 dataset, 16-column mirror-repeat model)
--
-- Generated from the live file `hdnadb_extractions.duckdb` (DuckDB 0.10.3), which is
-- built by `pipeline/ingest_hdna_2026.py`. This is DOCUMENTATION of what is deployed —
-- the ingest script creates the tables itself (types are UINTEGER/USMALLINT/UTINYINT, set
-- by the build's casts). The older `pipeline/schema.sql` describes the pre-June-2026
-- is_hdna/arm_sequence model and is kept only for the legacy `pipeline/ingest.py`.
--
-- Do not apply this blindly to a populated DB; it is for reference and for building
-- empty test fixtures. Regenerate after any schema change:
--   duckdb.connect(DB, read_only=True).execute("select sql from duckdb_tables()")
-- =============================================================================

-- ---------------------------------------------------------------------------
-- hdna_sites  (622,480,159 rows)
-- Core table, one row per mirror-repeat site. `start`/`end` are reserved words: always double-quote.
-- `id` is a dense 1..N row number assigned at build time (cursor pagination key); no PK/UNIQUE
-- constraint is declared (built with CTAS). Rows are physically clustered by assembly_acc, which
-- is what makes `assembly_acc = ?` zone-map prune (use `=`, never `IN (?)`, on DuckDB 0.10.x).
-- ---------------------------------------------------------------------------
CREATE TABLE hdna_sites(id UINTEGER, assembly_acc VARCHAR, seq_id VARCHAR, "start" UINTEGER, "end" UINTEGER, left_arm VARCHAR, right_arm VARCHAR, arm_length USMALLINT, spacer_sequence VARCHAR, spacer_length UTINYINT, full_sequence VARCHAR, total_length USMALLINT, ga_pct FLOAT, ct_pct FLOAT, mirror_identity FLOAT, is_perfect BOOLEAN);

-- ---------------------------------------------------------------------------
-- assembly_metadata  (195,246 rows)
-- NCBI assembly metadata + 8 taxonomic ranks (domain..species). May hold assemblies that have
-- no sites in the current dataset; join to assembly_stats_cache to count only assemblies with sites.
-- ---------------------------------------------------------------------------
CREATE TABLE assembly_metadata(accession VARCHAR PRIMARY KEY, refseq_accession VARCHAR, assembly_name VARCHAR, organism_name VARCHAR, common_name VARCHAR, tax_id INTEGER, species_tax_id INTEGER, assembly_level VARCHAR, assembly_status VARCHAR, release_date DATE, seq_rel_date DATE, bioproject VARCHAR, biosample VARCHAR, infraspecific_name VARCHAR, total_length BIGINT, ungapped_length BIGINT, num_chromosomes INTEGER, num_scaffolds INTEGER, num_contigs INTEGER, scaffold_n50 BIGINT, scaffold_l50 INTEGER, contig_n50 BIGINT, contig_l50 INTEGER, gc_percent FLOAT, annotation_source VARCHAR, gene_count_total INTEGER, gene_count_protein INTEGER, fetched_at DATE, "domain" VARCHAR, kingdom VARCHAR, phylum VARCHAR, "class" VARCHAR, "order" VARCHAR, "family" VARCHAR, genus VARCHAR, species VARCHAR);

-- ---------------------------------------------------------------------------
-- assemblies  (173,551 rows)
-- Accession list (enrichment-progress count).
-- ---------------------------------------------------------------------------
CREATE TABLE assemblies(accession VARCHAR);

-- ---------------------------------------------------------------------------
-- assembly_stats_cache  (173,551 rows)
-- Per-assembly site/perfect counts: powers the assembly list and the taxonomy aggregates.
-- ---------------------------------------------------------------------------
CREATE TABLE assembly_stats_cache(assembly_acc VARCHAR, total_sites BIGINT, perfect_sites BIGINT, unique_chromosomes INTEGER);

-- ---------------------------------------------------------------------------
-- global_stats_cache  (1 rows)
-- Single row of dataset-wide aggregates (powers /stats/global).
-- ---------------------------------------------------------------------------
CREATE TABLE global_stats_cache(total_sites BIGINT, unique_assemblies INTEGER, unique_chromosomes INTEGER, perfect_sites BIGINT, arm_length_mean DOUBLE, arm_length_median DOUBLE, arm_length_min INTEGER, arm_length_max INTEGER, spacer_length_mean DOUBLE, total_length_mean DOUBLE, mirror_identity_mean DOUBLE);

-- ---------------------------------------------------------------------------
-- arm_length_dist_cache  (1,849 rows)
-- Global arm-length histogram (powers /stats/by-arm-length without a scan).
-- ---------------------------------------------------------------------------
CREATE TABLE arm_length_dist_cache(arm_length USMALLINT, total BIGINT, perfect_count BIGINT);

-- ---------------------------------------------------------------------------
-- spacer_length_dist_cache  (11 rows)
-- Global spacer-length histogram.
-- ---------------------------------------------------------------------------
CREATE TABLE spacer_length_dist_cache(spacer_length UTINYINT, total BIGINT);

-- ---------------------------------------------------------------------------
-- proportion_dist_cache  (8 rows)
-- Global GA/CT proportion histogram.
-- ---------------------------------------------------------------------------
CREATE TABLE proportion_dist_cache(proportion_type VARCHAR, bin_label FLOAT, count BIGINT);
