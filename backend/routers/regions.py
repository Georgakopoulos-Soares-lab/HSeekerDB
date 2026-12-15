"""
backend/routers/regions.py
===========================
Endpoints for querying HDNA genomic sites.
"""
from typing import Optional
from fastapi import APIRouter, Query, HTTPException

from backend.db import query_ctx
from backend.models.hdna import HDNASite, PaginatedSites, ChromosomeSummary

router = APIRouter(tags=["regions"])

# Canonical 16-column site projection (matches export_utils + all routers).
_SITE_SELECT = """
    SELECT
        h.id, h.assembly_acc, h.seq_id, h.start, h."end",
        h.left_arm, h.right_arm, h.arm_length,
        h.spacer_sequence, h.spacer_length,
        h.full_sequence, h.total_length,
        h.ga_pct, h.ct_pct, h.mirror_identity, h.is_perfect
    FROM hdna_sites h
"""


def _row_to_site(row: tuple) -> HDNASite:
    return HDNASite(
        id=row[0], assembly_acc=row[1], seq_id=row[2], start=row[3], end=row[4],
        left_arm=row[5], right_arm=row[6], arm_length=row[7],
        spacer_sequence=row[8], spacer_length=row[9],
        full_sequence=row[10], total_length=row[11],
        ga_pct=row[12], ct_pct=row[13], mirror_identity=row[14], is_perfect=row[15],
    )


@router.get("/", response_model=PaginatedSites)
def list_sites(
    assembly: str = Query(..., description="Assembly accession, e.g. GCF_000007185.1"),
    seq_id: Optional[str] = Query(None, description="Sequence/chromosome accession"),
    start: Optional[int] = Query(None, ge=0),
    end: Optional[int] = Query(None, ge=0),
    is_perfect: Optional[bool] = Query(None),
    min_arm: Optional[int] = Query(None, ge=1),
    max_arm: Optional[int] = Query(None, le=65535),
    min_ga: Optional[float] = Query(None, ge=0.0, le=100.0),
    max_ga: Optional[float] = Query(None, ge=0.0, le=100.0),
    min_ct: Optional[float] = Query(None, ge=0.0, le=100.0),
    max_ct: Optional[float] = Query(None, ge=0.0, le=100.0),
    min_identity: Optional[float] = Query(None, ge=0.0, le=100.0),
    max_identity: Optional[float] = Query(None, ge=0.0, le=100.0),
    min_spacer: Optional[int] = Query(None, ge=0),
    max_spacer: Optional[int] = Query(None, ge=0),
    cursor: Optional[int] = Query(0, ge=0, description="Cursor id for pagination"),
    limit: int = Query(1000, ge=1, le=5000),
):
    """Return a paginated list of mirror-repeat (H-DNA) sites for an assembly."""
    where = ["h.assembly_acc = ?"]
    params: list = [assembly]

    if seq_id:
        where.append("h.seq_id = ?")
        params.append(seq_id)
    if start is not None:
        where.append("h.start >= ?")
        params.append(start)
    if end is not None:
        where.append('h."end" <= ?')
        params.append(end)
    if is_perfect is not None:
        where.append("h.is_perfect = ?")
        params.append(is_perfect)
    if min_arm is not None:
        where.append("h.arm_length >= ?")
        params.append(min_arm)
    if max_arm is not None:
        where.append("h.arm_length <= ?")
        params.append(max_arm)
    if min_ga is not None:
        where.append("h.ga_pct >= ?")
        params.append(min_ga)
    if max_ga is not None:
        where.append("h.ga_pct <= ?")
        params.append(max_ga)
    if min_ct is not None:
        where.append("h.ct_pct >= ?")
        params.append(min_ct)
    if max_ct is not None:
        where.append("h.ct_pct <= ?")
        params.append(max_ct)
    if min_identity is not None:
        where.append("h.mirror_identity >= ?")
        params.append(min_identity)
    if max_identity is not None:
        where.append("h.mirror_identity <= ?")
        params.append(max_identity)
    if min_spacer is not None:
        where.append("h.spacer_length >= ?")
        params.append(min_spacer)
    if max_spacer is not None:
        where.append("h.spacer_length <= ?")
        params.append(max_spacer)
    if cursor:
        where.append("h.id > ?")
        params.append(cursor)

    sql = f"{_SITE_SELECT} WHERE {' AND '.join(where)} ORDER BY h.id LIMIT ?"
    params.append(limit + 1)  # fetch one extra to detect next page

    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    has_more = len(rows) > limit
    items = [_row_to_site(r) for r in rows[:limit]]
    next_cursor = items[-1].id if has_more and items else None

    return PaginatedSites(items=items, next_cursor=next_cursor, returned=len(items))


@router.get("/density/windows")
def get_density():
    """Pre-computed density windows are not available for this dataset.

    The new extraction has no `hdna_density_windows` table, so this returns an
    empty list (the frontend hides the heatmap when empty).
    """
    return []


@router.get("/by-chromosome/summary", response_model=list[ChromosomeSummary])
def by_chromosome(
    assembly: str = Query(...),
    is_perfect: Optional[bool] = Query(None),
):
    """Return per-sequence (chromosome) site counts for an assembly."""
    where = ["assembly_acc = ?"]
    params: list = [assembly]
    if is_perfect is not None:
        where.append("is_perfect = ?")
        params.append(is_perfect)

    sql = f"""
        SELECT
            seq_id,
            COUNT(*) AS total_sites,
            SUM(is_perfect::INT)::INTEGER AS perfect_sites
        FROM hdna_sites
        WHERE {' AND '.join(where)}
        GROUP BY seq_id
        ORDER BY total_sites DESC
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        ChromosomeSummary(
            seq_id=r[0], chromosome_name=None,
            total_sites=r[1], perfect_sites=r[2],
        )
        for r in rows
    ]


@router.get("/{site_id}", response_model=HDNASite)
def get_site(site_id: int):
    """Return a single site by ID."""
    sql = f"{_SITE_SELECT} WHERE h.id = ?"
    with query_ctx() as conn:
        row = conn.execute(sql, [site_id]).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Site not found")
    return _row_to_site(row)
