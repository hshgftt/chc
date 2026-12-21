"""版本层（2 张表）：revision / revision_ref。

- 版本线 = scope：scope_type ∈ platform / project / sub_project，scope_id 为对应实体 id；
- 每个 scope 同时最多一条 draft 或 pending_review（部分唯一索引 uq_revision_one_draft 兜底）；
- 「当前生效版」= 该 scope status='published' 中 rev_no 最大的一条；历史版 = 其余 published（不存 superseded 状态）；
- revision_ref 引用其它 scope 的已发布版本：草稿 follow_latest 或 pinned，提交审批时冻结。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, iso, utcnow


class Revision(Base):
    __tablename__ = "revision"
    __table_args__ = (
        UniqueConstraint("scope_type", "scope_id", "rev_no"),
        Index(
            "uq_revision_one_draft",
            "scope_type",
            "scope_id",
            unique=True,
            sqlite_where=text("status IN ('draft','pending_review')"),
            postgresql_where=text("status IN ('draft','pending_review')"),
        ),
        Index("ix_revision_scope", "scope_type", "scope_id", "rev_no"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)  # platform / project / sub_project
    scope_id: Mapped[str] = mapped_column(String(36), nullable=False)
    rev_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")  # draft / pending_review / published
    reason: Mapped[str | None] = mapped_column(Text)
    based_on_revision_id: Mapped[str | None] = mapped_column(ForeignKey("revision.id", ondelete="SET NULL"))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("user_account.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    published_by: Mapped[str | None] = mapped_column(ForeignKey("user_account.id", ondelete="SET NULL"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def serialize(self) -> dict:
        return {
            "id": self.id,
            "scope_type": self.scope_type,
            "scope_id": self.scope_id,
            "rev_no": self.rev_no,
            "status": self.status,
            "reason": self.reason,
            "based_on_revision_id": self.based_on_revision_id,
            "created_by": self.created_by,
            "created_at": iso(self.created_at),
            "published_by": self.published_by,
            "published_at": iso(self.published_at),
        }


class RevisionRef(Base):
    __tablename__ = "revision_ref"
    __table_args__ = (
        UniqueConstraint("revision_id", "ref_scope_type", "ref_scope_id"),
        Index("ix_revision_ref_ref_revision", "ref_revision_id"),
        CheckConstraint("(mode = 'pinned') = (ref_revision_id IS NOT NULL)", name="ref_pinned"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("revision.id", ondelete="CASCADE"), nullable=False)
    ref_scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    ref_scope_id: Mapped[str] = mapped_column(String(36), nullable=False)
    ref_revision_id: Mapped[str | None] = mapped_column(ForeignKey("revision.id", ondelete="RESTRICT"))
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="follow_latest")  # follow_latest / pinned
    last_seen_revision_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
