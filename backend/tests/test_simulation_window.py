"""模拟时窗筛选 + 风流候选受理单 端到端验收。

场景（与需求一致）：
1. 给 H18 和相邻站 J18 各送一组风流（含 H18 窗外 10 点以后的数据）；
2. 筛选 08–10 点候选并发首次开始（sim_x8，当前峰值 14）；
3. H18 补报 09 点风速 19，时窗出现两个完整版本；
4. 打开原请求核对：运行回执不被补报改写、重按开始只有一轮实际模拟；
5. 未开始的 sim_y2 进入待确认，等待复确认时原请求不能开新一轮；
6. 复确认后无论沿用原候选还是采用新候选，实际采用的风和流都属于同一候选。

运行：backend/.venv/bin/python tests/test_simulation_window.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
PYTHON = BACKEND / ".venv" / "bin" / "python"
PORT = 8123
BASE = f"http://127.0.0.1:{PORT}"

DAY = "2026-12-03"
START = "08:00"
END = "10:00"


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        BASE + urllib.parse.quote(path, safe="/?=&"), data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def check(label: str, cond: bool, extra: str = "") -> None:
    if cond:
        print(f"  PASS {label}")
    else:
        print(f"  FAIL {label} {extra}")
        raise SystemExit(1)


def send_wind(station: str, speed: str, moment: str) -> int:
    status, result = call("POST", "/api/meteorological_obs", {"values": {
        "观测站点": station, "风速读数": speed, "风向数据": "北10°",
        "观测时间": moment, "备注说明": "验收数据",
    }})
    check(f"登记海气 {station} {moment} {speed}", status == 200 and result.get("ok"), str(result))
    return result["entry"]["id"]


def send_current(station: str, speed: str, moment: str) -> int:
    status, result = call("POST", "/api/current_measure", {"values": {
        "测量站点": station, "流速数据": speed, "流向数据": "东90°",
        "测量时间": moment, "备注说明": "验收数据",
    }})
    check(f"登记海流 {station} {moment} {speed}", status == 200 and result.get("ok"), str(result))
    return result["entry"]["id"]


def create_sim(theme: str) -> dict:
    status, result = call("POST", "/api/simulation-window/simulations", {"values": {
        "模拟主题": theme, "模型类型": "ROMS区域海洋模式", "操作人": "马模型",
        "站点": "H18", "日期": DAY, "开始": START, "结束": END,
    }})
    check(f"凭候选发起 {theme}", status == 200 and result.get("ok"), str(result))
    return result["entry"]


def candidate() -> dict:
    status, result = call(
        "GET",
        f"/api/simulation-window/candidates?站点=H18&日期={DAY}&开始={START}&结束={END}",
    )
    check("筛选风流候选", status == 200, str(result))
    return result


def start(sim_id: int) -> dict:
    status, result = call("POST", f"/api/simulation-window/simulations/{sim_id}/start")
    check(f"开始模拟 {sim_id}", status == 200 and result.get("ok"), str(result))
    return result


def detail(sim_id: int) -> dict:
    status, result = call("GET", f"/api/simulation-window/simulations/{sim_id}")
    check(f"打开原任务 {sim_id}", status == 200, str(result))
    return result


def wind_ids(receipt_rows: list[dict]) -> list[int]:
    return [row["id"] for row in receipt_rows]


def main() -> None:
    # ── 1. 给 H18 和相邻站各送一组风流 ─────────────────────
    print("== 1. 登记风流数据 ==")
    w1 = send_wind("H18", "12m/s", f"{DAY} 08:10")
    w2 = send_wind("H18", "14m/s", f"{DAY} 08:50")
    send_wind("H18", "20m/s", f"{DAY} 10:30")          # 本地 10 点以后，不纳入
    c1 = send_current("H18", "0.4m/s", f"{DAY} 08:20")
    c2 = send_current("H18", "0.5m/s", f"{DAY} 09:10")
    send_wind("J18", "30m/s", f"{DAY} 09:00")          # 隔壁站 09 点，不纳入
    send_current("J18", "0.9m/s", f"{DAY} 09:00")

    # ── 2. 筛选 08–10 点候选 ──────────────────────────────
    print("== 2. 筛选 08-10 点候选 ==")
    cand = candidate()
    check("候选资料完整", cand["完整"] is True)
    check("候选风速峰值为 14", cand["风速峰值"] == 14.0, str(cand["风速峰值"]))
    check("候选风来源行 2 行", cand["风记录数"] == 2, str(cand["风记录数"]))
    check("候选流来源行 2 行", cand["流记录数"] == 2, str(cand["流记录数"]))
    check("候选不含 10 点以后数据", all("10:30" not in r["观测时间"] for r in cand["风来源行"]))
    check("候选不含隔壁站 30m/s", all(r["风速读数"] != "30m/s" for r in cand["风来源行"]))
    v1 = cand["版本"]

    # ── 3. 发起 sim_x8 / sim_y2 并首次开始 sim_x8 ─────────
    print("== 3. 凭候选发起并首次开始 ==")
    sim_x8 = create_sim("sim_x8")
    sim_y2 = create_sim("sim_y2")
    x8_id, y2_id = sim_x8["id"], sim_y2["id"]
    check("sim_x8 状态待模拟", sim_x8["status"] == "待模拟")
    check("受理单待开始", sim_x8["风流受理单"]["状态"] == "待开始")
    check("受理单峰值 14", sim_x8["风流受理单"]["风速峰值"] == 14.0)
    check("受理单绑定 v1", sim_x8["风流受理单"]["绑定版本"] == v1)

    first = start(x8_id)
    check("首次开始已受理", first["started"] is True)
    check("运行回执状态", first["回执"]["状态"] == "运行")
    check("实际峰值 14", first["回执"]["实际采用"]["实际峰值"] == 14.0)
    check("实际风来源行来自 v1", wind_ids(first["回执"]["实际采用"]["风来源行"]) == [w1, w2])
    check("实际流来源行来自 v1", wind_ids(first["回执"]["实际采用"]["流来源行"]) == [c1, c2])

    # ── 4. H18 补报 09 点风速 19，时窗出现两个完整版本 ─────
    print("== 4. 补报后打开原请求 ==")
    w3 = send_wind("H18", "19m/s", f"{DAY} 09:00")
    cand2 = candidate()
    check("补报后当前峰值 19", cand2["风速峰值"] == 19.0, str(cand2["风速峰值"]))
    check("补报后出现新版本", cand2["版本"] != v1)
    check("新版本仍不含隔壁站 30", cand2["风速峰值"] != 30.0)

    x8_detail = detail(x8_id)
    receipt = x8_detail["受理单"]
    check("原任务回执仍为运行", receipt["状态"] == "运行")
    check("原任务实际峰值仍是 14", receipt["实际采用"]["实际峰值"] == 14.0)
    check("原任务来源行未被补报改写", wind_ids(receipt["实际采用"]["风来源行"]) == [w1, w2])
    check("详情给出当前候选峰值 19", x8_detail["当前候选"]["风速峰值"] == 19.0)
    check("详情显示两个版本", x8_detail["当前候选"]["版本"] != receipt["绑定版本"])

    again = start(x8_id)
    check("重按开始只有一轮", again["started"] is False)
    check("重按开始回执仍运行", again["回执"]["状态"] == "运行")
    check("重按开始实际峰值仍 14", again["回执"]["实际采用"]["实际峰值"] == 14.0)
    status, generic = call("POST", f"/api/model_simulation/{x8_id}/actions", {"action": "开始模拟"})
    check("通用动作也不重复开轮", status == 200 and generic.get("ok") and generic["entry"]["status"] == "模拟中", str(generic))

    # ── 5. 未开始的 sim_y2 进入待确认，复确认前不能开新一轮 ──
    print("== 5. 待确认与复确认 ==")
    blocked = start(y2_id)
    check("补报后开始被拦截", blocked["started"] is False)
    check("回执待确认", blocked["回执"]["状态"] == "待确认")
    check("待确认给出新峰值 19", blocked["回执"]["当前风速峰值"] == 19.0)
    check("拦截后仍是待模拟", blocked["entry"]["status"] == "待模拟")
    retry = start(y2_id)
    check("等待复确认时原请求不能再开", retry["started"] is False and retry["entry"]["status"] == "待模拟")
    status, generic = call("POST", f"/api/model_simulation/{y2_id}/actions", {"action": "开始模拟"})
    check("通用动作同样被拦截", status == 200 and not generic.get("ok") and generic["entry"] is None or generic.get("entry", {}).get("status") == "待模拟", str(generic))

    y2_detail = detail(y2_id)
    check("详情显示不能直接开始", y2_detail["能否直接开始"] is False)
    check("详情提示复确认", "复确认" in y2_detail["提示"])

    status, confirmed = call("POST", f"/api/simulation-window/simulations/{y2_id}/confirm", {"choice": "bound"})
    check("复确认沿用原候选", status == 200 and confirmed.get("ok"), str(confirmed))
    y2_started = start(y2_id)
    check("复确认后可开始", y2_started["started"] is True)
    adopt = y2_started["回执"]["实际采用"]
    check("沿用原候选实际峰值 14", adopt["实际峰值"] == 14.0)
    check("沿用原候选风源行属于 v1", wind_ids(adopt["风来源行"]) == [w1, w2])
    check("沿用原候选流源行属于 v1", wind_ids(adopt["流来源行"]) == [c1, c2])
    check("采用版本与绑定版本一致", adopt["采用版本"] == y2_started["回执"]["绑定版本"])

    # ── 6. 采用新候选：峰值与来源行同属新版本 ──────────────
    print("== 6. 采用新候选 ==")
    sim_z3 = create_sim("sim_z3")
    z3_id = sim_z3["id"]
    check("sim_z3 绑定 v2 峰值 19", sim_z3["风流受理单"]["风速峰值"] == 19.0)
    w4 = send_wind("H18", "22m/s", f"{DAY} 09:30")
    blocked_z3 = start(z3_id)
    check("再次补报后 z3 待确认", blocked_z3["回执"]["状态"] == "待确认")
    status, confirmed = call("POST", f"/api/simulation-window/simulations/{z3_id}/confirm", {"choice": "new"})
    check("复确认采用新候选", status == 200 and confirmed.get("ok"), str(confirmed))
    z3_started = start(z3_id)
    check("采用新候选后可开始", z3_started["started"] is True)
    adopt = z3_started["回执"]["实际采用"]
    check("新候选实际峰值 22", adopt["实际峰值"] == 22.0)
    check("新候选风源行含全部补报", wind_ids(adopt["风来源行"]) == [w1, w2, w3, w4])
    check("新候选流源行未混配", wind_ids(adopt["流来源行"]) == [c1, c2])
    check("新候选采用版本即当前版本", adopt["采用版本"] == candidate()["版本"])

    # ── 7. 资料不完整不能受理 ─────────────────────────────
    print("== 7. 边界校验 ==")
    send_wind("K18", "5m/s", f"{DAY} 08:00")
    status, result = call(
        "GET",
        f"/api/simulation-window/candidates?站点=K18&日期={DAY}&开始={START}&结束={END}",
    )
    check("只有风的候选不完整", status == 200 and result["完整"] is False)
    status, result = call("POST", "/api/simulation-window/simulations", {"values": {
        "模拟主题": "sim_k9", "模型类型": "ROMS区域海洋模式",
        "站点": "K18", "日期": DAY, "开始": START, "结束": END,
    }})
    check("资料不完整不受理", status == 200 and result.get("ok") is False)
    status, result = call("GET", "/api/simulation-window/candidates?站点=H18&日期=2026-13-01&开始=08:00&结束=10:00")
    check("非法日期被拒绝", status == 400)

    status, listing = call("GET", "/api/model_simulation?keyword=sim_x8")
    row = next((r for r in listing["items"] if r["id"] == x8_id), None)
    check("列表展示受理单状态", row is not None and row.get("_link_受理单") == "运行", str(row))

    print("\n全部验收通过")


if __name__ == "__main__":
    tmpdir = tempfile.mkdtemp(prefix="sim_window_")
    env = dict(os.environ, WORKBENCH_DB=str(Path(tmpdir) / "test.sqlite3"))
    server = subprocess.Popen(
        [str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=BACKEND, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(BASE + "/api/health", timeout=2) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.5)
        else:
            print("后端未能在 30 秒内就绪")
            sys.exit(1)
        main()
    finally:
        server.terminate()
        server.wait(timeout=10)
