"""核心实体：车辆库、项目、子项目、目标对比列（实体列）。

只放「身份与关系」字段；可变的表单字段一律进 data.py 的通用数据层（matrix_cell / dataset_record），
这样页面组件调整、平台结构变化都不需要改这里的表结构。
"""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, JSONType, TimestampMixin


class Vehicle(Base, TimestampMixin):
    """竞品/基础车候选车辆库（真实环境对应外部 VD 数据库的车型清单）。"""

    __tablename__ = "vehicle"

    id: Mapped[int] = mapped_column(primary_key=True)
    brand: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    year: Mapped[int | None] = mapped_column(Integer)
    trim: Mapped[str | None] = mapped_column(String(100))
    vin: Mapped[str | None] = mapped_column(String(64))
    full_name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)


class Project(Base, TimestampMixin):
    __tablename__ = "project"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    brand: Mapped[str | None] = mapped_column(String(64))
    series: Mapped[str | None] = mapped_column(String(64))
    is_export: Mapped[bool | None] = mapped_column(Boolean)
    sales_regions: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    product_director: Mapped[str | None] = mapped_column(String(64))
    rd_manager: Mapped[str | None] = mapped_column(String(64))
    project_supervisor: Mapped[str | None] = mapped_column(String(64))
    performance_supervisor: Mapped[str | None] = mapped_column(String(64))
    platform_id: Mapped[int | None] = mapped_column(ForeignKey("platform.id", ondelete="SET NULL"))
    project_type: Mapped[str | None] = mapped_column(String(64))
    project_type_note: Mapped[str | None] = mapped_column(Text)
    change_points: Mapped[str | None] = mapped_column(Text)
    # {"has": true/false/null, "directions": [...], "other": ""}
    improvement: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    background: Mapped[str | None] = mapped_column(Text)
    # 与目标定义页同源：驾驶风格定位是项目级字段
    driving_style: Mapped[str | None] = mapped_column(Text)
    market_position: Mapped[str | None] = mapped_column(String(8))

    sub_projects: Mapped[list["SubProject"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="SubProject.sort_order"
    )


class SubProject(Base, TimestampMixin):
    __tablename__ = "sub_project"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_sub_project_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    platform_id: Mapped[int | None] = mapped_column(ForeignKey("platform.id", ondelete="SET NULL"))
    front_suspension: Mapped[str | None] = mapped_column(String(100))
    rear_suspension: Mapped[str | None] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    project: Mapped[Project] = relationship(back_populates="sub_projects")


class TargetEntity(Base, TimestampMixin):
    """目标定义矩阵的一列：本项目/本平台 / 基础车N / 核心竞品 / 市场竞品N / 其他竞品N。

    owner_type ∈ sub_project / platform；列是数据不是字段：
    增删竞品只是增删这里的行，单元格值在 matrix_cell 里用 col_key=str(entity.id) 关联。
    """

    __tablename__ = "target_entity"
    __table_args__ = (Index("ix_target_entity_owner", "owner_type", "owner_id", "role", "sort_order"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_type: Mapped[str] = mapped_column(String(16), default="sub_project", nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicle.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
