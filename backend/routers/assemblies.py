"""
backend/routers/assemblies.py
==============================
Endpoints for assembly metadata and per-assembly analytics.

`assembly_metadata` is a separate table populated by pipeline/enrich_metadata.py.
Per-assembly queries LEFT JOIN it so endpoints work even before enrichment
completes. Taxonomy aggregates (tree, summary, hierarchy, levels, values) INNER
JOIN `assembly_stats_cache`: after a dataset refresh `assembly_metadata` can keep
rows for assemblies that have no sites in the current data, and those must not
inflate assembly counts or offer taxa that return nothing.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException, Query

from backend.db import query_ctx
from backend.routers.search import _MAX_ASSEMBLY_BRANCHES, _match_any
from backend.models.assembly import (
    AssemblyMetadata, AssemblyListItem, ChromosomeDetail, TaxonSummary, TaxonHierarchyRow,
)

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
    m.fetched_at,
    m.domain, m.kingdom, m.phylum, m."class", m."order", m.family, m.genus, m.species
"""

# Taxonomic rank columns (domain → species). 'class'/'order' are SQL reserved
# words → always double-quoted. Used for projection, filtering, and aggregation.
TAX_RANKS = ["domain", "kingdom", "phylum", "class", "order", "family", "genus", "species"]


def _qrank(rank: str) -> str:
    return f'm."{rank}"' if rank in ("class", "order") else f"m.{rank}"


def _has_meta(conn) -> bool:
    try:
        conn.execute("SELECT 1 FROM assembly_metadata LIMIT 0")
        return True
    except Exception:
        return False


@router.get("/", response_model=list[AssemblyListItem])
def list_assemblies(
    search: str = Query("", description="Filter by accession or organism name"),
    domain: Optional[str] = Query(None),
    kingdom: Optional[str] = Query(None),
    phylum: Optional[str] = Query(None),
    class_: Optional[str] = Query(None, alias="class"),
    order_: Optional[str] = Query(None, alias="order"),
    family: Optional[str] = Query(None),
    genus: Optional[str] = Query(None),
    species: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=5000),
    offset: int = Query(0, ge=0),
):
    """List assemblies with site counts, organism metadata, and taxonomy.

    Served from assembly_stats_cache + assembly_metadata LEFT JOIN (instant).
    Taxonomy rank filters (domain…species) are exact matches and require the
    metadata table. Falls back to a live GROUP BY when the cache is absent.
    """
    tax_filters = {
        "domain": domain, "kingdom": kingdom, "phylum": phylum, "class": class_,
        "order": order_, "family": family, "genus": genus, "species": species,
    }

    with query_ctx() as conn:
        use_meta = _has_meta(conn)
        join = "LEFT JOIN assembly_metadata m ON m.accession = c.assembly_acc" if use_meta else ""
        m_org = "m.organism_name" if use_meta else "NULL"
        m_cn  = "m.common_name"   if use_meta else "NULL"
        m_lvl = "m.assembly_level" if use_meta else "NULL"
        tax_sel = (", " + ", ".join(_qrank(r) for r in TAX_RANKS)) if use_meta else \
                  (", " + ", ".join(["NULL"] * len(TAX_RANKS)))

        where = ["1=1"]
        params: list = []
        if search:
            where.append(f"(c.assembly_acc ILIKE ? OR COALESCE({m_org}, '') ILIKE ?)")
            params += [f"%{search}%", f"%{search}%"]
        if use_meta:
            for rank, val in tax_filters.items():
                if val:
                    where.append(f"{_qrank(rank)} = ?")
                    params.append(val)

        cached_sql = f"""
            SELECT c.assembly_acc, c.total_sites, c.perfect_sites,
                   {m_org}, {m_cn}, {m_lvl}{tax_sel}
            FROM assembly_stats_cache c
            {join}
            WHERE {' AND '.join(where)}
            ORDER BY c.total_sites DESC
            LIMIT ? OFFSET ?
        """
        try:
            rows = conn.execute(cached_sql, params + [limit, offset]).fetchall()
        except Exception:
            # Live fallback (no cache) — taxonomy filters/cols still honoured when meta exists.
            live_join = "LEFT JOIN assembly_metadata m ON m.accession = h.assembly_acc" if use_meta else ""
            where_live = list(where)
            where_live = [w.replace("c.assembly_acc", "h.assembly_acc") for w in where_live]
            grp_tax = (", " + ", ".join(_qrank(r) for r in TAX_RANKS)) if use_meta else ""
            live_sql = f"""
                SELECT h.assembly_acc, COUNT(*) AS total_sites,
                       SUM(h.is_perfect::INT)::INTEGER AS perfect_sites,
                       {m_org}, {m_cn}, {m_lvl}{tax_sel}
                FROM hdna_sites h
                {live_join}
                WHERE {' AND '.join(where_live)}
                GROUP BY h.assembly_acc, {m_org}, {m_cn}, {m_lvl}{grp_tax}
                ORDER BY total_sites DESC
                LIMIT ? OFFSET ?
            """
            rows = conn.execute(live_sql, params + [limit, offset]).fetchall()

    return [
        AssemblyListItem(
            accession=r[0], total_sites=r[1], perfect_sites=r[2],
            organism_name=r[3], common_name=r[4], assembly_level=r[5],
            domain=r[6], kingdom=r[7], phylum=r[8], class_=r[9],
            order_=r[10], family=r[11], genus=r[12], species=r[13],
        )
        for r in rows
    ]


