"""版本管控：通用快照版本表（data_version）。

与旧版「活跃版存原表 + 历史版存快照表 + version 列互斥」不同，这里把两件事彻底分开：
- 工作区（matrix_cell / dataset_record / catalog_item / target_entity 等）永远只存当前编辑态；
- 每次升版把工作区按「业务域 scope」整份冻结成一条不可变快照，版本号在 scope 内递增。

定位键：(owner_type, owner_id, scope, version)。
scope 是业务域（platform.basic / platform.target / platform.system_target / target.definition / planning），
不是页面；页面改版不影响历史版本。
"""
from __future__ import annotations

from sqlalchemy import Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, JSONType, TimestampMixin


class DataVersion(Base, TimestampMixin):
    __tablename__ = "data_version"
    __table_args__ = (
        UniqueConstraint("owner_type", "owner_id", "scope", "version", name="uq_data_version_pos"),
        Index("ix_data_version_owner", "owner_type", "owner_id", "scope", "version"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_type: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(String(48), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 升版原因：首发版（V1）可为空，后续版本必填
    reason: Mapped[str | None] = mapped_column(Text)
    # 快照内容：与该业务域「保存入参」同构，恢复时直接回放保存逻辑
    payload: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
