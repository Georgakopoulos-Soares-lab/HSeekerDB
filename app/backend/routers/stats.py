"""
backend/routers/stats.py
=========================
Global and per-assembly analytics endpoints.
"""
from typing import Optional
from fastapi import APIRouter, Query

from backend.db import query_ctx
from backend.models.hdna import (
    GlobalStats, ArmLengthBin, SpacerLengthBin, ProportionBin, ChromosomeSummary,
)

router = APIRouter(tags=["stats"])


@router.get("/global", response_model=GlobalStats)
def global_stats():
    """Return global statistics across all assemblies."""
    sql = """
        SELECT
            COUNT(*)                            AS total_sites,
            SUM(is_hdna)::INTEGER               AS hdna_sites,
            COUNT(*) - SUM(is_hdna)::INTEGER    AS non_hdna_sites,
            ROUND(SUM(is_hdna) * 100.0 / COUNT(*), 4) AS hdna_prevalence,
            COUNT(DISTINCT assembly_acc)         AS unique_assemblies,
            COUNT(DISTINCT seq_id)               AS unique_chromosomes,
            ROUND(AVG(arm_length)::DOUBLE, 2)   AS arm_length_mean,
            MEDIAN(arm_length)                  AS arm_length_median,
            MIN(arm_length)                     AS arm_length_min,
            MAX(arm_length)                     AS arm_length_max,
            ROUND(AVG(spacer_length)::DOUBLE, 4) AS spacer_length_mean,
            ROUND(AVG(sequence_length)::DOUBLE, 2) AS sequence_length_mean
        FROM hdna_sites
    """
    with query_ctx() as conn:
        row = conn.execute(sql).fetchone()

    return GlobalStats(
        total_sites=row[0], hdna_sites=row[1], non_hdna_sites=row[2],
        hdna_prevalence=float(row[3]), unique_assemblies=row[4],
        unique_chromosomes=row[5], arm_length_mean=float(row[6]),
        arm_length_median=float(row[7]), arm_length_min=row[8], arm_length_max=row[9],
        spacer_length_mean=float(row[10]), sequence_length_mean=float(row[11]),
    )


@router.get("/by-arm-length", response_model=list[ArmLengthBin])
def by_arm_length(
    assembly: Optional[str] = Query(None),
    bin_size: int = Query(1, ge=1, le=20, description="Bin width in bp"),
):
    """Return arm_length distribution split by is_hdna class."""
    where = "WHERE 1=1"
    params: list = []
    if assembly:
        where += " AND assembly_acc = ?"
        params.append(assembly)

    sql = f"""
        SELECT
            (arm_length // ?) * ? AS arm_bin,
            SUM(is_hdna)::INTEGER AS hdna_count,
            COUNT(*) - SUM(is_hdna)::INTEGER AS non_hdna_count,
            COUNT(*) AS total,
            ROUND(SUM(is_hdna) * 1.0 / COUNT(*), 4) AS hdna_fraction
        FROM hdna_sites
        {where}
        GROUP BY arm_bin
        ORDER BY arm_bin
    """
    params = [bin_size, bin_size] + params

    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        ArmLengthBin(
            arm_length=r[0], hdna_count=r[1], non_hdna_count=r[2],
            total=r[3], hdna_fraction=float(r[4]),
        )
        for r in rows
    ]


@router.get("/by-spacer-length", response_model=list[SpacerLengthBin])
def by_spacer_length(assembly: Optional[str] = Query(None)):
    """Return spacer_length distribution split by is_hdna."""
    where = "WHERE 1=1"
    params: list = []
    if assembly:
        where += " AND assembly_acc = ?"
        params.append(assembly)

    sql = f"""
        SELECT
            spacer_length,
            SUM(is_hdna)::INTEGER AS hdna_count,
            COUNT(*) - SUM(is_hdna)::INTEGER AS non_hdna_count,
            COUNT(*) AS total
        FROM hdna_sites
        {where}
        GROUP BY spacer_length
        ORDER BY spacer_length
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        SpacerLengthBin(spacer_length=r[0], hdna_count=r[1], non_hdna_count=r[2], total=r[3])
        for r in rows
    ]


@router.get("/proportions", response_model=list[ProportionBin])
def proportion_distribution(
    assembly: Optional[str] = Query(None),
    proportion: str = Query("ga", description="ga, gt, or at"),
):
    """Return binned distribution of a proportion column split by is_hdna."""
    col_map = {"ga": "ga_proportion", "gt": "gt_proportion", "at": "at_proportion"}
    if proportion not in col_map:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="proportion must be ga, gt, or at")
    col = col_map[proportion]

    where = "WHERE 1=1"
    params: list = []
    if assembly:
        where += " AND assembly_acc = ?"
        params.append(assembly)

    sql = f"""
        SELECT
            ROUND({col}, 1) AS bin_label,
            is_hdna,
            COUNT(*) AS count
        FROM hdna_sites
        {where}
        GROUP BY bin_label, is_hdna
        ORDER BY bin_label, is_hdna
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        ProportionBin(bin_label=float(r[0]), proportion_type=proportion, is_hdna=r[1], count=r[2])
        for r in rows
    ]


@router.get("/enrichment-progress")
def enrichment_progress():
    """Return how many assemblies have been enriched with NCBI metadata."""
    sql = """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN organism_name IS NOT NULL THEN 1 ELSE 0 END) AS enriched
        FROM assemblies
    """
    with query_ctx() as conn:
        row = conn.execute(sql).fetchone()
    total = row[0] or 0
    enriched = row[1] or 0
    return {
        "total": total,
        "enriched": enriched,
        "pct": round(enriched * 100.0 / total, 1) if total > 0 else 0,
    }


def chromosome_profile(assembly: str = Query(...)):
    """Return per-chromosome HDNA density for an assembly."""
    sql = """
        SELECT
            h.seq_id,
            c.ucsc_name,
            COUNT(*) AS total_sites,
            SUM(h.is_hdna)::INTEGER AS hdna_sites,
            COUNT(*) - SUM(h.is_hdna)::INTEGER AS non_hdna_sites,
            ROUND(SUM(h.is_hdna) * 100.0 / COUNT(*), 4) AS hdna_pct
        FROM hdna_sites h
        LEFT JOIN chromosomes c ON h.seq_id = c.seq_id AND h.assembly_acc = c.assembly_acc
        WHERE h.assembly_acc = ?
        GROUP BY h.seq_id, c.ucsc_name
        ORDER BY hdna_sites DESC
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, [assembly]).fetchall()

    return [
        ChromosomeSummary(
            seq_id=r[0], chromosome_name=r[1],
            total_sites=r[2], hdna_sites=r[3],
            non_hdna_sites=r[4], hdna_pct=float(r[5]),
        )
        for r in rows
    ]
