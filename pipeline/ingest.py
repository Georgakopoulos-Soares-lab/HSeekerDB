"""
pipeline/ingest.py
==================
Ingests the HDNA TSV file into DuckDB using DuckDB's native parallel CSV reader.

Usage (from project root):
    conda run -n hdnadb python pipeline/ingest.py

Environment variables (via .env):
    DUCKDB_PATH     - path to the DuckDB file (default: data/db/hdnadb.duckdb)
    HDNA_TSV_GLOB   - glob pattern for input TSV (default: data/raw/*.tsv)
"""

import time
import logging
from pathlib import Path

import duckdb
import typer
from dotenv import load_dotenv
import os

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

app = typer.Typer()

DB_PATH = os.getenv("DUCKDB_PATH", "data/db/hdnadb.duckdb")
TSV_GLOB = os.getenv("HDNA_TSV_GLOB", "data/raw/*.tsv")


def get_connection(db_path: str = DB_PATH) -> duckdb.DuckDBPyConnection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(db_path)


def run_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Create all tables from schema.sql."""
    schema_path = Path(__file__).parent / "schema.sql"
    sql = schema_path.read_text()
    conn.executemany("", [])  # no-op to ensure connection is live
    for statement in sql.split(";"):
        statement = statement.strip()
        if statement:
            conn.execute(statement)
    log.info("Schema applied.")


def ingest_tsv(conn: duckdb.DuckDBPyConnection, tsv_glob: str = TSV_GLOB) -> int:
    """
    Load TSV into hdna_sites using DuckDB parallel CSV reader.
    Returns the number of rows inserted.
    """
    log.info("Starting ingest from: %s", tsv_glob)
    t0 = time.perf_counter()

    # Drop + recreate for idempotent re-runs
    conn.execute("DROP TABLE IF EXISTS hdna_sites")
    conn.execute("DROP SEQUENCE IF EXISTS hdna_sites_seq")
    conn.execute("CREATE SEQUENCE hdna_sites_seq START 1")

    conn.execute(f"""
        CREATE TABLE hdna_sites AS
        SELECT
            nextval('hdna_sites_seq')           AS id,
            seqID                               AS seq_id,
            "start"::INTEGER                    AS start,
            "end"::INTEGER                      AS "end",
            sequence_of_arm                     AS arm_sequence,
            arm_length::SMALLINT                AS arm_length,
            NULLIF(sequence_of_spacer, '.')     AS spacer_sequence,
            spacer_length::TINYINT              AS spacer_length,
            sequence                            AS full_sequence,
            sequence_length::SMALLINT           AS sequence_length,
            "#assembly_accession"               AS assembly_acc,
            CASE WHEN is_run = 'True' THEN TRUE ELSE FALSE END::BOOLEAN AS is_run,
            ga_proportion::FLOAT                AS ga_proportion,
            gt_proportion::FLOAT                AS gt_proportion,
            at_proportion::FLOAT                AS at_proportion,
            is_HDNA::TINYINT                    AS is_hdna
        FROM read_csv(
            '{tsv_glob}',
            delim='\\t',
            header=true,
            null_padding=true,
            parallel=true,
            columns={{
                'seqID':                  'VARCHAR',
                'start':                  'VARCHAR',
                'end':                    'VARCHAR',
                'sequence_of_arm':        'VARCHAR',
                'arm_length':             'VARCHAR',
                'sequence_of_spacer':     'VARCHAR',
                'spacer_length':          'VARCHAR',
                'sequence':               'VARCHAR',
                'sequence_length':        'VARCHAR',
                '#assembly_accession':    'VARCHAR',
                'is_run':                 'VARCHAR',
                'ga_proportion':          'VARCHAR',
                'gt_proportion':          'VARCHAR',
                'at_proportion':          'VARCHAR',
                'is_HDNA':                'VARCHAR'
            }}
        )
    """)

    row_count = conn.execute("SELECT COUNT(*) FROM hdna_sites").fetchone()[0]
    elapsed = time.perf_counter() - t0
    log.info("Ingest complete: %d rows in %.1f seconds", row_count, elapsed)
    conn.execute("ANALYZE hdna_sites")
    log.info("ANALYZE done.")
    return row_count


def seed_assemblies_stub(conn: duckdb.DuckDBPyConnection) -> None:
    """
    Insert placeholder rows into assemblies for all unique accessions found in hdna_sites.
    Full metadata is filled in by enrich_assemblies.py.
    """
    conn.execute("""
        INSERT OR IGNORE INTO assemblies (accession)
        SELECT DISTINCT assembly_acc FROM hdna_sites
    """)
    count = conn.execute("SELECT COUNT(*) FROM assemblies").fetchone()[0]
    log.info("Assembly stubs inserted: %d", count)


@app.command()
def main(
    db_path: str = typer.Option(DB_PATH, "--db", help="Path to DuckDB file"),
    tsv_glob: str = typer.Option(TSV_GLOB, "--tsv", help="Glob pattern for input TSV files"),
    skip_schema: bool = typer.Option(False, "--skip-schema", help="Skip schema creation"),
):
    """Ingest HDNA TSV data into DuckDB."""
    conn = get_connection(db_path)
    try:
        if not skip_schema:
            run_schema(conn)
        row_count = ingest_tsv(conn, tsv_glob)
        seed_assemblies_stub(conn)
        typer.echo(f"✓ Ingested {row_count:,} rows into {db_path}")
    finally:
        conn.close()


if __name__ == "__main__":
    app()
