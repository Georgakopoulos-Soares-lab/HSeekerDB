"""
pipeline/enrich_metadata_fallback.py
======================================
Resolve assembly metadata for accessions not found by NCBI Datasets API v2.

Strategy (in order):
  1. NCBI FTP assembly_summary_genbank.txt + assembly_summary_refseq.txt
     — flat TSV of ALL ~2.4M assemblies; stream-parse, no rate limit.
  2. NCBI E-utilities esummary (Entrez) for any still missing after FTP.
  3. Write truly unresolvable accessions to data/missing_assemblies_final.txt.

Usage (from project root, backend stopped):
    # Full pipeline (FTP + Entrez fallback):
    conda run -n hdnadb python pipeline/enrich_metadata_fallback.py run-all

    # Individual steps:
    conda run -n hdnadb python pipeline/enrich_metadata_fallback.py ftp
    conda run -n hdnadb python pipeline/enrich_metadata_fallback.py entrez
    conda run -n hdnadb python pipeline/enrich_metadata_fallback.py report

Environment:
    DUCKDB_PATH      — path to new DB
    NCBI_API_KEY     — optional, raises Entrez rate limit 3→10 req/s
    MISSING_TXT      — input missing list (default data/missing_assemblies.txt)
"""
from __future__ import annotations

import asyncio
import csv
import io
import logging
import os
from datetime import date, datetime
from pathlib import Path
from urllib.request import urlopen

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
NCBI_API_KEY = os.getenv("NCBI_API_KEY", "")

# NCBI FTP assembly summary URLs
FTP_GENBANK = "https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/assembly_summary_genbank.txt"
FTP_REFSEQ  = "https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/assembly_summary_refseq.txt"
LOCAL_GENBANK = Path("/Volumes/PortableSSD/hdnadb_build/assembly_summary_genbank.txt")
LOCAL_REFSEQ  = Path("/Volumes/PortableSSD/hdnadb_build/assembly_summary_refseq.txt")

ENTREZ_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
ENTREZ_BATCH = 200
ENTREZ_DELAY = 0.12 if NCBI_API_KEY else 0.4  # ~8/s with key, ~2.5/s without


# ── Schema helpers ─────────────────────────────────────────────────────────────

UPSERT_SQL = """
    INSERT OR REPLACE INTO assembly_metadata (
        accession, refseq_accession, assembly_name, organism_name, common_name,
        tax_id, species_tax_id, assembly_level, assembly_status,
        release_date, seq_rel_date, bioproject, biosample, infraspecific_name,
        total_length, ungapped_length, gc_percent, fetched_at
    ) VALUES (?,?,?,?,?, ?,?,?,?,?, ?,?,?,?,?, ?,?,?)
"""


def _parse_date(s: str | None) -> date | None:
    if not s or s in ("na", "NA", ""):
        return None
    try:
        parts = s.split("/")
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        parts = s.split("-")
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except (ValueError, TypeError):
        pass
    return None


def _safe_int(s: str | None) -> int | None:
    try:
        return int(s) if s and s not in ("na", "NA", "", "0") else None
    except (ValueError, TypeError):
        return None


def _safe_float(s: str | None) -> float | None:
    try:
        return float(s) if s and s not in ("na", "NA", "") else None
    except (ValueError, TypeError):
        return None


