"""公众宣教领域服务：发布时接收影像公开取用单，按受众生成可见资料。

发布需要一张处于授权状态的影像公开取用单；受众必须落在单子的开放范围内。
发布成功会写出可追查的发布回执（发布回执编号、所用取用单、当时授权摘要、
可见素材），后续下架时按回执定位受影响的发布。

没有绑定取用单的文字宣教资料是纯文字资料，保留原来的发布状态，不额外加锁。
"""
from __future__ import annotations

from app.services import image_access_order as access
from app.services.base import BaseModuleService
from app.store import store

# 发布回执台账：不属于示例业务模块，只用来保证回执号唯一和可追查。
RECEIPT_MODULE = "publication_receipt"


class PublicEducationService(BaseModuleService):
    MODULE = "public_education"
    ENTITY = "宣教资料"
    OPERATION_TERM = "发布资料"
    ACTION_HOLD = None
    LIST_FIELDS = ["资料名称", "宣教主题", "目标受众", "资料形式", "发布日期",
                   "制作人", "使用次数", "备注说明"]
    # 其它模块写入的发布回执字段，列表与导出时一并回显。
    EXTRA_FILTER_FIELDS = ["发布回执", "影像公开取用单", "影像编号", "可见素材"]
    REQUIRED_FIELDS = ["资料名称", "宣教主题", "目标受众"]
    STATUS_ORDER = ["制作中", "已发布", "已下架", "待更新"]
    ACTION_RULES = {"发布资料": "已发布", "下架资料": "已下架", "更新内容": "待更新"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id, action, values=None, audience=None, order_code=None):
        # 每个分支自己开事务：发布需要一个跨模块的写事务，不能再被基类
        # 的外层 store.edit 包住（嵌套写事务会互锁）。
        return self._run_action(entry_id, action, values or {}, audience, order_code)

    def _run_action(self, entry_id, action, values=None, audience=None, order_code=None):
        values = values or {}
        audience = str(values.get("受众") or audience or "").strip() or None
        order_code = str(values.get("影像公开取用单") or order_code or "").strip() or None

        if action == "发布资料":
            return self._publish(entry_id, audience, order_code)
        if action == "下架资料":
            return self._unpublish(entry_id)
        if action == "更新内容":
            return self._update(entry_id, values, audience, order_code)

        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档", None
            target = self.ACTION_RULES.get(action)
            if target is None:
                return None, f"动作「{action}」不属于{self.MODULE}可执行范围", None
            entry["status"] = target
            entry["pending"] = True
            return entry, f"{self.ENTITY}已{action}", None

    def _publish(self, entry_id, audience, order_code):
        with store.edit(self.MODULE, access.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档", None

            # 未绑定取用单的文字资料保持原有发布流程，不因影像规则被拦。
            if not order_code:
                # 之前绑定过影像的资料不能借“不填单子”绕开撤销后的核验。
                bound = entry.get("影像公开取用单")
                if bound:
                    current = access.find_by_code(str(bound))
                    own_audience = str(entry.get("目标受众") or "")
                    if not access.audience_in_scope(current, own_audience):
                        receipt = {
                            "发布回执": self._next_receipt_no(),
                            "资料名称": entry.get("资料名称"),
                            "目标受众": own_audience,
                            "影像公开取用单": bound,
                            "授权摘要": access.signature(current),
                            "发布成立": False,
                            "原因": "资料原先绑定的取用单已失效，需重新提交授权单",
                            "仍可采用的素材": access.related_active_materials(
                                current, own_audience) or "同一条影像下暂无仍可采用的授权素材",
                        }
                        return None, receipt["原因"], receipt
                if entry.get("status") == "已下架":
                    return None, "资料已下架，请先更新内容后重新发布", None
                entry["status"] = "已发布"
                entry["pending"] = True
                entry["发布回执"] = self._next_receipt_no()
                receipt = {
                    "发布回执": entry["发布回执"],
                    "资料名称": entry.get("资料名称"),
                    "目标受众": entry.get("目标受众"),
                    "影像公开取用单": None,
                    "可见素材": "纯文字资料，无影像素材",
                    "发布成立": True,
                }
                return entry, "宣教资料已发布（纯文字资料）", receipt

            order = access.find_by_code(order_code)
            if order is None:
                return None, f"影像公开取用单「{order_code}」不存在", None
            if not access.audience_in_scope(order, audience or ""):
                # 回执里必须同时给出“发布是否成立”和“仍可采用的素材”，
                # 编辑才能不换单子地改用同一条影像下仍获授权的素材。
                materials = access.related_active_materials(order, audience or "")
                if not materials:
                    materials = access.available_materials(
                        str(entry.get("影像编号") or ""), audience or "")
                receipt = {
                    "发布回执": self._next_receipt_no(),
                    "资料名称": entry.get("资料名称"),
                    "目标受众": audience,
                    "影像公开取用单": order_code,
                    "授权摘要": access.signature(order),
                    "发布成立": False,
                    "原因": (
                        "该受众不在本取用单的开放范围内，或授权已被撤销"
                    ),
                    "仍可采用的素材": materials or "同一条影像下暂无仍可采用的授权素材",
                }
                return None, receipt["原因"], receipt
            # 受众一致性与资料本身的目标受众也必须一致，避免拿内训单发公众页。
            if str(entry.get("目标受众") or "") != str(audience or ""):
                return None, (
                    f"资料受众「{entry.get('目标受众')}」与本次发布受众「{audience}」不一致"
                ), None

            view = access.audience_view(order, audience)
            if entry.get("status") == "已下架":
                return None, "资料已下架，请先更新内容后重新发布", None
            entry["status"] = "已发布"
            entry["pending"] = False
            entry["影像公开取用单"] = order.get("影像公开取用单")
            entry["影像编号"] = order.get("影像编号")
            entry["可见素材"] = view.get("素材") or view.get("影像编号")
            receipt = self._receipt(entry, order, view, audience)
            entry["发布回执"] = receipt["发布回执"]
            return entry, f"宣教资料已面向{audience}发布", receipt

    def _unpublish(self, entry_id):
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档", None
            if entry.get("status") != "已发布":
                return None, f"只有已发布的资料才能下架，当前状态：{entry.get('status')}", None
            # 回执号取本模块自己的唯一号；台账里的失败草稿不会占用资料上的回执号。
            receipt_code = self._next_receipt_no()
            entry["status"] = "已下架"
            entry["pending"] = True
            receipt = {
                "发布回执": receipt_code,
                "资料名称": entry.get("资料名称"),
                "目标受众": entry.get("目标受众"),
                "影像公开取用单": entry.get("影像公开取用单"),
                "可见素材": entry.get("可见素材"),
                "发布成立": False,
                "发布状态": "已下架",
            }
            entry["发布回执"] = receipt_code
            return entry, f"宣教资料已下架（回执 {receipt_code}）", receipt

    def _update(self, entry_id, values, audience, order_code):
        with store.edit(self.MODULE, access.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档", None
            if order_code:
                order = access.find_by_code(order_code)
                if order is None:
                    return None, f"影像公开取用单「{order_code}」不存在", None
                if not access.audience_in_scope(order, audience or ""):
                    return None, "新公开规则下该受众无权取用此影像素材，更新未提交", None
                entry["影像公开取用单"] = order.get("影像公开取用单")
                entry["影像编号"] = order.get("影像编号")
            # 更新内容会退出发布态，重新发布时按最新公开规则再核验。
            entry["status"] = "待更新"
            entry["pending"] = True
            return entry, "宣教资料已转入待更新", None

    def _receipt(self, entry, order, view, audience):
        return {
            "发布回执": self._next_receipt_no(),
            "资料名称": entry.get("资料名称"),
            "目标受众": audience,
            "影像公开取用单": order.get("影像公开取用单"),
            "授权摘要": access.signature(order),
            "开放范围": order.get("开放范围"),
            "可见素材": view.get("素材") or view.get("影像编号"),
            "素材类型": view.get("素材类型"),
            "发布成立": True,
        }

    def _next_receipt_no(self):
        numbers = []
        for source in (self.MODULE, RECEIPT_MODULE):
            for row in store.rows(source):
                code = str(row.get("发布回执", ""))
                if code.startswith("PUB-") and code[len("PUB-"):].isdigit():
                    numbers.append(int(code[len("PUB-"):]))
        return f"PUB-{max(numbers, default=0) + 1:04d}"

    def record_receipt(self, receipt: dict | None) -> dict | None:
        """每笔发布尝试都进回执台账（成功和未成立都有），
        这样两个编辑的失败回执不会各自占用同一个回执号。"""
        if not receipt:
            return receipt
        code = str(receipt.get("发布回执") or "") or "PUB-DRAFT"
        receipt = {**receipt, "发布回执": code}
        with store.edit(RECEIPT_MODULE):
            rows = store.rows(RECEIPT_MODULE)
            rows.append({
                "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
                **receipt,
            })
        return receipt
