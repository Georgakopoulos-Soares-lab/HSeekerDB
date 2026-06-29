"""
backend/models/scoring.py
=========================
Request/response models for the sequence-scoring (annotation) endpoints.
"""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class ToolInfo(BaseModel):
    name: str
    label: str
    description: str
    available: bool
    reason: str = ""                       # why unavailable (empty when available)
    param_specs: list[dict[str, Any]] = Field(default_factory=list)
    result_fields: list[dict[str, Any]] = Field(default_factory=list)


class SeqInput(BaseModel):
    id: int
    left_arm: str = ""
    right_arm: str = ""
    spacer: Optional[str] = None           # "." or None → treated as no spacer
    arm_length: int = 0
    full_sequence: Optional[str] = None


class AnnotateRequest(BaseModel):
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)
    sequences: list[SeqInput] = Field(default_factory=list)


class AnnotateResponse(BaseModel):
    tool: str
    scored: int                            # number of input sequences with a result
    requested: int                         # number of input sequences
    result_fields: list[dict[str, Any]] = Field(default_factory=list)
    # id (as string) → {field_key: value}
    results: dict[str, dict[str, Any]] = Field(default_factory=dict)
