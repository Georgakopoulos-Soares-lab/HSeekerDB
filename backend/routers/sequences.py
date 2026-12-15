"""
backend/routers/sequences.py
=============================
Endpoints for sequence-level analysis: motif frequency, PWM logo, motif search.

Arms are analysed across BOTH arms (left_arm ∪ right_arm) per the dataset
migration decision.
"""
import math
from collections import Counter
from typing import Literal, Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend.db import query_ctx, get_conn
from backend.config import settings
from backend.models.hdna import MotifFrequency, HDNASite, PaginatedSites, PWMPosition
from backend.routers.regions import _SITE_SELECT, _row_to_site
from backend.export_utils import (
    EXPORT_FORMATS, MEDIA_TYPES, export_headers, stream_export,
)

router = APIRouter(tags=["sequences"])

# GC% of the left arm (representative; full composition is in ga_pct/ct_pct).
_GC_EXPR = (
    "(length(left_arm) - length(replace(replace(upper(left_arm), 'G', ''), 'C', '')))"
    " * 100.0 / arm_length"
)


# Arms/spacers/sequences are stored lowercase → lowercase the pattern and use
# binary, case-sensitive operators (contains/prefix/suffix), ~2x faster than ILIKE.
_MODE_OPS = {
    'contains':    lambda c: f"contains({c}, ?)",
    'starts_with': lambda c: f"prefix({c}, ?)",
    'ends_with':   lambda c: f"suffix({c}, ?)",
    'regex':       lambda c: f"regexp_matches({c}, ?)",
}

# Logical field -> (sequence column, length column). Length prefilter prunes
# targets shorter than the pattern (skipped for regex — length unknown).
_FIELD_COLS = {
    'left_arm':  ('left_arm',        'arm_length'),
    'right_arm': ('right_arm',       'arm_length'),
    'spacer':    ('spacer_sequence', 'spacer_length'),
    'sequence':  ('full_sequence',   'total_length'),
}

_MATCH_MODES = ('contains', 'starts_with', 'ends_with', 'regex')


def _field_clause(field: str, pattern: str, mode: str, negate: bool = False) -> tuple[str, list]:
    """Single-field text match clause (lowercased) + length prefilter.

    negate=True → NOT match. The length prefilter is dropped when negated (a
    target shorter than the pattern trivially satisfies NOT-contains).
    """
    col, len_col = _FIELD_COLS[field]
    pat = pattern.lower()
    op = _MODE_OPS[mode](col)
    if negate:
        return f"(NOT {op})", [pat]
    parts = [op]
    params: list = [pat]
    if mode != 'regex':
        parts.append(f"{len_col} >= ?")
        params.append(len(pat))
    return "(" + " AND ".join(parts) + ")", params


def _build_fielded_where(
    *,
    field_specs: list[tuple],                         # (field, pattern, mode[, negate]), AND-chained
    legacy_pattern: Optional[str] = None,             # back-compat: match either arm
    legacy_mode: str = 'contains',
    assembly: Optional[str] = None,
    min_arm: Optional[int] = None, max_arm: Optional[int] = None,
    min_spacer: Optional[int] = None, max_spacer: Optional[int] = None,
    min_total: Optional[int] = None, max_total: Optional[int] = None,
    min_gc: Optional[float] = None, max_gc: Optional[float] = None,
) -> tuple[list[str], list]:
    """Build WHERE + params for the per-field sequence search (motif search/export)."""
    where: list[str] = []
    params: list = []

    for spec in field_specs:
        field, pat, mode = spec[0], spec[1], spec[2]
        negate = spec[3] if len(spec) > 3 else False
        if not pat:
            continue
        clause, p = _field_clause(field, pat, mode, negate)
        where.append(clause)
        params.extend(p)

    if legacy_pattern:
        pat = legacy_pattern.lower()
        op = _MODE_OPS[legacy_mode]
        if legacy_mode != 'regex':
            where.append(f"(({op('left_arm')} OR {op('right_arm')}) AND arm_length >= ?)")
            params.extend([pat, pat, len(pat)])
        else:
            where.append(f"({op('left_arm')} OR {op('right_arm')})")
            params.extend([pat, pat])

    if assembly:
        where.append("assembly_acc = ?")
        params.append(assembly)

    for col, lo, hi in (
        ("arm_length", min_arm, max_arm),
        ("spacer_length", min_spacer, max_spacer),
        ("total_length", min_total, max_total),
    ):
        if lo is not None:
            where.append(f"{col} >= ?")
            params.append(lo)
        if hi is not None:
            where.append(f"{col} <= ?")
            params.append(hi)

    if min_gc is not None:
        where.append(f"{_GC_EXPR} >= ?")
        params.append(min_gc)
    if max_gc is not None:
        where.append(f"{_GC_EXPR} <= ?")
        params.append(max_gc)

    return where, params


