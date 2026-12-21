"""版本 / 审批 / 权限 / 提醒请求模型（v2：revision 一等实体 + approval + scope_member + reminder_rule）。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ScopeType = Literal["platform", "project", "sub_project"]


class RevisionSubmitIn(BaseModel):
    reason: str | None = None
    submit_comment: str | None = None
    domain_key: str = ""


class RevisionRestoreIn(BaseModel):
    from_revision_id: str
    refs_mode: Literal["pinned", "follow_latest"] = "pinned"


class RefModeIn(BaseModel):
    mode: Literal["follow_latest", "pinned"]
    ref_revision_id: str | None = None


class ApprovalDecisionIn(BaseModel):
    comment: str | None = None


class MemberAssignIn(BaseModel):
    scope_type: ScopeType
    scope_id: str
    user_id: str
    role: Literal["owner", "editor", "approver", "viewer"]
    domain_key: str = ""


class ReminderRuleIn(BaseModel):
    scope_type: ScopeType | None = None
    scope_id: str | None = None
    remind_type: Literal["node_due", "task_due", "approval_pending"]
    advance_days: list[int] = Field(default_factory=lambda: [3, 1])
    recipients: dict = Field(default_factory=lambda: {"roles": ["owner", "editor"]})
    enabled: bool = True


class ReminderRuleUpdateIn(BaseModel):
    scope_type: ScopeType | None = None
    scope_id: str | None = None
    remind_type: Literal["node_due", "task_due", "approval_pending"] | None = None
    advance_days: list[int] | None = None
    recipients: dict | None = None
    enabled: bool | None = None
