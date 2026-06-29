"""
backend/scoring/hseeker_tool.py
===============================
HSeeker thermodynamic H-DNA / triplex scoring. In-process C core — fast enough
to score a page of sequences synchronously with no subprocess.

``hseeker.score_hit(left_arm, spacer, right_arm, arm_length)`` returns
``{stacking_score, pairing_score, total_score, putative_triplex}``.
"""
from __future__ import annotations

from typing import Any

from .base import Seq

try:
    import hseeker  # type: ignore
    _IMPORT_ERR = ""
except Exception as exc:  # pragma: no cover - env dependent
    hseeker = None  # type: ignore
    _IMPORT_ERR = str(exc)


class HSeekerTool:
    name = "hseeker"
    label = "HSeeker"
    description = (
        "Thermodynamic H-DNA / triplex stability scoring (stacking + pairing "
        "energy) for the mirror-repeat arms. C core, in-process."
    )

    def available(self) -> tuple[bool, str]:
        if hseeker is None:
            return False, f"hseeker not importable: {_IMPORT_ERR}"
        return True, ""

    def param_specs(self) -> list[dict[str, Any]]:
        # score_hit itself is parameter-free; the only knob is the threshold
        # used to flag a hit as triplex-favourable in the table/viz.
        return [
            {
                "key": "min_total_score",
                "label": "Min total score to flag as favourable",
                "type": "number",
                "default": 0.0,
                "min": 0.0,
                "max": 500.0,
                "step": 5.0,
                "help": "total_score strictly greater than this → triplex-favourable.",
            },
        ]

    def result_fields(self) -> list[dict[str, Any]]:
        return [
            {"key": "total_score", "label": "Total", "kind": "number",
             "help": "Combined stability score (stacking + pairing). Higher = more stable triplex."},
            {"key": "stacking_score", "label": "Stacking", "kind": "number",
             "help": "Base-stacking energy contribution to triplex stability."},
            {"key": "pairing_score", "label": "Pairing", "kind": "number",
             "help": "Hoogsteen base-pairing contribution to triplex stability."},
            {"key": "triplex_favourable", "label": "Favourable", "kind": "bool",
             "help": "True when the total score exceeds the chosen threshold."},
            {"key": "putative_triplex", "label": "Putative triplex", "kind": "str",
             "help": "Mirror-arm alignment; brackets mark the central loop/spacer."},
        ]

    def score(self, seqs: list[Seq], params: dict[str, Any]) -> dict[str, dict[str, Any]]:
        if hseeker is None:
            return {}
        try:
            min_total = float(params.get("min_total_score", 0.0) or 0.0)
        except (TypeError, ValueError):
            min_total = 0.0

        out: dict[str, dict[str, Any]] = {}
        for s in seqs:
            try:
                res = hseeker.score_hit(s.left_arm, s.spacer or ".", s.right_arm, s.arm_length)
            except Exception:
                res = None
            if not res:
                continue
            total = float(res.get("total_score", 0.0) or 0.0)
            out[str(s.id)] = {
                "total_score": round(total, 3),
                "stacking_score": round(float(res.get("stacking_score", 0.0) or 0.0), 3),
                "pairing_score": round(float(res.get("pairing_score", 0.0) or 0.0), 3),
                "triplex_favourable": total > min_total,
                "putative_triplex": res.get("putative_triplex", ""),
            }
        return out
