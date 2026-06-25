"""
pipeline/enrich_assemblies.py
==============================
Fetches NCBI Datasets API v2 metadata for all assembly accessions in hdna_sites
and populates the `assemblies` and `chromosomes` tables.

Usage (from project root):
    python pipeline/enrich_assemblies.py
    python pipeline/enrich_assemblies.py --assemblies-only   # skip chromosome mapping
    python pipeline/enrich_assemblies.py --concurrency 8     # parallel batches

Environment variables (via .env):
    DUCKDB_PATH   - path to DuckDB file
    NCBI_API_KEY  - optional NCBI API key (10 req/s without, 20/s with)
    NCBI_EMAIL    - contact email for NCBI (recommended)
"""

import asyncio
import logging
from datetime import date
from typing import Any

import duckdb
import httpx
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
NCBI_API_KEY = os.getenv("NCBI_API_KEY", "")
NCBI_EMAIL = os.getenv("NCBI_EMAIL", "")

NCBI_BASE = "https://api.ncbi.nlm.nih.gov/datasets/v2"
BATCH_SIZE = 100       # GET URL with 100 accessions is ~3KB, safe for URL limits
# Delay INSIDE semaphore so each semaphore slot holds for at least this long.
# With concurrency=2: effective rate = 2 / (req_time + delay) ≈ 2/0.8 = 2.5 req/s < 3 req/s
RATE_LIMIT_DELAY = 0.3 if NCBI_API_KEY else 0.55  # seconds


def _make_headers() -> dict:
    headers = {"Accept": "application/json"}
    if NCBI_API_KEY:
        headers["api-key"] = NCBI_API_KEY
    return headers


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        parts = s.split("-")
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        if len(parts) == 2:
            return date(int(parts[0]), int(parts[1]), 1)
        return None
    except (ValueError, TypeError):
        return None


def _extract_assembly(report: dict) -> dict:
    """Parse a single NCBI dataset report JSON object into a flat dict."""
    acc = report.get("accession", "")
    organism = report.get("organism", {})
    info = report.get("assembly_info", {})
    stats = report.get("assembly_stats", {})
    annotation = report.get("annotation_info", {})
    bioprojects = report.get("bioproject_lineages", [])
    bioproject = bioprojects[0].get("bioprojects", [{}])[0].get("accession") if bioprojects else None

    return {
        "accession": acc,
        "refseq_accession": report.get("paired_accession"),
        "assembly_name": info.get("assembly_name"),
        "organism_name": organism.get("organism_name"),
        "common_name": organism.get("common_name"),
        "tax_id": organism.get("tax_id"),
        "species_tax_id": organism.get("species_tax_id"),
        "assembly_level": info.get("assembly_level"),
        "assembly_status": info.get("assembly_status"),
        "release_date": _parse_date(info.get("release_date")),
        "seq_rel_date": _parse_date(info.get("seq_rel_date")),
        "bioproject": bioproject,
        "biosample": report.get("biosample_accession"),
        "infraspecific_name": organism.get("infraspecific_names", {}).get("strain"),
        "total_length": stats.get("total_sequence_length"),
        "ungapped_length": stats.get("total_ungapped_length"),
        "num_chromosomes": stats.get("number_of_chromosomes"),
        "num_scaffolds": stats.get("number_of_scaffolds"),
        "num_contigs": stats.get("number_of_contigs"),
        "scaffold_n50": stats.get("scaffold_n50"),
        "scaffold_l50": stats.get("scaffold_l50"),
        "contig_n50": stats.get("contig_n50"),
        "contig_l50": stats.get("contig_l50"),
        "gc_percent": stats.get("gc_percent"),
        "annotation_source": annotation.get("source") if annotation else None,
        "gene_count_total": annotation.get("stats", {}).get("gene_counts", {}).get("total") if annotation else None,
        "gene_count_protein": annotation.get("stats", {}).get("gene_counts", {}).get("protein_coding") if annotation else None,
    }


