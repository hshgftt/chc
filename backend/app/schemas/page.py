"""通用页面装配契约（PageView）与批量写请求模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class ColumnOut(BaseModel):
    dim_key: str
    label: str
    role: str | None = None
    sort_no: int = 0
    readonly: bool = False
    source_id: str | None = None


class FieldOut(BaseModel):
    field_key: str
    label: str
    unit: str | None = None
    value_type: str = "text"
    direction: str | None = None
    sort_no: int = 0
    source: str | None = None


class CellOut(BaseModel):
    value_form: str | None = None
    num_min: float | None = None
    num_max: float | None = None
    text_value: str | None = None
    # 乐观锁版本：前端编辑后随 cells 批量提交回传，版本不匹配 → 409 STALE_VERSION
    version: int | None = None
    updated_by: str | None = None
    updated_at: str | None = None


class RowOut(BaseModel):
    row_id: str
    row_key: str
    name: str
    section_key: str = ""
    unit: str | None = None
    direction: str = "higher"
    sort_no: int = 0
    attrs: dict = {}
    values: dict[str, CellOut] = {}
    verdict: str | None = None
    verdict_basis: dict | None = None


class PanelOut(BaseModel):
    key: str
    label: str
    layout: str
    module_key: str | None = None
    editable: bool = True
    columns: list[ColumnOut] = []
    fields: list[FieldOut] = []
    rows: list[RowOut] = []
    row_columns: list[dict] = []
    meta: dict = {}
    hint: str | None = None


class PageView(BaseModel):
    page_key: str
    title: str
    revision: dict
    ref_pin: dict | None = None
    sub_project: dict | None = None
    platform: dict | None = None
    sources: dict = {}
    project_derived: dict = {}
    panels: list[PanelOut] = []
    notes: list[dict] = []
    vehicles: list[dict] = []


# ------------------------------------------------------------------ 写请求
class CellIn(BaseModel):
    row_id: str
    field_key: str = "value"
    dim_key: str = "self"
    value_form: str | None = "plain"
    num_min: float | None = None
    num_max: float | None = None
    text_value: str | None = None
    version: int | None = None


class CellBatchIn(BaseModel):
    items: list[CellIn] = Field(default_factory=list)


class FormValueIn(BaseModel):
    page_key: str | None = None
    section_key: str = ""
    field_key: str
    value_text: str | None = None
    version: int | None = None


class FormBatchIn(BaseModel):
    items: list[FormValueIn] = Field(default_factory=list)


class SourceIn(BaseModel):
    key: str | None = None  # 已有列：e:<vehicle_source.id>（保留 id，供 metric_value.dim_key 引用）
    role: str
    seq: int = 1
    vehicle_id: str | None = None
    attachment_id: str | None = None


class NoteIn(BaseModel):
    note_type: str = "summary"
    row_id: str | None = None
    content: str | None = None
    attachment_id: str | None = None


class RefPinIn(BaseModel):
    ref_revision_id: str | None = None


class BdsFillIn(BaseModel):
    dataset: str
    score: str
