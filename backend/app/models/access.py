"""权限与审批（2 张表）：scope_member / approval。

- scope_member：指派编辑 / 审批人 / 只读（scope + domain_key 逻辑域 + 单角色 owner/editor/approver/viewer）；
- approval：每次提交审批一条记录；revision.status 与最新 approval.status 同步（见设计文档 4.1）。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, iso, utcnow


class ScopeMember(Base):
    __tablename__ = "scope_member"
    __table_args__ = (
        UniqueConstraint("scope_type", "scope_id", "domain_key", "user_id"),
        Index("ix_scope_member_lookup", "scope_type", "scope_id", "domain_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)  # platform / project / sub_project
    scope_id: Mapped[str] = mapped_column(String(36), nullable=False)
    domain_key: Mapped[str] = mapped_column(String(64), nullable=False, default="")  # '' = 整个 scope
    user_id: Mapped[str] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # owner / editor / approver / viewer
    created_by: Mapped[str | None] = mapped_column(ForeignKey("user_account.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Approval(Base):
    __tablename__ = "approval"
    __table_args__ = (
        Index("ix_approval_revision", "revision_id", "created_at"),
        Index("ix_approval_status", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("revision.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")  # pending/approved/rejected/cancelled
    submit_comment: Mapped[str | None] = mapped_column(Text)
    decision_comment: Mapped[str | None] = mapped_column(Text)
    submitted_by: Mapped[str | None] = mapped_column(ForeignKey("user_account.id", ondelete="SET NULL"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("user_account.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    def serialize(self) -> dict:
        return {
            "id": self.id,
            "revision_id": self.revision_id,
            "status": self.status,
            "submit_comment": self.submit_comment,
            "decision_comment": self.decision_comment,
            "submitted_by": self.submitted_by,
            "submitted_at": iso(self.submitted_at),
            "decided_by": self.decided_by,
            "decided_at": iso(self.decided_at),
            "created_at": iso(self.created_at),
        }
