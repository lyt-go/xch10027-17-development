"""模型模拟领域服务：整合海流和海气数据，运行海洋数值模型并输出模拟结果。

模拟时窗筛选：模型员按站点+时窗筛选风流候选（只取选中站在时窗内的
海气/海流行），凭风流候选受理单发起模拟。补报使时窗出现新版本时，
开始动作保持幂等且等待复确认，一次实际开始只采用同一候选的风和流。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store

WINDOW_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WINDOW_TIME = re.compile(r"^(\d{1,2})(?::(\d{2}))?(?::(\d{2}))?$")
MOMENT = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:[T\s](\d{1,2}):(\d{2})(?::(\d{2}))?)?")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _normalize_time(text: Any) -> str | None:
    """把 8 / 08:00 / 08:00:00 之类的时间写法归一成 HH:MM。"""
    match = WINDOW_TIME.match(str(text or "").strip())
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def _moment_of(raw: Any) -> tuple[str | None, str | None]:
    """从观测/测量时间中拆出 (日期, HH:MM)；只有日期没有时刻时时刻为 None。"""
    match = MOMENT.match(str(raw or "").strip())
    if not match:
        return None, None
    day = match.group(1)
    if match.group(2) is None:
        return day, None
    return day, f"{int(match.group(2)):02d}:{match.group(3)}"


def _num(raw: Any) -> float:
    match = NUMBER.search(str(raw or ""))
    return float(match.group(0)) if match else 0.0


class ModelSimulationService(BaseModuleService):
    MODULE = "model_simulation"
    ENTITY = "模拟记录"
    OPERATION_TERM = "开始模拟"
    ACTION_HOLD = None
    LIST_FIELDS = ["模拟主题", "模型类型", "输入参数", "模拟结果", "验证状态", "操作人", "模拟日期", "备注说明"]
    REQUIRED_FIELDS = ["模拟主题", "模型类型", "输入参数"]
    STATUS_ORDER = ["待模拟", "模拟中", "已提交", "已验证"]
    ACTION_RULES = {"开始模拟": "模拟中", "提交结果": "已提交", "验证结果": "已验证"}
    NEGATIVE_ACTIONS = []

    # ── 模拟时窗筛选 ──────────────────────────────────────

    @staticmethod
    def normalize_window_spec(values: dict[str, Any]) -> tuple[str, str, str, str, str | None]:
        """从请求参数中解析站点与时窗，返回 (站点, 日期, 开始, 结束, 错误)。"""
        window = values.get("时窗") if isinstance(values.get("时窗"), dict) else {}

        def pick(*keys: str) -> str:
            for key in keys:
                raw = values.get(key)
                if raw is not None and str(raw).strip():
                    return str(raw).strip()
                raw = window.get(key)
                if raw is not None and str(raw).strip():
                    return str(raw).strip()
            return ""

        station = pick("站点", "station")
        day = pick("日期", "date")
        start = pick("开始", "start")
        end = pick("结束", "end")
        if not station:
            return "", "", "", "", "缺少站点，无法筛选风流候选"
        if not WINDOW_DATE.match(day):
            return "", "", "", "", "时窗日期需为 YYYY-MM-DD"
        try:
            datetime.strptime(day, "%Y-%m-%d")
        except ValueError:
            return "", "", "", "", "时窗日期不是有效日期"
        start_norm = _normalize_time(start)
        end_norm = _normalize_time(end)
        if start_norm is None or end_norm is None:
            return "", "", "", "", "时窗开始/结束需为 HH:MM"
        if start_norm > end_norm:
            return "", "", "", "", "时窗开始不能晚于结束"
        return station, day, start_norm, end_norm, None

    @staticmethod
    def build_wind_current_candidate(station: str, day: str, start: str, end: str) -> dict[str, Any]:
        """按站点+时窗组装风流候选：只取选中站在时窗内的海气与海流行。"""
        wind_rows = []
        for row in store.rows("meteorological_obs"):
            if row.get("观测站点") != station:
                continue
            rday, rtime = _moment_of(row.get("观测时间"))
            if rday != day or rtime is None or not (start <= rtime <= end):
                continue
            wind_rows.append({
                "id": row.get("id"),
                "观测时间": row.get("观测时间", ""),
                "风速读数": row.get("风速读数", ""),
                "风向数据": row.get("风向数据", ""),
            })
        current_rows = []
        for row in store.rows("current_measure"):
            if row.get("测量站点") != station:
                continue
            rday, rtime = _moment_of(row.get("测量时间"))
            if rday != day or rtime is None or not (start <= rtime <= end):
                continue
            current_rows.append({
                "id": row.get("id"),
                "测量时间": row.get("测量时间", ""),
                "流速数据": row.get("流速数据", ""),
                "流向数据": row.get("流向数据", ""),
            })
        wind_rows.sort(key=lambda r: (str(r["观测时间"]), r["id"] or 0))
        current_rows.sort(key=lambda r: (str(r["测量时间"]), r["id"] or 0))
        peak = max((_num(r["风速读数"]) for r in wind_rows), default=0.0)
        payload = json.dumps(
            {
                "风": [[r["id"], r["观测时间"], r["风速读数"], r["风向数据"]] for r in wind_rows],
                "流": [[r["id"], r["测量时间"], r["流速数据"], r["流向数据"]] for r in current_rows],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        version = "v" + hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]
        return {
            "站点": station,
            "时窗": {"日期": day, "开始": start, "结束": end},
            "版本": version,
            "完整": bool(wind_rows) and bool(current_rows),
            "风速峰值": peak,
            "风记录数": len(wind_rows),
            "流记录数": len(current_rows),
            "风来源行": wind_rows,
            "流来源行": current_rows,
        }

    # ── 凭风流候选受理单发起模拟 ──────────────────────────

    def create_window_simulation(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            return self._create_window_simulation(values)

    def _create_window_simulation(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        station, day, start, end, error = self.normalize_window_spec(values)
        if error:
            return None, error
        theme = str(values.get("模拟主题") or "").strip()
        model = str(values.get("模型类型") or "").strip()
        if not theme or not model:
            return None, "缺少必填字段：模拟主题、模型类型"
        candidate = self.build_wind_current_candidate(station, day, start, end)
        if not candidate["完整"]:
            return None, "时窗内风流资料不完整，无法受理"
        rows = store.rows(self.MODULE)
        entry_id = max((int(row.get("id", 0)) for row in rows), default=0) + 1
        receipt = {
            "受理单号": f"FC-{entry_id:04d}",
            "站点": station,
            "时窗": candidate["时窗"],
            "绑定版本": candidate["版本"],
            "确认版本": candidate["版本"],
            "风速峰值": candidate["风速峰值"],
            "风来源行": candidate["风来源行"],
            "流来源行": candidate["流来源行"],
            "状态": "待开始",
            "实际采用": None,
            "确认历史": [],
        }
        entry = {"id": entry_id}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["输入参数"] = f"风流候选{candidate['版本']}（{station} {day} {start}~{end}）"
        entry["模拟结果"] = entry.get("模拟结果") or "待计算"
        entry["验证状态"] = entry.get("验证状态") or "待验证"
        entry["模拟日期"] = entry.get("模拟日期") or day
        entry["备注说明"] = entry.get("备注说明") or f"凭风流候选受理单{receipt['受理单号']}发起"
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        entry["风流受理单"] = receipt
        rows.append(entry)
        return entry, ""

    # ── 受理单详情：能否直接开始 + 实际采用的精确观测 ──────

    def window_simulation_detail(self, entry_id: int) -> dict[str, Any] | None:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None
        receipt = entry.get("风流受理单")
        detail: dict[str, Any] = {
            "entry": entry,
            "受理单": receipt,
            "当前候选": None,
            "能否直接开始": False,
            "提示": "",
        }
        if not receipt:
            detail["提示"] = "该模拟未绑定风流候选受理单"
            return detail
        window = receipt["时窗"]
        current = self.build_wind_current_candidate(
            receipt["站点"], window["日期"], window["开始"], window["结束"])
        detail["当前候选"] = current
        if entry.get("status") != self.STATUS_ORDER[0]:
            detail["提示"] = "模拟已开始，受理单即运行回执，重复开始不会开启新一轮"
        elif receipt.get("状态") == "待确认":
            detail["提示"] = "时窗资料已补报更新，等待复确认，确认前不能开始"
        elif current["版本"] != receipt.get("确认版本"):
            detail["提示"] = "时窗资料已有新版本，开始前需复确认"
        elif not current["完整"]:
            detail["提示"] = "当前时窗风流资料不完整，不能开始"
        else:
            detail["能否直接开始"] = True
            detail["提示"] = "受理单候选与当前时窗一致，可直接开始"
        return detail

    # ── 守卫式幂等开始 ────────────────────────────────────

    def start_window_simulation(self, entry_id: int) -> tuple[dict[str, Any] | None, str, bool]:
        with store.edit(self.MODULE):
            return self._start_window_simulation(entry_id)

    def _start_window_simulation(self, entry_id: int) -> tuple[dict[str, Any] | None, str, bool]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档", False
        receipt = entry.get("风流受理单")
        if not receipt:
            return None, "该模拟未绑定风流候选受理单，无法按受理单开始", False
        if entry.get("status") != self.STATUS_ORDER[0]:
            return entry, "模拟已开始，本次未重复开启新一轮", False
        if receipt.get("状态") == "待确认":
            return entry, "时窗资料已补报更新，等待复确认，未开启新一轮模拟", False
        window = receipt["时窗"]
        current = self.build_wind_current_candidate(
            receipt["站点"], window["日期"], window["开始"], window["结束"])
        if not current["完整"]:
            return entry, "当前时窗风流资料不完整，无法开始", False
        if current["版本"] != receipt.get("确认版本"):
            receipt["状态"] = "待确认"
            receipt["当前版本"] = current["版本"]
            receipt["当前风速峰值"] = current["风速峰值"]
            return entry, (
                f"时窗资料已补报更新（风速峰值{receipt['风速峰值']}→{current['风速峰值']}），"
                "请复确认后再开始"
            ), False
        # 一次实际开始：风和流整体取自同一绑定候选，不与重新计算的版本混配
        entry["status"] = "模拟中"
        entry["pending"] = True
        entry["模拟结果"] = "模拟计算中"
        receipt["状态"] = "运行"
        receipt["实际采用"] = {
            "采用版本": receipt["绑定版本"],
            "实际峰值": receipt["风速峰值"],
            "风来源行": receipt["风来源行"],
            "流来源行": receipt["流来源行"],
            "开始时间": datetime.now().isoformat(timespec="seconds"),
        }
        return entry, (
            f"已按受理单{receipt['受理单号']}开始模拟，"
            f"实际风速峰值{receipt['风速峰值']}"
        ), True

    # ── 复确认：采用新候选或沿用原候选 ─────────────────────

    def confirm_window_candidate(self, entry_id: int, choice: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            return self._confirm_window_candidate(entry_id, choice)

    def _confirm_window_candidate(self, entry_id: int, choice: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        receipt = entry.get("风流受理单")
        if not receipt:
            return None, "该模拟未绑定风流候选受理单"
        if entry.get("status") != self.STATUS_ORDER[0]:
            return entry, "模拟已开始，无需复确认"
        if receipt.get("状态") != "待确认":
            return entry, "受理单当前无需复确认"
        window = receipt["时窗"]
        current = self.build_wind_current_candidate(
            receipt["站点"], window["日期"], window["开始"], window["结束"])
        if choice == "new":
            if not current["完整"]:
                return entry, "当前时窗风流资料不完整，无法采用新候选"
            receipt["绑定版本"] = current["版本"]
            receipt["风速峰值"] = current["风速峰值"]
            receipt["风来源行"] = current["风来源行"]
            receipt["流来源行"] = current["流来源行"]
            label = "采用新候选"
        else:
            label = "沿用原候选"
        receipt["确认版本"] = current["版本"]
        receipt["状态"] = "待开始"
        receipt.setdefault("确认历史", []).append({
            "选择": label,
            "时间": datetime.now().isoformat(timespec="seconds"),
            "确认时窗口版本": current["版本"],
        })
        return entry, f"已复确认（{label}），可按受理单{receipt['受理单号']}开始"

    # ── 通用骨架接入 ──────────────────────────────────────

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "开始模拟":
            entry = store.find(self.MODULE, entry_id)
            if entry is not None and entry.get("风流受理单"):
                started_entry, message, _started = self._start_window_simulation(entry_id)
                return started_entry, message
        return super()._run_action(entry_id, action)

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            theme = item.get("模拟主题", "")
            stations = CrossModule.stations(store)
            linked = [s.get("站点名称") for s in stations if theme in s.get("站点名称", "")]
            meteo_count = sum(len(CrossModule.meteo_by_station(store, s.get("站点名称", "")))
                              for s in stations if theme in s.get("站点名称", ""))
            item["_linked_stations"] = len(linked)
            item["_meteo_data"] = meteo_count
            receipt = item.get("风流受理单")
            if receipt:
                item["_link_受理单"] = receipt.get("状态", "")
        return items, total

    def cross_module_snapshot(self) -> dict:
        rows = store.rows(self.MODULE)
        verified = len([r for r in rows if r.get("status") == "已验证"])
        return {"model_count": len(rows), "verified": verified}
