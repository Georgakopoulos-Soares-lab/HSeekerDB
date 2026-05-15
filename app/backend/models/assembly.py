"""
backend/models/assembly.py
===========================
Pydantic models for assembly and chromosome metadata.
"""
from __future__ import annotations
from typing import Optional
from datetime import date, datetime
from pydantic import BaseModel


class AssemblyMetadata(BaseModel):
    accession: str
    refseq_accession: Optional[str] = None
    assembly_name: Optional[str] = None
    organism_name: Optional[str] = None
    common_name: Optional[str] = None
    tax_id: Optional[int] = None
    species_tax_id: Optional[int] = None
    assembly_level: Optional[str] = None
    assembly_status: Optional[str] = None
    release_date: Optional[date] = None
    seq_rel_date: Optional[date] = None
    bioproject: Optional[str] = None
    biosample: Optional[str] = None
    infraspecific_name: Optional[str] = None
    total_length: Optional[int] = None
    ungapped_length: Optional[int] = None
    num_chromosomes: Optional[int] = None
    num_scaffolds: Optional[int] = None
    num_contigs: Optional[int] = None
    scaffold_n50: Optional[int] = None
    scaffold_l50: Optional[int] = None
    contig_n50: Optional[int] = None
    contig_l50: Optional[int] = None
    gc_percent: Optional[float] = None
    annotation_source: Optional[str] = None
    gene_count_total: Optional[int] = None
    gene_count_protein: Optional[int] = None
    fetched_at: Optional[datetime] = None
    # HDNA computed fields
    hdna_count: Optional[int] = None
    total_sites: Optional[int] = None
    hdna_prevalence: Optional[float] = None


class AssemblyListItem(BaseModel):
    accession: str
    organism_name: Optional[str] = None
    common_name: Optional[str] = None
    assembly_level: Optional[str] = None
    hdna_count: int
    total_sites: int
    hdna_prevalence: float


class ChromosomeDetail(BaseModel):
    seq_id: str
    chromosome_name: Optional[str] = None
    ucsc_name: Optional[str] = None
    length: Optional[int] = None
    chromosome_role: Optional[str] = None
    total_sites: int
    hdna_sites: int
    non_hdna_sites: int
    hdna_density_per_mb: Optional[float] = None
