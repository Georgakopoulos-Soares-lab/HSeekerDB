"""
backend/routers/assemblies.py
==============================
Endpoints for assembly metadata and per-assembly analytics.

`assembly_metadata` is a separate table populated by pipeline/enrich_metadata.py.
All queries LEFT JOIN it so endpoints work even before enrichment completes.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, HTTPException, Query

from backend.db import query_ctx
from backend.models.assembly import AssemblyMetadata, AssemblyListItem, ChromosomeDetail

router = APIRouter(tags=["assemblies"])

# Columns selected from assembly_metadata (LEFT JOIN alias m)
_META_COLS = """
    m.refseq_accession, m.assembly_name, m.organism_name, m.common_name,
    m.tax_id, m.species_tax_id, m.assembly_level, m.assembly_status,
    m.release_date, m.seq_rel_date, m.bioproject, m.biosample,
    m.infraspecific_name, m.total_length, m.ungapped_length,
    m.num_chromosomes, m.num_scaffolds, m.num_contigs,
    m.scaffold_n50, m.scaffold_l50, m.contig_n50, m.contig_l50,
    m.gc_percent, m.annotation_source, m.gene_count_total, m.gene_count_protein,
    m.fetched_at
"""


def _has_meta(conn) -> bool:
    try:
        conn.execute("SELECT 1 FROM assembly_metadata LIMIT 0")
        return True
    except Exception:
        return False


@router.get("/", response_model=list[AssemblyListItem])
def list_assemblies(
    search: str = Query("", description="Filter by accession or organism name"),
    limit: int = Query(100, ge=1, le=5000),
    offset: int = Query(0, ge=0),
):
    """List assemblies with site counts and organism metadata (when available).

    Served from assembly_stats_cache + assembly_metadata LEFT JOIN (instant).
    Falls back to live GROUP BY when cache is absent.
    """
    params: list = []

    def _where(acc_col: str) -> str:
        if not search:
            return "WHERE 1=1"
        params.append(f"%{search}%")
        params.append(f"%{search}%")
        return f"WHERE ({acc_col} ILIKE ? OR COALESCE(m.organism_name,'') ILIKE ?)"

    with query_ctx() as conn:
        use_meta = _has_meta(conn)
        join = "LEFT JOIN assembly_metadata m ON m.accession = c.assembly_acc" if use_meta else ""
        m_org  = "m.organism_name" if use_meta else "NULL"
        m_cn   = "m.common_name"   if use_meta else "NULL"
        m_lvl  = "m.assembly_level" if use_meta else "NULL"

        where = _where("c.assembly_acc")
        cached_sql = f"""
            SELECT c.assembly_acc, c.total_sites, c.perfect_sites,
                   {m_org}, {m_cn}, {m_lvl}
            FROM assembly_stats_cache c
            {join}
            {where}
            ORDER BY c.total_sites DESC
            LIMIT ? OFFSET ?
        """
        params_cached = list(params) + [limit, offset]
        try:
            rows = conn.execute(cached_sql, params_cached).fetchall()
        except Exception:
            # Live fallback (no cache)
            params2: list = []
            where2 = _where("h.assembly_acc")
            live_sql = f"""
                SELECT h.assembly_acc, COUNT(*) AS total_sites,
                       SUM(h.is_perfect::INT)::INTEGER AS perfect_sites,
                       {m_org}, {m_cn}, {m_lvl}
                FROM hdna_sites h
                {"LEFT JOIN assembly_metadata m ON m.accession = h.assembly_acc" if use_meta else ""}
                {where2}
                GROUP BY h.assembly_acc, {m_org}, {m_cn}, {m_lvl}
                ORDER BY total_sites DESC
                LIMIT ? OFFSET ?
            """
            rows = conn.execute(live_sql, params2 + [limit, offset]).fetchall()

    return [
        AssemblyListItem(
            accession=r[0], total_sites=r[1], perfect_sites=r[2],
            organism_name=r[3], common_name=r[4], assembly_level=r[5],
        )
        for r in rows
    ]


@router.get("/levels")
def assembly_levels():
    """Distinct assembly levels with counts (from assembly_metadata when present)."""
    with query_ctx() as conn:
        if not _has_meta(conn):
            return []
        try:
            rows = conn.execute("""
                SELECT assembly_level, COUNT(*) AS cnt
                FROM assembly_metadata
                WHERE assembly_level IS NOT NULL
                GROUP BY assembly_level
                ORDER BY cnt DESC
            """).fetchall()
            return [{"assembly_level": r[0], "count": r[1]} for r in rows]
        except Exception:
            return []


@router.get("/autocomplete")
def assembly_autocomplete(
    q: str = Query(..., min_length=1, description="Prefix/substring of accession or organism name"),
    limit: int = Query(20, ge=1, le=50),
):
    """Typeahead for accession OR organism name. Declared before /{accession}."""
    like = f"%{q}%"
    pre = f"{q}%"
    with query_ctx() as conn:
        if not _has_meta(conn):
            # No metadata table — match accessions only via the stats cache.
            rows = conn.execute(
                "SELECT assembly_acc, NULL FROM assembly_stats_cache WHERE assembly_acc ILIKE ? "
                "ORDER BY total_sites DESC LIMIT ?",
                [like, limit],
            ).fetchall()
            return [{"accession": r[0], "organism_name": r[1]} for r in rows]
        # Rank exact prefix matches first, then substring; bigger genomes first.
        rows = conn.execute(
            """
            SELECT accession, organism_name
            FROM assembly_metadata
            WHERE accession ILIKE ? OR organism_name ILIKE ?
            ORDER BY (accession ILIKE ? OR organism_name ILIKE ?) DESC,
                     total_length DESC NULLS LAST
            LIMIT ?
            """,
            [like, like, pre, pre, limit],
        ).fetchall()
    return [{"accession": r[0], "organism_name": r[1]} for r in rows]


@router.get("/chromosomes-autocomplete")
def chromosome_autocomplete(
    assembly: list[str] = Query(..., description="One or more assembly accessions to scope to"),
    q: str = Query("", description="Optional seq_id prefix/substring filter"),
    limit: int = Query(30, ge=1, le=100),
):
    """Distinct seq_ids (chromosomes) for the given assemblies — scoped typeahead.

    Requires at least one assembly so the scan stays on the assembly-clustered
    partition (a global distinct seq_id over 1.08B rows would be slow).
    """
    accs = [a for a in assembly if a]
    if not accs:
        return []
    where = [f"assembly_acc IN ({', '.join('?' for _ in accs)})"]
    params: list = list(accs)
    if q:
        where.append("seq_id ILIKE ?")
        params.append(f"%{q}%")
    params.append(limit)
    sql = f"""
        SELECT DISTINCT seq_id FROM hdna_sites
        WHERE {' AND '.join(where)}
        ORDER BY seq_id
        LIMIT ?
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [r[0] for r in rows]


