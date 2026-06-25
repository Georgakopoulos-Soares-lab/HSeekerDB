"""
pipeline/ingest_extractions.py
==============================
Builds a fresh DuckDB file from the HSEEKER_DB extractions TSV (gzipped).

Reads the .gz directly (no decompression to disk) via DuckDB's native CSV
reader, and uses the attached SSD for all temporary/spill storage so the
build does not exhaust the small local disk.

New TSV columns (June 2026 export):
    accession_id, start, end, arm_length, spacer_length, total_length,
    ga_pct, ct_pct, mirror_identity, is_perfect, left_arm, spacer,
    right_arm, full_sequence, seq_id

`accession_id` is a full scratch path ending in e.g.
`GCF_000007185.1_ASM718v1_genomic.fna.gz`; we parse out the clean assembly
accession (GCF_000007185.1).

Usage (from project root):
    conda run -n hdnadb python pipeline/ingest_extractions.py sample
    conda run -n hdnadb python pipeline/ingest_extractions.py build
"""

import os
import time
import logging
from pathlib import Path

import duckdb
import typer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

app = typer.Typer(add_completion=False)

# ── Paths (default to the SSD for everything heavy) ─────────────────────────
TSV_GZ = os.getenv(
    "HDNA_TSV_GZ",
    "/Users/kap4722/Downloads/hdnadb_exp/HSEEKER_DB_extractions_06_13_2026_01_22_2026.tsv.gz",
)
DB_PATH = os.getenv("DUCKDB_PATH", "/Volumes/PortableSSD/hdnadb_build/hdnadb_extractions.duckdb")
TEMP_DIR = os.getenv("DUCKDB_TEMP_DIR", "/Volumes/PortableSSD/hdnadb_build/duckdb_tmp")
MEMORY_LIMIT = os.getenv("DUCKDB_MEMORY_LIMIT", "12GB")

# Raw column types: read everything as VARCHAR, cast in SQL for full control.
RAW_COLUMNS = {
    "accession_id": "VARCHAR",
    "start": "VARCHAR",
    "end": "VARCHAR",
    "arm_length": "VARCHAR",
    "spacer_length": "VARCHAR",
    "total_length": "VARCHAR",
    "ga_pct": "VARCHAR",
    "ct_pct": "VARCHAR",
    "mirror_identity": "VARCHAR",
    "is_perfect": "VARCHAR",
    "left_arm": "VARCHAR",
    "spacer": "VARCHAR",
    "right_arm": "VARCHAR",
    "full_sequence": "VARCHAR",
    "seq_id": "VARCHAR",
}


def _read_csv_clause(tsv_gz: str, limit: int | None = None) -> str:
    cols = ", ".join(f"'{k}': '{v}'" for k, v in RAW_COLUMNS.items())
    sample_clause = f"\n    LIMIT {limit}" if limit else ""
    return f"""
    SELECT
        regexp_extract(accession_id, 'GC[AF]_[0-9]+\\.[0-9]+', 0) AS assembly_acc,
        seq_id                              AS seq_id,
        "start"::INTEGER                    AS start,
        "end"::INTEGER                      AS "end",
        left_arm                            AS left_arm,
        right_arm                           AS right_arm,
        arm_length::INTEGER                 AS arm_length,
        NULLIF(spacer, '.')                 AS spacer_sequence,
        spacer_length::INTEGER              AS spacer_length,
        full_sequence                       AS full_sequence,
        total_length::INTEGER               AS total_length,
        ga_pct::FLOAT                       AS ga_pct,
        ct_pct::FLOAT                       AS ct_pct,
        mirror_identity::FLOAT              AS mirror_identity,
        (is_perfect = 'True')               AS is_perfect
    FROM read_csv(
        '{tsv_gz}',
        delim='\\t',
        header=true,
        compression='gzip',
        null_padding=true,
        parallel=true,
        columns={{{cols}}}
    ){sample_clause}
    """