@router.get("/taxonomy/values")
def taxonomy_values(
    rank: str = Query(..., description="Rank to list distinct values for"),
    q: str = Query("", description="Optional substring filter"),
    domain: Optional[str] = Query(None),
    kingdom: Optional[str] = Query(None),
    phylum: Optional[str] = Query(None),
    class_: Optional[str] = Query(None, alias="class"),
    order_: Optional[str] = Query(None, alias="order"),
    family: Optional[str] = Query(None),
    genus: Optional[str] = Query(None),
    limit: int = Query(500, ge=1, le=5000),
):
    """Distinct taxon values at `rank`, optionally scoped by higher-rank filters.

    Powers cascading filter dropdowns in the Assembly browser.
    """
    if rank not in TAX_RANKS:
        raise HTTPException(status_code=400, detail=f"rank must be one of {TAX_RANKS}")
    scope = {"domain": domain, "kingdom": kingdom, "phylum": phylum, "class": class_,
             "order": order_, "family": family, "genus": genus}
    with query_ctx() as conn:
        if not _has_meta(conn):
            return []
        where = [f"{_qrank(rank)} IS NOT NULL"]
        params: list = []
        for r, v in scope.items():
            if v and TAX_RANKS.index(r) < TAX_RANKS.index(rank):  # only higher ranks
                where.append(f"{_qrank(r)} = ?")
                params.append(v)
        if q:
            where.append(f"{_qrank(rank)} ILIKE ?")
            params.append(f"%{q}%")
        params.append(limit)
        rows = conn.execute(f"""
            SELECT DISTINCT {_qrank(rank)} AS taxon
            FROM assembly_metadata m
            JOIN assembly_stats_cache s ON s.assembly_acc = m.accession
            WHERE {' AND '.join(where)}
            ORDER BY taxon
            LIMIT ?
        """, params).fetchall()
    return [r[0] for r in rows]


