"""模拟时窗筛选与风流候选受理单 API。

模型员按站点+时窗筛选风流候选，凭受理单发起模拟；补报产生新版本时
开始动作保持幂等并等待复确认。路径独立于通用资源路由，避免与
/api/{module}/{entry_id} 的动态段冲突。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.services import service_for
from app.services.model_simulation import ModelSimulationService

router = APIRouter(prefix="/api/simulation-window", tags=["模拟时窗"])


def _service() -> ModelSimulationService:
    service = service_for("model_simulation")
    if not isinstance(service, ModelSimulationService):
        raise HTTPException(status_code=500, detail="模型模拟服务未就绪")
    return service


class WindowSimulationPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class ConfirmPayload(BaseModel):
    choice: str | None = None


@router.get("/candidates")
def wind_current_candidates(request: Request) -> dict[str, Any]:
    """筛选风流候选：只取选中站在给定时窗内的海气/海流行。"""
    params = request.query_params
    service = _service()
    station, day, start, end, error = service.normalize_window_spec(dict(params))
    if error:
        raise HTTPException(status_code=400, detail=error)
    return service.build_wind_current_candidate(station, day, start, end)


@router.post("/simulations")
def create_window_simulation(payload: WindowSimulationPayload) -> dict[str, Any]:
    """凭风流候选受理单发起模拟。"""
    service = _service()
    entry, error = service.create_window_simulation(payload.values)
    if error:
        return {"ok": False, "message": error, "entry": None}
    receipt = entry.get("风流受理单", {})
    return {
        "ok": True,
        "message": f"模拟记录已登记，风流候选受理单{receipt.get('受理单号', '')}待开始",
        "entry": entry,
    }


@router.get("/simulations/{entry_id}")
def window_simulation_detail(entry_id: int) -> dict[str, Any]:
    """打开原任务：受理单、当前窗口版本、能否直接开始与实际采用。"""
    service = _service()
    detail = service.window_simulation_detail(entry_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"模拟记录 {entry_id} 不存在或已归档")
    return detail


@router.post("/simulations/{entry_id}/start")
def start_window_simulation(entry_id: int) -> dict[str, Any]:
    """按受理单开始模拟：幂等，等待复确认时不会开启新一轮。"""
    service = _service()
    entry, message, started = service.start_window_simulation(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=message)
    return {
        "ok": True,
        "started": started,
        "message": message,
        "entry": entry,
        "回执": entry.get("风流受理单"),
    }


@router.post("/simulations/{entry_id}/confirm")
def confirm_window_candidate(entry_id: int, payload: ConfirmPayload) -> dict[str, Any]:
    """复确认候选：choice=new 采用新候选，choice=bound 沿用原候选。"""
    service = _service()
    raw = (payload.choice or "").strip()
    aliases = {"new": "new", "采用新候选": "new", "bound": "bound", "沿用原候选": "bound"}
    choice = aliases.get(raw)
    if choice is None:
        raise HTTPException(status_code=400, detail="复确认选择需为 new（采用新候选）或 bound（沿用原候选）")
    entry, message = service.confirm_window_candidate(entry_id, choice)
    if entry is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "entry": entry, "回执": entry.get("风流受理单")}