def _connect(db_path: str) -> duckdb.DuckDBPyConnection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    Path(TEMP_DIR).mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(db_path)
    conn.execute(f"SET temp_directory='{TEMP_DIR}'")
    conn.execute(f"SET memory_limit='{MEMORY_LIMIT}'")
    conn.execute("SET preserve_insertion_order=false")
    log.info("Connected: db=%s temp=%s mem=%s", db_path, TEMP_DIR, MEMORY_LIMIT)
    return conn


@app.command()
def sample(limit: int = typer.Option(1000, help="Rows to read for the preview")):
    """Read a small slice from the gz and print parsed rows + inferred shape."""
    conn = duckdb.connect()  # in-memory; no disk write
    conn.execute(f"SET temp_directory='{TEMP_DIR}'")
    rel = conn.execute(_read_csv_clause(TSV_GZ, limit=limit))
    rows = rel.fetchall()
    cols = [d[0] for d in rel.description]
    log.info("Columns: %s", cols)
    log.info("Read %d sample rows. First 8:", len(rows))
    for r in rows[:8]:
        print(dict(zip(cols, r)))
    # quick distinct-accession check on the sample
    conn.execute(f"CREATE TEMP TABLE s AS {_read_csv_clause(TSV_GZ, limit=limit)}")
    print("\n-- sample profile --")
    prof = conn.execute("""
        SELECT count(*) AS n_rows,
               count(DISTINCT assembly_acc) AS distinct_acc,
               min(arm_length) AS min_arm, max(arm_length) AS max_arm,
               max(total_length) AS max_total,
               min(ga_pct) AS min_ga, max(ga_pct) AS max_ga,
               sum(is_perfect::INT) AS perfect_rows,
               sum((spacer_sequence IS NULL)::INT) AS null_spacers
        FROM s
    """)
    for d, v in zip([c[0] for c in prof.description], prof.fetchone()):
        print(f"  {d:14} = {v}")
    print("\nexample assembly_acc:",
          conn.execute("SELECT DISTINCT assembly_acc FROM s LIMIT 5").fetchall())
    conn.close()


@app.command()
def build():
    """Full build: stream the entire gz into hdna_sites on the SSD."""
    t0 = time.perf_counter()
    conn = _connect(DB_PATH)
    log.info("Dropping any existing hdna_sites and rebuilding...")
    conn.execute("DROP TABLE IF EXISTS hdna_sites")
    conn.execute(f"CREATE TABLE hdna_sites AS {_read_csv_clause(TSV_GZ)}")
    n = conn.execute("SELECT count(*) FROM hdna_sites").fetchone()[0]
    log.info("Rows ingested: %d (%.1fs)", n, time.perf_counter() - t0)
    conn.close()
    _finalize()  # assign id + seed assemblies in a separate connection


def _finalize():
    """Assign a sequential `id` via a streaming rewrite, then seed assemblies.

    A whole-table UPDATE on ~1B rows OOMs; instead we rebuild the table with
    `row_number() OVER ()` (a streaming, low-memory window) into a new table
    and swap it in. Reads from the DB only — no gz re-parsing.
    """
    t0 = time.perf_counter()
    conn = _connect(DB_PATH)

    # If a prior run left an orphan all-NULL id column, drop it first.
    cols = [r[1] for r in conn.execute("PRAGMA table_info(hdna_sites)").fetchall()]
    exclude = " EXCLUDE (id)" if "id" in cols else ""

    log.info("Rewriting table with sequential id (streaming)...")
    conn.execute("DROP TABLE IF EXISTS hdna_sites_new")
    conn.execute(f"""
        CREATE TABLE hdna_sites_new AS
        SELECT row_number() OVER () AS id, *{exclude}
        FROM hdna_sites
    """)
    conn.execute("DROP TABLE hdna_sites")
    conn.execute("ALTER TABLE hdna_sites_new RENAME TO hdna_sites")
    log.info("id assigned (%.1fs)", time.perf_counter() - t0)

    log.info("Seeding assemblies stub...")
    conn.execute("CREATE TABLE IF NOT EXISTS assemblies (accession VARCHAR PRIMARY KEY)")
    conn.execute("""
        INSERT OR IGNORE INTO assemblies (accession)
        SELECT DISTINCT assembly_acc FROM hdna_sites
    """)
    na = conn.execute("SELECT count(*) FROM assemblies").fetchone()[0]
    log.info("Distinct assemblies: %d", na)

    conn.execute("ANALYZE hdna_sites")
    log.info("Finalize done in %.1fs. DB: %s", time.perf_counter() - t0, DB_PATH)
    conn.close()


