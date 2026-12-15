"""
backend/routers/search.py
==========================
Advanced search and streaming export endpoints.
"""
from __future__ import annotations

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


def _match_any(col: str, values: list[str], negate: bool = False) -> tuple[str, list[str]]:
    """Parameterized "col is one of values" predicate (or its negation).

    A single value is emitted as `col = ?` / `col <> ?`, never `col IN (?)`.
    DuckDB 0.10.x does not push `IN (single_param)` down for zone-map pruning,
    so `assembly_acc IN (?)` turns a one-assembly search into a scan of the whole
    ~620M-row table (20-50 s and 4-14 GB RAM — enough to OOM-kill a small
    container), while `assembly_acc = ?` prunes to the matching row groups
    (~0.0 s, ~0.1 GB). Several values become OR-chained equalities; note that
    neither OR nor IN is zone-map-pruned for multiple accessions, which is why
    _plan splits a multi-assembly request into one `= ?` branch per assembly.
    """
    if len(values) == 1:
        return (f"{col} <> ?" if negate else f"{col} = ?"), list(values)
    if negate:
        return f"{col} NOT IN ({', '.join('?' for _ in values)})", list(values)
    return "(" + " OR ".join(f"{col} = ?" for _ in values) + ")", list(values)


def _included_accessions(req: AdvancedSearchRequest) -> list[str]:
    """Assemblies to keep, de-duplicated, in request order. The list form wins;
    falls back to the single-value field when the list form is absent."""
    accs = [a for a in (req.assembly_accs or []) if a] or ([req.assembly_acc] if req.assembly_acc else [])
    return list(dict.fromkeys(accs))


def _included_seq_ids(req: AdvancedSearchRequest) -> list[str]:
    """Sequences to keep (blank entries dropped); list form wins over the scalar."""
    return [s for s in (req.seq_ids or []) if s] or ([req.seq_id] if req.seq_id else [])


def _build_where(
    req: AdvancedSearchRequest,
    only_acc: str | None = None,
    *,
    accs: list[str] | None = None,
    taxonomy: bool = True,
) -> tuple[str, list, bool]:
    """Build a parameterized WHERE clause.

    Returns (where_sql, params, needs_meta_join). The third value is True when a
    taxonomy filter requires LEFT JOIN assembly_metadata.

    `only_acc` pins the assembly to one accession (used to build one pruned branch
    per assembly — see _plan); `accs` replaces the request's accession list.
    `taxonomy=False` leaves the taxonomy filters out (_plan has already applied
    them to the accession list, so no join is needed).
    """
    where = ["1=1"]
    params: list = []
    needs_meta_join = False

    # Accession / chromosome → equality (single) or OR-chained equalities (see _match_any).
    if only_acc:
        accs = [only_acc]
    elif accs is None:
        accs = _included_accessions(req)
    if accs:
        clause, vals = _match_any("h.assembly_acc", accs)
        where.append(clause)
        params.extend(vals)
    seqs = _included_seq_ids(req)
    if seqs:
        clause, vals = _match_any("h.seq_id", seqs)
        where.append(clause)
        params.extend(vals)
    # Exclusions — NOT IN (...).
    accs_not = [a for a in (req.assembly_accs_not or []) if a]
    if accs_not:
        clause, vals = _match_any("h.assembly_acc", accs_not, negate=True)
        where.append(clause)
        params.extend(vals)
    seqs_not = [s for s in (req.seq_ids_not or []) if s]
    if seqs_not:
        clause, vals = _match_any("h.seq_id", seqs_not, negate=True)
        where.append(clause)
        params.extend(vals)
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
    if taxonomy and req.taxonomy:
        needs_meta_join = True
        tclauses, tparams = _taxonomy_where(req)
        where.extend(tclauses)
        params.extend(tparams)
    if req.cursor:
        where.append("h.id > ?")
        params.append(req.cursor)

    return " AND ".join(where), params, needs_meta_join


# Max per-assembly branches before falling back to one OR-chained query.
_MAX_ASSEMBLY_BRANCHES = 64

_META_JOIN = "LEFT JOIN assembly_metadata m ON m.accession = h.assembly_acc"


def _taxonomy_where(req: AdvancedSearchRequest) -> tuple[list[str], list]:
    """Taxonomy predicates on assembly_metadata `m` (assumed LEFT JOINed)."""
    clauses: list[str] = []
    params: list = []
    for tf in (req.taxonomy or []):
        col = _qmrank(tf.rank)
        if tf.negate:
            # Exclude this taxon — keeps assemblies with no metadata at that rank.
            clauses.append(f"COALESCE({col}, '') <> ?")
        else:
            clauses.append(f"{col} = ?")
        params.append(tf.value)
    return clauses, params


