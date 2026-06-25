"""
pipeline/enrich_metadata_ena.py
================================
Resolve assembly metadata for accessions NCBI does not serve (Datasets API v2
+ assembly_summary FTP both miss them). These are INSDC/ENA records — phage,
microbial, environmental, and suppressed/historical GCA assemblies — that the
EBI/ENA Browser still holds.

Source: ENA Browser XML API (batch, no API key, lenient rate limit):
    https://www.ebi.ac.uk/ena/browser/api/xml/<acc1,acc2,...>

Usage (from project root, backend stopped):
    conda run -n hdnadb python pipeline/enrich_metadata_ena.py fetch
    conda run -n hdnadb python pipeline/enrich_metadata_ena.py fetch -c 6 --batch 40
    conda run -n hdnadb python pipeline/enrich_metadata_ena.py report

Environment:
    DUCKDB_PATH  — path to new DB
    MISSING_TXT  — input missing list (default data/missing_assemblies.txt)
"""
from __future__ import annotations

import asyncio
import logging
import os
import xml.etree.ElementTree as ET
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

NEW_DB      = os.getenv("DUCKDB_PATH", "data/db/hdnadb_extractions.duckdb")
MISSING_IN  = Path(os.getenv("MISSING_TXT", "data/missing_assemblies.txt"))
MISSING_OUT = Path("data/missing_assemblies_final.txt")

ENA_XML = "https://www.ebi.ac.uk/ena/browser/api/xml"
RATE_DELAY = 0.2

UPSERT_SQL = """
    INSERT OR REPLACE INTO assembly_metadata (
        accession, refseq_accession, assembly_name, organism_name, common_name,
        tax_id, species_tax_id, assembly_level, assembly_status,
        release_date, seq_rel_date, bioproject, biosample, infraspecific_name,
        total_length, ungapped_length, gc_percent, fetched_at
    ) VALUES (?,?,?,?,?, ?,?,?,?,?, ?,?,?,?,?, ?,?,?)
"""


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        p = s.strip()[:10].split("-")
        if len(p) == 3:
            return date(int(p[0]), int(p[1]), int(p[2]))
    except (ValueError, TypeError):
        pass
    return None


def _safe_int(s: str | None) -> int | None:
    try:
        return int(s) if s else None
    except (ValueError, TypeError):
        return None


def _load_missing(path: Path) -> list[str]:
    if not path.exists():
        return []
    return sorted({l.strip() for l in path.read_text().splitlines() if l.strip()})


def _parse_assembly_elem(el: ET.Element) -> tuple | None:
    """Map one <ASSEMBLY> XML element to an assembly_metadata row tuple."""
    acc = el.get("accession")
    if not acc:
        return None
    name = el.findtext("NAME") or el.get("alias")
    level = el.findtext("ASSEMBLY_LEVEL")          # e.g. "complete genome"
    taxon = el.find("TAXON")
    organism = taxon.findtext("SCIENTIFIC_NAME") if taxon is not None else None
    tax_id   = _safe_int(taxon.findtext("TAXON_ID")) if taxon is not None else None

    # ASSEMBLY_ATTRIBUTE tag/value pairs
    attrs: dict[str, str] = {}
    for a in el.findall("./ASSEMBLY_ATTRIBUTES/ASSEMBLY_ATTRIBUTE"):
        tag = a.findtext("TAG")
        val = a.findtext("VALUE")
        if tag:
            attrs[tag] = val or ""

    total_len   = _safe_int(attrs.get("total-length"))
    ungapped    = _safe_int(attrs.get("ungapped-length"))
    last_update = _parse_date(attrs.get("ENA-LAST-UPDATED"))

    # Optional study/sample refs (bioproject / biosample)
    bioproject = el.findtext("./STUDY_REF/IDENTIFIERS/PRIMARY_ID")
    biosample  = el.findtext("./SAMPLE_REF/IDENTIFIERS/PRIMARY_ID")

    today = datetime.utcnow().date()
    return (
        acc, None, name, organism, None,
        tax_id, None,
        level.lower() if level else None, None,
        last_update, last_update, bioproject, biosample, None,
        total_len, ungapped, None, today,
    )


