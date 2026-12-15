"""
pipeline/ingest_hdna_2026.py
============================
Builds a fresh DuckDB file from the October-2026 HDNA export
(`data/HDNA_database_10_18_2026_updated.tsv.gz`) that is **schema-identical**
to the live `hdnadb_extractions.duckdb`. Only the data changes.

Reads the .gz directly (no decompression to disk) via DuckDB's native CSV
reader, streaming straight into the final column layout.

The 2026 export renamed/added columns relative to the June-2026 one that
`ingest_extractions.py` handles. Translation applied here:

    2026 TSV column        ->  hdna_sites column
    ---------------------------------------------------
    #assembly_accession    ->  assembly_acc   (already a clean GCA_/GCF_ acc)
    seqID                  ->  seq_id
    sequence               ->  full_sequence
    spacer                 ->  spacer_sequence   ('.' -> NULL)
    stacking_score         ->  (dropped)
    pairing_score          ->  (dropped)
    total_score            ->  (dropped)
    putative_triplex       ->  (dropped)

The four score columns have no home in the existing schema and are dropped so
the API keeps working unchanged.

IMPORTANT: must be run with duckdb 0.10.3 — the version pinned in
requirements.txt and the one that wrote the current storage file. A newer
duckdb writes a storage format 0.10.3 cannot open.

Usage (from project root):
    uv run --python 3.11 --with 'duckdb==0.10.3' python pipeline/ingest_hdna_2026.py sample
    uv run --python 3.11 --with 'duckdb==0.10.3' python pipeline/ingest_hdna_2026.py build
    uv run --python 3.11 --with 'duckdb==0.10.3' python pipeline/ingest_hdna_2026.py caches
    uv run --python 3.11 --with 'duckdb==0.10.3' python pipeline/ingest_hdna_2026.py verify
"""

import os
import sys
import time
import logging
from pathlib import Path

import duckdb

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent

TSV_GZ = os.getenv("HDNA_TSV_GZ", str(ROOT / "data/HDNA_database_10_18_2026_updated.tsv.gz"))
DB_PATH = os.getenv("HDNA_OUT_DB", str(ROOT / "data/db/hdnadb_extractions_2026.duckdb"))
# Source of assembly_metadata (taxonomy + NCBI enrichment) to carry forward.
OLD_DB = os.getenv("HDNA_OLD_DB", str(ROOT / "data/db/hdnadb_extractions.duckdb"))
TEMP_DIR = os.getenv("DUCKDB_TEMP_DIR", str(ROOT / "data/db/duckdb_tmp"))
MEMORY_LIMIT = os.getenv("DUCKDB_MEMORY_LIMIT", "12GB")

# Positional column layout of the 2026 TSV. Everything is read as VARCHAR and
# cast in SQL for full control over the resulting types.
RAW_COLUMNS = {
    "assembly_accession": "VARCHAR",  # header is '#assembly_accession'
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
    "sequence": "VARCHAR",
    "seqID": "VARCHAR",
    "stacking_score": "VARCHAR",
    "pairing_score": "VARCHAR",
    "total_score": "VARCHAR",
    "putative_triplex": "VARCHAR",
}

# Column order and types copied verbatim from the live hdna_sites table.
# id is assigned inline with a streaming window so no second rewrite pass is
# needed (the table is ~26 GB; a rewrite would double the disk requirement).
PROJECTION = """
    (row_number() OVER ())::UINTEGER    AS id,
    COALESCE(
        NULLIF(regexp_extract(assembly_accession, 'GC[AF]_[0-9]+\\.[0-9]+', 0), ''),
        assembly_accession
    )                                   AS assembly_acc,
    "seqID"                             AS seq_id,
    "start"::UINTEGER                   AS "start",
    "end"::UINTEGER                     AS "end",
    left_arm                            AS left_arm,
    right_arm                           AS right_arm,
    arm_length::USMALLINT               AS arm_length,
    NULLIF(spacer, '.')                 AS spacer_sequence,
    spacer_length::UTINYINT             AS spacer_length,
    "sequence"                          AS full_sequence,
    total_length::USMALLINT             AS total_length,
    ga_pct::FLOAT                       AS ga_pct,
    ct_pct::FLOAT                       AS ct_pct,
    mirror_identity::FLOAT              AS mirror_identity,
    (is_perfect = 'True')               AS is_perfect
"""


def _read_csv_clause(tsv_gz: str, projection: str = PROJECTION, limit: int | None = None) -> str:
    cols = ", ".join(f"'{k}': '{v}'" for k, v in RAW_COLUMNS.items())
    sample_clause = f"\n    LIMIT {limit}" if limit else ""
    return f"""
    SELECT {projection}
    FROM read_csv(
        '{tsv_gz}',
        delim='\\t',
        header=true,
        compression='gzip',
        null_padding=true,
        columns={{{cols}}}
    ){sample_clause}
    """


