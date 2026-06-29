"""
backend/scoring/base.py
=======================
Shared types for sequence-scoring tools.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class Seq:
    """One sequence to score, carrying the fields already stored on a DB row."""
    id: int
    left_arm: str
    right_arm: str
    spacer: str           # "" when there is no spacer (DB stores "." → "")
    arm_length: int
    full_sequence: str    # complete site sequence (reconstructed if missing)

    @property
    def dna(self) -> str:
        """Best available full DNA string for whole-sequence detectors."""
        if self.full_sequence:
            return self.full_sequence
        return f"{self.left_arm}{self.spacer}{self.right_arm}"


class ScoringTool(Protocol):
    """Interface every scoring engine implements.

    Tools are stateless singletons. ``score`` is called once per annotate
    request with the *current page* of sequences and returns a mapping of
    ``str(seq.id) -> {field_key: value}``. Missing ids (e.g. a sequence the
    tool could not score) simply have no entry.
    """

    name: str
    label: str
    description: str

    def available(self) -> tuple[bool, str]:
        """Return ``(ok, reason)``. ``reason`` explains why a tool is disabled."""
        ...

    def param_specs(self) -> list[dict[str, Any]]:
        """UI parameter schema (rendered as an expandable pane)."""
        ...

    def result_fields(self) -> list[dict[str, Any]]:
        """Columns this tool adds to the table + viz hints.

        Each: ``{key, label, kind}`` where kind ∈
        ``number`` (histogram), ``int`` (histogram), ``bool`` (category split),
        ``category`` (bar of counts), ``str`` (display only).
        """
        ...

    def score(self, seqs: list[Seq], params: dict[str, Any]) -> dict[str, dict[str, Any]]:
        ...