def _parse_xml(text: str) -> list[tuple]:
    rows: list[tuple] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        log.warning("XML parse error: %s", e)
        return rows
    for el in root.iter("ASSEMBLY"):
        row = _parse_assembly_elem(el)
        if row:
            rows.append(row)
    return rows


async def _fetch_batch(
    client: httpx.AsyncClient,
    accs: list[str],
    sem: asyncio.Semaphore,
    retries: int = 4,
) -> tuple[list[tuple], list[str]]:
    """Return (parsed_rows, failed_accs)."""
    url = f"{ENA_XML}/{','.join(accs)}"
    async with sem:
        for attempt in range(retries):
            try:
                resp = await client.get(url, timeout=90)
                if resp.status_code in (429, 503):
                    await asyncio.sleep(2 ** attempt * 3)
                    continue
                if resp.status_code == 404:
                    await asyncio.sleep(RATE_DELAY)
                    return [], accs
                resp.raise_for_status()
                rows = _parse_xml(resp.text)
                found = {r[0] for r in rows}
                failed = [a for a in accs if a not in found]
                await asyncio.sleep(RATE_DELAY)
                return rows, failed
            except Exception as e:
                log.warning("attempt %d failed (batch @ %s): %s", attempt + 1, accs[0], e)
                if attempt < retries - 1:
                    await asyncio.sleep(2 ** attempt * 2)
        await asyncio.sleep(RATE_DELAY)
        return [], accs


async def _fetch_async(new_db: str, missing: Path, concurrency: int, batch: int) -> None:
    todo = _load_missing(missing)
    if not todo:
        log.info("Missing list empty — nothing to do.")
        return
    log.info("ENA lookup for %d accessions (concurrency=%d, batch=%d)...",
             len(todo), concurrency, batch)

    batches = [todo[i:i + batch] for i in range(0, len(todo), batch)]
    sem = asyncio.Semaphore(concurrency)
    failed: list[str] = []
    inserted = 0
    done = 0

    async with httpx.AsyncClient(headers={"Accept": "application/xml"}) as client:
        tasks = [_fetch_batch(client, b, sem) for b in batches]
        for coro in asyncio.as_completed(tasks):
            rows, fails = await coro
            if rows:
                conn = duckdb.connect(new_db)
                conn.executemany(UPSERT_SQL, rows)
                conn.execute("CHECKPOINT")
                conn.close()
                inserted += len(rows)
            failed.extend(fails)
            done += 1
            if done % 20 == 0 or done == len(batches):
                log.info("  %d/%d batches — inserted %d, failed %d so far",
                         done, len(batches), inserted, len(failed))

    log.info("ENA done: inserted %d, unresolved %d", inserted, len(failed))
    still = sorted(set(failed))
    missing.write_text("\n".join(still) + "\n" if still else "")
    MISSING_OUT.write_text("\n".join(still) + "\n" if still else "")
    log.info("%d still unresolved -> %s", len(still), MISSING_OUT)


@app.command()
def fetch(
    new_db:      str  = typer.Option(NEW_DB, "--new-db"),
    missing:     Path = typer.Option(MISSING_IN, "--missing"),
    concurrency: int  = typer.Option(5, "--concurrency", "-c"),
    batch:       int  = typer.Option(40, "--batch"),
):
    """Fetch ENA Browser XML metadata for all accessions in the missing list (resumable)."""
    asyncio.run(_fetch_async(new_db, missing, concurrency, batch))


@app.command()
def report(new_db: str = typer.Option(NEW_DB, "--new-db")):
    """Print current enrichment status."""
    conn = duckdb.connect(new_db, read_only=True)
    total    = conn.execute("SELECT COUNT(*) FROM assemblies").fetchone()[0]
    enriched = conn.execute("SELECT COUNT(*) FROM assembly_metadata").fetchone()[0]
    conn.close()
    log.info("assemblies total : %d", total)
    log.info("metadata present : %d  (%.1f%%)", enriched, 100 * enriched / total)
    log.info("still missing    : %d", total - enriched)


if __name__ == "__main__":
    app()
