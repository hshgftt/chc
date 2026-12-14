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


class VersionReasonIn(BaseModel):
    reason: str = Field(default="")