# A dataset-wide motif ranking GROUPs BY every arm string (2 x rows, tens of millions
# of distinct values on the full dataset) — far beyond a small container's memory and
# a trivial way for any visitor to tie up the server. Above this size, require `assembly`.
_MAX_UNSCOPED_ROWS = 50_000_000


def _approx_total_rows(conn) -> Optional[int]:
    """Total site count: the 1-row global_stats_cache, else DuckDB's table-size
    estimate from the catalog (both O(1)). Falling back instead of returning None
    keeps the guard closed on a DB whose caches are missing or not built yet."""
    for sql in (
        "SELECT total_sites FROM global_stats_cache LIMIT 1",
        "SELECT estimated_size FROM duckdb_tables() "
        "WHERE table_name = 'hdna_sites' AND schema_name = 'main' "
        "AND database_name = current_database()",
    ):
        try:
            row = conn.execute(sql).fetchone()
        except Exception:
            continue
        if row and row[0] is not None:
            return int(row[0])
    return None


@router.get("/motif-frequency", response_model=list[MotifFrequency])
def motif_frequency(
    assembly: Optional[str] = Query(None, description="Assembly accession. Required on large datasets."),
    top_n: int = Query(50, ge=1, le=200),
):
    """Return the top-N most frequent arm sequences (across both arms).

    On a large dataset (> 50M sites) an `assembly` is required: ranking every arm in
    the database is not computable within this server's memory.
    """
    if not assembly:
        with query_ctx() as conn:
            total = _approx_total_rows(conn)
        if total is not None and total > _MAX_UNSCOPED_ROWS:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"A dataset-wide motif ranking over {total:,} sites is not supported; "
                    "pass `assembly=<accession>` to rank motifs within one assembly."
                ),
            )
    asm = ""
    params: list = []
    if assembly:
        asm = "WHERE assembly_acc = ?"
        params.append(assembly)
        params.append(assembly)  # used once per UNION branch

    sql = f"""
        WITH arms AS (
            SELECT left_arm  AS arm, ga_pct, ct_pct, is_perfect FROM hdna_sites {asm}
            UNION ALL
            SELECT right_arm AS arm, ga_pct, ct_pct, is_perfect FROM hdna_sites {asm}
        )
        SELECT
            arm,
            COUNT(*) AS total,
            SUM(is_perfect::INT)::INTEGER AS perfect_count,
            ROUND(AVG(ga_pct)::DOUBLE, 4) AS avg_ga,
            ROUND(AVG(ct_pct)::DOUBLE, 4) AS avg_ct
        FROM arms
        GROUP BY arm
        HAVING COUNT(*) >= 5
        ORDER BY total DESC
        LIMIT ?
    """
    params.append(top_n)

    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        MotifFrequency(
            arm_sequence=r[0], count=r[1], perfect_count=r[2],
            avg_ga_pct=float(r[3]), avg_ct_pct=float(r[4]),
        )
        for r in rows
    ]


_Mode = Literal['contains', 'starts_with', 'ends_with', 'regex']


