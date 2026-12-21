"""结构层（接口 / JSON 驱动，3 张表）：structure_module / structure_row / structure_field。

- owner_key = platform.id（平台结构 / 平台自定义行）或 '__system__'（体系指标目录）或 sub_project.id（子项目自定义指标）；
- structure_row.attrs 保存接口行原始 JSON（查询/渲染时投影回接口形态）；
- structure_field 的 auto_label / auto_unit 是接口基线（同步覆盖），label_override / unit_override 是本地覆盖（同步不动）；
  读取显示名 / 单位用 COALESCE(label_override, auto_label) / COALESCE(unit_override, auto_unit)。
"""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, JSONType


class StructureModule(Base):
    __tablename__ = "structure_module"
    __table_args__ = (UniqueConstraint("owner_key", "module_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(64), nullable=False)
    platform_id: Mapped[str | None] = mapped_column(ForeignKey("platform.id", ondelete="SET NULL"))
    module_key: Mapped[str] = mapped_column(String(64), nullable=False)
    module_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    section_fields: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    group_keys: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    columns: Mapped[object | None] = mapped_column(JSONType, nullable=True)
    meta: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    sort_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class StructureRow(Base):
    __tablename__ = "structure_row"
    __table_args__ = (
        UniqueConstraint("owner_key", "module_key", "section_key", "row_key"),
        Index("ix_structure_row_lookup", "owner_key", "module_key", "section_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # platform（接口同步行）/ system（体系指标目录）/ local（运行期自定义指标等）
    catalog_source: Mapped[str] = mapped_column(String(16), nullable=False, default="local")
    platform_id: Mapped[str | None] = mapped_column(ForeignKey("platform.id", ondelete="CASCADE"))
    module_key: Mapped[str] = mapped_column(String(64), nullable=False)
    section_key: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    row_key: Mapped[str] = mapped_column(String(300), nullable=False)
    attrs: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    catalog_version: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class StructureField(Base):
    __tablename__ = "structure_field"
    __table_args__ = (UniqueConstraint("owner_key", "module_key", "field_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(64), nullable=False)
    module_key: Mapped[str] = mapped_column(String(64), nullable=False)
    field_key: Mapped[str] = mapped_column(String(64), nullable=False)
    auto_label: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    auto_unit: Mapped[str | None] = mapped_column(String(32))
    label_override: Mapped[str | None] = mapped_column(String(128))
    unit_override: Mapped[str | None] = mapped_column(String(32))
    value_type: Mapped[str] = mapped_column(String(16), nullable=False, default="text")
    direction: Mapped[str | None] = mapped_column(String(8))  # min / max / range
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
