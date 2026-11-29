"""影像公开取用单：让宣教发布能按开放范围取用合适的影像素材。

一张取用单绑定一条影像档案，记录开放范围（公开 / 内训 / 课题组内部 /
受限）、目标受众、素材类型（原片 / 派生图）和所属原片。编辑从影像档案
新增取用单，档案员可以收紧范围或撤销授权。

关键约束：
- 公众受众不能取用研究组原片，也看不到原片的存储位置；研究组成员只读
  查看原始影像。
- 派生图按自己的开放范围独立核验，只能追查所属原片，不能因为文件名相似
  就自动继承原片授权。
- 调整公开规则只能收紧，不能放宽；撤销后新提交一律无权取用。
"""
from __future__ import annotations

import hashlib
import json

from app.store import store

MODULE = "image_access_order"
ENTITY = "影像公开取用单"

SCOPE_RANK = {"公开": 0, "内训": 1, "课题组内部": 2, "受限": 3}
VALID_SCOPES = set(SCOPE_RANK)
PUBLIC_AUDIENCE = "公众"
INTERNAL_AUDIENCES = {"内训", "研究组"}
MATERIAL_TYPES = {"原片", "派生图"}
STATUS_ORDER = ["已授权", "已撤销"]
HOLD_FIELDS = [
    "影像公开取用单", "影像编号", "素材类型", "所属原片", "开放范围",
    "目标受众", "取用编辑", "归档员", "存储路径", "取用说明", "备注说明",
]


def normalize_scope(scope: str) -> str:
    """开放范围以公开规则为准；传入受众名「公众」时等同于「公开」。"""
    text = str(scope or "").strip()
    return "公开" if text == "公众" else text


def is_public(audience: str) -> bool:
    return str(audience) == PUBLIC_AUDIENCE


def is_internal(audience: str) -> bool:
    return str(audience) in INTERNAL_AUDIENCES


def orders() -> list[dict]:
    return store.rows(MODULE)


def get_order(order_id: int) -> dict | None:
    return next((row for row in orders() if row.get("id") == order_id), None)


def find_by_code(code: str | None) -> dict | None:
    if not code:
        return None
    return next((row for row in orders() if row.get("影像公开取用单") == code), None)


def find_active_for_image(image: str, audience: str | None = None) -> list[dict]:
    rows = [row for row in orders()
            if row.get("status") == "已授权" and row.get("影像编号") == image]
    if audience is not None:
        rows = [row for row in rows if row.get("目标受众") == audience]
    return rows


def next_code() -> str:
    numbers = []
    for row in orders():
        code = str(row.get("影像公开取用单", ""))
        if not code.startswith("IMG-AUTH-"):
            continue
        suffix = code[len("IMG-AUTH-"):]
        if suffix.isdigit():
            numbers.append(int(suffix))
    return f"IMG-AUTH-{max(numbers, default=0) + 1:03d}"


def is_live(order: dict | None) -> bool:
    return order is not None and order.get("status") == "已授权"


def audience_in_scope(order: dict, audience: str) -> bool:
    """受众权限核对：授权状态、受众匹配、开放范围与素材级别逐项检查。

    公众渠道只能使用派生素材，原片即使开放范围写得很宽也不放行；内训/
    研究组可以用到比“内训”更宽或相等的范围。范围按独立核验，不参考文件名。
    """
    if not is_live(order):
        return False
    scope = str(order.get("开放范围") or "")
    material = str(order.get("素材类型") or "派生图")
    if scope not in SCOPE_RANK or material not in MATERIAL_TYPES:
        return False
    if is_public(audience):
        if str(order.get("目标受众") or "") != PUBLIC_AUDIENCE:
            return False
        # 公众只拿得到“公开”范围下的派生素材：范围一旦收紧到内训及以下，
        # 即使原片文件名很像也不放行；原片永远不进入公众渠道。
        return material == "派生图" and scope == "公开"
    if is_internal(audience):
        # 内训受众（含研究组）可以用到“内训”及更宽范围的授权单，
        # 例如同一张裁剪图先给内训页、研究组再只读核对原片。
        return SCOPE_RANK[scope] <= SCOPE_RANK["内训"]
    return False