@app.command()
def finalize():
    """Run only the id-assignment + assemblies-seed step on an existing table."""
    _finalize()


@app.command()
def build_caches(db_path: str = typer.Option(DB_PATH, "--db", help="Path to DuckDB file")):
    """Precompute small summary tables so hot endpoints don't scan 1B rows.

    Builds:
      - assembly_stats_cache(assembly_acc, total_sites, perfect_sites, unique_chromosomes)
      - global_stats_cache (single row of global aggregates)

    Run once after the table is final. Requires exclusive (read-write) access, so
    stop the API server first. Uses approx_quantile for the median to stay fast.
    """
    t0 = time.perf_counter()
    conn = _connect(db_path)

    log.info("Building assembly_stats_cache (grouped scan)...")
    conn.execute("DROP TABLE IF EXISTS assembly_stats_cache")
    conn.execute("""
        CREATE TABLE assembly_stats_cache AS
        SELECT
            assembly_acc,
            COUNT(*)::BIGINT                  AS total_sites,
            SUM(is_perfect::INT)::BIGINT      AS perfect_sites,
            COUNT(DISTINCT seq_id)::INTEGER   AS unique_chromosomes
        FROM hdna_sites
        GROUP BY assembly_acc
    """)

    log.info("Building global_stats_cache (global scan)...")
    conn.execute("DROP TABLE IF EXISTS global_stats_cache")
    conn.execute("""
        CREATE TABLE global_stats_cache AS
        SELECT
            (SELECT SUM(total_sites) FROM assembly_stats_cache)::BIGINT AS total_sites,
            (SELECT COUNT(*) FROM assembly_stats_cache)::INTEGER        AS unique_assemblies,
            COUNT(DISTINCT seq_id)::INTEGER                             AS unique_chromosomes,
            SUM(is_perfect::INT)::BIGINT                                AS perfect_sites,
            ROUND(AVG(arm_length)::DOUBLE, 2)                           AS arm_length_mean,
            approx_quantile(arm_length, 0.5)::DOUBLE                    AS arm_length_median,
            MIN(arm_length)::INTEGER                                    AS arm_length_min,
            MAX(arm_length)::INTEGER                                    AS arm_length_max,
            ROUND(AVG(spacer_length)::DOUBLE, 4)                        AS spacer_length_mean,
            ROUND(AVG(total_length)::DOUBLE, 2)                         AS total_length_mean,
            ROUND(AVG(mirror_identity)::DOUBLE, 3)                      AS mirror_identity_mean
        FROM hdna_sites
    """)
    conn.execute("CHECKPOINT")
    g = conn.execute("SELECT * FROM global_stats_cache").fetchone()
    na = conn.execute("SELECT COUNT(*) FROM assembly_stats_cache").fetchone()[0]
    conn.close()
    log.info("Caches built in %.1fs. assemblies=%d global=%s", time.perf_counter() - t0, na, g)


# Right-sized column projection used by `optimize`. Casts chosen from the
# observed value ranges over all 1.08B rows:
#   id<=1.08B -> UINTEGER, start/end<=1.20B -> UINTEGER,
#   arm_length<=1000 -> USMALLINT, spacer_length<=10 -> UTINYINT,
#   total_length<=2010 -> USMALLINT. Floats kept as-is.
_OPTIMIZED_PROJECTION = """
    id::UINTEGER                AS id,
    assembly_acc,
    seq_id,
    start::UINTEGER             AS start,
    "end"::UINTEGER             AS "end",
    left_arm,
    right_arm,
    arm_length::USMALLINT       AS arm_length,
    spacer_sequence,
    spacer_length::UTINYINT     AS spacer_length,
    full_sequence,
    total_length::USMALLINT     AS total_length,
    ga_pct,
    ct_pct,
    mirror_identity,
    is_perfect
"""


