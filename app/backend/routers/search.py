"""
backend/routers/search.py
==========================
Advanced search and streaming export endpoints.
"""
import csv
import io
from typing import Optional
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from backend.db import query_ctx, get_conn
from backend.models.hdna import AdvancedSearchRequest, PaginatedSites, HDNASite
from backend.config import settings

router = APIRouter(tags=["search"])


def _build_where(req: AdvancedSearchRequest) -> tuple[str, list]:
    """Build parameterized WHERE clause from AdvancedSearchRequest."""
    where = ["1=1"]
    params: list = []

    if req.assembly_acc:
        where.append("h.assembly_acc = ?")
        params.append(req.assembly_acc)
    if req.seq_id:
        where.append("h.seq_id = ?")
        params.append(req.seq_id)
    if req.start is not None:
        where.append("h.start >= ?")
        params.append(req.start)
    if req.end is not None:
        where.append('h."end" <= ?')
        params.append(req.end)
    if req.is_hdna is not None:
        where.append("h.is_hdna = ?")
        params.append(req.is_hdna)
    if req.is_run is not None:
        where.append("h.is_run = ?")
        params.append(req.is_run)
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
    if req.min_ga_proportion is not None:
        where.append("h.ga_proportion >= ?")
        params.append(req.min_ga_proportion)
    if req.max_ga_proportion is not None:
        where.append("h.ga_proportion <= ?")
        params.append(req.max_ga_proportion)
    if req.min_gt_proportion is not None:
        where.append("h.gt_proportion >= ?")
        params.append(req.min_gt_proportion)
    if req.max_gt_proportion is not None:
        where.append("h.gt_proportion <= ?")
        params.append(req.max_gt_proportion)
    if req.min_at_proportion is not None:
        where.append("h.at_proportion >= ?")
        params.append(req.min_at_proportion)
    if req.max_at_proportion is not None:
        where.append("h.at_proportion <= ?")
        params.append(req.max_at_proportion)
    if req.arm_sequence_contains:
        safe = req.arm_sequence_contains.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("h.arm_sequence ILIKE ?")
        params.append(f"%{safe}%")
    if req.cursor:
        where.append("h.id > ?")
        params.append(req.cursor)

    return " AND ".join(where), params


_SEARCH_SELECT = """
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
"""


@router.post("/advanced", response_model=PaginatedSites)
def advanced_search(req: AdvancedSearchRequest):
    """Multi-field search across HDNA sites. Returns paginated results."""
    where_clause, params = _build_where(req)
    limit = req.limit or settings.default_page_size
    sql = f"{_SEARCH_SELECT} WHERE {where_clause} ORDER BY h.id LIMIT ?"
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


@router.post("/export")
def export_data(
    req: AdvancedSearchRequest,
    fmt: str = Query("tsv", description="Output format: tsv, bed, bed6, fasta"),
):
    """Stream a filtered export in TSV, BED, BED6, or FASTA format."""
    if fmt not in ("tsv", "bed", "bed6", "fasta"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="fmt must be tsv, bed, bed6, or fasta")

    req.cursor = None  # reset cursor for full export
    where_clause, params = _build_where(req)
    sql = f"{_SEARCH_SELECT} WHERE {where_clause} ORDER BY h.id"

    chunk_size = settings.export_chunk_size
    media_types = {
        "tsv": "text/tab-separated-values",
        "bed": "text/plain",
        "bed6": "text/plain",
        "fasta": "text/plain",
    }
    extensions = {"tsv": "tsv", "bed": "bed", "bed6": "bed", "fasta": "fa"}

    def generate():
        conn = get_conn()
        cur = conn.execute(sql, params)

        if fmt == "tsv":
            header = (
                "id\tseq_id\tstart\tend\tarm_sequence\tarm_length\t"
                "spacer_sequence\tspacer_length\tfull_sequence\tsequence_length\t"
                "assembly_acc\tis_run\tga_proportion\tgt_proportion\tat_proportion\tis_hdna\n"
            )
            yield header

        while True:
            batch = cur.fetchmany(chunk_size)
            if not batch:
                break
            buf = io.StringIO()
            for r in batch:
                (rid, seq_id, start, end, arm_seq, arm_len,
                 sp_seq, sp_len, full_seq, seq_len,
                 acc, is_run, ga, gt, at, is_hdna, chr_name) = r

                if fmt == "tsv":
                    buf.write(
                        f"{rid}\t{seq_id}\t{start}\t{end}\t{arm_seq}\t{arm_len}\t"
                        f"{sp_seq or '.'}\t{sp_len}\t{full_seq}\t{seq_len}\t"
                        f"{acc}\t{is_run}\t{ga}\t{gt}\t{at}\t{is_hdna}\n"
                    )
                elif fmt == "bed":
                    buf.write(f"{seq_id}\t{start}\t{end}\n")
                elif fmt == "bed6":
                    score = int(is_hdna * 1000)
                    name = f"HDNA_{rid}"
                    buf.write(f"{seq_id}\t{start}\t{end}\t{name}\t{score}\t.\n")
                elif fmt == "fasta":
                    header_line = f">{seq_id}:{start}-{end}|{acc}|is_hdna={is_hdna}"
                    buf.write(f"{header_line}\n{full_seq}\n")

            yield buf.getvalue()

    filename = f"hdna_export.{extensions[fmt]}"
    return StreamingResponse(
        generate(),
        media_type=media_types[fmt],
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