@router.get("/search-motif", response_model=PaginatedSites)
def search_motif(
    # Per-field text match (AND-chained across fields).
    left_arm: Optional[str] = Query(None, max_length=400, description="Match in left arm"),
    left_arm_mode: _Mode = Query('contains'),
    left_arm_not: bool = Query(False, description="Negate left-arm match"),
    right_arm: Optional[str] = Query(None, max_length=400, description="Match in right arm"),
    right_arm_mode: _Mode = Query('contains'),
    right_arm_not: bool = Query(False),
    spacer: Optional[str] = Query(None, max_length=400, description="Match in spacer"),
    spacer_mode: _Mode = Query('contains'),
    spacer_not: bool = Query(False),
    sequence: Optional[str] = Query(None, max_length=800, description="Match in full sequence"),
    sequence_mode: _Mode = Query('contains'),
    sequence_not: bool = Query(False),
    # Legacy single pattern → matches either arm (back-compat).
    pattern: Optional[str] = Query(None, max_length=400, description="Legacy: match either arm"),
    mode: _Mode = Query('contains'),
    assembly: Optional[str] = Query(None),
    min_arm: Optional[int] = Query(None, ge=1, le=20000, description="Min arm length (bp)"),
    max_arm: Optional[int] = Query(None, ge=1, le=20000, description="Max arm length (bp)"),
    min_spacer: Optional[int] = Query(None, ge=0, le=100, description="Min spacer length (bp)"),
    max_spacer: Optional[int] = Query(None, ge=0, le=100, description="Max spacer length (bp)"),
    min_total: Optional[int] = Query(None, ge=1, le=40000, description="Min total length (bp)"),
    max_total: Optional[int] = Query(None, ge=1, le=40000, description="Max total length (bp)"),
    min_gc: Optional[float] = Query(None, ge=0, le=100, description="Min GC content (%)"),
    max_gc: Optional[float] = Query(None, ge=0, le=100, description="Max GC content (%)"),
    cursor: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=5000),
):
    """Find sites by per-field sequence match + length/composition filters."""
    specs = [
        ('left_arm', left_arm, left_arm_mode, left_arm_not),
        ('right_arm', right_arm, right_arm_mode, right_arm_not),
        ('spacer', spacer, spacer_mode, spacer_not),
        ('sequence', sequence, sequence_mode, sequence_not),
    ]
    where, params = _build_fielded_where(
        field_specs=specs, legacy_pattern=pattern, legacy_mode=mode, assembly=assembly,
        min_arm=min_arm, max_arm=max_arm, min_spacer=min_spacer, max_spacer=max_spacer,
        min_total=min_total, max_total=max_total, min_gc=min_gc, max_gc=max_gc,
    )
    if not where:
        raise HTTPException(status_code=400, detail="At least one filter is required.")
    if cursor:
        where.append("id > ?")
        params.append(cursor)

    # No ORDER BY: a global top-N sort over ~620M rows forces a full materialize
    # (~84s even with LIMIT). Without it, DuckDB streams the scan and stops once
    # `limit+1` matches arrive (~0.2s for common motifs). `id` is monotonic with
    # storage order, so the scan yields ascending ids; we sort the small page
    # in-app to guarantee a stable ascending cursor for keyset pagination.
    sql = f"{_SITE_SELECT} WHERE {' AND '.join(where)} LIMIT ?"
    params.append(limit + 1)

    try:
        with query_ctx() as conn:
            rows = conn.execute(sql, params).fetchall()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid search pattern: {exc}")

    items = sorted((_row_to_site(r) for r in rows), key=lambda s: s.id)
    has_more = len(items) > limit
    items = items[:limit]
    next_cursor = items[-1].id if has_more and items else None
    return PaginatedSites(items=items, next_cursor=next_cursor, returned=len(items))


