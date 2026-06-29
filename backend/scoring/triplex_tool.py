"""
backend/scoring/triplex_tool.py
===============================
Bioconductor `triplex` intramolecular-triplex (H-DNA) search, driven through a
single Rscript invocation (``triplex_score.R``). The whole page of sequences is
passed in one TSV; the R side loops and emits aggregated stats per id.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from backend.config import settings
from .base import Seq

_SCRIPT = Path(__file__).resolve().parent / "triplex_score.R"
_DEFAULT_RSCRIPT = ["conda", "run", "-n", "rtriplex", "Rscript"]

# Bioconductor triplex isoform code → short label.
_TYPE_LABELS = {
    0: "P-para", 1: "P-anti", 2: "A-para", 3: "A-anti",
    4: "M-para", 5: "M-anti", 6: "F-para", 7: "F-anti",
}


def _rscript_cmd() -> list[str]:
    if settings.rscript_cmd:
        return shlex.split(settings.rscript_cmd)
    return list(_DEFAULT_RSCRIPT)


class TriplexTool:
    name = "triplex"
    label = "Triplex (Bioconductor)"
    description = (
        "Bioconductor `triplex` search for intramolecular triplex (H-DNA) "
        "patterns. Reports triplex count, best alignment score, p-value and the "
        "most favourable isoform per sequence."
    )

    def __init__(self) -> None:
        self._avail: tuple[bool, str] | None = None  # cached availability

    def available(self) -> tuple[bool, str]:
        if self._avail is not None:
            return self._avail
        if not _SCRIPT.is_file():
            self._avail = (False, f"R script missing at {_SCRIPT}")
            return self._avail
        cmd = _rscript_cmd() + ["-e", "suppressMessages(library(triplex)); cat('OK')"]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except Exception as exc:  # noqa: BLE001
            self._avail = (False, f"Rscript not runnable: {exc}")
            return self._avail
        if "OK" in (res.stdout or ""):
            self._avail = (True, "")
        else:
            tail = (res.stderr or "").strip().splitlines()[-1:] or [""]
            self._avail = (False, f"triplex R package not loadable: {tail[0]}")
        return self._avail

    def param_specs(self) -> list[dict[str, Any]]:
        return [
            {"key": "min_score", "label": "Min alignment score", "type": "int",
             "default": 15, "min": 1, "max": 100, "step": 1,
             "help": "Minimum triplex alignment score to report. "
                     "Higher = only stronger, better-paired triplexes."},
            {"key": "p_value", "label": "Max p-value", "type": "number",
             "default": 0.05, "min": 0.0, "max": 1.0, "step": 0.01,
             "help": "Significance cutoff. Only triplexes with p-value below this are kept "
                     "(lower = more conservative)."},
            {"key": "min_len", "label": "Min triplex length", "type": "int",
             "default": 6, "min": 3, "max": 50, "step": 1,
             "help": "Shortest triplex (bases) to consider."},
            {"key": "max_len", "label": "Max triplex length", "type": "int",
             "default": 25, "min": 5, "max": 200, "step": 1,
             "help": "Longest triplex (bases) to consider."},
        ]

    def result_fields(self) -> list[dict[str, Any]]:
        return [
            {"key": "n_triplex", "label": "Triplexes", "kind": "int",
             "help": "Number of intramolecular triplex (H-DNA) patterns found in the sequence."},
            {"key": "max_score", "label": "Best score", "kind": "number",
             "help": "Highest triplex alignment score among the hits."},
            {"key": "min_pvalue", "label": "Min p-value", "kind": "number",
             "help": "Smallest (most significant) p-value among the hits."},
            {"key": "best_type", "label": "Isoform", "kind": "category",
             "help": "Structural isoform of the top hit (parallel/antiparallel × strand family)."},
            {"key": "has_triplex", "label": "Has triplex", "kind": "bool",
             "help": "Whether any significant triplex was found."},
        ]

    def score(self, seqs: list[Seq], params: dict[str, Any]) -> dict[str, dict[str, Any]]:
        ok, _ = self.available()
        if not ok or not seqs:
            return {}

        def _val(key: str, default: float) -> str:
            v = params.get(key, default)
            try:
                return str(float(v))
            except (TypeError, ValueError):
                return str(default)

        tmp = tempfile.mkdtemp(prefix="triplexR_")
        try:
            infile = os.path.join(tmp, "in.tsv")
            ids_in: list[str] = []
            with open(infile, "w") as fh:
                for s in seqs:
                    dna = s.dna
                    if not dna:
                        continue
                    ids_in.append(str(s.id))
                    fh.write(f"{s.id}\t{dna}\n")
            if not ids_in:
                return {}

            cmd = _rscript_cmd() + [
                str(_SCRIPT), infile,
                _val("min_score", 15), _val("p_value", 0.05),
                _val("min_len", 6), _val("max_len", 25),
            ]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            except subprocess.TimeoutExpired:
                return {}
            if res.returncode != 0 and not res.stdout:
                return {}

            out: dict[str, dict[str, Any]] = {}
            for line in (res.stdout or "").splitlines():
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 5 or cols[0] == "id":
                    continue
                rid = cols[0]
                try:
                    n = int(cols[1])
                except ValueError:
                    continue

                def _opt_float(x: str):
                    return None if x in ("NA", "") else float(x)

                if n <= 0:
                    out[rid] = {
                        "n_triplex": 0, "max_score": None, "min_pvalue": None,
                        "best_type": "—", "has_triplex": False,
                    }
                    continue
                try:
                    ty = int(cols[4])
                except ValueError:
                    ty = -1
                out[rid] = {
                    "n_triplex": n,
                    "max_score": _opt_float(cols[2]),
                    "min_pvalue": _opt_float(cols[3]),
                    "best_type": _TYPE_LABELS.get(ty, str(ty)),
                    "has_triplex": True,
                }
            return out
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
