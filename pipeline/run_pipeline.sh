#!/usr/bin/env bash
# pipeline/run_pipeline.sh
# ========================
# Orchestrates the full ETL pipeline in order.
# Usage: bash pipeline/run_pipeline.sh [--db PATH] [--tsv GLOB]
#
# Steps:
#   1. Ingest TSV → DuckDB  (pipeline/ingest.py)
#   2. Build indexes + density windows  (pipeline/build_indexes.py)
#   3. Enrich assembly metadata from NCBI  (pipeline/enrich_assemblies.py)

set -euo pipefail

DB_PATH="${DB_PATH:-data/db/hdnadb.duckdb}"
TSV_GLOB="${TSV_GLOB:-data/raw/*.tsv}"

echo "═══════════════════════════════════════════"
echo "  HDNAdb Pipeline"
echo "  DB:  $DB_PATH"
echo "  TSV: $TSV_GLOB"
echo "═══════════════════════════════════════════"

echo ""
echo "▶ Step 1/3: Ingest TSV data..."
conda run -n hdnadb python pipeline/ingest.py --db "$DB_PATH" --tsv "$TSV_GLOB"

echo ""
echo "▶ Step 2/3: Build indexes and density windows..."
conda run -n hdnadb python pipeline/build_indexes.py --db "$DB_PATH"

echo ""
echo "▶ Step 3/3: Enrich assembly metadata from NCBI..."
conda run -n hdnadb python pipeline/enrich_assemblies.py --db "$DB_PATH"

echo ""
echo "✓ Pipeline complete."
