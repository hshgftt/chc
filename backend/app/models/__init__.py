"""v2 模型汇总：22 张表（结构 3 / 版本 2 / 值 6 / 实体账号 6 / 权限审批 2 / 提醒通知 2 / 审计 1）。"""
from .access import Approval, ScopeMember
from .audit import AuditEvent
from .base import Base, JSONType, iso, new_id, utcnow, uuid7
from .entities import Attachment, Platform, Project, SubProject, UserAccount, VehicleRef
from .notify import Notification, ReminderRule
from .revision import Revision, RevisionRef
from .structure import StructureField, StructureModule, StructureRow
from .values import FormRow, FormValue, MetricValue, Note, VehiclePartChoice, VehicleSource

__all__ = [
    "Base",
    "JSONType",
    "new_id",
    "utcnow",
    "iso",
    "uuid7",
    # 结构层
    "StructureModule",
    "StructureRow",
    "StructureField",
    # 版本层
    "Revision",
    "RevisionRef",
    # 值层
    "MetricValue",
    "FormValue",
    "FormRow",
    "VehicleSource",
    "Note",
    "VehiclePartChoice",
    # 实体 / 账号
    "Platform",
    "Project",
    "SubProject",
    "VehicleRef",
    "UserAccount",
    "Attachment",
    # 权限 / 审批
    "ScopeMember",
    "Approval",
    # 提醒 / 通知
    "ReminderRule",
    "Notification",
    # 审计
    "AuditEvent",
]