def _taxonomy_accessions(conn, req: AdvancedSearchRequest, accs: list[str]) -> list[str] | None:
    """Apply the taxonomy filters to assemblies instead of to every site row.

    A taxonomy predicate depends only on the assembly, so it can be evaluated once per
    assembly against the small metadata table, letting the site scan skip the join.
    That matters on DuckDB 0.10.x: with a pruned `assembly_acc = ?` the planner builds
    the join's hash table on the *site* rows (3.4M rows for the largest assembly —
    seconds, and an out-of-memory error under a 2 GB container's cap), and the join
    does not preserve scan order, which keyset paging depends on.

    With `accs`: the subset that passes, in request order. Without: every assembly with
    sites that passes, if there are at most _MAX_ASSEMBLY_BRANCHES of them; else None
    (too many to branch on — the caller keeps the join). Same semantics as the join
    (LEFT JOIN, so negated filters keep assemblies that lack metadata).
    """
    clauses, tparams = _taxonomy_where(req)
    cond = " AND ".join(clauses)
    if accs:
        values = ", ".join("(?)" for _ in accs)
        rows = conn.execute(
            f"SELECT a.acc FROM (VALUES {values}) a(acc) "
            f"LEFT JOIN assembly_metadata m ON m.accession = a.acc WHERE {cond}",
            [*accs, *tparams],
        ).fetchall()
        keep = {r[0] for r in rows}
        return [a for a in accs if a in keep]
    try:
        rows = conn.execute(
            "SELECT DISTINCT s.assembly_acc FROM assembly_stats_cache s "
            f"LEFT JOIN assembly_metadata m ON m.accession = s.assembly_acc WHERE {cond} LIMIT ?",
            [*tparams, _MAX_ASSEMBLY_BRANCHES + 1],
        ).fetchall()
    except Exception:   # no stats cache: fall back to the join
        return None
    if len(rows) > _MAX_ASSEMBLY_BRANCHES:
        return None
    return sorted(r[0] for r in rows)


def _plan(req: AdvancedSearchRequest, conn=None) -> list[tuple[str, list, bool]]:
    """Split the request into one WHERE branch per selected assembly.

    DuckDB 0.10.x only zone-map-prunes a *single* `assembly_acc = ?`; `IN (...)` and
    `a = ? OR a = ?` both degrade to scanning the table until enough rows match (7-25 s
    for a 3-assembly search, 65 s for a 3-assembly export, vs 0.6-2 s / 2-6 s as a
    UNION ALL of one pruned equality per assembly — measured on the 622M-row DB).
    With 0/1 assemblies, or more than _MAX_ASSEMBLY_BRANCHES, there is a single branch.

    Taxonomy filters are resolved to assemblies first (_taxonomy_accessions), so a
    branch only joins assembly_metadata for a broad taxonomy-only search. Returns []
    when no assembly can match.
    """
    accs = _included_accessions(req)
    join = bool(req.taxonomy)
    if join:
        resolved = _taxonomy_accessions(conn or get_conn(), req, accs)
        if resolved is not None:
            if not resolved:
                return []
            accs, join = resolved, False
    if 2 <= len(accs) <= _MAX_ASSEMBLY_BRANCHES:
        return [_build_where(req, only_acc=a, taxonomy=join) for a in accs]
    return [_build_where(req, accs=accs, taxonomy=join)]


def _branch_sql(where: str, needs_join: bool) -> str:
    return f"{_SITE_SELECT} {_META_JOIN if needs_join else ''} WHERE {where}"


def _has_filter(req: AdvancedSearchRequest) -> bool:
    # Identifier lists are checked after dropping blank entries, exactly as
    # _build_where sees them: `{"assembly_accs": [""]}` is no filter at all and
    # must not unlock an unfiltered (whole-table) search or export.
    return any([
        _included_accessions(req), _included_seq_ids(req),
        any(req.assembly_accs_not or []), any(req.seq_ids_not or []),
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
    limit = req.limit or settings.default_page_size
    # No ORDER BY on the scan: a global top-N sort over ~620M rows forces a full
    # materialize (~84s even with LIMIT). Streaming the scan and stopping at limit+1
    # matches is ~400x faster. `id` is monotonic with storage order, so the scan yields
    # ascending ids; sort the small page in-app for a stable keyset cursor.
    with query_ctx() as conn:
        branches = _plan(req, conn)
        if not branches:
            return PaginatedSites(items=[], next_cursor=None, returned=0)

        if len(branches) == 1:
            where_clause, branch_params, needs_join = branches[0]
            rows = conn.execute(f"{_branch_sql(where_clause, needs_join)} LIMIT ?",
                                [*branch_params, limit + 1]).fetchall()
            if needs_join and len(rows) > limit:
                # Broad taxonomy-only search: the metadata join does not preserve scan
                # order, so these are limit+1 matches but not necessarily the smallest
                # ids. Their max id bounds the true first limit+1 (there are already
                # limit+1 matches at or below it), so re-read that id range in order:
                # `h.id <= ?` is zone-map pruned to what the first pass covered.
                hi = max(r[0] for r in rows)
                rows = conn.execute(
                    f"{_branch_sql(where_clause + ' AND h.id <= ?', needs_join)} ORDER BY h.id LIMIT ?",
                    [*branch_params, hi, limit + 1],
                ).fetchall()
        else:
            # One pruned, early-stopping branch per assembly (never joined — see _plan);
            # each branch's first limit+1 matches (ascending id) are enough to find the
            # first limit+1 of the union, so a tiny outer sort (<= branches x (limit+1)
            # rows) restores global id order.
            parts, params = [], []
            for where_clause, bparams, needs_join in branches:
                parts.append(f"({_branch_sql(where_clause, needs_join)} LIMIT ?)")
                params.extend([*bparams, limit + 1])
            sql = f"SELECT * FROM ({' UNION ALL '.join(parts)}) ORDER BY id LIMIT ?"
            params.append(limit + 1)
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
    # No ORDER BY — a full dump doesn't need sorting; skipping the sort is a big
    # speedup on large exports. Multiple assemblies stream branch after branch.
    with query_ctx() as conn:
        branches = _plan(req, conn) or [("1=0", [], False)]   # [] → header-only file
    sql = " UNION ALL ".join(_branch_sql(w, j) for w, _, j in branches)
    params = [v for _, bp, _ in branches for v in bp]

    return StreamingResponse(
        stream_export(get_conn, sql, params, fmt, gz, settings.export_chunk_size),
        media_type=MEDIA_TYPES[fmt],
        headers=export_headers(fmt, gz),
    )
