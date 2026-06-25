"""
pipeline/enrich_metadata.py
============================
Populate `assembly_metadata` table in the new DB by:
  1. Copying records that already exist in the old DB (fast, no network).
  2. Fetching NCBI Datasets API v2 for accessions only in the new DB.
  3. Writing any unresolvable accessions to data/missing_assemblies.txt.

Usage (from project root):
    # Step 1 – create table and seed from old DB:
    conda run -n hdnadb python pipeline/enrich_metadata.py init

    # Step 2 – fetch NCBI for new-only accessions (resumable):
    conda run -n hdnadb python pipeline/enrich_metadata.py fetch
    conda run -n hdnadb python pipeline/enrich_metadata.py fetch --concurrency 8

    # Step 3 – write still-missing accessions to txt:
    conda run -n hdnadb python pipeline/enrich_metadata.py report

    # Or run all three in sequence:
    conda run -n hdnadb python pipeline/enrich_metadata.py run-all
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import date, datetime
from pathlib import Path

import duckdb
import httpx
import typer
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

app = typer.Typer(add_completion=False)

NEW_DB   = os.getenv("DUCKDB_PATH", "data/db/hdnadb_extractions.duckdb")
OLD_DB   = os.getenv("OLD_DUCKDB_PATH", "data/db/hdnadb.duckdb")
MISSING_TXT = Path("data/missing_assemblies.txt")

NCBI_API_KEY = os.getenv("NCBI_API_KEY", "")
NCBI_BASE    = "https://api.ncbi.nlm.nih.gov/datasets/v2"
BATCH_SIZE   = 100
RATE_DELAY   = 0.3 if NCBI_API_KEY else 0.6


# ── Schema ────────────────────────────────────────────────────────────────────

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS assembly_metadata (
    accession            VARCHAR PRIMARY KEY,
    refseq_accession     VARCHAR,
    assembly_name        VARCHAR,
    organism_name        VARCHAR,
    common_name          VARCHAR,
    tax_id               INTEGER,
    species_tax_id       INTEGER,
    assembly_level       VARCHAR,
    assembly_status      VARCHAR,
    release_date         DATE,
    seq_rel_date         DATE,
    bioproject           VARCHAR,
    biosample            VARCHAR,
    infraspecific_name   VARCHAR,
    total_length         BIGINT,
    ungapped_length      BIGINT,
    num_chromosomes      INTEGER,
    num_scaffolds        INTEGER,
    num_contigs          INTEGER,
    scaffold_n50         BIGINT,
    scaffold_l50         INTEGER,
    contig_n50           BIGINT,
    contig_l50           INTEGER,
    gc_percent           FLOAT,
    annotation_source    VARCHAR,
    gene_count_total     INTEGER,
    gene_count_protein   INTEGER,
    fetched_at           DATE
)
"""

_INSERT_COLS = """
    accession, refseq_accession, assembly_name, organism_name, common_name,
    tax_id, species_tax_id, assembly_level, assembly_status,
    release_date, seq_rel_date, bioproject, biosample, infraspecific_name,
    total_length, ungapped_length, num_chromosomes, num_scaffolds, num_contigs,
    scaffold_n50, scaffold_l50, contig_n50, contig_l50, gc_percent,
    annotation_source, gene_count_total, gene_count_protein, fetched_at
"""

UPSERT_SQL = f"""
    INSERT OR REPLACE INTO assembly_metadata ({_INSERT_COLS})
    VALUES (?,?,?,?,?, ?,?,?,?,?, ?,?,?,?,?, ?,?,?,?,?, ?,?,?,?,?, ?,?,?)
"""


# ── NCBI helpers (self-contained, no import from enrich_assemblies) ───────────

def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        parts = s.split("-")
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        if len(parts) == 2:
            return date(int(parts[0]), int(parts[1]), 1)
    except (ValueError, TypeError):
        pass
    return None