@router.get("/taxonomy/summary", response_model=list[TaxonSummary])
def taxonomy_summary(
    rank: str = Query("domain", description="Rank to aggregate by"),
    domain: Optional[str] = Query(None),
    kingdom: Optional[str] = Query(None),
    phylum: Optional[str] = Query(None),
    class_: Optional[str] = Query(None, alias="class"),
    order_: Optional[str] = Query(None, alias="order"),
    family: Optional[str] = Query(None),
    genus: Optional[str] = Query(None),
    species: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=200, description="Top-N taxa by assembly count"),
):
    """Per-taxon assembly + site totals at `rank` (taxonomy visualisations)."""
    if rank not in TAX_RANKS:
        raise HTTPException(status_code=400, detail=f"rank must be one of {TAX_RANKS}")
    scope = {"domain": domain, "kingdom": kingdom, "phylum": phylum, "class": class_,
             "order": order_, "family": family, "genus": genus, "species": species}
    with query_ctx() as conn:
        if not _has_meta(conn):
            return []
        where = [f"{_qrank(rank)} IS NOT NULL"]
        params: list = []
        for r, v in scope.items():
            if v and r != rank:
                where.append(f"{_qrank(r)} = ?")
                params.append(v)
        params.append(limit)
        rows = conn.execute(f"""
            SELECT {_qrank(rank)} AS taxon,
                   COUNT(*) AS assembly_count,
                   COALESCE(SUM(s.total_sites), 0)::BIGINT AS total_sites,
                   COALESCE(SUM(s.perfect_sites), 0)::BIGINT AS perfect_sites
            FROM assembly_metadata m
            JOIN assembly_stats_cache s ON s.assembly_acc = m.accession
            WHERE {' AND '.join(where)}
            GROUP BY taxon
            ORDER BY assembly_count DESC
            LIMIT ?
        """, params).fetchall()
    return [
        TaxonSummary(taxon=r[0], assembly_count=int(r[1]),
                     total_sites=int(r[2]), perfect_sites=int(r[3]))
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
                SELECT m.assembly_level, COUNT(*) AS cnt
                FROM assembly_metadata m
                JOIN assembly_stats_cache s ON s.assembly_acc = m.accession
                WHERE m.assembly_level IS NOT NULL
                GROUP BY m.assembly_level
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
        # INNER JOIN the stats cache: orphan metadata rows (no sites) would 404.
        rows = conn.execute(
            """
            SELECT m.accession, m.organism_name
            FROM assembly_metadata m
            JOIN assembly_stats_cache s ON s.assembly_acc = m.accession
            WHERE m.accession ILIKE ? OR m.organism_name ILIKE ?
            ORDER BY (m.accession ILIKE ? OR m.organism_name ILIKE ?) DESC,
                     m.total_length DESC NULLS LAST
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
    partition (a global distinct seq_id over ~620M rows would be slow).
    """
    accs = list(dict.fromkeys(a for a in assembly if a))   # de-duplicated, request order
    if not accs:
        return []
    like = " AND seq_id ILIKE ?" if q else ""
    qparams = [f"%{q}%"] if q else []
    # `= ?` (not `IN (?)` / OR) so DuckDB 0.10.x can zone-map prune: one pruned branch
    # per assembly, UNION ALL'd (see backend/routers/search.py::_plan for the numbers).
    if 2 <= len(accs) <= _MAX_ASSEMBLY_BRANCHES:
        inner = " UNION ALL ".join(
            f"SELECT seq_id FROM hdna_sites WHERE assembly_acc = ?{like}" for _ in accs
        )
        params: list = [v for a in accs for v in (a, *qparams)]
    else:
        pred, params = _match_any("assembly_acc", accs)
        inner = f"SELECT seq_id FROM hdna_sites WHERE {pred}{like}"
        params = [*params, *qparams]
    params.append(limit)
    sql = f"SELECT DISTINCT seq_id FROM ({inner}) ORDER BY seq_id LIMIT ?"
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [r[0] for r in rows]


@router.get("/taxonomy/hierarchy", response_model=list[TaxonHierarchyRow])
def taxonomy_hierarchy(
    parent: str = Query("domain", description="Parent rank"),
    child: str = Query("phylum", description="Child rank (must be lower than parent)"),
    limit: int = Query(120, ge=1, le=1000, description="Top-N child taxa by sites"),
):
    """Parent→child taxon aggregates for hierarchical plots (treemap, sunburst)."""
    if parent not in TAX_RANKS or child not in TAX_RANKS:
        raise HTTPException(status_code=400, detail=f"ranks must be in {TAX_RANKS}")
    if TAX_RANKS.index(child) <= TAX_RANKS.index(parent):
        raise HTTPException(status_code=400, detail="child rank must be lower than parent rank")
    with query_ctx() as conn:
        if not _has_meta(conn):
            return []
        rows = conn.execute(f"""
            SELECT {_qrank(parent)} AS parent, {_qrank(child)} AS child,
                   COUNT(*) AS assembly_count,
                   COALESCE(SUM(s.total_sites), 0)::BIGINT AS total_sites,
                   COALESCE(SUM(s.perfect_sites), 0)::BIGINT AS perfect_sites
            FROM assembly_metadata m
            JOIN assembly_stats_cache s ON s.assembly_acc = m.accession
            WHERE {_qrank(parent)} IS NOT NULL AND {_qrank(child)} IS NOT NULL
            GROUP BY parent, child
            ORDER BY total_sites DESC
            LIMIT ?
        """, [limit]).fetchall()
    return [
        TaxonHierarchyRow(parent=r[0], child=r[1], assembly_count=int(r[2]),
                          total_sites=int(r[3]), perfect_sites=int(r[4]))
        for r in rows
    ]


# Precomputed nested taxonomy tree (domain→…→genus) for the drill-down treemap.
# Built once from a single GROUP BY and cached to disk so the homepage treemap
# loads instantly with no per-click queries.
_TREE_RANKS = ["domain", "phylum", "class", "order", "family", "genus"]


def _tree_cache_path() -> Path:
    """Cache file sits beside the active DuckDB file so a test DB (temp dir)
    never clobbers the production cache."""
    from backend.config import settings
    db = Path(settings.duckdb_path)
    return db.parent / "taxonomy_tree.json"


def _build_taxonomy_tree() -> dict:
    cols = ", ".join(_qrank(r) for r in _TREE_RANKS)
    sql = f"""
        SELECT {cols},
               COUNT(*) AS ac,
               COALESCE(SUM(s.total_sites), 0)::BIGINT AS ts,
               COALESCE(SUM(s.perfect_sites), 0)::BIGINT AS ps
        FROM assembly_metadata m
        JOIN assembly_stats_cache s ON s.assembly_acc = m.accession
        WHERE m.domain IS NOT NULL
        GROUP BY {cols}
    """
    with query_ctx() as conn:
        rows = conn.execute(sql).fetchall()

    root = {"name": "Life", "rank": "root", "total_sites": 0,
            "perfect_sites": 0, "assembly_count": 0, "_kids": {}}
    for row in rows:
        vals = row[: len(_TREE_RANKS)]
        ac, ts, ps = row[len(_TREE_RANKS):]
        node = root
        node["total_sites"] += ts
        node["perfect_sites"] += ps
        node["assembly_count"] += ac
        for depth, val in enumerate(vals):
            if not val:
                break
            kid = node["_kids"].get(val)
            if kid is None:
                kid = {"name": val, "rank": _TREE_RANKS[depth], "total_sites": 0,
                       "perfect_sites": 0, "assembly_count": 0, "_kids": {}}
                node["_kids"][val] = kid
            kid["total_sites"] += ts
            kid["perfect_sites"] += ps
            kid["assembly_count"] += ac
            node = kid

    def finalize(n: dict) -> dict:
        kids = sorted(n.pop("_kids").values(), key=lambda k: k["total_sites"], reverse=True)
        out = {k: n[k] for k in ("name", "rank", "total_sites", "perfect_sites", "assembly_count")}
        if kids:
            out["children"] = [finalize(k) for k in kids]
        return out

    return finalize(root)


@router.get("/taxonomy/tree")
def taxonomy_tree(rebuild: bool = Query(False, description="Force rebuild the cached tree")):
    """Full nested taxonomy tree (domain→genus) with site/perfect/assembly counts.

    Served from a cached JSON file; built on first request (or when ?rebuild=1).
    """
    cache = _tree_cache_path()
    if not rebuild and cache.is_file():
        try:
            return json.loads(cache.read_text())
        except Exception:
            pass
    tree = _build_taxonomy_tree()
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(tree))
    except Exception:
        pass
    return tree


@router.get("/{accession}", response_model=AssemblyMetadata)
def get_assembly(accession: str):
    """Return full metadata for one assembly (site stats + NCBI enrichment when available)."""
    with query_ctx() as conn:
        use_meta = _has_meta(conn)
        join = "LEFT JOIN assembly_metadata m ON m.accession = c.assembly_acc" if use_meta else ""
        meta_sel = _META_COLS if use_meta else ",".join(["NULL"] * 35)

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
        domain=row[31], kingdom=row[32], phylum=row[33], class_=row[34],
        order_=row[35], family=row[36], genus=row[37], species=row[38],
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
