"""
backend/routers/assemblies.py
==============================
Endpoints for assembly metadata and per-assembly analytics.
"""
from fastapi import APIRouter, HTTPException, Query

from backend.db import query_ctx
from backend.models.assembly import AssemblyMetadata, AssemblyListItem, ChromosomeDetail

router = APIRouter(tags=["assemblies"])


@router.get("/", response_model=list[AssemblyListItem])
def list_assemblies(
    search: str = Query("", description="Filter by accession or organism name"),
    limit: int = Query(100, ge=1, le=5000),
    offset: int = Query(0, ge=0),
):
    """List assemblies with HDNA site counts. Supports search and pagination."""
    where = "WHERE 1=1"
    params: list = []
    if search:
        where += " AND (h.assembly_acc ILIKE ? OR a.organism_name ILIKE ? OR a.common_name ILIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])

    sql = f"""
        SELECT
            h.assembly_acc AS accession,
            a.organism_name,
            a.common_name,
            a.assembly_level,
            SUM(h.is_hdna)::INTEGER AS hdna_count,
            COUNT(*) AS total_sites,
            ROUND(SUM(h.is_hdna) * 100.0 / COUNT(*), 4) AS hdna_prevalence
        FROM hdna_sites h
        LEFT JOIN assemblies a ON h.assembly_acc = a.accession
        {where}
        GROUP BY h.assembly_acc, a.organism_name, a.common_name, a.assembly_level
        ORDER BY hdna_count DESC
        LIMIT ? OFFSET ?
    """
    params.extend([limit, offset])
    with query_ctx() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        AssemblyListItem(
            accession=r[0], organism_name=r[1], common_name=r[2],
            assembly_level=r[3], hdna_count=r[4],
            total_sites=r[5], hdna_prevalence=float(r[6] or 0),
        )
        for r in rows
    ]


@router.get("/{accession}", response_model=AssemblyMetadata)
def get_assembly(accession: str):
    """Return full metadata for one assembly, including HDNA stats."""
    sql = """
        SELECT
            a.accession, a.refseq_accession, a.assembly_name, a.organism_name,
            a.common_name, a.tax_id, a.species_tax_id,
            a.assembly_level, a.assembly_status,
            a.release_date, a.seq_rel_date, a.bioproject, a.biosample,
            a.infraspecific_name, a.total_length, a.ungapped_length,
            a.num_chromosomes, a.num_scaffolds, a.num_contigs,
            a.scaffold_n50, a.scaffold_l50, a.contig_n50, a.contig_l50,
            a.gc_percent, a.annotation_source,
            a.gene_count_total, a.gene_count_protein, a.fetched_at,
            COALESCE(s.hdna_count, 0) AS hdna_count,
            COALESCE(s.total_sites, 0) AS total_sites,
            COALESCE(s.hdna_prevalence, 0.0) AS hdna_prevalence
        FROM assemblies a
        LEFT JOIN (
            SELECT
                assembly_acc,
                SUM(is_hdna)::INTEGER AS hdna_count,
                COUNT(*) AS total_sites,
                ROUND(SUM(is_hdna) * 100.0 / COUNT(*), 4) AS hdna_prevalence
            FROM hdna_sites
            WHERE assembly_acc = ?
            GROUP BY assembly_acc
        ) s ON a.accession = s.assembly_acc
        WHERE a.accession = ?
    """
    with query_ctx() as conn:
        row = conn.execute(sql, [accession, accession]).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail=f"Assembly {accession} not found")

    return AssemblyMetadata(
        accession=row[0], refseq_accession=row[1], assembly_name=row[2],
        organism_name=row[3], common_name=row[4], tax_id=row[5],
        species_tax_id=row[6], assembly_level=row[7], assembly_status=row[8],
        release_date=row[9], seq_rel_date=row[10],
        bioproject=row[11], biosample=row[12], infraspecific_name=row[13],
        total_length=row[14], ungapped_length=row[15],
        num_chromosomes=row[16], num_scaffolds=row[17], num_contigs=row[18],
        scaffold_n50=row[19], scaffold_l50=row[20],
        contig_n50=row[21], contig_l50=row[22],
        gc_percent=row[23], annotation_source=row[24],
        gene_count_total=row[25], gene_count_protein=row[26], fetched_at=row[27],
        hdna_count=row[28], total_sites=row[29], hdna_prevalence=float(row[30]),
    )


@router.get("/{accession}/chromosomes", response_model=list[ChromosomeDetail])
def assembly_chromosomes(accession: str):
    """Return per-chromosome HDNA statistics for an assembly."""
    sql = """
        SELECT
            h.seq_id,
            c.ucsc_name AS chromosome_name,
            c.ucsc_name,
            c.length,
            c.chromosome_role,
            COUNT(*) AS total_sites,
            SUM(h.is_hdna)::INTEGER AS hdna_sites,
            COUNT(*) - SUM(h.is_hdna)::INTEGER AS non_hdna_sites,
            CASE
                WHEN c.length IS NOT NULL AND c.length > 0
                THEN ROUND(SUM(h.is_hdna) * 1e6 / c.length, 4)
                ELSE NULL
            END AS hdna_density_per_mb
        FROM hdna_sites h
        LEFT JOIN chromosomes c ON h.seq_id = c.seq_id AND h.assembly_acc = c.assembly_acc
        WHERE h.assembly_acc = ?
        GROUP BY h.seq_id, c.ucsc_name, c.length, c.chromosome_role
        ORDER BY hdna_sites DESC
    """
    with query_ctx() as conn:
        rows = conn.execute(sql, [accession]).fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail=f"Assembly {accession} not found or has no sites")

    return [
        ChromosomeDetail(
            seq_id=r[0], chromosome_name=r[1], ucsc_name=r[2],
            length=r[3], chromosome_role=r[4],
            total_sites=r[5], hdna_sites=r[6],
            non_hdna_sites=r[7], hdna_density_per_mb=r[8],
        )
        for r in rows
    ]