@app.command()
def build_dist_caches(db_path: str = typer.Option(DB_PATH, "--db", help="Path to DuckDB file")):
    """Precompute GLOBAL distribution tables for the dashboard (no-assembly path).

    Builds tiny tables so the homepage charts don't scan 1B rows:
      - arm_length_dist_cache(arm_length, total, perfect_count)   [per exact arm_length]
      - spacer_length_dist_cache(spacer_length, total)
      - proportion_dist_cache(proportion_type, bin_label, count)  [ga + ct, 10% bins]

    Requires exclusive access — stop the API server first.
    """
    t0 = time.perf_counter()
    conn = _connect(db_path)

    log.info("arm_length_dist_cache...")
    conn.execute("DROP TABLE IF EXISTS arm_length_dist_cache")
    conn.execute("""
        CREATE TABLE arm_length_dist_cache AS
        SELECT arm_length,
               COUNT(*)::BIGINT AS total,
               SUM(is_perfect::INT)::BIGINT AS perfect_count
        FROM hdna_sites GROUP BY arm_length
    """)

    log.info("spacer_length_dist_cache...")
    conn.execute("DROP TABLE IF EXISTS spacer_length_dist_cache")
    conn.execute("""
        CREATE TABLE spacer_length_dist_cache AS
        SELECT spacer_length, COUNT(*)::BIGINT AS total
        FROM hdna_sites GROUP BY spacer_length
    """)

    log.info("proportion_dist_cache...")
    conn.execute("DROP TABLE IF EXISTS proportion_dist_cache")
    conn.execute("""
        CREATE TABLE proportion_dist_cache AS
        SELECT 'ga' AS proportion_type, FLOOR(ga_pct / 10) * 10 AS bin_label, COUNT(*)::BIGINT AS count
        FROM hdna_sites GROUP BY bin_label
        UNION ALL
        SELECT 'ct' AS proportion_type, FLOOR(ct_pct / 10) * 10 AS bin_label, COUNT(*)::BIGINT AS count
        FROM hdna_sites GROUP BY bin_label
    """)
    conn.execute("CHECKPOINT")
    conn.close()
    log.info("Distribution caches built in %.1fs", time.perf_counter() - t0)


@app.command()
def optimize(
    out_path: str = typer.Option(
        "/Volumes/PortableSSD/hdnadb_build/hdnadb_optimized.duckdb",
        help="Path for the freshly-compacted optimized DB",
    ),
):
    """Compacting rewrite into a fresh DB file with right-sized types.

    Reclaims the ~50% dead blocks left by earlier rewrites (DuckDB never frees
    blocks in-place), recompresses every column, and shrinks integer columns.
    Preserves the existing assembly-clustered row order (no global re-sort).
    """
    t0 = time.perf_counter()
    if Path(out_path).exists():
        Path(out_path).unlink()

    conn = _connect(DB_PATH)  # source DB
    conn.execute(f"ATTACH '{out_path}' AS opt")

    log.info("Rewriting hdna_sites -> %s (right-sized, recompressed)...", out_path)
    conn.execute(f"""
        CREATE TABLE opt.hdna_sites AS
        SELECT {_OPTIMIZED_PROJECTION}
        FROM hdna_sites
    """)
    n = conn.execute("SELECT count(*) FROM opt.hdna_sites").fetchone()[0]
    log.info("Copied %d rows (%.1fs)", n, time.perf_counter() - t0)

    log.info("Copying assemblies table...")
    conn.execute("CREATE TABLE opt.assemblies AS SELECT * FROM assemblies")

    log.info("ANALYZE + CHECKPOINT on optimized DB...")
    conn.execute("ANALYZE opt.hdna_sites")
    conn.execute("CHECKPOINT opt")
    conn.execute("VACUUM")
    conn.close()
    log.info("Optimize done in %.1fs. New DB: %s", time.perf_counter() - t0, out_path)


if __name__ == "__main__":
    app()
