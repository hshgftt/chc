"""提醒与通知（2 张表）：reminder_rule / notification（邮件 outbox）。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, JSONType, iso, utcnow


class ReminderRule(Base):
    __tablename__ = "reminder_rule"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scope_type: Mapped[str | None] = mapped_column(String(16))  # 空 = 全局
    scope_id: Mapped[str | None] = mapped_column(String(36))
    remind_type: Mapped[str] = mapped_column(String(32), nullable=False)  # node_due / task_due / approval_pending
    advance_days: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    recipients: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("user_account.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    def serialize(self) -> dict:
        return {
            "id": self.id,
            "scope_type": self.scope_type,
            "scope_id": self.scope_id,
            "remind_type": self.remind_type,
            "advance_days": self.advance_days or [],
            "recipients": self.recipients or {},
            "enabled": self.enabled,
            "created_at": iso(self.created_at),
        }


class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = (
        UniqueConstraint("biz_key", "recipient_email"),
        Index("ix_notification_status_sched", "status", "scheduled_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    channel: Mapped[str] = mapped_column(String(16), nullable=False, default="email")
    recipient_email: Mapped[str] = mapped_column(String(128), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    biz_type: Mapped[str] = mapped_column(String(32), nullable=False)  # reminder / approval / assignment
    biz_key: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")  # pending/sending/sent/failed
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    def serialize(self) -> dict:
        return {
            "id": self.id,
            "channel": self.channel,
            "recipient_email": self.recipient_email,
            "subject": self.subject,
            "body": self.body,
            "biz_type": self.biz_type,
            "biz_key": self.biz_key,
            "status": self.status,
            "attempts": self.attempts,
            "locked_at": iso(self.locked_at),
            "scheduled_at": iso(self.scheduled_at),
            "sent_at": iso(self.sent_at),
            "error": self.error,
            "created_at": iso(self.created_at),
        }
