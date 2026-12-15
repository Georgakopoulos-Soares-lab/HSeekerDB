"""
backend/export_utils.py
=======================
Shared helpers for streaming filtered site exports in TSV / BED / BED6 / FASTA /
GFF3, with optional gzip compression.

Both the advanced-search export and the sequence-search export reuse these so the
formats, headers, and streaming behaviour stay identical. The row tuple must match
the 16-column canonical site SELECT used across the API:

    (id, assembly_acc, seq_id, start, end, left_arm, right_arm, arm_length,
     spacer_sequence, spacer_length, full_sequence, total_length,
     ga_pct, ct_pct, mirror_identity, is_perfect)
"""
import zlib
from typing import Callable, Iterator

EXPORT_FORMATS = ("tsv", "bed", "bed6", "fasta", "gff3")

MEDIA_TYPES = {
    "tsv": "text/tab-separated-values",
    "bed": "text/plain",
    "bed6": "text/plain",
    "fasta": "text/plain",
    "gff3": "text/plain",
}

EXTENSIONS = {"tsv": "tsv", "bed": "bed", "bed6": "bed", "fasta": "fa", "gff3": "gff3"}


def format_export_row(fmt: str, row: tuple) -> str:
    """Format a single 16-column site row for the requested export format."""
    (rid, acc, seq_id, start, end, left_arm, right_arm, arm_len,
     sp_seq, sp_len, full_seq, total_len,
     ga, ct, identity, is_perfect) = row

    if fmt == "tsv":
        return (
            f"{rid}\t{acc}\t{seq_id}\t{start}\t{end}\t{left_arm}\t{right_arm}\t{arm_len}\t"
            f"{sp_seq or '.'}\t{sp_len}\t{full_seq}\t{total_len}\t"
            f"{ga}\t{ct}\t{identity}\t{is_perfect}\n"
        )
    if fmt == "bed":
        return f"{seq_id}\t{start}\t{end}\n"
    if fmt == "bed6":
        # Score 0–1000 scaled from mirror_identity (90–100 -> 0–1000).
        score = max(0, min(1000, int((identity - 90.0) * 100)))
        name = f"MR_{rid}"
        return f"{seq_id}\t{start}\t{end}\t{name}\t{score}\t.\n"
    if fmt == "fasta":
        header_line = f">{seq_id}:{start}-{end}|{acc}|identity={identity:.2f}|perfect={is_perfect}"
        return f"{header_line}\n{full_seq}\n"
    if fmt == "gff3":
        type_ = "perfect_mirror_repeat" if is_perfect else "mirror_repeat"
        attrs = (
            f"ID=site_{rid};"
            f"is_perfect={is_perfect};"
            f"arm_length={arm_len};"
            f"spacer_length={sp_len};"
            f"mirror_identity={identity:.4f};"
            f"ga_pct={ga:.4f};"
            f"ct_pct={ct:.4f};"
            f"left_arm={left_arm};"
            f"right_arm={right_arm}"
        )
        return f"{seq_id}\tHSeekerDB\t{type_}\t{start + 1}\t{end}\t{identity:.4f}\t.\t.\t{attrs}\n"
    return ""


def header_text(fmt: str) -> str:
    """Return the leading header lines for a format (empty for formats without one)."""
    if fmt == "tsv":
        return (
            "id\tassembly_acc\tseq_id\tstart\tend\tleft_arm\tright_arm\tarm_length\t"
            "spacer_sequence\tspacer_length\tfull_sequence\ttotal_length\t"
            "ga_pct\tct_pct\tmirror_identity\tis_perfect\n"
        )
    if fmt == "gff3":
        return (
            "##gff-version 3\n# source=HSeekerDB\n"
            "# columns: seqid source type start end score strand phase attributes\n"
        )
    return ""


def stream_export(
    get_conn: Callable,
    sql: str,
    params: list,
    fmt: str,
    gz: bool,
    chunk_size: int,
) -> Iterator[bytes]:
    """Yield the export as a stream of bytes.

    Both paths stream incrementally — the gzip path uses an incremental zlib
    compressor (gzip framing via wbits=31) so nothing is buffered in full and the
    download starts immediately. Rows are joined per batch -> one encode per chunk.

    The query runs on a private cursor, not the thread-local connection itself:
    Starlette advances a sync generator on arbitrary threadpool threads, and
    DuckDB's `conn.execute()` returns the connection, so any later request that
    reuses the originating thread's connection would replace this export's
    pending result mid-stream (truncated / foreign rows in the download).
    """
    cur = get_conn().cursor()
    try:
        cur.execute(sql, params)
        head = header_text(fmt)

        if gz:
            comp = zlib.compressobj(6, zlib.DEFLATED, 31)  # 31 = 16 + MAX_WBITS -> gzip
            out = comp.compress(head.encode("utf-8"))
            if out:
                yield out
            while True:
                batch = cur.fetchmany(chunk_size)
                if not batch:
                    break
                data = "".join(format_export_row(fmt, r) for r in batch).encode("utf-8")
                out = comp.compress(data)
                if out:
                    yield out
            tail = comp.flush()
            if tail:
                yield tail
        else:
            yield head.encode("utf-8")
            while True:
                batch = cur.fetchmany(chunk_size)
                if not batch:
                    break
                yield "".join(format_export_row(fmt, r) for r in batch).encode("utf-8")
    finally:
        cur.close()


def export_filename(fmt: str, gz: bool, prefix: str = "hdna_export") -> str:
    return f"{prefix}.{EXTENSIONS[fmt]}{'.gz' if gz else ''}"


def export_headers(fmt: str, gz: bool, prefix: str = "hdna_export") -> dict:
    return {"Content-Disposition": f"attachment; filename={export_filename(fmt, gz, prefix)}"}