@router.get("/{accession}", response_model=AssemblyMetadata)
def get_assembly(accession: str):
    """Return full metadata for one assembly (site stats + NCBI enrichment when available)."""
    with query_ctx() as conn:
        use_meta = _has_meta(conn)
        join = "LEFT JOIN assembly_metadata m ON m.accession = c.assembly_acc" if use_meta else ""
        meta_sel = _META_COLS if use_meta else "NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL"

        cached_sql = f"""
            SELECT c.assembly_acc, c.total_sites, c.perfect_sites, c.unique_chromosomes,
                   {meta_sel}
            FROM assembly_stats_cache c
            {join}
            WHERE c.assembly_acc = ?
        """
        try:
            row = conn.execute(cached_sql, [accession]).fetchone()
        except Exception:
            row = None

        if row is None:
            live_sql = f"""
                SELECT h.assembly_acc, COUNT(*) AS total_sites,
                       SUM(h.is_perfect::INT)::INTEGER AS perfect_sites,
                       COUNT(DISTINCT h.seq_id) AS unique_chromosomes,
                       {meta_sel}
                FROM hdna_sites h
                {join.replace("c.assembly_acc", "h.assembly_acc")}
                WHERE h.assembly_acc = ?
                GROUP BY h.assembly_acc{"," + _META_COLS if use_meta else ""}
            """
            try:
                row = conn.execute(live_sql, [accession]).fetchone()
            except Exception:
                row = None

    if not row:
        raise HTTPException(status_code=404, detail=f"Assembly {accession} not found")

    return AssemblyMetadata(
        accession=row[0],
        total_sites=row[1], perfect_sites=row[2], unique_chromosomes=row[3],
        # metadata cols start at index 4
        refseq_accession=row[4],   assembly_name=row[5],
        organism_name=row[6],      common_name=row[7],
        tax_id=row[8],             species_tax_id=row[9],
        assembly_level=row[10],    assembly_status=row[11],
        release_date=row[12],      seq_rel_date=row[13],
        bioproject=row[14],        biosample=row[15],
        infraspecific_name=row[16],
        total_length=row[17],      ungapped_length=row[18],
        num_chromosomes=row[19],   num_scaffolds=row[20],
        num_contigs=row[21],
        scaffold_n50=row[22],      scaffold_l50=row[23],
        contig_n50=row[24],        contig_l50=row[25],
        gc_percent=row[26],
        annotation_source=row[27],
        gene_count_total=row[28],  gene_count_protein=row[29],
        fetched_at=row[30],
    )


@router.get("/{accession}/chromosomes", response_model=list[ChromosomeDetail])
def assembly_chromosomes(accession: str):
    """Per-sequence (chromosome) statistics. Names/lengths unavailable (no chromosomes table)."""
    sql = """
        SELECT seq_id, COUNT(*) AS total_sites,
               SUM(is_perfect::INT)::INTEGER AS perfect_sites
        FROM hdna_sites
        WHERE assembly_acc = ?
        GROUP BY seq_id
        ORDER BY total_sites DESC
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, [accession]).fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail=f"Assembly {accession} not found or has no sites")

    return [
        ChromosomeDetail(
            seq_id=r[0], chromosome_name=None, ucsc_name=None,
            length=None, chromosome_role=None,
            total_sites=r[1], perfect_sites=r[2],
        )
        for r in rows
    ]