async def fetch_assembly_batch(
    client: httpx.AsyncClient,
    accessions: list[str],
    semaphore: asyncio.Semaphore,
    retries: int = 5,
) -> list[dict]:
    """Fetch dataset reports for a batch of accessions via NCBI GET endpoint (comma-separated)."""
    acc_str = ",".join(accessions)
    url = f"{NCBI_BASE}/genome/accession/{acc_str}/dataset_report"
    async with semaphore:
        result: list[dict] = []
        for attempt in range(retries):
            try:
                resp = await client.get(url, headers=_make_headers(), timeout=60)
                if resp.status_code == 429:
                    wait = 2 ** attempt * 5
                    log.warning("Rate limited. Waiting %ds...", wait)
                    await asyncio.sleep(wait)
                    continue
                if resp.status_code == 404:
                    result = []
                    break
                resp.raise_for_status()
                data = resp.json()
                result = data.get("reports", [])
                break
            except (httpx.HTTPStatusError, httpx.TransportError, httpx.ReadError) as e:
                log.warning("Request error for batch %s (attempt %d): %s", accessions[:3], attempt, e)
                if attempt == retries - 1:
                    result = []
                else:
                    await asyncio.sleep(2 ** attempt * 2)
        # Hold the semaphore slot for the rate-limit delay so we never burst
        await asyncio.sleep(RATE_LIMIT_DELAY)
        return result


async def fetch_chromosome_report(
    client: httpx.AsyncClient,
    accession: str,
    semaphore: asyncio.Semaphore | None = None,
    retries: int = 3,
) -> list[dict]:
    """Fetch sequence/chromosome name mapping for a single assembly."""
    url = f"{NCBI_BASE}/genome/accession/{accession}/sequence_reports"
    sem = semaphore or asyncio.Semaphore(1)
    async with sem:
        for attempt in range(retries):
            try:
                resp = await client.get(url, headers=_make_headers(), timeout=30)
                if resp.status_code == 429:
                    await asyncio.sleep(2 ** attempt * 5)
                    continue
                if resp.status_code == 404:
                    return []
                resp.raise_for_status()
                data = resp.json()
                return data.get("sequence_reports", [])
            except httpx.HTTPStatusError as e:
                log.error("HTTP error for chromosomes %s: %s", accession, e)
                if attempt == retries - 1:
                    return []
                await asyncio.sleep(2 ** attempt)
    return []


def upsert_assemblies(conn: duckdb.DuckDBPyConnection, records: list[dict]) -> None:
    """Insert or replace assembly metadata rows."""
    if not records:
        return
    conn.executemany("""
        INSERT OR REPLACE INTO assemblies (
            accession, refseq_accession, assembly_name, organism_name, common_name,
            tax_id, species_tax_id, assembly_level, assembly_status,
            release_date, seq_rel_date, bioproject, biosample, infraspecific_name,
            total_length, ungapped_length, num_chromosomes, num_scaffolds, num_contigs,
            scaffold_n50, scaffold_l50, contig_n50, contig_l50, gc_percent,
            annotation_source, gene_count_total, gene_count_protein, fetched_at
        ) VALUES (
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, now()
        )
    """, [
        (
            r["accession"], r["refseq_accession"], r["assembly_name"], r["organism_name"],
            r["common_name"], r["tax_id"], r["species_tax_id"], r["assembly_level"],
            r["assembly_status"], r["release_date"], r["seq_rel_date"], r["bioproject"],
            r["biosample"], r["infraspecific_name"], r["total_length"], r["ungapped_length"],
            r["num_chromosomes"], r["num_scaffolds"], r["num_contigs"], r["scaffold_n50"],
            r["scaffold_l50"], r["contig_n50"], r["contig_l50"], r["gc_percent"],
            r["annotation_source"], r["gene_count_total"], r["gene_count_protein"],
        )
        for r in records
    ])


def upsert_chromosomes(conn: duckdb.DuckDBPyConnection, assembly_acc: str, seq_reports: list[dict]) -> None:
    """Insert chromosome name mappings."""
    rows = []
    for s in seq_reports:
        seq_id = s.get("refseq_accession") or s.get("genbank_accession") or s.get("sequence_name")
        if not seq_id:
            continue
        rows.append((
            seq_id,
            assembly_acc,
            s.get("ucsc_style_name"),
            s.get("assigned_molecule"),  # Ensembl-style name (1, 2, X, ...)
            s.get("sequence_role"),
            s.get("length"),
        ))
    if rows:
        conn.executemany("""
            INSERT OR REPLACE INTO chromosomes (seq_id, assembly_acc, ucsc_name, ensembl_name, chromosome_role, length)
            VALUES (?, ?, ?, ?, ?, ?)
        """, rows)


