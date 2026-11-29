"""影像公开取用单的领域服务：查询/导出复用基类，动作走取用单自己的事务。"""
from __future__ import annotations

from app.services import image_access_order as access
from app.services.base import BaseModuleService
from app.services.image_access_order import ENTITY, HOLD_FIELDS, MODULE, STATUS_ORDER


class ImageAccessOrderService(BaseModuleService):
    MODULE = MODULE
    ENTITY = ENTITY
    OPERATION_TERM = "撤销公开"
    ACTION_HOLD = None
    LIST_FIELDS = HOLD_FIELDS
    # 这些列已在 LIST_FIELDS 里，不用再作为额外导出列重复输出。
    EXTRA_FILTER_FIELDS = ["所属影像档案"]
    REQUIRED_FIELDS = ["影像编号", "开放范围", "目标受众"]
    STATUS_ORDER = STATUS_ORDER
    ACTION_RULES = {"撤销公开": "已撤销", "重新授权": "已授权"}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values):
        return access.create_order(values)

    def _run_action(self, entry_id, action, values=None, audience=None, order_code=None):
        values = values or {}
        if action in ("撤销公开", "撤销公众许可", "撤销公开许可", "revoke"):
            order, message = access.revoke(entry_id)
        elif action in ("重新授权", "恢复授权", "restore"):
            order, message = access.reauthorize(entry_id)
        elif action in ("收紧公开范围", "调整公开范围", "scope", "adjust_scope"):
            scope = str(values.get("开放范围") or values.get("scope") or
                        values.get("remark") or "").strip()
            order, message = access.tighten_scope(entry_id, scope)
        else:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围", None
        return order, message, None
