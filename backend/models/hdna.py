"""
backend/models/hdna.py
=======================
Pydantic request/response models for HDNA sites and related objects.

Schema note (June 2026 dataset migration):
  The extraction dataset is pre-filtered to homopurine/homopyrimidine mirror
  repeats, so EVERY site is an H-DNA candidate — the old `is_hdna` 0/1 split no
  longer exists. Quality is now described by `mirror_identity` (90–100) and
  `is_perfect`. Arms are split into `left_arm` / `right_arm`, composition is
  `ga_pct` / `ct_pct` (0–100), and `sequence_length` is now `total_length`.
"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class HDNASite(BaseModel):
    id: int
    assembly_acc: str
    seq_id: str
    start: int
    end: int
    left_arm: Optional[str] = None
    right_arm: Optional[str] = None
    arm_length: int
    spacer_sequence: Optional[str] = None
    spacer_length: int
    full_sequence: Optional[str] = None
    total_length: int
    ga_pct: float
    ct_pct: float
    mirror_identity: float
    is_perfect: bool


class PaginatedSites(BaseModel):
    items: list[HDNASite]
    next_cursor: Optional[int] = None
    returned: int


class ChromosomeSummary(BaseModel):
    seq_id: str
    chromosome_name: Optional[str] = None  # no chromosomes table — always null
    total_sites: int
    perfect_sites: int


class GlobalStats(BaseModel):
    total_sites: int
    unique_assemblies: int
    unique_chromosomes: int
    perfect_sites: int
    arm_length_mean: float
    arm_length_median: float
    arm_length_min: int
    arm_length_max: int
    spacer_length_mean: float
    total_length_mean: float
    mirror_identity_mean: float


class DomainCoverage(BaseModel):
    """One row of the per-domain coverage table (NAR-style summary)."""
    domain: str
    assembly_count: int
    total_sites: int
    perfect_sites: int
    perfect_pct: float
    arm_length_mean: Optional[float] = None


class ArmLengthBin(BaseModel):
    arm_length: int
    total: int
    perfect_count: int


class SpacerLengthBin(BaseModel):
    spacer_length: int
    total: int


class ProportionBin(BaseModel):
    bin_label: float          # e.g. 0, 10, 20, ... 100
    proportion_type: str      # "ga" or "ct"
    count: int


class MotifFrequency(BaseModel):
    arm_sequence: str         # an arm (from left_arm ∪ right_arm)
    count: int
    perfect_count: int
    avg_ga_pct: float
    avg_ct_pct: float


class PWMPosition(BaseModel):
    pos: int           # 0-based position in the arm sequence
    a: float           # frequency of A
    c: float           # frequency of C
    g: float           # frequency of G
    t: float           # frequency of T
    bits: float        # Shannon information content (0–2 bits)


_TAX_RANKS = ("domain", "kingdom", "phylum", "class", "order", "family", "genus", "species")


class TaxonomyFilter(BaseModel):
    """One taxonomic constraint: keep (or exclude) assemblies of `value` at `rank`."""
    rank: str
    value: str = Field(..., max_length=200)
    negate: bool = False

    @field_validator("rank")
    @classmethod
    def _valid_rank(cls, v: str) -> str:
        if v not in _TAX_RANKS:
            raise ValueError(f"rank must be one of {_TAX_RANKS}")
        return v


class AdvancedSearchRequest(BaseModel):
    assembly_acc: Optional[str] = None
    seq_id: Optional[str] = None
    # Multi-value variants — OR-chained equalities on assembly_acc / seq_id.
    assembly_accs: Optional[list[str]] = None
    seq_ids: Optional[list[str]] = None
    # Exclusion variants — NOT IN (...).
    assembly_accs_not: Optional[list[str]] = None
    seq_ids_not: Optional[list[str]] = None
    arm_contains_not: Optional[bool] = None   # negate arm_contains match
    start: Optional[int] = Field(None, ge=0)
    end: Optional[int] = Field(None, ge=0)
    is_perfect: Optional[bool] = None
    min_arm_length: Optional[int] = Field(None, ge=1)
    max_arm_length: Optional[int] = Field(None, le=65535)  # arm_length is USMALLINT; data reaches 2000 bp
    min_spacer_length: Optional[int] = Field(None, ge=0)
    max_spacer_length: Optional[int] = Field(None, le=10)
    min_ga_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    max_ga_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    min_ct_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    max_ct_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    min_mirror_identity: Optional[float] = Field(None, ge=0.0, le=100.0)
    max_mirror_identity: Optional[float] = Field(None, ge=0.0, le=100.0)
    # Total (full-site) length range.
    min_total_length: Optional[int] = Field(None, ge=0)
    max_total_length: Optional[int] = Field(None, ge=0)
    # Sub-sequence "contains" filters (+ optional negation).
    arm_contains: Optional[str] = Field(None, max_length=200)
    spacer_contains: Optional[str] = Field(None, max_length=200)
    spacer_contains_not: Optional[bool] = None
    sequence_contains: Optional[str] = Field(None, max_length=400)   # full_sequence
    sequence_contains_not: Optional[bool] = None
    # Taxonomic constraints (joined from assembly_metadata). Each entry is an
    # include or exclude on one rank.
    taxonomy: Optional[list[TaxonomyFilter]] = None
    cursor: Optional[int] = Field(None, ge=0)
    limit: Optional[int] = Field(1000, ge=1, le=5000)

    @field_validator("arm_contains", "spacer_contains", "sequence_contains")
    @classmethod
    def no_sql_injection(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        # Reject SQL metacharacters beyond the wildcards DuckDB LIKE supports
        forbidden = {";", "--", "/*", "*/", "xp_", "EXEC", "DROP", "INSERT", "UPDATE", "DELETE"}
        for f in forbidden:
            if f.lower() in v.lower():
                raise ValueError(f"Invalid character sequence: {f}")
        return v
