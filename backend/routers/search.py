"""
backend/routers/search.py
==========================
Advanced search and streaming export endpoints.
"""
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend.db import query_ctx, get_conn
from backend.models.hdna import AdvancedSearchRequest, PaginatedSites, HDNASite
from backend.config import settings
from backend.routers.regions import _SITE_SELECT, _row_to_site
from backend.export_utils import (
    EXPORT_FORMATS, MEDIA_TYPES, export_headers, stream_export,
)

router = APIRouter(tags=["search"])


def _qmrank(rank: str) -> str:
    """Qualified, quoted assembly_metadata rank column."""
    return f'm."{rank}"' if rank in ("class", "order") else f"m.{rank}"


def _build_where(req: AdvancedSearchRequest) -> tuple[str, list, bool]:
    """Build a parameterized WHERE clause.

    Returns (where_sql, params, needs_meta_join). The third value is True when a
    taxonomy filter requires LEFT JOIN assembly_metadata.
    """
    where = ["1=1"]
    params: list = []
    needs_meta_join = False

    # Multi-value accession / chromosome → OR-chained via IN (...). Falls back to
    # the single-value field when the list form is absent.
    accs = [a for a in (req.assembly_accs or []) if a] or ([req.assembly_acc] if req.assembly_acc else [])
    if accs:
        where.append(f"h.assembly_acc IN ({', '.join('?' for _ in accs)})")
        params.extend(accs)
    seqs = [s for s in (req.seq_ids or []) if s] or ([req.seq_id] if req.seq_id else [])
    if seqs:
        where.append(f"h.seq_id IN ({', '.join('?' for _ in seqs)})")
        params.extend(seqs)
    # Exclusions — NOT IN (...).
    accs_not = [a for a in (req.assembly_accs_not or []) if a]
    if accs_not:
        where.append(f"h.assembly_acc NOT IN ({', '.join('?' for _ in accs_not)})")
        params.extend(accs_not)
    seqs_not = [s for s in (req.seq_ids_not or []) if s]
    if seqs_not:
        where.append(f"h.seq_id NOT IN ({', '.join('?' for _ in seqs_not)})")
        params.extend(seqs_not)
    if req.start is not None:
        where.append("h.start >= ?")
        params.append(req.start)
    if req.end is not None:
        where.append('h."end" <= ?')
        params.append(req.end)
    if req.is_perfect is not None:
        where.append("h.is_perfect = ?")
        params.append(req.is_perfect)
    if req.min_arm_length is not None:
        where.append("h.arm_length >= ?")
        params.append(req.min_arm_length)
    if req.max_arm_length is not None:
        where.append("h.arm_length <= ?")
        params.append(req.max_arm_length)
    if req.min_spacer_length is not None:
        where.append("h.spacer_length >= ?")
        params.append(req.min_spacer_length)
    if req.max_spacer_length is not None:
        where.append("h.spacer_length <= ?")
        params.append(req.max_spacer_length)
    if req.min_ga_pct is not None:
        where.append("h.ga_pct >= ?")
        params.append(req.min_ga_pct)
    if req.max_ga_pct is not None:
        where.append("h.ga_pct <= ?")
        params.append(req.max_ga_pct)
    if req.min_ct_pct is not None:
        where.append("h.ct_pct >= ?")
        params.append(req.min_ct_pct)
    if req.max_ct_pct is not None:
        where.append("h.ct_pct <= ?")
        params.append(req.max_ct_pct)
    if req.min_mirror_identity is not None:
        where.append("h.mirror_identity >= ?")
        params.append(req.min_mirror_identity)
    if req.max_mirror_identity is not None:
        where.append("h.mirror_identity <= ?")
        params.append(req.max_mirror_identity)
    if req.arm_contains:
        # Arms stored lowercase → case-sensitive contains() (~2x faster than ILIKE).
        pat = req.arm_contains.lower()
        match = "(contains(h.left_arm, ?) OR contains(h.right_arm, ?))"
        if req.arm_contains_not:
            # NOT: keep all sites whose arms do NOT contain the pattern. Can't use
            # the length prune here (short arms trivially satisfy NOT-contains).
            where.append(f"NOT {match}")
            params.extend([pat, pat])
        else:
            where.append(match)
            params.extend([pat, pat])
            where.append("h.arm_length >= ?")  # cheap prune (positive match only)
            params.append(len(pat))
    if req.min_total_length is not None:
        where.append("h.total_length >= ?")
        params.append(req.min_total_length)
    if req.max_total_length is not None:
        where.append("h.total_length <= ?")
        params.append(req.max_total_length)
    if req.spacer_contains:
        pat = req.spacer_contains.lower()
        clause = "contains(COALESCE(h.spacer_sequence, ''), ?)"
        where.append(f"NOT {clause}" if req.spacer_contains_not else clause)
        params.append(pat)
    if req.sequence_contains:
        pat = req.sequence_contains.lower()
        clause = "contains(h.full_sequence, ?)"
        where.append(f"NOT {clause}" if req.sequence_contains_not else clause)
        params.append(pat)
    # Taxonomy constraints (require assembly_metadata join).
    for tf in (req.taxonomy or []):
        needs_meta_join = True
        col = _qmrank(tf.rank)
        if tf.negate:
            # Exclude this taxon — also drops rows with no metadata at that rank.
            where.append(f"COALESCE({col}, '') <> ?")
        else:
            where.append(f"{col} = ?")
        params.append(tf.value)
    if req.cursor:
        where.append("h.id > ?")
        params.append(req.cursor)

    return " AND ".join(where), params, needs_meta_join