@router.get("/search-motif/export")
def export_motif(
    left_arm: Optional[str] = Query(None, max_length=400),
    left_arm_mode: _Mode = Query('contains'),
    left_arm_not: bool = Query(False),
    right_arm: Optional[str] = Query(None, max_length=400),
    right_arm_mode: _Mode = Query('contains'),
    right_arm_not: bool = Query(False),
    spacer: Optional[str] = Query(None, max_length=400),
    spacer_mode: _Mode = Query('contains'),
    spacer_not: bool = Query(False),
    sequence: Optional[str] = Query(None, max_length=800),
    sequence_mode: _Mode = Query('contains'),
    sequence_not: bool = Query(False),
    pattern: Optional[str] = Query(None, max_length=400),
    mode: _Mode = Query('contains'),
    assembly: Optional[str] = Query(None),
    min_arm: Optional[int] = Query(None, ge=1, le=20000),
    max_arm: Optional[int] = Query(None, ge=1, le=20000),
    min_spacer: Optional[int] = Query(None, ge=0, le=100),
    max_spacer: Optional[int] = Query(None, ge=0, le=100),
    min_total: Optional[int] = Query(None, ge=1, le=40000),
    max_total: Optional[int] = Query(None, ge=1, le=40000),
    min_gc: Optional[float] = Query(None, ge=0, le=100),
    max_gc: Optional[float] = Query(None, ge=0, le=100),
    fmt: str = Query("tsv", description="Output format: tsv, bed, bed6, fasta, gff3"),
    gz: bool = Query(False, description="Enable gzip compression"),
):
    """Stream the full per-field search result set (ignores pagination) as a file."""
    if fmt not in EXPORT_FORMATS:
        raise HTTPException(status_code=400, detail=f"fmt must be one of: {', '.join(EXPORT_FORMATS)}")

    specs = [
        ('left_arm', left_arm, left_arm_mode, left_arm_not),
        ('right_arm', right_arm, right_arm_mode, right_arm_not),
        ('spacer', spacer, spacer_mode, spacer_not),
        ('sequence', sequence, sequence_mode, sequence_not),
    ]
    where, params = _build_fielded_where(
        field_specs=specs, legacy_pattern=pattern, legacy_mode=mode, assembly=assembly,
        min_arm=min_arm, max_arm=max_arm, min_spacer=min_spacer, max_spacer=max_spacer,
        min_total=min_total, max_total=max_total, min_gc=min_gc, max_gc=max_gc,
    )
    if not where:
        raise HTTPException(status_code=400, detail="At least one filter is required.")
    # No ORDER BY — full dump, skip the sort for speed.
    sql = f"{_SITE_SELECT} WHERE {' AND '.join(where)}"

    # Validate the pattern up front so a bad regex returns 400 instead of a broken stream.
    try:
        with query_ctx() as conn:
            conn.execute(f"{sql} LIMIT 0", params)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid search pattern: {exc}")

    return StreamingResponse(
        stream_export(get_conn, sql, params, fmt, gz, settings.export_chunk_size),
        media_type=MEDIA_TYPES[fmt],
        headers=export_headers(fmt, gz, prefix="hdna_motif_export"),
    )


@router.get("/motif-logo", response_model=list[PWMPosition])
def motif_logo(
    arm_length: int = Query(..., ge=3, le=30, description="Exact arm length to build logo from"),
    perfect_only: bool = Query(False, description="If true, use only perfect mirror repeats"),
    max_seqs: int = Query(10_000, ge=100, le=100_000, description="Max sequences to sample for the PWM"),
    assembly: Optional[str] = Query(None),
):
    """Return a position weight matrix (PWM) for arm sequences of a given length.

    Samples across both arms. Each position returns nucleotide frequencies
    (A, C, G, T) and information content in bits (0–2).
    """
    branch_where = ["arm_length = ?"]
    branch_params: list = [arm_length]
    if perfect_only:
        branch_where.append("is_perfect = TRUE")
    if assembly:
        branch_where.append("assembly_acc = ?")
        branch_params.append(assembly)
    bw = "WHERE " + " AND ".join(branch_where)

    # Same params for each UNION branch.
    params = branch_params + branch_params
    sql = f"""
        SELECT arm FROM (
            SELECT left_arm  AS arm FROM hdna_sites {bw}
            UNION ALL
            SELECT right_arm AS arm FROM hdna_sites {bw}
        )
        USING SAMPLE {max_seqs} ROWS
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    if not rows:
        return []

    seqs = [r[0].upper() for r in rows if r[0] and len(r[0]) == arm_length]
    if not seqs:
        return []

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
