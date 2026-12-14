"""通用数据层：所有「可变结构 / 页面组件可能更换」的数据都落在这两张表里。

1. matrix_cell —— 矩阵单元格（行 × 列）：
   目标定义（指标 × 实体列）、车辆库指标（指标 × 'value'）、
   以及后续的平台目标 / 系统&零部件目标（接口 JSON 给出的结构行 × 列）。
   定位键：(owner_type, owner_id, dataset, row_key, col_key)

2. dataset_record —— 行记录（一行一个 JSON 对象）：
   开发策划页的各类逐行表单（调校策划、支撑文件、整车参数、工作阶段、项目节点、进程管控）
   与目标定义附加信息。定位键：(owner_type, owner_id, dataset, record_key)

约定：
- owner_type ∈ platform / project / sub_project / vehicle；
- owner_id 为多态引用（不建外键），删除主体时由服务层按 (owner_type, owner_id) 级联清理；
- dataset 是「逻辑数据集」而不是页面：一个页面可以由多个 dataset 组成，页面改版不动库。
"""
from __future__ import annotations

from sqlalchemy import Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, JSONType, TimestampMixin


class MatrixCell(Base, TimestampMixin):
    __tablename__ = "matrix_cell"
    __table_args__ = (
        UniqueConstraint("owner_type", "owner_id", "dataset", "row_key", "col_key", name="uq_matrix_cell_pos"),
        Index("ix_matrix_cell_owner", "owner_type", "owner_id", "dataset"),
        Index("ix_matrix_cell_dataset", "dataset", "row_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_type: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset: Mapped[str] = mapped_column(String(80), nullable=False)
    row_key: Mapped[str] = mapped_column(String(200), nullable=False)
    col_key: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    raw_value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # 仅目标定义的本项目列使用：该指标的目标形式（plain/lte/gte/pm/range/formula_gte）
    metric_format: Mapped[str | None] = mapped_column(String(16))


class DatasetRecord(Base, TimestampMixin):
    __tablename__ = "dataset_record"
    __table_args__ = (
        UniqueConstraint("owner_type", "owner_id", "dataset", "record_key", name="uq_dataset_record_pos"),
        Index("ix_dataset_record_owner", "owner_type", "owner_id", "dataset", "sort_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_type: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset: Mapped[str] = mapped_column(String(80), nullable=False)
    record_key: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
