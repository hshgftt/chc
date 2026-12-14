"""目录层：体系指标目录 + BDS 预设。

这里只放「不随平台变化」的指标（主观/客观/车辆基本信息字段），是数据不是表字段：
新增或删除指标 = 插删 catalog_item 行，不改表结构。
sub_project_id 为空 = 全局体系指标；非空 = 某子项目自定义目标（metric_key 以 custom_ 开头）。
"""
from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, JSONType, TimestampMixin


class CatalogItem(Base, TimestampMixin):
    __tablename__ = "catalog_item"
    __table_args__ = (
        UniqueConstraint("dataset", "metric_key", "sub_project_id", "platform_id", name="uq_catalog_item_key"),
        Index("ix_catalog_item_dataset", "dataset", "sub_project_id", "platform_id", "sort_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sub_project_id: Mapped[int | None] = mapped_column(
        ForeignKey("sub_project.id", ondelete="CASCADE"), nullable=True
    )
    # 平台级自定义目标（平台目标页新增的悬架/转向目标）；全局体系指标两个 owner 均为空
    platform_id: Mapped[int | None] = mapped_column(
        ForeignKey("platform.id", ondelete="CASCADE"), nullable=True
    )
    # 逻辑数据集编码，如 target.subjective_l1 / target.objective_ride / target.vehicle_basic
    dataset: Mapped[str] = mapped_column(String(80), nullable=False)
    group_code: Mapped[str | None] = mapped_column(String(64))
    group_name: Mapped[str | None] = mapped_column(String(100))
    metric_key: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(32))
    # higher=越大越好 / lower=越小越好（单元格 ≤/≥ 前缀优先于该值）
    direction: Mapped[str] = mapped_column(String(8), default="higher", nullable=False)
    default_format: Mapped[str] = mapped_column(String(16), default="plain", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    meta: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)


class BdsPreset(Base):
    """BDS 分数 → 目标值映射（按数据集）。"""

    __tablename__ = "bds_preset"
    __table_args__ = (UniqueConstraint("dataset", "score", name="uq_bds_preset_score"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[str] = mapped_column(String(80), nullable=False)
    score: Mapped[str] = mapped_column(String(16), nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    values: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