def _has_filter(req: AdvancedSearchRequest) -> bool:
    return any([
        req.assembly_acc, req.seq_id, req.assembly_accs, req.seq_ids,
        req.assembly_accs_not, req.seq_ids_not,
        req.is_perfect is not None,
        req.arm_contains, req.spacer_contains, req.sequence_contains,
        req.taxonomy,
        req.start is not None, req.end is not None,
        req.min_arm_length is not None, req.max_arm_length is not None,
        req.min_spacer_length is not None, req.max_spacer_length is not None,
        req.min_total_length is not None, req.max_total_length is not None,
        req.min_ga_pct is not None, req.max_ga_pct is not None,
        req.min_ct_pct is not None, req.max_ct_pct is not None,
        req.min_mirror_identity is not None, req.max_mirror_identity is not None,
    ])


@router.post("/advanced", response_model=PaginatedSites)
def advanced_search(req: AdvancedSearchRequest):
    """Multi-field search across sites. Returns paginated results."""
    if not _has_filter(req):
        raise HTTPException(
            status_code=400,
            detail="At least one filter is required (assembly, sequence, arm length, etc.).",
        )
    where_clause, params, needs_join = _build_where(req)
    join = "LEFT JOIN assembly_metadata m ON m.accession = h.assembly_acc" if needs_join else ""
    limit = req.limit or settings.default_page_size
    # No ORDER BY: a global top-N sort over 1.08B rows forces a full materialize
    # (~84s even with LIMIT). Streaming the scan and stopping at limit+1 matches
    # is ~400x faster. `id` is monotonic with storage order, so the scan yields
    # ascending ids; sort the small page in-app for a stable keyset cursor.
    sql = f"{_SITE_SELECT} {join} WHERE {where_clause} LIMIT ?"
    params.append(limit + 1)

    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    items = sorted((_row_to_site(r) for r in rows), key=lambda s: s.id)
    has_more = len(items) > limit
    items = items[:limit]
    next_cursor = items[-1].id if has_more and items else None
    return PaginatedSites(items=items, next_cursor=next_cursor, returned=len(items))


@router.post("/export")
def export_data(
    req: AdvancedSearchRequest,
    fmt: str = Query("tsv", description="Output format: tsv, bed, bed6, fasta, gff3"),
    gz: bool = Query(False, description="Enable gzip compression for the output stream"),
):
    """Stream a filtered export in TSV, BED, BED6, FASTA, or GFF3 format.

    Exports the full filtered result set (ignores pagination). Set gz=true to enable
    streaming gzip compression (saves 10–20x bandwidth on large exports).
    """
    if fmt not in EXPORT_FORMATS:
        raise HTTPException(status_code=400, detail=f"fmt must be one of: {', '.join(EXPORT_FORMATS)}")
    if not _has_filter(req):
        raise HTTPException(status_code=400, detail="At least one filter is required for export.")

    req.cursor = None  # reset cursor for full export
    where_clause, params, needs_join = _build_where(req)
    join = "LEFT JOIN assembly_metadata m ON m.accession = h.assembly_acc" if needs_join else ""
    # No ORDER BY — a full dump doesn't need sorting; skipping the sort is a big
    # speedup on large exports.
    sql = f"{_SITE_SELECT} {join} WHERE {where_clause}"

    return StreamingResponse(
        stream_export(get_conn, sql, params, fmt, gz, settings.export_chunk_size),
        media_type=MEDIA_TYPES[fmt],
        headers=export_headers(fmt, gz),
    )
