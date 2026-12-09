from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from cobsquay.lineperf.gate import gate_state_for_berth, gate_states_for_all_berths
from cobsquay.lineperf.service import LinePerfService
from cobsquay.routes_auth import require_user

router = APIRouter(prefix="/api/lineperf", tags=["lineperf"])
_svc = LinePerfService()


class SampleBody(BaseModel):
    berth_id: int
    bps: float
    budget_bps: float | None = None
    sample_ref: str | None = None


@router.get("/board")
def board(berth_id: int | None = None, _user=Depends(require_user)):
    return _svc.board(berth_id)


@router.get("/kit")
def kit(berth_id: int | None = None, _user=Depends(require_user)):
    """齐套绿灯面唯一权威投影：与线速板、交割闸同一来源（刀14 甲路径）。"""
    if berth_id is not None:
        return {"kit": gate_state_for_berth(berth_id), "items": [gate_state_for_berth(berth_id)]}
    return {"items": gate_states_for_all_berths()}


@router.post("/sample")
def sample(body: SampleBody, _user=Depends(require_user)):
    return _svc.record_sample(
        berth_id=body.berth_id,
        bps=body.bps,
        budget_bps=body.budget_bps,
        sample_ref=body.sample_ref,
    )
