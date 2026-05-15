"""
backend/routers/sequences.py
=============================
Endpoints for sequence-level analysis: motif frequency, spacer content.
"""
import math
from collections import Counter
from typing import Optional
from fastapi import APIRouter, Query

from backend.db import query_ctx
from backend.models.hdna import MotifFrequency, HDNASite, PaginatedSites, PWMPosition

router = APIRouter(tags=["sequences"])


@router.get("/motif-frequency", response_model=list[MotifFrequency])
def motif_frequency(
    assembly: Optional[str] = Query(None),
    top_n: int = Query(50, ge=1, le=200),
):
    """Return the top-N most frequent arm sequences."""
    where = "WHERE 1=1"
    params: list = []
    if assembly:
        where += " AND assembly_acc = ?"
        params.append(assembly)

    sql = f"""
        SELECT
            arm_sequence,
            COUNT(*) AS total,
            SUM(is_hdna)::INTEGER AS hdna_count,
            ROUND(SUM(is_hdna) * 1.0 / COUNT(*), 4) AS hdna_fraction,
            ROUND(AVG(ga_proportion)::DOUBLE, 4) AS avg_ga,
            ROUND(AVG(gt_proportion)::DOUBLE, 4) AS avg_gt,
            ROUND(AVG(at_proportion)::DOUBLE, 4) AS avg_at
        FROM hdna_sites
        {where}
        GROUP BY arm_sequence
        HAVING COUNT(*) >= 5
        ORDER BY hdna_fraction DESC, total DESC
        LIMIT ?
    """
    params.append(top_n)

    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        MotifFrequency(
            arm_sequence=r[0], count=r[1], hdna_count=r[2],
            hdna_fraction=float(r[3]), avg_ga_prop=float(r[4]),
            avg_gt_prop=float(r[5]), avg_at_prop=float(r[6]),
        )
        for r in rows
    ]


@router.get("/search-motif", response_model=PaginatedSites)
def search_motif(
    pattern: str = Query(..., min_length=1, max_length=200, description="Substring to match in arm_sequence"),
    assembly: Optional[str] = Query(None),
    cursor: int = Query(0, ge=0),
    limit: int = Query(500, ge=1, le=5000),
):
    """Find sites whose arm_sequence contains the given substring."""
    # Escape SQL LIKE wildcards in the user pattern to prevent injection
    safe_pattern = pattern.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like_pattern = f"%{safe_pattern}%"

    where = ["arm_sequence ILIKE ?"]
    params: list = [like_pattern]

    if assembly:
        where.append("assembly_acc = ?")
        params.append(assembly)
    if cursor:
        where.append("id > ?")
        params.append(cursor)

    sql = f"""
        SELECT
            h.id, h.seq_id, h.start, h."end",
            h.arm_sequence, h.arm_length,
            h.spacer_sequence, h.spacer_length,
            h.full_sequence, h.sequence_length,
            h.assembly_acc, h.is_run,
            h.ga_proportion, h.gt_proportion, h.at_proportion,
            h.is_hdna,
            c.ucsc_name
        FROM hdna_sites h
        LEFT JOIN chromosomes c ON h.seq_id = c.seq_id AND h.assembly_acc = c.assembly_acc
        WHERE {' AND '.join(where)}
        ORDER BY h.id
        LIMIT ?
    """
    params.append(limit + 1)

    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    has_more = len(rows) > limit
    items = [
        HDNASite(
            id=r[0], seq_id=r[1], start=r[2], end=r[3],
            arm_sequence=r[4], arm_length=r[5],
            spacer_sequence=r[6], spacer_length=r[7],
            full_sequence=r[8], sequence_length=r[9],
            assembly_acc=r[10], is_run=r[11],
            ga_proportion=r[12], gt_proportion=r[13], at_proportion=r[14],
            is_hdna=r[15], chromosome_name=r[16],
        )
        for r in rows[:limit]
    ]
    next_cursor = items[-1].id if has_more and items else None
    return PaginatedSites(items=items, next_cursor=next_cursor, returned=len(items))


@router.get("/motif-logo", response_model=list[PWMPosition])
def motif_logo(
    arm_length: int = Query(..., ge=3, le=30, description="Exact arm length to build logo from"),
    hdna_only: bool = Query(True, description="If true, use only H-DNA classified sites"),
    max_seqs: int = Query(10_000, ge=100, le=100_000, description="Max sequences to sample for the PWM"),
    assembly: Optional[str] = Query(None),
):
    """Return a position weight matrix (PWM) for arm sequences of a given length.

    Each position returns nucleotide frequencies (A, C, G, T) and information
    content in bits (0–2). Use this to render a sequence logo.
    """
    where_parts = ["arm_length = ?"]
    params: list = [arm_length]

    if hdna_only:
        where_parts.append("is_hdna = 1")
    if assembly:
        where_parts.append("assembly_acc = ?")
        params.append(assembly)

    where = "WHERE " + " AND ".join(where_parts)

    sql = f"""
        SELECT arm_sequence
        FROM hdna_sites
        {where}
        USING SAMPLE {max_seqs} ROWS
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    if not rows:
        return []

    seqs = [r[0].upper() for r in rows if r[0] and len(r[0]) == arm_length]
    if not seqs:
        return []

    n = len(seqs)
    result: list[PWMPosition] = []
    bases = ["A", "C", "G", "T"]

    for i in range(arm_length):
        counts = Counter(s[i] for s in seqs if i < len(s))
        total = sum(counts.get(b, 0) for b in bases) or 1
        freqs = {b: counts.get(b, 0) / total for b in bases}

        # Shannon IC: 2 - H  (H = -sum(f * log2(f)), max entropy for 4 symbols = 2 bits)
        entropy = -sum(f * math.log2(f) for f in freqs.values() if f > 0)
        ic = max(0.0, 2.0 - entropy)

        result.append(PWMPosition(
            pos=i,
            a=round(freqs["A"], 4),
            c=round(freqs["C"], 4),
            g=round(freqs["G"], 4),
            t=round(freqs["T"], 4),
            bits=round(ic, 4),
        ))

    return result
