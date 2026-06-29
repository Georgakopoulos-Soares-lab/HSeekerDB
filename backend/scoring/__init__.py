"""
backend/scoring
===============
Sequence-annotation scoring tools. Each tool re-scores the mirror-repeat
sequences that are *already* stored on a row (left/right arm + spacer, or the
full site sequence) — no genome re-scan, no user FASTA upload.

Three engines:
  * ``hseeker``     — H-DNA / triplex thermodynamic scoring (in-process C core).
  * ``triplexator`` — triplex-forming-oligo detection (compiled C++ binary).
  * ``triplex``     — Bioconductor intramolecular-triplex search (Rscript).

A tool is *available* only when its runtime is present; the router reports
availability so the UI can disable engines that aren't installed in a given
deployment.
"""
from __future__ import annotations

from .base import Seq, ScoringTool
from .hseeker_tool import HSeekerTool
from .triplexator_tool import TriplexatorTool
from .triplex_tool import TriplexTool

# Registry — insertion order is the display order in the UI.
_TOOLS: dict[str, ScoringTool] = {
    t.name: t
    for t in (HSeekerTool(), TriplexatorTool(), TriplexTool())
}


def get_tools() -> list[ScoringTool]:
    return list(_TOOLS.values())


def get_tool(name: str) -> ScoringTool | None:
    return _TOOLS.get(name)


__all__ = ["Seq", "ScoringTool", "get_tools", "get_tool"]