def audience_view(order: dict, audience: str) -> dict:
    """按受众生成可见素材：公众看不到原片和存储位置，研究组只读原片。"""
    if not audience_in_scope(order, audience):
        return {
            "audience": audience,
            "granted": False,
            "reason": "该受众不在本取用单的开放范围内，或授权已被撤销",
        }
    view = {
        "audience": audience,
        "granted": True,
        "影像公开取用单": order.get("影像公开取用单"),
        "影像编号": order.get("影像编号"),
        "素材类型": order.get("素材类型"),
        "开放范围": order.get("开放范围"),
        "取用说明": order.get("取用说明"),
        "public_scope_verified": str(order.get("开放范围")) == "公开",
    }
    if is_public(audience):
        # 派生图可追查所属原片编号，但原片本体与原始存储路径全部遮蔽。
        view["原片"] = None
        view["存储路径"] = None
        view["所属原片编号"] = order.get("所属原片") or None
        view["说明"] = "公众仅可使用本单放行的派生素材；原片及其存储位置不对公众开放。"
    else:
        view["原片"] = order.get("所属原片") or order.get("影像编号")
        view["存储路径"] = order.get("存储路径")
        view["权限"] = "只读查看原始影像"
    return view


def signature(order: dict | None) -> str:
    """回执摘要：让编辑核对发布用的是哪一版授权。"""
    if order is None:
        return ""
    payload = {key: order.get(key) for key in
               ("影像公开取用单", "影像编号", "所属原片", "开放范围",
                "目标受众", "素材类型", "status")}
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def _missing_order_fields(values: dict, body: dict | None = None) -> list[str]:
    body = body or {}
    if not str(values.get("影像编号") or "").strip():
        return ["影像编号"]
    if not str(values.get("开放范围") or body.get("开放范围") or body.get("scope") or "").strip():
        return ["开放范围"]
    if not str(values.get("目标受众") or body.get("目标受众") or body.get("audience") or "").strip():
        return ["目标受众"]
    return []


def _normalize(values: dict, body: dict | None = None) -> dict:
    """把业务字段落到正式列名上（同时兼容 values 嵌套和顶层字段写法）。"""
    merged = {**dict(body or {}), **values}
    order = {}
    for field in HOLD_FIELDS:
        order[field] = merged.get(field)
    order["素材类型"] = str(merged.get("素材类型") or merged.get("material") or "派生图").strip() or "派生图"
    order["开放范围"] = str(merged.get("开放范围") or merged.get("scope") or "").strip()
    order["目标受众"] = str(merged.get("目标受众") or merged.get("audience") or "").strip()
    order["影像编号"] = str(merged.get("影像编号") or merged.get("image") or "").strip()
    return order


def create_order(values: dict, body: dict | None = None) -> tuple[dict | None, list[str]]:
    body = body or {}
    missing = _missing_order_fields(values, body)
    if missing:
        return None, missing
    scope = normalize_scope(values.get("开放范围") or body.get("开放范围") or body.get("scope"))
    if scope not in VALID_SCOPES:
        return None, ["开放范围"]
    if str(values.get("素材类型") or "派生图") not in MATERIAL_TYPES:
        return None, ["素材类型"]
    audience = str(values.get("目标受众") or body.get("目标受众") or body.get("audience") or "").strip()
    if is_public(audience) and str(values.get("素材类型") or "派生图") == "原片":
        return None, ["公众受众不能直接取用研究组原片"]
    with store.edit(MODULE):
        rows = orders()
        order = _normalize(values, body)
        # 顶层写法也要落到正式字段上，回显与后续核验都和 values 写法一致。
        order["开放范围"] = scope
        order["目标受众"] = audience
        order["影像编号"] = str(order.get("影像编号") or "").strip() or str(
            body.get("影像编号") or "").strip()
        order["id"] = max((int(row.get("id", 0)) for row in rows), default=0) + 1
        order["影像公开取用单"] = str(values.get("影像公开取用单") or "").strip() or next_code()
        if any(row.get("影像公开取用单") == order["影像公开取用单"] for row in rows):
            return None, ["影像公开取用单已存在"]
        order["status"] = "已授权"
        order["pending"] = True
        order["abnormal"] = False
        rows.append(order)
        return order, []