def _extract(report: dict) -> dict:
    org   = report.get("organism", {})
    info  = report.get("assembly_info", {})
    stats = report.get("assembly_stats", {})
    ann   = report.get("annotation_info", {}) or {}
    bps   = report.get("bioproject_lineages", [])
    bp    = bps[0].get("bioprojects", [{}])[0].get("accession") if bps else None
    return {
        "accession":          report.get("accession", ""),
        "refseq_accession":   report.get("paired_accession"),
        "assembly_name":      info.get("assembly_name"),
        "organism_name":      org.get("organism_name"),
        "common_name":        org.get("common_name"),
        "tax_id":             org.get("tax_id"),
        "species_tax_id":     org.get("species_tax_id"),
        "assembly_level":     info.get("assembly_level"),
        "assembly_status":    info.get("assembly_status"),
        "release_date":       _parse_date(info.get("release_date")),
        "seq_rel_date":       _parse_date(info.get("seq_rel_date")),
        "bioproject":         bp,
        "biosample":          report.get("biosample_accession"),
        "infraspecific_name": org.get("infraspecific_names", {}).get("strain"),
        "total_length":       stats.get("total_sequence_length"),
        "ungapped_length":    stats.get("total_ungapped_length"),
        "num_chromosomes":    stats.get("number_of_chromosomes"),
        "num_scaffolds":      stats.get("number_of_scaffolds"),
        "num_contigs":        stats.get("number_of_contigs"),
        "scaffold_n50":       stats.get("scaffold_n50"),
        "scaffold_l50":       stats.get("scaffold_l50"),
        "contig_n50":         stats.get("contig_n50"),
        "contig_l50":         stats.get("contig_l50"),
        "gc_percent":         stats.get("gc_percent"),
        "annotation_source":  ann.get("source"),
        "gene_count_total":   ann.get("stats", {}).get("gene_counts", {}).get("total"),
        "gene_count_protein": ann.get("stats", {}).get("gene_counts", {}).get("protein_coding"),
    }


def _row(d: dict) -> tuple:
    today = datetime.utcnow().date()
    return (
        d["accession"], d["refseq_accession"], d["assembly_name"],
        d["organism_name"], d["common_name"], d["tax_id"], d["species_tax_id"],
        d["assembly_level"], d["assembly_status"], d["release_date"],
        d["seq_rel_date"], d["bioproject"], d["biosample"],
        d["infraspecific_name"], d["total_length"], d["ungapped_length"],
        d["num_chromosomes"], d["num_scaffolds"], d["num_contigs"],
        d["scaffold_n50"], d["scaffold_l50"], d["contig_n50"], d["contig_l50"],
        d["gc_percent"], d["annotation_source"], d["gene_count_total"],
        d["gene_count_protein"], today,
    )


def _make_headers() -> dict:
    h = {"Accept": "application/json"}
    if NCBI_API_KEY:
        h["api-key"] = NCBI_API_KEY
    return h


async def _fetch_batch(
    client: httpx.AsyncClient,
    accessions: list[str],
    sem: asyncio.Semaphore,
    retries: int = 5,
) -> tuple[list[dict], list[str]]:
    """Returns (parsed_records, failed_accessions)."""
    url = f"{NCBI_BASE}/genome/accession/{','.join(accessions)}/dataset_report"
    async with sem:
        for attempt in range(retries):
            try:
                resp = await client.get(url, headers=_make_headers(), timeout=60)
                if resp.status_code == 429:
                    await asyncio.sleep(2 ** attempt * 5)
                    continue
                if resp.status_code == 404:
                    await asyncio.sleep(RATE_DELAY)
                    return [], accessions  # entire batch not found
                resp.raise_for_status()
                reports = resp.json().get("reports", [])
                found = {r["accession"] for r in reports}
                failed = [a for a in accessions if a not in found]
                await asyncio.sleep(RATE_DELAY)
                return [_extract(r) for r in reports], failed
            except Exception as e:
                log.warning("Attempt %d failed for batch starting %s: %s", attempt + 1, accessions[0], e)
                if attempt < retries - 1:
                    await asyncio.sleep(2 ** attempt * 2)
        await asyncio.sleep(RATE_DELAY)
        return [], accessions  # all retries exhausted


# ── Commands ──────────────────────────────────────────────────────────────────

@app.command()
def init(
    new_db: str = typer.Option(NEW_DB, "--new-db"),
    old_db: str = typer.Option(OLD_DB, "--old-db"),
):
    """Create assembly_metadata table and seed from old DB."""
    conn = duckdb.connect(new_db)
    conn.execute(CREATE_TABLE_SQL)
    log.info("Table assembly_metadata ready.")

    log.info("Attaching old DB: %s", old_db)
    conn.execute(f"ATTACH '{old_db}' AS old (READ_ONLY)")

    # New accessions that exist in old DB
    conn.execute(f"""
        INSERT OR IGNORE INTO assembly_metadata ({_INSERT_COLS})
        SELECT
            o.accession, o.refseq_accession, o.assembly_name, o.organism_name, o.common_name,
            o.tax_id, o.species_tax_id, o.assembly_level, o.assembly_status,
            o.release_date, o.seq_rel_date, o.bioproject, o.biosample, o.infraspecific_name,
            o.total_length, o.ungapped_length, o.num_chromosomes, o.num_scaffolds, o.num_contigs,
            o.scaffold_n50, o.scaffold_l50, o.contig_n50, o.contig_l50, o.gc_percent,
            o.annotation_source, o.gene_count_total, o.gene_count_protein, o.fetched_at
        FROM old.assemblies o
        WHERE o.accession IN (SELECT accession FROM assemblies)
    """)
    copied = conn.execute("SELECT COUNT(*) FROM assembly_metadata").fetchone()[0]
    log.info("Copied %d records from old DB.", copied)

    conn.execute("DETACH old")
    conn.execute("CHECKPOINT")
    conn.close()

    # How many still need NCBI?
    conn2 = duckdb.connect(new_db, read_only=True)
    new_only = conn2.execute("""
        SELECT COUNT(*) FROM assemblies a
        WHERE NOT EXISTS (SELECT 1 FROM assembly_metadata m WHERE m.accession = a.accession)
    """).fetchone()[0]
    conn2.close()
    log.info("Still need NCBI fetch: %d assemblies. Run `fetch` next.", new_only)


