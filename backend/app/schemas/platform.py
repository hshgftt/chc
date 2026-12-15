"""平台开发（基本信息）请求模型。"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PlatformNodeIn(BaseModel):
    name: str = ""
    plan_date: str | None = None
    actual_date: str | None = None


class PlatformInputFileIn(BaseModel):
    file_no: str | None = None
    file_name: str | None = None
    attachment: str | None = None


class PlatformPrinciplesIn(BaseModel):
    modal: str | None = None
    handling: str | None = None
    comfort: str | None = None


class PlatformInputsIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    input_files: list[PlatformInputFileIn] = Field(default_factory=list)
    suspension_schemes: list[str] = Field(default_factory=list)
    powertrain_schemes: list[str] = Field(default_factory=list)
    platform_scheme: str | None = None
    principles: PlatformPrinciplesIn = Field(default_factory=PlatformPrinciplesIn)
    basic_vehicles: list[int] = Field(default_factory=list)
    core_competitors: list[int] = Field(default_factory=list)
    market_competitors: list[int] = Field(default_factory=list)
    other_references: list[int] = Field(default_factory=list)


class PlatformTeamIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    platform_director: str | None = None
    platform_rd_manager: str | None = None
    platform_vd_supervisor: str | None = None
    chassis_platform_supervisor: str | None = None
    chassis_platform_manager: str | None = None


class PlatformBasicIn(BaseModel):
    team: PlatformTeamIn = Field(default_factory=PlatformTeamIn)
    nodes: list[PlatformNodeIn] = Field(default_factory=list)
    inputs: PlatformInputsIn = Field(default_factory=PlatformInputsIn)


class PlatformBasicUpgradeIn(PlatformBasicIn):
    """平台基本信息升版：在保存内容基础上必须填写升版原因。"""

    reason: str = ""
    # True = 复制式升版（归档后活跃版继承上一版内容，不再写入本次提交内容）
    inherit_prev: bool = False


class SystemTargetSaveIn(BaseModel):
    """系统&零部件性能目标保存：dataset -> row_key -> col_key -> 文本值。"""

    cells: dict[str, dict[str, dict[str, str | None]]] = Field(default_factory=dict)
