"""值层（6 张表，全部挂 revision_id 真外键，页面无关，带 version 乐观锁）。

- metric_value        行 × 字段 × 维度（矩阵：目标定义 / 平台目标 / 系统&零部件目标）
- form_value          逻辑域 × 字段（单值表单：基本信息 / 开发策划主表 / 整车参数）
- form_row            逻辑域 × 行 JSON（逐行表单：调校策划 / 节点 / 工作阶段 / 支撑文件…）
- vehicle_source      车型列（基础车 / 竞品，非 self）
- note                备注 / 说明 + 附件（逻辑域 note_key，row_key 默认 ''）
- vehicle_part_choice 车型部件选择（引用结构行，真外键）

寻址语义（不要混用）：
- metric_value.dim_key = 矩阵列维度（'self' / 车型列 vehicle_source.id / 阶段列…）；
- form_value.sub_key / form_row.sub_key = project 整页版本线内的子项目归属（sub_project.id；非子项目为 ''）。
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, JSONType, utcnow


class _Versioned:
    """乐观锁列：更新带 version 条件，影响 0 行 → 409。"""

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class MetricValue(_Versioned, Base):
    __tablename__ = "metric_value"
    __table_args__ = (
        UniqueConstraint("revision_id", "row_id", "field_key", "dim_key"),
        Index("ix_metric_value_revision_row", "revision_id", "row_id"),
        Index("ix_metric_value_revision_dim", "revision_id", "dim_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("revision.id", ondelete="CASCADE"), nullable=False)
    row_id: Mapped[str] = mapped_column(ForeignKey("structure_row.id", ondelete="CASCADE"), nullable=False)
    field_key: Mapped[str] = mapped_column(String(64), nullable=False, default="value")
    dim_key: Mapped[str] = mapped_column(String(128), nullable=False, default="self")
    value_form: Mapped[str | None] = mapped_column(String(16))  # plain / range / lte / gte / formula…
    num_min: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    num_max: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    text_value: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(32))


class FormValue(_Versioned, Base):
    __tablename__ = "form_value"
    __table_args__ = (
        UniqueConstraint("revision_id", "form_key", "sub_key", "field_key"),
        Index("ix_form_value_scan", "revision_id", "form_key", "sub_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("revision.id", ondelete="CASCADE"), nullable=False)
    form_key: Mapped[str] = mapped_column(String(64), nullable=False)
    sub_key: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    field_key: Mapped[str] = mapped_column(String(64), nullable=False)
    value_text: Mapped[str | None] = mapped_column(Text)  # 保真文本
    num_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))  # 可查询数值，可与 value_text 同时有值


class FormRow(_Versioned, Base):
    __tablename__ = "form_row"
    __table_args__ = (
        UniqueConstraint("revision_id", "form_key", "sub_key", "row_key"),
        Index("ix_form_row_scan", "revision_id", "form_key", "sub_key", "sort_no"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("revision.id", ondelete="CASCADE"), nullable=False)
    form_key: Mapped[str] = mapped_column(String(64), nullable=False)
    sub_key: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    row_key: Mapped[str] = mapped_column(String(64), nullable=False)
    sort_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    data: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)


class VehicleSource(_Versioned, Base):
    __tablename__ = "vehicle_source"
    __table_args__ = (
        UniqueConstraint("revision_id", "role", "seq"),
        Index("ix_vehicle_source_revision_role", "revision_id", "role"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("revision.id", ondelete="CASCADE"), nullable=False)
    # basic / other_basic / core_competitor / market_competitor / other_competitor（self 列不落库，隐式为修订所属 scope）
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    vehicle_id: Mapped[str | None] = mapped_column(ForeignKey("vehicle_ref.id", ondelete="SET NULL"))
    attachment_id: Mapped[str | None] = mapped_column(ForeignKey("attachment.id", ondelete="SET NULL"))


class Note(_Versioned, Base):
    __tablename__ = "note"
    __table_args__ = (
        UniqueConstraint("revision_id", "note_key", "row_key"),
        Index("ix_note_revision_key", "revision_id", "note_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("revision.id", ondelete="CASCADE"), nullable=False)
    note_key: Mapped[str] = mapped_column(String(64), nullable=False)
    row_key: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    content: Mapped[str | None] = mapped_column(Text)
    attachment_id: Mapped[str | None] = mapped_column(ForeignKey("attachment.id", ondelete="SET NULL"))


class VehiclePartChoice(_Versioned, Base):
    __tablename__ = "vehicle_part_choice"
    __table_args__ = (
        UniqueConstraint("revision_id", "sub_project_id", "module_key", "row_id"),
        Index("ix_vehicle_part_choice_revision_sub", "revision_id", "sub_project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("revision.id", ondelete="CASCADE"), nullable=False)
    sub_project_id: Mapped[str] = mapped_column(ForeignKey("sub_project.id", ondelete="CASCADE"), nullable=False)
    module_key: Mapped[str] = mapped_column(String(64), nullable=False)
    row_id: Mapped[str] = mapped_column(ForeignKey("structure_row.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
