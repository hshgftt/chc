"""版本管控请求模型。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

OwnerType = Literal["platform", "project", "sub_project"]


class VersionCreateIn(BaseModel):
    owner_type: OwnerType
    owner_id: int
    scope: str
    reason: str | None = None
    # True = 复制式升版（归档后活跃版保留上一版内容）；默认清空式（归档后活跃版清空）
    inherit_prev: bool = False


class VersionReasonIn(BaseModel):
    owner_type: OwnerType
    owner_id: int
    scope: str
    reason: str = Field(default="")