def tighten_scope(order_id: int, scope: str) -> tuple[dict | None, str]:
    """调整公开规则：只允许收紧或保持，不允许放宽。"""
    with store.edit("image_access_order"):
        order = get_order(order_id)
        if order is None:
            return None, f"取用单 {order_id} 不存在"
        if order.get("status") != "已授权":
            return None, "取用单已撤销，不能调整开放范围"
        new = str(scope or "").strip()
        new = normalize_scope(new)
        if new not in VALID_SCOPES:
            return None, f"未知的公开范围：{scope}"
        current = str(order.get("开放范围", ""))
        if SCOPE_RANK[new] < SCOPE_RANK.get(current, 99):
            return None, f"只能收紧公开范围，不能从「{current}」放宽到「{new}」"
        if new == current:
            return order, "公开范围未变化"
        order["开放范围"] = new
        order["pending"] = True
        return order, f"取用单公开范围已收紧为「{new}」"


def revoke(order_id: int) -> tuple[dict | None, str]:
    with store.edit("image_access_order"):
        order = get_order(order_id)
        if order is None:
            return None, f"取用单 {order_id} 不存在"
        if order.get("status") == "已撤销":
            return order, "取用单已是撤销状态"
        order["status"] = "已撤销"
        order["pending"] = True
        return order, "取用单公开许可已撤销"


def reauthorize(order_id: int) -> tuple[dict | None, str]:
    with store.edit("image_access_order"):
        order = get_order(order_id)
        if order is None:
            return None, f"取用单 {order_id} 不存在"
        if order.get("status") == "已授权":
            return order, "取用单已是授权状态"
        order["status"] = "已授权"
        order["pending"] = True
        return order, "取用单已重新授权"


def available_materials(image: str, audience: str) -> list[dict]:
    """发布失败时告诉编辑：同一条影像还有哪些仍可采用的素材。

    只列授权仍在、受众匹配、范围足够的单子；不会因为文件名相似而把别的
    影像算进来——这里严格按影像编号和所属原片编号匹配。
    """
    materials = []
    for row in orders():
        if not audience_in_scope(row, audience):
            continue
        if row.get("影像编号") != image:
            continue
        materials.append({
            "影像公开取用单": row.get("影像公开取用单"),
            "影像编号": row.get("影像编号"),
            "素材类型": row.get("素材类型"),
            "开放范围": row.get("开放范围"),
            "目标受众": row.get("目标受众"),
        })
    return materials


def related_active_materials(order: dict | None, audience: str) -> list[dict]:
    """以取用单为线索，找到同一裁剪/所属原片下仍可采用的素材。

    失败回执里的“仍可采用的素材”也走这里：既看本裁剪自己的其它授权单，
    也看用户明确指出的所属原片编号，不做文件名相似推断。
    """
    if order is None:
        return []
    codes = {str(order.get("影像编号") or ""), str(order.get("所属原片") or "")}
    codes.discard("")
    return [
        material
        for code in sorted(codes)
        for material in available_materials(code, audience)
    ]


def affected_publications(code: str | None) -> list[dict]:
    """从取用单反查受影响的发布，下架时按发布回执定位。"""
    if not code:
        return []
    return [
        {
            "id": row.get("id"),
            "发布回执": row.get("发布回执"),
            "资料名称": row.get("资料名称"),
            "目标受众": row.get("目标受众"),
            "status": row.get("status"),
            "可见素材": row.get("可见素材"),
        }
        for row in store.rows("public_education")
        if row.get("影像公开取用单") == code
    ]


def image_code_from_path(path: str) -> str | None:
    """从已归档存储路径推导影像编号；只认后缀前的文件名，不按相似度猜。"""
    name = str(path or "").strip().rsplit("/", 1)[-1]
    if not name:
        return None
    return name.rsplit(".", 1)[0] or None


def parent_from_tags(tags: str | None, image: str | None = None) -> str | None:
    """从标签/备注里找明确写出的原片编号（如 IMG-1001）；找不到留空，不猜。"""
    import re
    text = str(tags or "")
    for raw in re.findall(r"IMG-[A-Za-z0-9]+", text):
        if raw != image and "-C" not in raw.upper():
            return raw
    return None
