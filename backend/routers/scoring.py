"""
backend/routers/scoring.py
==========================
Sequence-annotation scoring endpoints.

  GET  /api/v1/scoring/tools     — list engines, availability + param schema
  POST /api/v1/scoring/annotate  — score a page of sequences with one engine
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.config import settings
from backend.scoring import Seq, get_tool, get_tools
from backend.models.scoring import (
    ToolInfo, AnnotateRequest, AnnotateResponse,
)

router = APIRouter(tags=["scoring"])


@router.get("/tools", response_model=list[ToolInfo])
def list_tools():
    """List scoring engines with availability and UI parameter schemas."""
    infos: list[ToolInfo] = []
    for t in get_tools():
        ok, reason = t.available()
        infos.append(ToolInfo(
            name=t.name, label=t.label, description=t.description,
            available=ok, reason=reason,
            param_specs=t.param_specs(), result_fields=t.result_fields(),
        ))
    return infos


@router.post("/annotate", response_model=AnnotateResponse)
def annotate(req: AnnotateRequest):
    """Score the supplied sequences (current table page) with one engine."""
    tool = get_tool(req.tool)
    if tool is None:
        raise HTTPException(status_code=404, detail=f"Unknown tool: {req.tool}")

    ok, reason = tool.available()
    if not ok:
        raise HTTPException(status_code=503, detail=f"{tool.label} unavailable: {reason}")

    if not req.sequences:
        raise HTTPException(status_code=400, detail="No sequences supplied")
    if len(req.sequences) > settings.scoring_max_batch:
        raise HTTPException(
            status_code=413,
            detail=f"Too many sequences ({len(req.sequences)}); max {settings.scoring_max_batch} per request",
        )

    seqs: list[Seq] = []
    for s in req.sequences:
        spacer = "" if (s.spacer is None or s.spacer == ".") else s.spacer
        full = s.full_sequence or f"{s.left_arm}{spacer}{s.right_arm}"
        seqs.append(Seq(
            id=s.id, left_arm=s.left_arm or "", right_arm=s.right_arm or "",
            spacer=spacer, arm_length=s.arm_length or 0, full_sequence=full,
        ))

    try:
        results = tool.score(seqs, req.params or {})
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Scoring failed: {exc}")

    return AnnotateResponse(
        tool=tool.name,
        scored=len(results),
        requested=len(req.sequences),
        result_fields=tool.result_fields(),
        results=results,
    )
