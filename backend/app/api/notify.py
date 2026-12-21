"""提醒规则 / 通知 outbox / 审计接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ForbiddenError, NotFoundError, ValidationError
from ..models import Notification, ReminderRule, new_id, utcnow
from ..schemas.version import ReminderRuleIn, ReminderRuleUpdateIn
from ..services import audit_service, member_service, notification_service
from .deps import get_current_user

router = APIRouter(tags=["notify"])

REMIND_TYPES = ("node_due", "task_due", "approval_pending")


def _require_rule_manage(db: Session, user, scope_type: str | None, scope_id: str | None) -> None:
    if scope_type:
        member_service.require_scope_exists(db, scope_type, scope_id or "")
        member_service.require_manage(db, user, scope_type, scope_id or "")
    elif not member_service.is_admin(user):
        raise ForbiddenError("全局提醒规则仅管理员可维护")


@router.get("/reminders")
def list_reminders(
    scope_type: str | None = None,
    scope_id: str | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(ReminderRule).order_by(ReminderRule.created_at.desc())
    if scope_type:
        stmt = stmt.where(ReminderRule.scope_type == scope_type)
    if scope_id:
        stmt = stmt.where(ReminderRule.scope_id == scope_id)
    return {"items": [r.serialize() for r in db.scalars(stmt)]}


@router.post("/reminders")
def create_reminder(
    payload: ReminderRuleIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    _require_rule_manage(db, user, payload.scope_type, payload.scope_id)
    if payload.remind_type not in REMIND_TYPES:
        raise ValidationError(f"未知提醒类型：{payload.remind_type}")
    rule = ReminderRule(
        id=new_id(),
        scope_type=payload.scope_type,
        scope_id=payload.scope_id if payload.scope_type else None,
        remind_type=payload.remind_type,
        advance_days=[int(x) for x in (payload.advance_days or [])],
        recipients=payload.recipients or {},
        enabled=bool(payload.enabled),
        created_by=user.id,
        created_at=utcnow(),
    )
    db.add(rule)
    db.flush()
    audit_service.log(
        db,
        "reminder_rule",
        rule.id,
        "created",
        actor_id=user.id,
        payload={
            "scope_type": rule.scope_type,
            "scope_id": rule.scope_id,
            "remind_type": rule.remind_type,
            "advance_days": rule.advance_days,
        },
    )
    db.commit()
    return rule.serialize()


@router.put("/reminders/{rule_id}")
def update_reminder(
    rule_id: str,
    payload: ReminderRuleUpdateIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rule = db.get(ReminderRule, rule_id)
    if rule is None:
        raise NotFoundError("提醒规则不存在")
    _require_rule_manage(db, user, rule.scope_type, rule.scope_id)
    data = payload.model_dump(exclude_unset=True)
    if "scope_type" in data:
        rule.scope_type = data["scope_type"]
        rule.scope_id = data.get("scope_id") if data["scope_type"] else None
        _require_rule_manage(db, user, rule.scope_type, rule.scope_id)
    elif "scope_id" in data:
        rule.scope_id = data["scope_id"]
    if "remind_type" in data and data["remind_type"] is not None:
        if data["remind_type"] not in REMIND_TYPES:
            raise ValidationError(f"未知提醒类型：{data['remind_type']}")
        rule.remind_type = data["remind_type"]
    if "advance_days" in data and data["advance_days"] is not None:
        rule.advance_days = [int(x) for x in data["advance_days"]]
    if "recipients" in data and data["recipients"] is not None:
        rule.recipients = data["recipients"]
    if "enabled" in data and data["enabled"] is not None:
        rule.enabled = bool(data["enabled"])
    audit_service.log(db, "reminder_rule", rule.id, "updated", actor_id=user.id, payload=data)
    db.commit()
    return rule.serialize()


@router.delete("/reminders/{rule_id}")
def delete_reminder(
    rule_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rule = db.get(ReminderRule, rule_id)
    if rule is None:
        raise NotFoundError("提醒规则不存在")
    _require_rule_manage(db, user, rule.scope_type, rule.scope_id)
    audit_service.log(
        db,
        "reminder_rule",
        rule.id,
        "deleted",
        actor_id=user.id,
        payload={"remind_type": rule.remind_type},
    )
    db.delete(rule)
    db.commit()
    return {"ok": True}


@router.post("/reminders/scan")
def scan_reminders(db: Session = Depends(get_db)):
    return notification_service.scan_reminders(db)


@router.get("/notifications")
def list_notifications(
    status: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    stmt = select(Notification).order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
    if status:
        stmt = stmt.where(Notification.status == status)
    return {"items": [n.serialize() for n in db.scalars(stmt)]}


@router.post("/notifications/run-worker")
def run_notification_worker(db: Session = Depends(get_db)):
    return notification_service.run_worker(db)


@router.get("/audit")
def list_audit(
    target_type: str | None = None,
    target_id: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    return {"items": audit_service.list_events(db, target_type, target_id, limit)}
