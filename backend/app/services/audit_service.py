"""审计留痕：版本 / 权限 / 规则 / 恢复等操作写 audit_event。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditEvent, new_id, utcnow


def log(
    db: Session,
    target_type: str,
    target_id: str,
    event_type: str,
    actor_id: str | None = None,
    payload: dict | None = None,
) -> AuditEvent:
    ev = AuditEvent(
        id=new_id(),
        target_type=target_type,
        target_id=target_id,
        event_type=event_type,
        payload=payload or {},
        actor_id=actor_id,
        created_at=utcnow(),
    )
    db.add(ev)
    return ev


def list_events(
    db: Session,
    target_type: str | None = None,
    target_id: str | None = None,
    limit: int = 100,
) -> list[dict]:
    stmt = select(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
    if target_type:
        stmt = stmt.where(AuditEvent.target_type == target_type)
    if target_id:
        stmt = stmt.where(AuditEvent.target_id == target_id)
    rows = list(db.scalars(stmt.limit(limit)))
    return [r.serialize() for r in rows]