def _load_missing(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {line.strip() for line in path.read_text().splitlines() if line.strip()}


# ── Step 1: NCBI FTP assembly_summary ────────────────────────────────────────

def _parse_ftp_stream(url_or_path: str, want: set[str]) -> list[dict]:
    """Parse an assembly_summary TSV (local file or URL); return rows in `want`."""
    found: list[dict] = []
    local = Path(url_or_path) if not url_or_path.startswith("http") else None
    log.info("Parsing %s ...", url_or_path)
    raw = open(local, "rb") if local and local.exists() else urlopen(url_or_path, timeout=300)  # type: ignore[arg-type]
    buf = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
    header_line = None
    for line in buf:
        if line.startswith("##"):
            continue
        if line.startswith("#"):
            header_line = line.lstrip("#").strip()
            break
    if not header_line:
        log.error("Could not find header in %s", url)
        return found
    fieldnames = [f.strip() for f in header_line.split("\t")]
    reader = csv.DictReader(buf, fieldnames=fieldnames, delimiter="\t")
    checked = 0
    for row in reader:
        acc = row.get("assembly_accession", "").strip()
        if acc in want:
            found.append(row)
            want.discard(acc)
        checked += 1
        if checked % 500_000 == 0:
            log.info("  scanned %dk rows, found %d, %d still wanted",
                     checked // 1000, len(found), len(want))
        if not want:
            log.info("  all targets found after %d rows", checked)
            break
    log.info("  done: scanned %d rows, found %d", checked, len(found))
    return found


def _rows_from_ftp(records: list[dict]) -> list[tuple]:
    today = datetime.utcnow().date()
    rows = []
    for r in records:
        acc = r.get("assembly_accession", "").strip()
        if not acc:
            continue
        paired = r.get("gbrs_paired_asm", "").strip()
        refseq = paired if paired and paired != "na" else None
        rows.append((
            acc,
            refseq,
            r.get("asm_name", "").strip() or None,
            r.get("organism_name", "").strip() or None,
            None,  # common_name — not in FTP summary
            _safe_int(r.get("taxid")),
            _safe_int(r.get("species_taxid")),
            r.get("assembly_level", "").strip() or None,
            r.get("version_status", "").strip() or None,
            _parse_date(r.get("seq_rel_date")),   # release_date
            _parse_date(r.get("seq_rel_date")),   # seq_rel_date
            r.get("bioproject", "").strip() or None,
            r.get("biosample", "").strip() or None,
            r.get("infraspecific_name", "").strip() or None,
            _safe_int(r.get("genome_size")),
            _safe_int(r.get("genome_size_ungapped")),
            _safe_float(r.get("gc_percent")),
            today,
        ))
    return rows


@app.command()
def ftp(
    new_db:  str  = typer.Option(NEW_DB, "--new-db"),
    missing: Path = typer.Option(MISSING_IN, "--missing"),
):
    """Stream NCBI FTP assembly_summary files for all accessions in missing list."""
    want = _load_missing(missing)
    if not want:
        log.info("Missing list empty — nothing to do.")
        return
    log.info("Target: %d missing accessions", len(want))

    all_records: list[dict] = []
    sources = [
        str(LOCAL_GENBANK) if LOCAL_GENBANK.exists() else FTP_GENBANK,
        str(LOCAL_REFSEQ)  if LOCAL_REFSEQ.exists()  else FTP_REFSEQ,
    ]
    for src in sources:
        if not want:
            break
        recs = _parse_ftp_stream(src, want)
        all_records.extend(recs)

    if all_records:
        rows = _rows_from_ftp(all_records)
        conn = duckdb.connect(new_db)
        conn.executemany(UPSERT_SQL, rows)
        conn.execute("CHECKPOINT")
        conn.close()
        log.info("Inserted/updated %d records from FTP.", len(rows))
    else:
        log.info("No records found in FTP summary.")

    # Update missing list
    still = sorted(want)
    missing.write_text("\n".join(still) + "\n" if still else "")
    log.info("%d still missing after FTP — saved to %s", len(still), missing)


# ── Step 2: NCBI E-utilities (Entrez) esummary ───────────────────────────────

async def _esummary_batch(
    client: httpx.AsyncClient,
    uids: list[str],
    sem: asyncio.Semaphore,
    retries: int = 4,
) -> list[dict]:
    """Fetch esummary for a batch of assembly UIDs."""
    id_str = ",".join(uids)
    params: dict = {"db": "assembly", "id": id_str, "retmode": "json"}
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY
    async with sem:
        for attempt in range(retries):
            try:
                resp = await client.get(f"{ENTREZ_BASE}/esummary.fcgi",
                                        params=params, timeout=60)
                if resp.status_code == 429:
                    await asyncio.sleep(2 ** attempt * 3)
                    continue
                resp.raise_for_status()
                data = resp.json()
                result = data.get("result", {})
                uids_returned = result.get("uids", [])
                records = [result[u] for u in uids_returned if u in result]
                await asyncio.sleep(ENTREZ_DELAY)
                return records
            except Exception as e:
                log.warning("esummary attempt %d failed: %s", attempt + 1, e)
                if attempt < retries - 1:
                    await asyncio.sleep(2 ** attempt)
        await asyncio.sleep(ENTREZ_DELAY)
        return []


async def _esearch_accession(
    client: httpx.AsyncClient,
    accession: str,
    sem: asyncio.Semaphore,
) -> str | None:
    """Resolve an accession string to an assembly UID via esearch."""
    params: dict = {"db": "assembly", "term": f"{accession}[Assembly Accession]",
                    "retmode": "json", "retmax": "1"}
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY
    async with sem:
        try:
            resp = await client.get(f"{ENTREZ_BASE}/esearch.fcgi",
                                    params=params, timeout=30)
            resp.raise_for_status()
            ids = resp.json().get("esearchresult", {}).get("idlist", [])
            await asyncio.sleep(ENTREZ_DELAY)
            return ids[0] if ids else None
        except Exception:
            await asyncio.sleep(ENTREZ_DELAY)
            return None


def _parse_esummary(record: dict, accession: str) -> tuple | None:
    today = datetime.utcnow().date()
    try:
        return (
            accession,
            record.get("synonym", {}).get("refseq"),
            record.get("assemblyname"),
            record.get("speciesname") or record.get("organism"),
            record.get("commonname") or None,
            _safe_int(record.get("taxid")),
            _safe_int(record.get("speciestaxid")),
            record.get("assemblystatus"),
            record.get("assemblystatus"),
            _parse_date(record.get("seqreleasedate", "")[:10] if record.get("seqreleasedate") else None),
            _parse_date(record.get("seqreleasedate", "")[:10] if record.get("seqreleasedate") else None),
            record.get("biosampleaccn"),
            None,  # biosample ID — not directly in esummary
            record.get("infraspecies"),
            _safe_int(record.get("meta", {}).get("Stats", {}).get("total-length") if isinstance(record.get("meta"), dict) else None),
            None,  # ungapped_length
            None,  # gc_percent
            today,
        )
    except Exception as e:
        log.debug("Parse error for %s: %s", accession, e)
        return None


async def _entrez_async(new_db: str, missing: Path, concurrency: int) -> None:
    want = _load_missing(missing)
    if not want:
        log.info("No missing accessions for Entrez lookup.")
        return
    log.info("Entrez lookup for %d accessions (concurrency=%d)...", len(want), concurrency)

    sem = asyncio.Semaphore(concurrency)
    todo = sorted(want)
    failed: list[str] = []
    inserted = 0

    async with httpx.AsyncClient() as client:
        # Batch esearch (100 at a time to resolve accession → UID)
        search_tasks = [_esearch_accession(client, acc, sem) for acc in todo]
        uid_map: dict[str, str] = {}  # uid -> accession
        for acc, uid in zip(todo, await asyncio.gather(*search_tasks)):
            if uid:
                uid_map[uid] = acc
            else:
                failed.append(acc)

        log.info("Resolved %d/%d accessions to UIDs; %d not found",
                 len(uid_map), len(todo), len(failed))

        # Batch esummary in groups of ENTREZ_BATCH
        uids = list(uid_map.keys())
        batches = [uids[i:i + ENTREZ_BATCH] for i in range(0, len(uids), ENTREZ_BATCH)]
        summary_tasks = [_esummary_batch(client, b, sem) for b in batches]

        done_count = 0
        for batch_uids, records in zip(batches, await asyncio.gather(*summary_tasks)):
            rows = []
            found_uids = set()
            for r in records:
                uid = str(r.get("uid", ""))
                acc = uid_map.get(uid)
                if acc:
                    row = _parse_esummary(r, acc)
                    if row:
                        rows.append(row)
                        found_uids.add(uid)
            for uid in batch_uids:
                if uid not in found_uids:
                    failed.append(uid_map[uid])
            if rows:
                conn = duckdb.connect(new_db)
                conn.executemany(UPSERT_SQL, rows)
                conn.execute("CHECKPOINT")
                conn.close()
                inserted += len(rows)
            done_count += 1
            if done_count % 10 == 0:
                log.info("  %d/%d batches — inserted %d total", done_count, len(batches), inserted)

    log.info("Entrez done: inserted %d, failed %d", inserted, len(failed))
    still = sorted(set(failed))
    missing.write_text("\n".join(still) + "\n" if still else "")
    MISSING_OUT.write_text("\n".join(still) + "\n" if still else "")
    log.info("%d truly unresolvable -> %s", len(still), MISSING_OUT)


@app.command()
def entrez(
    new_db:      str  = typer.Option(NEW_DB, "--new-db"),
    missing:     Path = typer.Option(MISSING_IN, "--missing"),
    concurrency: int  = typer.Option(3, "--concurrency", "-c"),
):
    """NCBI E-utilities (Entrez) esearch + esummary fallback for still-missing accessions."""
    asyncio.run(_entrez_async(new_db, missing, concurrency))


@app.command()
def report(new_db: str = typer.Option(NEW_DB, "--new-db")):
    """Print current enrichment status and write final missing list."""
    conn = duckdb.connect(new_db, read_only=True)
    total    = conn.execute("SELECT COUNT(*) FROM assemblies").fetchone()[0]
    enriched = conn.execute("SELECT COUNT(*) FROM assembly_metadata").fetchone()[0]
    missing  = total - enriched
    sample   = conn.execute(
        "SELECT a.accession FROM assemblies a "
        "WHERE NOT EXISTS (SELECT 1 FROM assembly_metadata m WHERE m.accession=a.accession) "
        "LIMIT 5"
    ).fetchall()
    conn.close()
    log.info("assemblies total  : %d", total)
    log.info("metadata present  : %d  (%.1f%%)", enriched, 100 * enriched / total)
    log.info("still missing     : %d", missing)
    if sample:
        log.info("sample missing    : %s", [r[0] for r in sample])
    MISSING_OUT.parent.mkdir(parents=True, exist_ok=True)
    still = _load_missing(MISSING_IN)
    MISSING_OUT.write_text("\n".join(sorted(still)) + "\n" if still else "")
    log.info("Final missing list : %s", MISSING_OUT)


@app.command(name="run-all")
def run_all(
    new_db:      str  = typer.Option(NEW_DB, "--new-db"),
    missing:     Path = typer.Option(MISSING_IN, "--missing"),
    concurrency: int  = typer.Option(3, "--concurrency", "-c"),
):
    """Run FTP → Entrez → report in sequence."""
    ftp(new_db=new_db, missing=missing)
    entrez(new_db=new_db, missing=missing, concurrency=concurrency)
    report(new_db=new_db)


if __name__ == "__main__":
    app()