@app.command()
def fetch(
    new_db:      str = typer.Option(NEW_DB, "--new-db"),
    concurrency: int = typer.Option(5, "--concurrency", "-c"),
    batch_size:  int = typer.Option(BATCH_SIZE, "--batch-size"),
):
    """Fetch NCBI metadata for accessions not yet in assembly_metadata (resumable)."""
    asyncio.run(_fetch_async(new_db, concurrency, batch_size))


async def _fetch_async(new_db: str, concurrency: int, batch_size: int) -> None:
    # Collect accessions without metadata
    conn = duckdb.connect(new_db, read_only=True)
    todo = [r[0] for r in conn.execute("""
        SELECT a.accession FROM assemblies a
        WHERE NOT EXISTS (SELECT 1 FROM assembly_metadata m WHERE m.accession = a.accession)
        ORDER BY a.accession
    """).fetchall()]
    conn.close()

    if not todo:
        log.info("Nothing to fetch — all assemblies already have metadata.")
        return

    log.info("Fetching NCBI metadata for %d assemblies (concurrency=%d, batch=%d)...",
             len(todo), concurrency, batch_size)

    batches = [todo[i:i + batch_size] for i in range(0, len(todo), batch_size)]
    sem = asyncio.Semaphore(concurrency)
    all_failed: list[str] = []
    done = 0

    async with httpx.AsyncClient() as client:
        tasks = [_fetch_batch(client, b, sem) for b in batches]
        for coro in asyncio.as_completed(tasks):
            records, failed = await coro
            if records:
                wconn = duckdb.connect(new_db)
                wconn.executemany(UPSERT_SQL, [_row(r) for r in records])
                wconn.execute("CHECKPOINT")
                wconn.close()
            all_failed.extend(failed)
            done += 1
            if done % 20 == 0 or done == len(batches):
                log.info("  %d/%d batches done — %d failed so far", done, len(batches), len(all_failed))

    if all_failed:
        MISSING_TXT.parent.mkdir(parents=True, exist_ok=True)
        # Merge with any existing missing list
        existing = set(MISSING_TXT.read_text().splitlines()) if MISSING_TXT.exists() else set()
        combined = sorted(existing | set(all_failed))
        MISSING_TXT.write_text("\n".join(combined) + "\n")
        log.info("%d failed accessions written to %s", len(combined), MISSING_TXT)
    else:
        log.info("All batches resolved — no missing accessions.")


@app.command()
def report(new_db: str = typer.Option(NEW_DB, "--new-db")):
    """Write any still-missing accessions to data/missing_assemblies.txt."""
    conn = duckdb.connect(new_db, read_only=True)
    missing = [r[0] for r in conn.execute("""
        SELECT a.accession FROM assemblies a
        WHERE NOT EXISTS (SELECT 1 FROM assembly_metadata m WHERE m.accession = a.accession)
        ORDER BY a.accession
    """).fetchall()]
    conn.close()

    # Merge with any previously recorded failures
    existing = set(MISSING_TXT.read_text().splitlines()) if MISSING_TXT.exists() else set()
    combined = sorted(existing | set(missing))

    MISSING_TXT.parent.mkdir(parents=True, exist_ok=True)
    MISSING_TXT.write_text("\n".join(combined) + "\n")

    # Summary
    conn2 = duckdb.connect(new_db, read_only=True)
    total   = conn2.execute("SELECT COUNT(*) FROM assemblies").fetchone()[0]
    enriched = conn2.execute("SELECT COUNT(*) FROM assembly_metadata").fetchone()[0]
    conn2.close()

    log.info("assemblies total  : %d", total)
    log.info("metadata present  : %d", enriched)
    log.info("still missing     : %d  -> %s", len(combined), MISSING_TXT)


@app.command(name="run-all")
def run_all(
    new_db:      str = typer.Option(NEW_DB, "--new-db"),
    old_db:      str = typer.Option(OLD_DB, "--old-db"),
    concurrency: int = typer.Option(5, "--concurrency", "-c"),
):
    """Run init → fetch → report in sequence."""
    init(new_db=new_db, old_db=old_db)
    fetch(new_db=new_db, concurrency=concurrency, batch_size=BATCH_SIZE)
    report(new_db=new_db)


if __name__ == "__main__":
    app()
