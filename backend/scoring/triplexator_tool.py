"""
backend/scoring/triplexator_tool.py
===================================
Triplexator triplex-forming-oligo (TFO) detection. Compiled C++ binary.

The whole page of sequences is written to one multi-record FASTA and scored in
a single ``triplexator -ss`` invocation; results are aggregated per record.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from backend.config import settings
from .base import Seq

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_BIN = _REPO_ROOT / "tools" / "triplexator" / "bin" / "triplexator"

# Valid triplexator motif codes (-m): purine, pyrimidine, mixed, parallel, anti.
_MOTIF_CODES = ["R", "Y", "M", "P", "A"]
_SAFE_ID = re.compile(r"[^A-Za-z0-9_]")


def _bin_path() -> str:
    return settings.triplexator_bin or str(_DEFAULT_BIN)


class TriplexatorTool:
    name = "triplexator"
    label = "Triplexator"
    description = (
        "Detects triplex-forming oligonucleotides (TFOs) within each sequence "
        "via approximate matching. Reports TFO count, best score, guanine rate "
        "and motif class per sequence."
    )

    def available(self) -> tuple[bool, str]:
        b = _bin_path()
        if not os.path.isfile(b):
            return False, f"triplexator binary not found at {b}"
        if not os.access(b, os.X_OK):
            return False, f"triplexator binary not executable at {b}"
        return True, ""

    def param_specs(self) -> list[dict[str, Any]]:
        return [
            {"key": "min_length", "label": "Min TFO length (-l)", "type": "int",
             "default": 16, "min": 6, "max": 60, "step": 1,
             "help": "Shortest triplex-forming oligo (TFO) to report, in bases. "
                     "Longer minimum = fewer, more confident hits."},
            {"key": "max_error_rate", "label": "Max error rate % (-e)", "type": "number",
             "default": 20.0, "min": 0.0, "max": 50.0, "step": 1.0,
             "help": "Max percentage of mismatched positions tolerated within a TFO. "
                     "Lower = stricter matching."},
            {"key": "min_guanine", "label": "Min guanine % (-g)", "type": "number",
             "default": 10.0, "min": 0.0, "max": 100.0, "step": 5.0,
             "help": "Minimum guanine content (%) a TFO must have. "
                     "Triplex stability depends on G — raise to favour G-rich tracts."},
            {"key": "max_consecutive_errors", "label": "Max consecutive errors (-c)", "type": "int",
             "default": 2, "min": 0, "max": 10, "step": 1,
             "help": "Most consecutive mismatches allowed inside a TFO before it is split."},
            {"key": "motifs", "label": "Triplex motifs (-m)", "type": "multiselect",
             "default": ["R", "Y", "M"], "options": _MOTIF_CODES,
             "help": "Which triplex motif classes to search. "
                     "R purine · Y pyrimidine · M mixed · P parallel · A anti-parallel."},
        ]

    def result_fields(self) -> list[dict[str, Any]]:
        return [
            {"key": "tfo_count", "label": "TFOs", "kind": "int",
             "help": "Number of triplex-forming oligonucleotides detected in the sequence."},
            {"key": "max_score", "label": "Best score", "kind": "number",
             "help": "Highest TFO score (matched length minus mismatch penalties)."},
            {"key": "max_guanine_pct", "label": "Guanine %", "kind": "number",
             "help": "Highest guanine content (%) among the detected TFOs."},
            {"key": "best_motif", "label": "Motif", "kind": "category",
             "help": "Motif class of the top-scoring TFO (R purine / Y pyrimidine / M mixed)."},
            {"key": "has_tfo", "label": "Has TFO", "kind": "bool",
             "help": "Whether any triplex-forming oligo was found in the sequence."},
        ]

    # ── helpers ──────────────────────────────────────────────────────────────
    def _build_args(self, params: dict[str, Any], fasta: str, out_dir: str, out_name: str) -> list[str]:
        def _num(key: str, default: float) -> float:
            try:
                return float(params.get(key, default))
            except (TypeError, ValueError):
                return default

        def _int(key: str, default: int) -> int:
            try:
                return int(params.get(key, default))
            except (TypeError, ValueError):
                return default

        motifs = params.get("motifs") or ["R", "Y", "M"]
        motifs = [m for m in motifs if m in _MOTIF_CODES] or ["R", "Y", "M"]

        return [
            _bin_path(),
            "-ss", fasta,
            "-od", out_dir,
            "-o", out_name,
            "-l", str(_int("min_length", 16)),
            "-e", str(_num("max_error_rate", 20.0)),
            "-g", str(_num("min_guanine", 10.0)),
            "-c", str(_int("max_consecutive_errors", 2)),
            "-m", ",".join(motifs),
            "-of", "0",      # tab-separated
        ]

    def score(self, seqs: list[Seq], params: dict[str, Any]) -> dict[str, dict[str, Any]]:
        ok, _ = self.available()
        if not ok or not seqs:
            return {}

        # Map a FASTA-safe record id back to the real DB id.
        id_for_record: dict[str, str] = {}
        tmp = tempfile.mkdtemp(prefix="tpx_")
        try:
            fasta = os.path.join(tmp, "in.fa")
            with open(fasta, "w") as fh:
                for s in seqs:
                    dna = s.dna
                    if not dna:
                        continue
                    rec = f"s{s.id}"
                    id_for_record[rec] = str(s.id)
                    fh.write(f">{rec}\n{dna}\n")
            if not id_for_record:
                return {}

            out_name = "out.tpx"
            args = self._build_args(params, fasta, tmp, out_name)
            try:
                subprocess.run(args, capture_output=True, timeout=120, check=False)
            except subprocess.TimeoutExpired:
                return {}

            out_path = os.path.join(tmp, out_name)
            if not os.path.isfile(out_path):
                return {}

            # Aggregate per record.
            agg: dict[str, dict[str, Any]] = {}
            with open(out_path) as fh:
                for line in fh:
                    if not line or line.startswith("#"):
                        continue
                    cols = line.rstrip("\n").split("\t")
                    if len(cols) < 8:
                        continue
                    rec = cols[0]
                    real = id_for_record.get(rec)
                    if real is None:
                        continue
                    try:
                        score = float(cols[3])
                    except ValueError:
                        score = 0.0
                    motif = cols[4] or "?"
                    try:
                        guanine = float(cols[7]) * 100.0
                    except ValueError:
                        guanine = 0.0

                    a = agg.setdefault(real, {
                        "tfo_count": 0, "max_score": 0.0,
                        "max_guanine_pct": 0.0, "best_motif": motif,
                    })
                    a["tfo_count"] += 1
                    if score >= a["max_score"]:
                        a["max_score"] = score
                        a["best_motif"] = motif
                    a["max_guanine_pct"] = max(a["max_guanine_pct"], guanine)

            # Emit a row for every input (0 TFOs when absent).
            out: dict[str, dict[str, Any]] = {}
            for rec, real in id_for_record.items():
                a = agg.get(real)
                if a:
                    out[real] = {
                        "tfo_count": int(a["tfo_count"]),
                        "max_score": round(a["max_score"], 2),
                        "max_guanine_pct": round(a["max_guanine_pct"], 1),
                        "best_motif": a["best_motif"],
                        "has_tfo": True,
                    }
                else:
                    out[real] = {
                        "tfo_count": 0, "max_score": 0.0,
                        "max_guanine_pct": 0.0, "best_motif": "—", "has_tfo": False,
                    }
            return out
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