async def enrich(db_path: str, assemblies_only: bool = False, concurrency: int = 5, batch_size: int = BATCH_SIZE) -> None:
    conn = duckdb.connect(db_path)
    try:
        accessions: list[str] = [
            row[0] for row in conn.execute(
                "SELECT DISTINCT assembly_acc FROM hdna_sites ORDER BY assembly_acc"
            ).fetchall()
        ]
        log.info("Found %d unique assemblies to enrich.", len(accessions))

        # Resume: skip already-enriched accessions
        done: set[str] = {
            row[0] for row in conn.execute(
                "SELECT accession FROM assemblies WHERE organism_name IS NOT NULL"
            ).fetchall()
        }
        to_fetch = [a for a in accessions if a not in done]
        log.info("%d already enriched, fetching %d remaining.", len(done), len(to_fetch))

        semaphore = asyncio.Semaphore(concurrency)
        write_lock = asyncio.Lock()  # serialize DB writes — DuckDB does not support concurrent writers
        total_batches = -(-len(to_fetch) // batch_size)

        async with httpx.AsyncClient(timeout=60) as client:
            # --- Assembly metadata (concurrent batches) ---
            completed = 0

            async def process_batch(batch_idx: int, batch: list[str]) -> None:
                nonlocal completed
                reports = await fetch_assembly_batch(client, batch, semaphore)
                if reports:
                    parsed = [_extract_assembly(r) for r in reports]
                    async with write_lock:
                        upsert_assemblies(conn, parsed)
                completed += 1
                if completed % 10 == 0 or completed == total_batches:
                    log.info("  Progress: %d/%d batches done (%d assemblies)", completed, total_batches, completed * BATCH_SIZE)

            tasks = []
            for i in range(0, len(to_fetch), batch_size):
                batch = to_fetch[i: i + batch_size]
                tasks.append(process_batch(i // batch_size, batch))

            # Run in chunks to avoid too many concurrent tasks
            chunk = concurrency * 4
            for i in range(0, len(tasks), chunk):
                await asyncio.gather(*tasks[i: i + chunk])

            # --- Chromosome mappings ---
            if not assemblies_only:
                chr_done: set[str] = {
                    row[0] for row in conn.execute(
                        "SELECT DISTINCT assembly_acc FROM chromosomes"
                    ).fetchall()
                }
                chr_todo = [a for a in accessions if a not in chr_done]
                log.info("Fetching chromosome reports for %d assemblies...", len(chr_todo))
                chr_sem = asyncio.Semaphore(concurrency)

                async def fetch_chr(acc: str) -> None:
                    seq_reports = await fetch_chromosome_report(client, acc, chr_sem)
                    if seq_reports:
                        async with write_lock:
                            upsert_chromosomes(conn, acc, seq_reports)
                    await asyncio.sleep(RATE_LIMIT_DELAY)

                chr_tasks = [fetch_chr(a) for a in chr_todo]
                for i in range(0, len(chr_tasks), chunk):
                    await asyncio.gather(*chr_tasks[i: i + chunk])

        total_assemblies = conn.execute("SELECT COUNT(*) FROM assemblies WHERE organism_name IS NOT NULL").fetchone()[0]
        total_chromosomes = conn.execute("SELECT COUNT(*) FROM chromosomes").fetchone()[0]
        log.info("Enrichment complete. Assemblies with metadata: %d | Chromosomes mapped: %d",
                 total_assemblies, total_chromosomes)
    finally:
        conn.close()


@app.command()
def main(
    db_path: str = typer.Option(DB_PATH, "--db", help="Path to DuckDB file"),
    assemblies_only: bool = typer.Option(False, "--assemblies-only", help="Skip chromosome mapping (much faster)"),
    concurrency: int = typer.Option(5, "--concurrency", help="Number of parallel HTTP batches"),
    batch_size: int = typer.Option(BATCH_SIZE, "--batch-size", help="Accessions per NCBI request"),
):
    """Enrich assembly metadata from NCBI Datasets API."""
    asyncio.run(enrich(db_path, assemblies_only=assemblies_only, concurrency=concurrency, batch_size=batch_size))
    typer.echo("✓ Assembly enrichment complete.")


if __name__ == "__main__":
    app()
