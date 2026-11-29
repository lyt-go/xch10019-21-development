"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import access, resource

# 固定路径（取用单/宣教发布）先注册，通用 /{module} 资源路由后注册。
ROUTERS = [access, resource]
