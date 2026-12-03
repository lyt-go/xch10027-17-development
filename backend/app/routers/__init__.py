"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import resource, analysis, stats, simulation_window

# simulation_window 放在资源路由之前：/api/simulation-window/* 的两段路径
# 会被资源路由的 /api/{module}/{entry_id} 抢先匹配，必须先注册专用路由。
ROUTERS = [simulation_window, resource, analysis, stats]