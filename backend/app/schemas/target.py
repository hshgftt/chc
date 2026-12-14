"""目标定义请求模型。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EntityRole = Literal["self", "basic", "other_basic", "core_competitor", "market_competitor", "other_competitor"]


class EntityIn(BaseModel):
    key: str  # 前端列标识：已有实体为 "e:<id>"，新增为临时 key
    role: EntityRole
    vehicle_id: int | None = None
    name: str = ""
    sort_order: int = 0


class CellIn(BaseModel):
    raw_value: str | None = ""
    format: str | None = None


class TargetDefinitionIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    market_position: str | None = None
    principles: str | None = None
    data_sources: dict = Field(default_factory=dict)
    attachments: list[dict] = Field(default_factory=list)
    notes: str | None = None


class CustomMetricIn(BaseModel):
    metric_key: str
    dataset: str
    group_code: str | None = None
    name: str
    sort_order: int = 999


class TargetSaveIn(BaseModel):
    definition: TargetDefinitionIn = Field(default_factory=TargetDefinitionIn)
    entities: list[EntityIn] = Field(default_factory=list)
    # dataset -> row_key(metric_key) -> entity_key -> cell
    cells: dict[str, dict[str, dict[str, CellIn]]] = Field(default_factory=dict)
    custom_metrics: list[CustomMetricIn] = Field(default_factory=list)


class BdsFillIn(BaseModel):
    dataset: Literal[
        "target.objective_ride", "target.objective_handling", "target.objective_steering"
    ]
    score: str
