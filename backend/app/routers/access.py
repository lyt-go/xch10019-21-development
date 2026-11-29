"""影像公开取用单与宣教发布的专用入口。

固定路径的路由必须比通用 `/{module}` 路由先注册，否则会被动态路径抢先匹配，
因此这个路由在 `ROUTERS` 里排在资源路由之前。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException

from app.schemas import ActionResult, EntryPayload
from app.services import image_access_order as access
from app.services.public_education import PublicEducationService
from app.store import store

router = APIRouter(prefix="/api", tags=["影像公开取用"])

education_service = PublicEducationService()


def _flat_values(body: dict[str, Any] | None) -> dict[str, Any]:
    """同时接受 {values:{...}} 与把业务字段放在顶层的写法。"""
    body = body or {}
    values: dict[str, Any] = dict(body.get("values") or {})
    for key, value in body.items():
        if key not in ("values", "remark") and value is not None:
            values.setdefault(key, value)
    if body.get("remark") is not None:
        values.setdefault("备注说明", body["remark"])
    return values


@router.post("/image_access_order", response_model=ActionResult)
def create_order(payload: dict[str, Any] | None = Body(default=None)) -> ActionResult:
    values = _flat_values(payload)
    order, missing = access.create_order(values)
    if missing:
        return ActionResult(ok=False, message=f"缺少或无法核验字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="影像公开取用单已授权", entry=order)


@router.post("/image_access_order/{order_id}/actions", response_model=ActionResult)
def order_action(order_id: int, payload: dict[str, Any] | None = Body(default=None)) -> ActionResult:
    body = payload or {}
    values = _flat_values(body)
    action = str(body.get("action") or values.pop("action", "") or "").strip()
    if action in ("撤销公开", "撤销公众许可", "撤销公开许可", "撤销授权", "revoke"):
        order, message = access.revoke(order_id)
        return ActionResult(ok=order is not None, message=message, entry=order)
    if action in ("重新授权", "恢复授权", "restore"):
        order, message = access.reauthorize(order_id)
        return ActionResult(ok=order is not None, message=message, entry=order)
    if action in ("收紧公开范围", "调整公开范围", "收紧授权", "scope", "adjust_scope"):
        scope = str(values.get("开放范围") or body.get("scope") or body.get("remark") or "").strip()
        order, message = access.tighten_scope(order_id, scope)
        return ActionResult(ok=order is not None, message=message, entry=order)
    return ActionResult(
        ok=False,
        message=f"动作「{action}」不属于影像公开取用单可执行范围",
    )


@router.post("/image_access_order/{order_id}/revoke", response_model=ActionResult)
def revoke_order(order_id: int) -> ActionResult:
    order, message = access.revoke(order_id)
    return ActionResult(ok=order is not None, message=message, entry=order)


@router.post("/image_access_order/{order_id}/restore", response_model=ActionResult)
def restore_order(order_id: int) -> ActionResult:
    order, message = access.reauthorize(order_id)
    return ActionResult(ok=order is not None, message=message, entry=order)


@router.post("/image_access_order/{order_id}/scope", response_model=ActionResult)
def scope_order(order_id: int, payload: dict[str, Any] | None = Body(default=None)) -> ActionResult:
    body = payload or {}
    scope = str(body.get("开放范围") or body.get("scope") or body.get("value") or "").strip()
    order, message = access.tighten_scope(order_id, scope)
    return ActionResult(ok=order is not None, message=message, entry=order)


@router.get("/image_access_order/{order_id}/audience/{audience}", response_model=dict)
def order_audience_view(order_id: int, audience: str) -> dict[str, Any]:
    order = access.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"影像公开取用单 {order_id} 不存在")
    return access.audience_view(order, audience)


@router.get("/image_access_order/by-code/{code}/audience/{audience}", response_model=dict)
def order_audience_view_by_code(code: str, audience: str) -> dict[str, Any]:
    order = access.find_by_code(code)
    if order is None:
        raise HTTPException(status_code=404, detail=f"影像公开取用单 {code} 不存在")
    return access.audience_view(order, audience)


@router.get("/image_access_order/{order_id}/affected", response_model=dict)
def order_affected(order_id: int) -> dict[str, Any]:
    """从取用单定位受影响的发布，下架前先看清面。"""
    order = access.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"影像公开取用单 {order_id} 不存在")
    return {
        "影像公开取用单": order.get("影像公开取用单"),
        "affected": access.affected_publications(order.get("影像公开取用单")),
    }


@router.post("/photo_archive/{entry_id}/access_orders", response_model=ActionResult)
def create_order_from_photo(entry_id: int, payload: dict[str, Any] | None = Body(default=None)) -> ActionResult:
    """从影像档案新增影像公开取用单，编辑按开放范围取用适合的素材。"""
    body = payload or {}
    values = _flat_values(body)
    order_body = {**dict(body.get("values") or {}), **{k: v for k, v in body.items() if k != "values"}}
    photo = store.find("photo_archive", entry_id)
    if photo is None:
        return ActionResult(ok=False, message=f"影像记录 {entry_id} 不存在或已归档")
    if photo.get("status") != "已归档":
        return ActionResult(
            ok=False, message="影像尚未归档，不能新增公开取用单，请先整理归档")
    path = str(photo.get("存储路径") or "")
    values.setdefault("存储路径", path)
    values.setdefault("影像编号", access.image_code_from_path(path))
    if not values.get("影像编号"):
        return ActionResult(ok=False, message="影像存储路径无法得到影像编号，请手工填写影像编号")
    values.setdefault("所属影像档案", entry_id)
    kind = str(photo.get("影像类型") or "")
    values.setdefault("素材类型", "派生图" if ("派生" in kind or "裁剪" in kind) else "原片")
    if not values.get("所属原片") and values.get("素材类型") == "派生图":
        # 派生图从档案的标签/备注里追所属原片（只按明确写出的原片编号匹配）。
        text = f"{photo.get('标签信息') or ''}/{photo.get('备注说明') or ''}"
        values.setdefault("所属原片", access.parent_from_tags(text, values["影像编号"]))
    values.setdefault("取用编辑", body.get("取用编辑") or body.get("editor"))
    order, missing = access.create_order(values, body=order_body)
    if missing:
        return ActionResult(ok=False, message=f"缺少或无法核验字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="影像公开取用单已授权", entry=order)


@router.post("/public_education/{entry_id}/publish", response_model=ActionResult)
def publish_education(entry_id: int, payload: dict[str, Any] | None = Body(default=None)) -> ActionResult:
    return _publish(entry_id, payload)


@router.post("/public_education/{entry_id}/unpublish", response_model=ActionResult)
def unpublish_education(entry_id: int) -> ActionResult:
    entry, message, receipt = education_service.run_action(entry_id, "下架资料")
    return ActionResult(ok=entry is not None, message=message, entry=entry, receipt=receipt)


@router.post("/public_education/{entry_id}/actions", response_model=ActionResult)
def education_action(entry_id: int, payload: dict[str, Any] | None = Body(default=None)) -> ActionResult:
    body = payload or {}
    values = _flat_values(body)
    action = str(body.get("action") or values.pop("action", "") or "").strip()
    audience = str(body.get("audience") or values.get("受众") or "").strip() or None
    order = str(body.get("order") or values.get("影像公开取用单") or "").strip() or None
    entry, message, receipt = education_service.run_action(
        entry_id, action, values=values, audience=audience, order_code=order)
    if action == "发布资料":
        receipt = education_service.record_receipt(receipt)
    return ActionResult(ok=entry is not None, message=message, entry=entry, receipt=receipt)


@router.get("/public_education/receipts/{code}", response_model=dict)
def receipt_lookup(code: str) -> dict[str, Any]:
    """按发布回执定位受影响的发布，下架时用回执号就能找到。"""
    rows = [row for row in store.rows("public_education") if row.get("发布回执") == code]
    ledger = [row for row in store.rows("publication_receipt") if row.get("发布回执") == code]
    if not rows and not ledger:
        raise HTTPException(status_code=404, detail=f"发布回执 {code} 不存在")
    return {"发布回执": code, "publications": rows, "receipt": ledger[0] if ledger else None}


@router.get("/public_education/affected", response_model=dict)
def affected_publications(order: str) -> dict[str, Any]:
    return {
        "影像公开取用单": order,
        "affected": access.affected_publications(order),
    }


def _publish(entry_id: int, payload: dict[str, Any] | None) -> ActionResult:
    body = payload or {}
    values = _flat_values(body)
    audience = str(body.get("audience") or values.get("受众") or "").strip() or None
    order = str(body.get("order") or values.get("影像公开取用单") or "").strip() or None
    entry, message, receipt = education_service.run_action(
        entry_id, "发布资料", values=values, audience=audience, order_code=order)
    receipt = education_service.record_receipt(receipt)
    return ActionResult(ok=entry is not None, message=message, entry=entry, receipt=receipt)
