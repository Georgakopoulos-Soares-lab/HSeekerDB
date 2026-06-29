"""
pipeline/migrations/add_assembly_taxonomy.py
============================================
Migration: add full taxonomic lineage (domain → species) to every assembly.

Adds 8 rank columns to ``assembly_metadata`` and fills them by resolving each
assembly's NCBI ``tax_id`` to a ranked lineage using the **offline NCBI taxdump**
(``nodes.dmp`` + ``names.dmp``). No per-assembly network calls.

Columns added (all VARCHAR, NULL when NCBI defines no taxon at that rank):
    domain, kingdom, phylum, class, "order", family, genus, species
(``order`` and ``class`` are SQL reserved words → always double-quoted.)

Resolution strategy (per assembly), in order:
    1. ``assembly_metadata.tax_id``            → walk lineage
    2. ``organism_name`` → tax_id (names.dmp)  → walk lineage   (fallback)
    3. unresolved                              → all ranks NULL (reported)

The migration is **idempotent**: columns are added with ``IF NOT EXISTS`` and a
re-run recomputes the same values. It also (optionally) inserts accession-only
rows for assemblies present in ``hdna_sites``/``assemblies`` but missing from
``assembly_metadata`` so the table covers every assembly.

SAFETY: this writes to the DuckDB file given by ``--db``. By default it does a
dry run (no writes). Pass ``--apply`` to commit. Never run against the live file
without a backup — the DuckDB storage format is pinned (duckdb==0.10.3).

Usage
-----
    # 1. fetch taxdump once (~400 MB download, extracts names.dmp + nodes.dmp)
    python -m pipeline.migrations.add_assembly_taxonomy --download-taxdump data/taxdump

    # 2. dry-run against a COPY of the DB to preview coverage
    python -m pipeline.migrations.add_assembly_taxonomy \
        --db data/db/hdnadb_extractions.duckdb --taxdump data/taxdump

    # 3. apply for real (after backing up the file)
    python -m pipeline.migrations.add_assembly_taxonomy \
        --db data/db/hdnadb_extractions.duckdb --taxdump data/taxdump --apply
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import tarfile
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

import duckdb

log = logging.getLogger("add_assembly_taxonomy")

# Canonical NCBI taxdump archive.
TAXDUMP_URL = "https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump.tar.gz"

# The 8 lineage ranks we populate, in display order. Keys are the DB column
# names; values are the set of NCBI rank strings that map to that column.
# 'domain' is the modern name for the old 'superkingdom' rank (Bacteria,
# Archaea, Eukaryota). NCBI tags the Viruses super-group as rank
# 'acellular root' instead — map it to domain too so viral assemblies get a
# top-level domain ("Viruses") rather than a NULL.
RANK_COLUMNS: list[tuple[str, set[str]]] = [
    ("domain",  {"domain", "superkingdom", "acellular root"}),
    ("kingdom", {"kingdom"}),
    ("phylum",  {"phylum"}),
    ("class",   {"class"}),
    ("order",   {"order"}),
    ("family",  {"family"}),
    ("genus",   {"genus"}),
    ("species", {"species"}),
]
COLUMN_NAMES = [c for c, _ in RANK_COLUMNS]
# class/order are reserved words → quote when used in SQL.
_RESERVED = {"order", "class"}


def _qcol(name: str) -> str:
    return f'"{name}"' if name in _RESERVED else name


# ── taxdump parsing ──────────────────────────────────────────────────────────
def _dmp_fields(line: str) -> list[str]:
    """Split one NCBI .dmp line. Fields are '\\t|\\t'-separated, line ends '\\t|'."""
    line = line.rstrip("\n")
    if line.endswith("\t|"):
        line = line[:-2]
    return [c.strip() for c in line.split("\t|\t")]


def parse_nodes(path: str) -> tuple[dict[int, int], dict[int, str]]:
    """Return (parent_of[taxid], rank_of[taxid]) from nodes.dmp."""
    parent: dict[int, int] = {}
    rank: dict[int, str] = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            f = _dmp_fields(line)
            if len(f) < 3:
                continue
            try:
                tid, pid = int(f[0]), int(f[1])
            except ValueError:
                continue
            parent[tid] = pid
            rank[tid] = f[2].lower()
    return parent, rank


def parse_names(path: str) -> tuple[dict[int, str], dict[str, int]]:
    """Return (scientific_name[taxid], name_lower -> taxid) from names.dmp.

    The reverse map prefers scientific names but also indexes synonyms /
    equivalent names (without overwriting a scientific-name entry) so the
    organism_name fallback matches more often.
    """
    sci: dict[int, str] = {}
    name2tax: dict[str, int] = {}
    synonyms: dict[str, int] = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            f = _dmp_fields(line)
            if len(f) < 4:
                continue
            try:
                tid = int(f[0])
            except ValueError:
                continue
            name_txt, name_class = f[1], f[3].lower()
            key = name_txt.lower()
            if name_class == "scientific name":
                sci[tid] = name_txt
                name2tax[key] = tid
            elif name_class in ("synonym", "equivalent name", "genbank synonym",
                                "common name", "genbank common name"):
                synonyms.setdefault(key, tid)
    # Scientific names win; fill gaps with synonyms.
    for k, v in synonyms.items():
        name2tax.setdefault(k, v)
    return sci, name2tax


# ── lineage resolution ───────────────────────────────────────────────────────
def lineage_ranks(
    tax_id: int,
    parent: dict[int, int],
    rank: dict[int, str],
    sci: dict[int, str],
    max_depth: int = 256,
) -> dict[str, Optional[str]]:
    """Walk taxid → root, collecting the scientific name at each target rank."""
    out: dict[str, Optional[str]] = {c: None for c in COLUMN_NAMES}
    # Map each NCBI rank string to the column it fills.
    rank_to_col = {r: col for col, rset in RANK_COLUMNS for r in rset}
    seen: set[int] = set()
    tid = tax_id
    depth = 0
    while tid and tid not in seen and depth < max_depth:
        seen.add(tid)
        r = rank.get(tid)
        col = rank_to_col.get(r) if r else None
        if col and out[col] is None:
            out[col] = sci.get(tid)
        nxt = parent.get(tid)
        if nxt is None or nxt == tid or tid == 1:   # reached root / dangling
            break
        tid = nxt
        depth += 1
    return out


def resolve_tax_id(
    tax_id: Optional[int],
    organism_name: Optional[str],
    name2tax: dict[str, int],
) -> tuple[Optional[int], str]:
    """Return (resolved_tax_id, via) where via ∈ {'taxid','name','none'}."""
    if tax_id:
        return tax_id, "taxid"
    if organism_name:
        key = organism_name.strip().lower()
        if key in name2tax:
            return name2tax[key], "name"
        # Trim to a binomial (genus species) and retry.
        toks = key.split()
        if len(toks) >= 2:
            binom = " ".join(toks[:2])
            if binom in name2tax:
                return name2tax[binom], "name"
        # Genus-only last resort.
        if toks and toks[0] in name2tax:
            return name2tax[toks[0]], "name"
    return None, "none"


# ── migration report ─────────────────────────────────────────────────────────
@dataclass
class Report:
    total: int = 0
    via_taxid: int = 0
    via_name: int = 0
    unresolved: int = 0
    inserted_missing: int = 0
    rank_filled: dict[str, int] = field(default_factory=lambda: {c: 0 for c in COLUMN_NAMES})
    unresolved_sample: list[str] = field(default_factory=list)

    def render(self) -> str:
        lines = [
            "── Taxonomy migration report ─────────────────────────────",
            f"  assemblies processed : {self.total:,}",
            f"  resolved via tax_id  : {self.via_taxid:,}",
            f"  resolved via name    : {self.via_name:,}",
            f"  unresolved (NULL)    : {self.unresolved:,}",
            f"  missing rows inserted: {self.inserted_missing:,}",
            "  rank fill counts:",
        ]
        for c in COLUMN_NAMES:
            pct = (self.rank_filled[c] * 100 / self.total) if self.total else 0
            lines.append(f"      {c:<8}: {self.rank_filled[c]:>8,}  ({pct:5.1f}%)")
        if self.unresolved_sample:
            lines.append(f"  unresolved sample: {', '.join(self.unresolved_sample[:10])}")
        lines.append("──────────────────────────────────────────────────────────")
        return "\n".join(lines)


# ── core migration ───────────────────────────────────────────────────────────
def add_columns(conn: duckdb.DuckDBPyConnection) -> None:
    """Idempotently add the 8 rank columns to assembly_metadata."""
    for col in COLUMN_NAMES:
        conn.execute(f"ALTER TABLE assembly_metadata ADD COLUMN IF NOT EXISTS {_qcol(col)} VARCHAR")


def _insert_missing_assemblies(conn: duckdb.DuckDBPyConnection) -> None:
    """Insert accession-only rows for assemblies absent from assembly_metadata.

    Sources accessions from the `assemblies` table when present, else from
    DISTINCT hdna_sites.assembly_acc. The row count is measured by the
    before/after delta in run_migration.
    """
    try:
        conn.execute("SELECT 1 FROM assemblies LIMIT 0")
        src = "SELECT accession FROM assemblies"
    except duckdb.Error:
        src = "SELECT DISTINCT assembly_acc AS accession FROM hdna_sites"
    conn.execute(f"""
        INSERT INTO assembly_metadata (accession)
        SELECT accession FROM ({src}) s
        WHERE accession NOT IN (SELECT accession FROM assembly_metadata)
    """)


def run_migration(
    db_path: str,
    taxdump_dir: str,
    apply: bool = False,
    insert_missing: bool = True,
) -> Report:
    """Resolve and write taxonomy. Read-only unless ``apply`` is True."""
    nodes = os.path.join(taxdump_dir, "nodes.dmp")
    names = os.path.join(taxdump_dir, "names.dmp")
    for p in (nodes, names):
        if not os.path.isfile(p):
            raise FileNotFoundError(f"taxdump file missing: {p} (run --download-taxdump first)")

    log.info("Loading taxdump from %s …", taxdump_dir)
    parent, rank = parse_nodes(nodes)
    sci, name2tax = parse_names(names)
    log.info("taxdump: %d nodes, %d scientific names", len(parent), len(sci))

    conn = duckdb.connect(db_path, read_only=not apply)
    rep = Report()
    try:
        if apply:
            add_columns(conn)
            if insert_missing:
                before = conn.execute("SELECT COUNT(*) FROM assembly_metadata").fetchone()[0]
                _insert_missing_assemblies(conn)
                after = conn.execute("SELECT COUNT(*) FROM assembly_metadata").fetchone()[0]
                rep.inserted_missing = after - before

        rows = conn.execute(
            "SELECT accession, tax_id, organism_name FROM assembly_metadata"
        ).fetchall()
        rep.total = len(rows)

        results: list[tuple] = []  # (accession, dom, king, phy, cls, ord, fam, gen, sp)
        for acc, tax_id, organism in rows:
            tid, via = resolve_tax_id(tax_id, organism, name2tax)
            if via == "taxid":
                rep.via_taxid += 1
            elif via == "name":
                rep.via_name += 1
            else:
                rep.unresolved += 1
                if len(rep.unresolved_sample) < 50:
                    rep.unresolved_sample.append(acc)
                results.append((acc, *[None] * len(COLUMN_NAMES)))
                continue

            ranks = lineage_ranks(tid, parent, rank, sci)
            for c in COLUMN_NAMES:
                if ranks[c] is not None:
                    rep.rank_filled[c] += 1
            results.append((acc, *[ranks[c] for c in COLUMN_NAMES]))

        if apply:
            _write_results(conn, results)
            log.info("Wrote taxonomy for %d assemblies.", len(results))
        else:
            log.info("DRY RUN — no rows written. Re-run with --apply to commit.")
    finally:
        conn.close()
    return rep


def _write_results(conn: duckdb.DuckDBPyConnection, results: list[tuple]) -> None:
    """Bulk-update assembly_metadata from a temp table (single UPDATE … FROM)."""
    cols_ddl = ", ".join(f"{_qcol(c)} VARCHAR" for c in COLUMN_NAMES)
    conn.execute("DROP TABLE IF EXISTS _tax_tmp")
    conn.execute(f"CREATE TEMP TABLE _tax_tmp (accession VARCHAR, {cols_ddl})")
    placeholders = ",".join(["?"] * (len(COLUMN_NAMES) + 1))
    conn.executemany(f"INSERT INTO _tax_tmp VALUES ({placeholders})", results)
    set_clause = ", ".join(f"{_qcol(c)} = t.{_qcol(c)}" for c in COLUMN_NAMES)
    conn.execute(f"""
        UPDATE assembly_metadata AS m
        SET {set_clause}
        FROM _tax_tmp t
        WHERE m.accession = t.accession
    """)
    conn.execute("DROP TABLE IF EXISTS _tax_tmp")


# ── taxdump download ─────────────────────────────────────────────────────────
def download_taxdump(dest_dir: str) -> None:
    """Download + extract names.dmp and nodes.dmp into dest_dir."""
    os.makedirs(dest_dir, exist_ok=True)
    archive = os.path.join(dest_dir, "taxdump.tar.gz")
    log.info("Downloading %s → %s", TAXDUMP_URL, archive)
    urllib.request.urlretrieve(TAXDUMP_URL, archive)
    log.info("Extracting names.dmp + nodes.dmp …")
    with tarfile.open(archive, "r:gz") as tar:
        for member in ("names.dmp", "nodes.dmp"):
            tar.extract(member, path=dest_dir)
    log.info("taxdump ready in %s", dest_dir)


# ── online fill for assemblies the offline taxdump can't resolve ─────────────
# Used by --fill-missing: resolves rows where `species IS NULL` (assemblies with
# no tax_id, or a tax_id too new for the local taxdump) via the NCBI Datasets v2
# API, then maps the returned lineage's ancestor ids back through the local
# taxdump (ancestor ids are old/stable and present in the dump).
NCBI_BASE = "https://api.ncbi.nlm.nih.gov/datasets/v2"


def _ncbi_headers() -> dict:
    import os
    key = os.getenv("NCBI_API_KEY", "")
    h = {"Accept": "application/json"}
    if key:
        h["api-key"] = key
    return h


def _swap_prefix(acc: str) -> Optional[str]:
    """GCF_x ↔ GCA_x (RefSeq/GenBank paired accession)."""
    if acc.startswith("GCF_"):
        return "GCA_" + acc[4:]
    if acc.startswith("GCA_"):
        return "GCF_" + acc[4:]
    return None


def fetch_taxid_for_accessions(accessions: list[str], batch: int = 80, delay: float = 0.4):
    """accession → (tax_id, organism_name) via dataset_report, with GCF/GCA fallback."""
    import time
    import httpx

    out: dict[str, tuple[Optional[int], Optional[str]]] = {}

    def _query(accs: list[str]) -> dict[str, dict]:
        url = f"{NCBI_BASE}/genome/accession/{','.join(accs)}/dataset_report"
        for attempt in range(4):
            try:
                r = httpx.get(url, headers=_ncbi_headers(), timeout=60)
                if r.status_code == 429:
                    time.sleep(2 ** attempt * 3)
                    continue
                return {rep["accession"]: rep.get("organism", {})
                        for rep in (r.json().get("reports", []) or [])}
            except Exception as exc:  # noqa: BLE001
                log.warning("dataset_report attempt %d failed: %s", attempt + 1, exc)
                time.sleep(2 ** attempt * 2)
        return {}

    found: dict[str, dict] = {}
    for i in range(0, len(accessions), batch):
        found.update(_query(accessions[i:i + batch]))
        time.sleep(delay)

    # Retry the misses under their paired GCF/GCA accession.
    miss = [a for a in accessions if a not in found]
    swap = {s: a for a in miss if (s := _swap_prefix(a))}
    if swap:
        alt = list(swap)
        got: dict[str, dict] = {}
        for i in range(0, len(alt), batch):
            got.update(_query(alt[i:i + batch]))
            time.sleep(delay)
        for s, org in got.items():
            found[swap[s]] = org

    for acc in accessions:
        org = found.get(acc) or {}
        tid = org.get("tax_id")
        out[acc] = (int(tid) if tid else None, org.get("organism_name"))
    return out


def fetch_taxonomy_nodes(tax_ids: list[int], batch: int = 50, delay: float = 0.4):
    """tax_id → node dict {tax_id, organism_name, rank, lineage[]} via taxonomy API."""
    import time
    import httpx

    nodes: dict[int, dict] = {}
    uniq = sorted({t for t in tax_ids if t})
    for i in range(0, len(uniq), batch):
        chunk = uniq[i:i + batch]
        url = f"{NCBI_BASE}/taxonomy/taxon/{','.join(map(str, chunk))}"
        for attempt in range(4):
            try:
                r = httpx.get(url, headers=_ncbi_headers(), timeout=60)
                if r.status_code == 429:
                    time.sleep(2 ** attempt * 3)
                    continue
                for n in (r.json().get("taxonomy_nodes", []) or []):
                    tx = n.get("taxonomy", {})
                    if not tx:
                        continue
                    # NCBI returns the CURRENT tax_id for merged ids — key the
                    # node under both the requested id(s) and the returned id.
                    for q in (n.get("query") or []):
                        try:
                            nodes[int(q)] = tx
                        except (TypeError, ValueError):
                            pass
                    if tx.get("tax_id"):
                        nodes[int(tx["tax_id"])] = tx
                break
            except Exception as exc:  # noqa: BLE001
                log.warning("taxonomy attempt %d failed: %s", attempt + 1, exc)
                time.sleep(2 ** attempt * 2)
        time.sleep(delay)
    return nodes


def ranks_from_node(
    node: dict,
    parent: dict[int, int],
    rank: dict[int, str],
    sci: dict[int, str],
) -> dict[str, Optional[str]]:
    """Build the 8 ranks from an NCBI taxonomy node + local taxdump ancestors."""
    out: dict[str, Optional[str]] = {c: None for c in COLUMN_NAMES}
    rank_to_col = {r: col for col, rset in RANK_COLUMNS for r in rset}
    # The node itself (rank may be SPECIES / SUBSPECIES / STRAIN …).
    self_rank = (node.get("rank") or "").lower()
    col = rank_to_col.get(self_rank)
    if col:
        out[col] = node.get("organism_name")
    # Ancestors (old, stable ids) resolved through the local taxdump.
    for aid in node.get("lineage", []) or []:
        r = rank.get(aid)
        c = rank_to_col.get(r) if r else None
        if c and out[c] is None:
            out[c] = sci.get(aid)
    return out


def fill_missing(db_path: str, taxdump_dir: str, apply: bool = False) -> dict:
    """Resolve rows with NULL species via NCBI, mapping ancestors via taxdump."""
    nodes_f = os.path.join(taxdump_dir, "nodes.dmp")
    names_f = os.path.join(taxdump_dir, "names.dmp")
    parent, rank = parse_nodes(nodes_f)
    sci, _ = parse_names(names_f)

    conn = duckdb.connect(db_path, read_only=not apply)
    try:
        rows = conn.execute(
            "SELECT accession, tax_id FROM assembly_metadata WHERE species IS NULL"
        ).fetchall()
        log.info("Rows missing species: %d", len(rows))

        # 1. accession → tax_id for those lacking one.
        no_tax = [acc for acc, tid in rows if tid is None]
        acc_org: dict[str, tuple] = {}
        if no_tax:
            log.info("Resolving tax_id for %d accessions via NCBI …", len(no_tax))
            acc_org = fetch_taxid_for_accessions(no_tax)

        # Assemble (accession, tax_id, organism) work list.
        work: list[tuple[str, int, Optional[str]]] = []
        for acc, tid in rows:
            if tid is None:
                new_tid, org = acc_org.get(acc, (None, None))
                if new_tid:
                    work.append((acc, new_tid, org))
            else:
                work.append((acc, tid, None))

        # 2. taxonomy nodes for all resolved tax_ids.
        node_by_tax = fetch_taxonomy_nodes([t for _, t, _ in work])

        # 3. build updates.
        updates: list[tuple] = []   # (dom..sp, tax_id, organism, accession)
        resolved = 0
        for acc, tid, org in work:
            node = node_by_tax.get(tid)
            if not node:
                continue
            ranks = ranks_from_node(node, parent, rank, sci)
            if ranks["species"] is None and (node.get("rank") or "").lower() == "species":
                ranks["species"] = node.get("organism_name")
            if all(ranks[c] is None for c in COLUMN_NAMES):
                continue
            resolved += 1
            updates.append((
                *[ranks[c] for c in COLUMN_NAMES],
                tid, org or node.get("organism_name"), acc,
            ))

        report = {
            "missing": len(rows),
            "accession_resolved": sum(1 for v in acc_org.values() if v[0]),
            "filled": resolved,
            "still_missing": len(rows) - resolved,
        }

        if apply and updates:
            set_cols = ", ".join(f"{_qcol(c)} = ?" for c in COLUMN_NAMES)
            conn.executemany(f"""
                UPDATE assembly_metadata
                SET {set_cols},
                    tax_id = COALESCE(tax_id, ?),
                    organism_name = COALESCE(organism_name, ?)
                WHERE accession = ?
            """, updates)
            log.info("Filled %d previously-missing assemblies.", resolved)
        elif not apply:
            log.info("DRY RUN — %d would be filled. Re-run with --apply.", resolved)
        return report
    finally:
        conn.close()


# ── CLI ──────────────────────────────────────────────────────────────────────
def main(argv: Optional[list[str]] = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Add taxonomic lineage to assembly_metadata.")
    ap.add_argument("--db", help="Path to the DuckDB file.")
    ap.add_argument("--taxdump", help="Directory containing names.dmp + nodes.dmp.")
    ap.add_argument("--download-taxdump", metavar="DIR",
                    help="Download + extract taxdump into DIR, then exit.")
    ap.add_argument("--apply", action="store_true",
                    help="Commit changes (default is a read-only dry run).")
    ap.add_argument("--fill-missing", action="store_true",
                    help="Online pass: resolve assemblies with NULL species via the NCBI "
                         "Datasets API (accession→tax_id→lineage). Run after the offline migration.")
    ap.add_argument("--no-insert-missing", action="store_true",
                    help="Do not insert accession-only rows for assemblies lacking metadata.")
    args = ap.parse_args(argv)

    if args.download_taxdump:
        download_taxdump(args.download_taxdump)
        return 0

    if not args.db or not args.taxdump:
        ap.error("--db and --taxdump are required (or use --download-taxdump).")

    if args.fill_missing:
        rep = fill_missing(args.db, args.taxdump, apply=args.apply)
        print("── Online fill report ─────────────────────────────────────")
        print(f"  rows missing species   : {rep['missing']:,}")
        print(f"  accession→tax_id (NCBI) : {rep['accession_resolved']:,}")
        print(f"  filled                  : {rep['filled']:,}")
        print(f"  still missing           : {rep['still_missing']:,}")
        print("────────────────────────────────────────────────────────────")
        return 0

    rep = run_migration(
        args.db, args.taxdump, apply=args.apply,
        insert_missing=not args.no_insert_missing,
    )
    print(rep.render())
    return 0


if __name__ == "__main__":
    sys.exit(main())