def _connect(db_path: str, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    Path(TEMP_DIR).mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(db_path, read_only=read_only)
    conn.execute(f"SET temp_directory='{TEMP_DIR}'")
    conn.execute(f"SET memory_limit='{MEMORY_LIMIT}'")
    # Insertion order is preserved on purpose: the TSV is grouped by assembly,
    # so keeping it gives assembly-clustered row order (good zonemap pruning)
    # and makes the inline row_number() ids monotonic within an assembly.
    log.info("Connected: db=%s temp=%s mem=%s", db_path, TEMP_DIR, MEMORY_LIMIT)
    return conn


def sample(limit: int = 1000) -> None:
    """Read a small slice from the gz and print parsed rows + a shape profile."""
    conn = duckdb.connect()  # in-memory; no disk write
    conn.execute(f"SET temp_directory='{TEMP_DIR}'")
    conn.execute(f"CREATE TEMP TABLE s AS {_read_csv_clause(TSV_GZ, limit=limit)}")
    cols = [r[0] for r in conn.execute("DESCRIBE s").fetchall()]
    log.info("Columns: %s", cols)
    for row in conn.execute("SELECT * FROM s LIMIT 5").fetchall():
        print(dict(zip(cols, row)))
    print("\n-- sample profile --")
    prof = conn.execute("""
        SELECT count(*) AS n_rows,
               count(DISTINCT assembly_acc) AS distinct_acc,
               count(DISTINCT seq_id) AS distinct_seq,
               min(arm_length) AS min_arm, max(arm_length) AS max_arm,
               max(total_length) AS max_total, max(spacer_length) AS max_spacer,
               min(ga_pct) AS min_ga, max(ga_pct) AS max_ga,
               sum(is_perfect::INT) AS perfect_rows,
               sum((spacer_sequence IS NULL)::INT) AS null_spacers,
               sum((assembly_acc NOT LIKE 'GC%')::INT) AS bad_acc
        FROM s
    """)
    for d, v in zip([c[0] for c in prof.description], prof.fetchone()):
        print(f"  {d:14} = {v}")
    conn.close()


def build() -> None:
    """Full build: stream the entire gz into hdna_sites, then seed assemblies."""
    t0 = time.perf_counter()
    conn = _connect(DB_PATH)

    log.info("Building hdna_sites from %s ...", TSV_GZ)
    conn.execute("DROP TABLE IF EXISTS hdna_sites")
    conn.execute(f"CREATE TABLE hdna_sites AS {_read_csv_clause(TSV_GZ)}")
    n = conn.execute("SELECT count(*) FROM hdna_sites").fetchone()[0]
    log.info("Rows ingested: %d (%.1f min)", n, (time.perf_counter() - t0) / 60)

    log.info("Seeding assemblies ...")
    conn.execute("DROP TABLE IF EXISTS assemblies")
    conn.execute("CREATE TABLE assemblies (accession VARCHAR)")
    conn.execute("INSERT INTO assemblies SELECT DISTINCT assembly_acc FROM hdna_sites")
    na = conn.execute("SELECT count(*) FROM assemblies").fetchone()[0]
    log.info("Distinct assemblies: %d", na)

    _copy_assembly_metadata(conn)

    conn.execute("ANALYZE hdna_sites")
    conn.execute("CHECKPOINT")
    conn.close()
    log.info("Build done in %.1f min. DB: %s", (time.perf_counter() - t0) / 60, DB_PATH)


def _copy_assembly_metadata(conn: duckdb.DuckDBPyConnection) -> None:
    """Carry forward the enriched assembly_metadata table from the old DB.

    It holds the NCBI enrichment + taxonomy columns, which are keyed on
    accession and independent of the site data, so they transfer as-is.
    """
    if not Path(OLD_DB).exists():
        log.warning("Old DB not found at %s — skipping assembly_metadata copy", OLD_DB)
        return
    log.info("Copying assembly_metadata from %s ...", OLD_DB)
    conn.execute(f"ATTACH '{OLD_DB}' AS old (READ_ONLY)")
    conn.execute("DROP TABLE IF EXISTS assembly_metadata")
    # Replay the source DDL verbatim rather than CREATE TABLE AS SELECT: CTAS
    # silently drops the PRIMARY KEY(accession) constraint (and its implicit
    # uniqueness + ART index), which would leave the copy only column-compatible.
    ddl = conn.execute("""
        SELECT sql FROM duckdb_tables()
        WHERE database_name = 'old' AND table_name = 'assembly_metadata'
    """).fetchone()[0]
    conn.execute(ddl)
    conn.execute("INSERT INTO assembly_metadata SELECT * FROM old.assembly_metadata")
    conn.execute("DETACH old")
    nm = conn.execute("SELECT count(*) FROM assembly_metadata").fetchone()[0]
    matched = conn.execute("""
        SELECT count(*) FROM assemblies a
        JOIN assembly_metadata m ON m.accession = a.accession
    """).fetchone()[0]
    na = conn.execute("SELECT count(*) FROM assemblies").fetchone()[0]
    log.info("assembly_metadata rows: %d; covers %d/%d assemblies in the new data", nm, matched, na)


def caches() -> None:
    """Rebuild every derived cache table from the new hdna_sites."""
    t0 = time.perf_counter()
    conn = _connect(DB_PATH)

    log.info("assembly_stats_cache ...")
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

    log.info("global_stats_cache ...")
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

    log.info("arm_length_dist_cache ...")
    conn.execute("DROP TABLE IF EXISTS arm_length_dist_cache")
    conn.execute("""
        CREATE TABLE arm_length_dist_cache AS
        SELECT arm_length,
               COUNT(*)::BIGINT AS total,
               SUM(is_perfect::INT)::BIGINT AS perfect_count
        FROM hdna_sites GROUP BY arm_length
    """)

    log.info("spacer_length_dist_cache ...")
    conn.execute("DROP TABLE IF EXISTS spacer_length_dist_cache")
    conn.execute("""
        CREATE TABLE spacer_length_dist_cache AS
        SELECT spacer_length, COUNT(*)::BIGINT AS total
        FROM hdna_sites GROUP BY spacer_length
    """)

    log.info("proportion_dist_cache ...")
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
    log.info("Caches built in %.1f min", (time.perf_counter() - t0) / 60)


def verify() -> None:
    """Compare the new DB's schema against the live one, table by table."""
    new = _connect(DB_PATH, read_only=True)
    new.execute(f"ATTACH '{OLD_DB}' AS old (READ_ONLY)")

    def schema_of(db: str, table: str):
        rows = new.execute(
            "SELECT column_name, data_type FROM duckdb_columns() "
            "WHERE database_name = ? AND table_name = ? ORDER BY column_index",
            [db, table],
        ).fetchall()
        return [(c, t) for c, t in rows]

    old_tables = {r[0] for r in new.execute(
        "SELECT table_name FROM duckdb_tables() WHERE database_name='old'").fetchall()}
    new_tables = {r[0] for r in new.execute(
        "SELECT table_name FROM duckdb_tables() WHERE database_name != 'old'").fetchall()}

    print(f"tables only in old: {sorted(old_tables - new_tables) or 'none'}")
    print(f"tables only in new: {sorted(new_tables - old_tables) or 'none'}\n")

    newdb = DB_PATH.split("/")[-1].replace(".duckdb", "")

    def constraints_of(db: str, table: str):
        return sorted(new.execute(
            "SELECT constraint_type, constraint_text FROM duckdb_constraints() "
            "WHERE database_name = ? AND table_name = ?",
            [db, table],
        ).fetchall())

    ok = True
    for t in sorted(old_tables & new_tables):
        a, b = schema_of("old", t), schema_of(newdb, t)
        ca, cb = constraints_of("old", t), constraints_of(newdb, t)
        cols_ok, cons_ok = a == b, ca == cb
        if not (cols_ok and cons_ok):
            ok = False
        print(f"{t:26} cols={'MATCH' if cols_ok else 'DIFFER'} "
              f"constraints={'MATCH' if cons_ok else 'DIFFER'}")
        if not cols_ok:
            print(f"   old cols: {a}")
            print(f"   new cols: {b}")
        if not cons_ok:
            print(f"   old constraints: {ca}")
            print(f"   new constraints: {cb}")

    print("\n-- row counts --")
    for t in sorted(new_tables):
        n_new = new.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0]
        n_old = (new.execute(f'SELECT count(*) FROM old."{t}"').fetchone()[0]
                 if t in old_tables else None)
        print(f"{t:26} new={n_new:>12,}  old={n_old if n_old is None else f'{n_old:,}':>12}")

    print("\n-- data sanity --")
    for label, sql in [
        ("rows with non-GC accession", "SELECT count(*) FROM hdna_sites WHERE assembly_acc NOT LIKE 'GC%'"),
        ("rows with NULL seq_id", "SELECT count(*) FROM hdna_sites WHERE seq_id IS NULL"),
        ("rows with end <= start", 'SELECT count(*) FROM hdna_sites WHERE "end" <= "start"'),
        ("min/max id", "SELECT min(id) || ' / ' || max(id) FROM hdna_sites"),
        ("distinct id = rowcount", "SELECT count(DISTINCT id) = count(*) FROM hdna_sites"),
    ]:
        print(f"  {label:30} = {new.execute(sql).fetchone()[0]}")

    new.close()
    print(f"\nschema parity: {'OK' if ok else 'MISMATCH'}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sample"
    if cmd == "sample":
        sample(int(sys.argv[2]) if len(sys.argv) > 2 else 1000)
    elif cmd == "build":
        build()
    elif cmd == "caches":
        caches()
    elif cmd == "verify":
        verify()
    else:
        sys.exit(f"unknown command: {cmd} (expected sample|build|caches|verify)")
