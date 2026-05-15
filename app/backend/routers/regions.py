"""
backend/routers/regions.py
===========================
Endpoints for querying HDNA genomic sites.
"""
from typing import Optional
from fastapi import APIRouter, Query, HTTPException

from backend.db import query_ctx
from backend.models.hdna import (
    HDNASite, PaginatedSites, DensityWindow, ChromosomeSummary
)

router = APIRouter(tags=["regions"])

_SITE_SELECT = """
    SELECT
        h.id, h.seq_id, h.start, h."end",
        h.arm_sequence, h.arm_length,
        h.spacer_sequence, h.spacer_length,
        h.full_sequence, h.sequence_length,
        h.assembly_acc, h.is_run,
        h.ga_proportion, h.gt_proportion, h.at_proportion,
        h.is_hdna,
        c.ucsc_name AS chromosome_name
    FROM hdna_sites h
    LEFT JOIN chromosomes c ON h.seq_id = c.seq_id AND h.assembly_acc = c.assembly_acc
"""


def _row_to_site(row: tuple) -> HDNASite:
    return HDNASite(
        id=row[0], seq_id=row[1], start=row[2], end=row[3],
        arm_sequence=row[4], arm_length=row[5],
        spacer_sequence=row[6], spacer_length=row[7],
        full_sequence=row[8], sequence_length=row[9],
        assembly_acc=row[10], is_run=row[11],
        ga_proportion=row[12], gt_proportion=row[13], at_proportion=row[14],
        is_hdna=row[15], chromosome_name=row[16],
    )


@router.get("/", response_model=PaginatedSites)
def list_sites(
    assembly: str = Query(..., description="Assembly accession, e.g. GCA_000003025.7"),
    seq_id: Optional[str] = Query(None, description="Sequence/chromosome accession"),
    start: Optional[int] = Query(None, ge=0),
    end: Optional[int] = Query(None, ge=0),
    is_hdna: Optional[int] = Query(None, ge=0, le=1),
    min_arm: Optional[int] = Query(None, ge=10),
    max_arm: Optional[int] = Query(None, le=505),
    min_ga: Optional[float] = Query(None, ge=0.0, le=1.0),
    max_ga: Optional[float] = Query(None, ge=0.0, le=1.0),
    cursor: Optional[int] = Query(0, ge=0, description="Cursor id for pagination"),
    limit: int = Query(1000, ge=1, le=5000),
):
    """Return a paginated list of H-DNA sites for a given assembly, with optional filters."""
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
    if is_hdna is not None:
        where.append("h.is_hdna = ?")
        params.append(is_hdna)
    if min_arm is not None:
        where.append("h.arm_length >= ?")
        params.append(min_arm)
    if max_arm is not None:
        where.append("h.arm_length <= ?")
        params.append(max_arm)
    if min_ga is not None:
        where.append("h.ga_proportion >= ?")
        params.append(min_ga)
    if max_ga is not None:
        where.append("h.ga_proportion <= ?")
        params.append(max_ga)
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


@router.get("/{site_id}", response_model=HDNASite)
def get_site(site_id: int):
    """Return a single H-DNA site by ID."""
    sql = f"{_SITE_SELECT} WHERE h.id = ?"
    with query_ctx() as conn:
        row = conn.execute(sql, [site_id]).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Site not found")
    return _row_to_site(row)


@router.get("/density/windows", response_model=list[DensityWindow])
def get_density(
    assembly: str = Query(...),
    seq_id: Optional[str] = Query(None),
    window_size: int = Query(100_000, description="Window size: 1000, 100000, or 1000000"),
    start: Optional[int] = Query(None, ge=0),
    end: Optional[int] = Query(None, ge=0),
):
    """Return pre-computed HDNA density windows."""
    if window_size not in (1_000, 100_000, 1_000_000):
        raise HTTPException(status_code=400, detail="window_size must be 1000, 100000, or 1000000")

    where = ["assembly_acc = ?", "window_size = ?"]
    params: list = [assembly, window_size]

    if seq_id:
        where.append("seq_id = ?")
        params.append(seq_id)
    if start is not None:
        where.append("window_end >= ?")
        params.append(start)
    if end is not None:
        where.append("window_start <= ?")
        params.append(end)

    sql = f"""
        SELECT seq_id, window_start, window_end, window_size,
               total_sites, hdna_sites, hdna_density,
               avg_ga_prop, avg_gt_prop, avg_at_prop
        FROM hdna_density_windows
        WHERE {' AND '.join(where)}
        ORDER BY seq_id, window_start
        LIMIT 50000
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        DensityWindow(
            seq_id=r[0], window_start=r[1], window_end=r[2], window_size=r[3],
            total_sites=r[4], hdna_sites=r[5], hdna_density=r[6],
            avg_ga_prop=r[7], avg_gt_prop=r[8], avg_at_prop=r[9],
        )
        for r in rows
    ]


@router.get("/by-chromosome/summary", response_model=list[ChromosomeSummary])
def by_chromosome(
    assembly: str = Query(...),
    is_hdna: Optional[int] = Query(None, ge=0, le=1),
):
    """Return per-chromosome site counts for an assembly."""
    where = ["h.assembly_acc = ?"]
    params: list = [assembly]
    if is_hdna is not None:
        where.append("h.is_hdna = ?")
        params.append(is_hdna)

    sql = f"""
        SELECT
            h.seq_id,
            c.ucsc_name AS chromosome_name,
            COUNT(*) AS total_sites,
            SUM(h.is_hdna)::INTEGER AS hdna_sites,
            COUNT(*) - SUM(h.is_hdna)::INTEGER AS non_hdna_sites,
            ROUND(SUM(h.is_hdna) * 100.0 / COUNT(*), 4) AS hdna_pct
        FROM hdna_sites h
        LEFT JOIN chromosomes c ON h.seq_id = c.seq_id AND h.assembly_acc = c.assembly_acc
        WHERE {' AND '.join(where)}
        GROUP BY h.seq_id, c.ucsc_name
        ORDER BY hdna_sites DESC
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        ChromosomeSummary(
            seq_id=r[0], chromosome_name=r[1],
            total_sites=r[2], hdna_sites=r[3],
            non_hdna_sites=r[4], hdna_pct=r[5],
        )
        for r in rows
    ]
