"""
backend/routers/stats.py
=========================
Global and per-assembly analytics endpoints.
"""
from typing import Optional
from fastapi import APIRouter, Query, HTTPException

from backend.db import query_ctx
from backend.models.hdna import (
    GlobalStats, ArmLengthBin, SpacerLengthBin, ProportionBin, ChromosomeSummary,
)

router = APIRouter(tags=["stats"])


_GLOBAL_COLS = (
    "total_sites, unique_assemblies, unique_chromosomes, perfect_sites, "
    "arm_length_mean, arm_length_median, arm_length_min, arm_length_max, "
    "spacer_length_mean, total_length_mean, mirror_identity_mean"
)

# Live fallback when the precomputed cache table is absent (scans all rows — slow).
_GLOBAL_LIVE_SQL = """
    SELECT
        COUNT(*)                                AS total_sites,
        COUNT(DISTINCT assembly_acc)            AS unique_assemblies,
        COUNT(DISTINCT seq_id)                  AS unique_chromosomes,
        SUM(is_perfect::INT)::INTEGER           AS perfect_sites,
        ROUND(AVG(arm_length)::DOUBLE, 2)       AS arm_length_mean,
        approx_quantile(arm_length, 0.5)::DOUBLE AS arm_length_median,
        MIN(arm_length)                         AS arm_length_min,
        MAX(arm_length)                         AS arm_length_max,
        ROUND(AVG(spacer_length)::DOUBLE, 4)    AS spacer_length_mean,
        ROUND(AVG(total_length)::DOUBLE, 2)     AS total_length_mean,
        ROUND(AVG(mirror_identity)::DOUBLE, 3)  AS mirror_identity_mean
    FROM hdna_sites
"""


@router.get("/global", response_model=GlobalStats)
def global_stats():
    """Return global statistics across all assemblies (served from cache when present)."""
    with query_ctx() as conn:
        try:
            row = conn.execute(f"SELECT {_GLOBAL_COLS} FROM global_stats_cache LIMIT 1").fetchone()
        except Exception:
            row = None
        if row is None:
            row = conn.execute(_GLOBAL_LIVE_SQL).fetchone()

    return GlobalStats(
        total_sites=row[0], unique_assemblies=row[1], unique_chromosomes=row[2],
        perfect_sites=row[3], arm_length_mean=float(row[4]),
        arm_length_median=float(row[5]), arm_length_min=row[6], arm_length_max=row[7],
        spacer_length_mean=float(row[8]), total_length_mean=float(row[9]),
        mirror_identity_mean=float(row[10]),
    )


@router.get("/by-arm-length", response_model=list[ArmLengthBin])
def by_arm_length(
    assembly: Optional[str] = Query(None),
    bin_size: int = Query(1, ge=1, le=20, description="Bin width in bp"),
):
    """Return arm_length distribution with perfect-repeat counts.

    Global (no assembly) is served by re-binning the small arm_length_dist_cache;
    per-assembly scans live (assembly-clustered, fast enough).
    """
    with query_ctx() as conn:
        if not assembly:
            try:
                rows = conn.execute("""
                    SELECT (arm_length // ?) * ? AS arm_bin,
                           SUM(total)::BIGINT AS total,
                           SUM(perfect_count)::BIGINT AS perfect_count
                    FROM arm_length_dist_cache
                    GROUP BY arm_bin ORDER BY arm_bin
                """, [bin_size, bin_size]).fetchall()
                return [ArmLengthBin(arm_length=r[0], total=r[1], perfect_count=r[2]) for r in rows]
            except Exception:
                pass  # cache absent — fall through to live
        where = "WHERE 1=1"
        params: list = [bin_size, bin_size]
        if assembly:
            where += " AND assembly_acc = ?"
            params.append(assembly)
        sql = f"""
            SELECT (arm_length // ?) * ? AS arm_bin,
                   COUNT(*) AS total,
                   SUM(is_perfect::INT)::INTEGER AS perfect_count
            FROM hdna_sites {where}
            GROUP BY arm_bin ORDER BY arm_bin
        """
        rows = conn.execute(sql, params).fetchall()

    return [
        ArmLengthBin(arm_length=r[0], total=r[1], perfect_count=r[2])
        for r in rows
    ]


