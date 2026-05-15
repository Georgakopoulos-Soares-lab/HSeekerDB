"""
backend/models/hdna.py
=======================
Pydantic request/response models for HDNA sites and related objects.
"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class HDNASite(BaseModel):
    id: int
    seq_id: str
    start: int
    end: int
    arm_sequence: Optional[str] = None
    arm_length: int
    spacer_sequence: Optional[str] = None
    spacer_length: int
    full_sequence: Optional[str] = None
    sequence_length: int
    assembly_acc: str
    is_run: bool
    ga_proportion: float
    gt_proportion: float
    at_proportion: float
    is_hdna: int
    chromosome_name: Optional[str] = None  # from chromosomes join


class PaginatedSites(BaseModel):
    items: list[HDNASite]
    next_cursor: Optional[int] = None
    returned: int


class DensityWindow(BaseModel):
    seq_id: str
    window_start: int
    window_end: int
    window_size: int
    total_sites: int
    hdna_sites: int
    hdna_density: float
    avg_ga_prop: Optional[float] = None
    avg_gt_prop: Optional[float] = None
    avg_at_prop: Optional[float] = None


class ChromosomeSummary(BaseModel):
    seq_id: str
    chromosome_name: Optional[str] = None
    total_sites: int
    hdna_sites: int
    non_hdna_sites: int
    hdna_pct: float


class GlobalStats(BaseModel):
    total_sites: int
    hdna_sites: int
    non_hdna_sites: int
    hdna_prevalence: float
    unique_assemblies: int
    unique_chromosomes: int
    arm_length_mean: float
    arm_length_median: float
    arm_length_min: int
    arm_length_max: int
    spacer_length_mean: float
    sequence_length_mean: float


class ArmLengthBin(BaseModel):
    arm_length: int
    hdna_count: int
    non_hdna_count: int
    total: int
    hdna_fraction: float


class SpacerLengthBin(BaseModel):
    spacer_length: int
    hdna_count: int
    non_hdna_count: int
    total: int


class ProportionBin(BaseModel):
    bin_label: float          # e.g. 0.1, 0.2, ... 1.0
    proportion_type: str      # "ga", "gt", or "at"
    is_hdna: int
    count: int


class MotifFrequency(BaseModel):
    arm_sequence: str
    count: int
    hdna_count: int
    hdna_fraction: float
    avg_ga_prop: float
    avg_gt_prop: float
    avg_at_prop: float


class PWMPosition(BaseModel):
    pos: int           # 0-based position in the arm sequence
    a: float           # frequency of A
    c: float           # frequency of C
    g: float           # frequency of G
    t: float           # frequency of T
    bits: float        # Shannon information content (0–2 bits)


class AdvancedSearchRequest(BaseModel):
    assembly_acc: Optional[str] = None
    seq_id: Optional[str] = None
    start: Optional[int] = Field(None, ge=0)
    end: Optional[int] = Field(None, ge=0)
    is_hdna: Optional[int] = Field(None, ge=0, le=1)
    is_run: Optional[bool] = None
    min_arm_length: Optional[int] = Field(None, ge=10)
    max_arm_length: Optional[int] = Field(None, le=505)
    min_spacer_length: Optional[int] = Field(None, ge=0)
    max_spacer_length: Optional[int] = Field(None, le=7)
    min_ga_proportion: Optional[float] = Field(None, ge=0.0, le=1.0)
    max_ga_proportion: Optional[float] = Field(None, ge=0.0, le=1.0)
    min_gt_proportion: Optional[float] = Field(None, ge=0.0, le=1.0)
    max_gt_proportion: Optional[float] = Field(None, ge=0.0, le=1.0)
    min_at_proportion: Optional[float] = Field(None, ge=0.0, le=1.0)
    max_at_proportion: Optional[float] = Field(None, ge=0.0, le=1.0)
    arm_sequence_contains: Optional[str] = Field(None, max_length=200)
    cursor: Optional[int] = Field(None, ge=0)
    limit: Optional[int] = Field(1000, ge=1, le=5000)

    @field_validator("arm_sequence_contains")
    @classmethod
    def no_sql_injection(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        # Reject SQL metacharacters beyond the wildcards DuckDB LIKE supports
        forbidden = {";", "--", "/*", "*/", "xp_", "EXEC", "DROP", "INSERT", "UPDATE", "DELETE"}
        for f in forbidden:
            if f.lower() in v.lower():
                raise ValueError(f"Invalid character sequence in arm_sequence_contains: {f}")
        return v
