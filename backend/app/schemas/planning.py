"""开发策划页请求模型（只做输入校验；存储走 dataset_record 通用层）。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..constants import IMPROVEMENT_DIRECTIONS

VEHICLE_PARAM_FLOAT_FIELDS = (
    "wheelbase", "track_width", "front_axle_load", "rear_axle_load", "design_mass",
    "front_axle_ratio", "cg_height", "cg_y", "iyy", "izz", "ydi", "pdi",
    "rear_steering_max_angle", "accel_0_100", "ev_range",
)
VEHICLE_PARAM_TEXT_FIELDS = (
    "steering_supplier", "steering_type", "rear_steering_supplier", "rear_steering_type",
    "energy_type", "drive_type", "front_mount_layout", "front_mount_type",
    "front_hydraulic_mount_position", "rear_mount_layout", "rear_mount_type",
    "rear_hydraulic_mount_position",
)


class VehicleParamIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    wheelbase: float | None = None
    track_width: float | None = None
    front_axle_load: float | None = None
    rear_axle_load: float | None = None
    design_mass: float | None = None
    front_axle_ratio: float | None = None
    cg_height: float | None = None
    cg_y: float | None = None
    iyy: float | None = None
    izz: float | None = None
    ydi: float | None = None
    pdi: float | None = None
    steering_supplier: str | None = None
    steering_type: str | None = None
    rear_steering_supplier: str | None = None
    rear_steering_type: str | None = None
    rear_steering_max_angle: float | None = None
    energy_type: str | None = None
    drive_type: str | None = None
    accel_0_100: float | None = None
    ev_range: float | None = None
    front_mount_layout: str | None = None
    front_mount_type: str | None = None
    front_hydraulic_mount_position: str | None = None
    rear_mount_layout: str | None = None
    rear_mount_type: str | None = None
    rear_hydraulic_mount_position: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_empty(cls, data):
        if not isinstance(data, dict):
            return data
        data = dict(data)
        for f in VEHICLE_PARAM_FLOAT_FIELDS:
            if f in data and data[f] in ("", "null", "undefined", "NaN"):
                data[f] = None
        for f in VEHICLE_PARAM_TEXT_FIELDS:
            if f in data and data[f] == "":
                data[f] = None
        return data


class ProjectIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str | None = None
    name: str = ""
    brand: str | None = None
    series: str | None = None
    is_export: bool | None = None
    sales_regions: list[str] = Field(default_factory=list)
    product_director: str | None = None
    rd_manager: str | None = None
    project_supervisor: str | None = None
    performance_supervisor: str | None = None
    platform_id: int | None = None
    project_type: str | None = None
    project_type_note: str | None = None
    change_points: str | None = None
    improvement: dict = Field(default_factory=dict)
    background: str | None = None
    driving_style: str | None = None
    market_position: str | None = None

    @model_validator(mode="after")
    def _check_improvement(self):
        imp = self.improvement or {}
        has = imp.get("has")
        directions = imp.get("directions") or []
        if has is True:
            invalid = [d for d in directions if d not in IMPROVEMENT_DIRECTIONS]
            if invalid:
                raise ValueError(f"性能提升点方向不合法：{invalid}")
            if not directions:
                raise ValueError("性能提升点选择「有」时至少勾选一个方向")
        return self


class TuningResultIn(BaseModel):
    mode: Literal["new", "borrow", "same_as", "other"] | None = None
    borrow_project_code: str | None = None
    borrow_sub_project_id: int | None = None
    same_as_sub_project_id: int | None = None
    other_note: str | None = None
    attachments: list[dict] = Field(default_factory=list)


class TuningPlanIn(BaseModel):
    kind: Literal["damper", "spring_stabilizer", "tire", "steering"]
    damper_type: str | None = None
    supplier: str | None = None
    spring_type: str | None = None
    spring_supplier: str | None = None
    stabilizer_type: str | None = None
    stabilizer_supplier: str | None = None
    tire_front_model: str | None = None
    tire_front_supplier: str | None = None
    tire_rear_model: str | None = None
    tire_rear_supplier: str | None = None
    steering_model: str | None = None
    steering_hw_supplier: str | None = None
    steering_sw_supplier: str | None = None
    result: TuningResultIn = Field(default_factory=TuningResultIn)
    logic: str | None = None

    @model_validator(mode="after")
    def _check_other_note(self):
        r = self.result
        if r.mode == "other" and not (r.other_note or "").strip():
            raise ValueError("调校策划结果选择「其它」时必须填写补充说明")
        return self


class StageCell(BaseModel):
    state: Literal["yes", "no", "same_as"] | None = None
    ref: int | None = None


class NodeCell(BaseModel):
    state: Literal["date", "same_as", "na"] | None = None
    date: str | None = None
    ref: int | None = None


class WorkStageIn(BaseModel):
    category: str | None = None
    stages: dict[str, StageCell] = Field(default_factory=dict)


class ProjectNodeIn(BaseModel):
    nodes: dict[str, NodeCell] = Field(default_factory=dict)


class ProcessControlIn(BaseModel):
    stage_code: str
    category: str | None = None
    items: dict[str, StageCell] = Field(default_factory=dict)


class SubProjectIn(BaseModel):
    id: int | None = None
    name: str
    platform_id: int | None = None
    front_suspension: str | None = None
    rear_suspension: str | None = None
    vehicle_param: VehicleParamIn = Field(default_factory=VehicleParamIn)
    tuning_plans: list[TuningPlanIn] = Field(default_factory=list)
    work_stage: WorkStageIn | None = None
    project_node: ProjectNodeIn | None = None
    process_controls: list[ProcessControlIn] = Field(default_factory=list)


class SupportFileIn(BaseModel):
    file_type: str | None = None
    file_no: str | None = None
    file_name: str | None = None
    attachment: dict | None = None


class PlanningSaveIn(BaseModel):
    project: ProjectIn
    sub_projects: list[SubProjectIn] = Field(default_factory=list)
    support_files: list[SupportFileIn] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_sub_projects(self):
        names: set[str] = set()
        for sp in self.sub_projects:
            name = (sp.name or "").strip()
            if not name:
                raise ValueError("子项目名称不能为空")
            if name in names:
                raise ValueError(f"子项目名称重复：{name}")
            names.add(name)
        return self