@router.get("/by-spacer-length", response_model=list[SpacerLengthBin])
def by_spacer_length(assembly: Optional[str] = Query(None)):
    """Return spacer_length distribution (global served from cache)."""
    with query_ctx() as conn:
        if not assembly:
            try:
                rows = conn.execute(
                    "SELECT spacer_length, total FROM spacer_length_dist_cache ORDER BY spacer_length"
                ).fetchall()
                return [SpacerLengthBin(spacer_length=r[0], total=r[1]) for r in rows]
            except Exception:
                pass
        where = "WHERE 1=1"
        params: list = []
        if assembly:
            where += " AND assembly_acc = ?"
            params.append(assembly)
        sql = f"""
            SELECT spacer_length, COUNT(*) AS total
            FROM hdna_sites {where}
            GROUP BY spacer_length ORDER BY spacer_length
        """
        rows = conn.execute(sql, params).fetchall()

    return [SpacerLengthBin(spacer_length=r[0], total=r[1]) for r in rows]


@router.get("/proportions", response_model=list[ProportionBin])
def proportion_distribution(
    assembly: Optional[str] = Query(None),
    proportion: str = Query("ga", description="ga or ct"),
):
    """Return binned distribution (0–100, step 10) of a composition column."""
    col_map = {"ga": "ga_pct", "ct": "ct_pct"}
    if proportion not in col_map:
        raise HTTPException(status_code=400, detail="proportion must be ga or ct")
    col = col_map[proportion]

    with query_ctx() as conn:
        if not assembly:
            try:
                rows = conn.execute(
                    "SELECT bin_label, count FROM proportion_dist_cache WHERE proportion_type = ? ORDER BY bin_label",
                    [proportion],
                ).fetchall()
                return [ProportionBin(bin_label=float(r[0]), proportion_type=proportion, count=r[1]) for r in rows]
            except Exception:
                pass
        where = "WHERE 1=1"
        params: list = []
        if assembly:
            where += " AND assembly_acc = ?"
            params.append(assembly)
        sql = f"""
            SELECT FLOOR({col} / 10) * 10 AS bin_label, COUNT(*) AS count
            FROM hdna_sites {where}
            GROUP BY bin_label ORDER BY bin_label
        """
        rows = conn.execute(sql, params).fetchall()

    return [
        ProportionBin(bin_label=float(r[0]), proportion_type=proportion, count=r[1])
        for r in rows
    ]


@router.get("/by-assembly-level")
def stats_by_assembly_level():
    """Site counts grouped by assembly quality level."""
    sql = """
        WITH asm AS (
            SELECT assembly_acc,
                   COUNT(*) AS total_sites,
                   SUM(is_perfect::INT)::INTEGER AS perfect_sites
            FROM hdna_sites
            GROUP BY assembly_acc
        )
        SELECT COALESCE(m.assembly_level, 'Unknown') AS assembly_level,
               COUNT(*) AS assembly_count,
               SUM(a.total_sites)::BIGINT AS total_sites,
               SUM(a.perfect_sites)::INTEGER AS perfect_sites,
               ROUND(SUM(a.perfect_sites) * 100.0 / NULLIF(SUM(a.total_sites), 0), 4) AS perfect_pct
        FROM asm a
        LEFT JOIN assembly_metadata m ON a.assembly_acc = m.accession
        GROUP BY COALESCE(m.assembly_level, 'Unknown')
        ORDER BY total_sites DESC
    """
    with query_ctx() as conn:
        rows = conn.execute(sql).fetchall()
    return [
        {
            "assembly_level": r[0],
            "assembly_count": int(r[1]),
            "total_sites": int(r[2]),
            "perfect_sites": int(r[3]),
            "perfect_pct": float(r[4]) if r[4] is not None else 0.0,
        }
        for r in rows
    ]


@router.get("/enrichment-progress")
def enrichment_progress():
    """Assembly NCBI enrichment is not available for this dataset.

    The `assemblies` table holds only accessions (no organism metadata), so
    `enriched` is always 0.
    """
    with query_ctx() as conn:
        total = conn.execute("SELECT COUNT(*) FROM assemblies").fetchone()[0] or 0
    return {"total": total, "enriched": 0, "pct": 0}


@router.get("/chromosome-profile", response_model=list[ChromosomeSummary])
def chromosome_profile(assembly: str = Query(...)):
    """Return per-sequence (chromosome) site counts for an assembly."""
    sql = """
        SELECT
            seq_id,
            COUNT(*) AS total_sites,
            SUM(is_perfect::INT)::INTEGER AS perfect_sites
        FROM hdna_sites
        WHERE assembly_acc = ?
        GROUP BY seq_id
        ORDER BY total_sites DESC
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, [assembly]).fetchall()

    return [
        ChromosomeSummary(
            seq_id=r[0], chromosome_name=None, total_sites=r[1], perfect_sites=r[2],
        )
        for r in rows
    ]
