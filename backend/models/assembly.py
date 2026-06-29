"""
backend/models/assembly.py
===========================
Pydantic models for assembly and chromosome metadata.

Schema note (June 2026 dataset migration):
  The new DB's `assemblies` table holds only `accession` (no NCBI enrichment),
  and there is no `chromosomes` table. All metadata fields are therefore
  optional/null; only `accession` and computed site stats are populated.
"""
from __future__ import annotations
from typing import Optional
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field


class TaxonomyMixin(BaseModel):
    """The 8 taxonomic rank columns (domain → species).

    `class` and `order` are Python keywords, so the attributes are suffixed `_`
    but serialize to the bare rank names via aliases.
    """
    model_config = ConfigDict(populate_by_name=True)

    domain: Optional[str] = None
    kingdom: Optional[str] = None
    phylum: Optional[str] = None
    class_: Optional[str] = Field(None, alias="class")
    order_: Optional[str] = Field(None, alias="order")
    family: Optional[str] = None
    genus: Optional[str] = None
    species: Optional[str] = None


class AssemblyMetadata(TaxonomyMixin):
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
    # Computed site fields
    total_sites: Optional[int] = None
    perfect_sites: Optional[int] = None
    unique_chromosomes: Optional[int] = None


class AssemblyListItem(TaxonomyMixin):
    accession: str
    organism_name: Optional[str] = None
    common_name: Optional[str] = None
    assembly_level: Optional[str] = None
    total_sites: int
    perfect_sites: int


class TaxonSummary(BaseModel):
    """One taxon's aggregate at a chosen rank (taxonomy viz)."""
    taxon: str
    assembly_count: int
    total_sites: int
    perfect_sites: int


class TaxonHierarchyRow(BaseModel):
    """A parent→child taxon pair with aggregates (treemap / hierarchical viz)."""
    parent: str
    child: str
    assembly_count: int
    total_sites: int
    perfect_sites: int


class ChromosomeDetail(BaseModel):
    seq_id: str
    chromosome_name: Optional[str] = None  # no chromosomes table — null
    ucsc_name: Optional[str] = None
    length: Optional[int] = None
    chromosome_role: Optional[str] = None
    total_sites: int
    perfect_sites: int
