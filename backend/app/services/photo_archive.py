"""影像档案领域服务：登记和归档；原片按受众做只读/遮蔽处理。

影像公开取用单从影像档案新增时引用这里的影像编号；原片本身继续用原有
整理归档流程，取用授权另行记录，不改变原片状态。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PhotoArchiveService(BaseModuleService):
    MODULE = "photo_archive"
    ENTITY = "影像记录"
    OPERATION_TERM = "整理归档"
    ACTION_HOLD = None
    LIST_FIELDS = ["拍摄对象", "拍摄地点", "影像类型", "存储路径", "拍摄时间", "拍摄人", "标签信息", "备注说明"]
    REQUIRED_FIELDS = ["拍摄对象", "拍摄地点", "影像类型"]
    STATUS_ORDER = ["待整理", "已整理", "已归档", "待标注"]
    ACTION_RULES = {"整理归档": "已整理", "添加标签": "已归档", "标注信息": "待标注"}
    NEGATIVE_ACTIONS = []
