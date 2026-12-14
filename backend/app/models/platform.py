"""结构层：从「平台表格结构接口 v2.0」同步下来的平台与模块结构。

三张表：
- platform                平台摘要（列表页/下拉/结构树首屏）
- platform_module         平台下 35 个模块的元信息（列定义、分组键、分区标签）
- platform_structure_row  结构行（只含结构字段，纯数值/目标值不入库）
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, JSONType, TimestampMixin


class Platform(Base, TimestampMixin):
    __tablename__ = "platform"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    platform_type: Mapped[str | None] = mapped_column(String(32))
    has_high_low: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    suspension_row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    powertrain_row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    suspension_schemes: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    powertrain_schemes: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    tabs: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    schema_version: Mapped[str | None] = mapped_column(String(16))
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    modules: Mapped[list["PlatformModule"]] = relationship(
        back_populates="platform", cascade="all, delete-orphan", order_by="PlatformModule.id"
    )


class PlatformModule(Base):
    __tablename__ = "platform_module"
    __table_args__ = (UniqueConstraint("platform_id", "module_key", name="uq_platform_module_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    platform_id: Mapped[int] = mapped_column(
        ForeignKey("platform.id", ondelete="CASCADE"), nullable=False, index=True
    )
    module_key: Mapped[str] = mapped_column(String(64), nullable=False)
    module_name: Mapped[str] = mapped_column(String(100), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    section_fields: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    group_keys: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    columns: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # 分区 key→label 映射、模块级 tabs（若有）等接口附带信息
    meta: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)

    platform: Mapped[Platform] = relationship(back_populates="modules")


class PlatformStructureRow(Base):
    """结构行。

    注意唯一键用 (platform_id, module_key, row_index) 而不是 row_key：
    接口真实数据里 hardpointEvolution 出现过完全相同的两行，用结构键做唯一约束会冲突。
    row_key 保留用于「结构是否变化」的比对。
    """

    __tablename__ = "platform_structure_row"
    __table_args__ = (
        UniqueConstraint("platform_id", "module_key", "row_index", name="uq_structure_row_pos"),
        Index("ix_structure_row_lookup", "platform_id", "module_key", "section_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    platform_id: Mapped[int] = mapped_column(
        ForeignKey("platform.id", ondelete="CASCADE"), nullable=False
    )
    module_key: Mapped[str] = mapped_column(String(64), nullable=False)
    section_key: Mapped[str | None] = mapped_column(String(128))
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    row_key: Mapped[str] = mapped_column(String(500), nullable=False)
    row_data: Mapped[dict] = mapped_column(JSONType, nullable=False)
