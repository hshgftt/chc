"""提醒与通知（outbox）：reminder_rule / notification。

流程（设计文档 §4.6）：
1. 定时扫描（scan_reminders）：按 reminder_rule 解析业务数据里的到期项，命中 due_at - advance_days 时生成 notification；
2. 发送 worker（run_worker）：认领（条件更新 status='sending' + locked_at）→ 发送 → sent / 失败重试 / 超阈值 failed；
   卡死的 sending 行（locked_at 超时）回收为 pending；
3. 幂等键：审批 `approval:{approval_id}:submitted|approved|rejected|cancelled`；
   提醒 `reminder:{rule_id}:{target_key}:{due_at}:{advance_days}`；唯一 (biz_key, recipient_email)；
4. 审批通知也走 outbox（提交给审批人，结果给提交人）。
"""
from __future__ import annotations

import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from .. import config
from ..domains import FORM_PLANNING_MILESTONE, FORM_PLANNING_TASK, SCOPE_PROJECT
from ..models import (
    Approval,
    Notification,
    ReminderRule,
    Revision,
    ScopeMember,
    UserAccount,
    new_id,
    utcnow,
)
from . import member_service

MAX_ATTEMPTS = 3
LOCK_TIMEOUT_SECONDS = 300


# ================================================================ 入队
def enqueue(
    db: Session,
    *,
    recipient_email: str,
    subject: str,
    body: str,
    biz_type: str,
    biz_key: str,
    scheduled_at: datetime | None = None,
) -> Notification | None:
    """写 outbox；同一 (biz_key, recipient_email) 已存在则跳过（幂等）。"""
    if not recipient_email:
        return None
    exists = db.scalar(
        select(Notification.id).where(
            Notification.biz_key == biz_key, Notification.recipient_email == recipient_email
        )
    )
    if exists is not None:
        return None
    now = utcnow()
    n = Notification(
        id=new_id(),
        channel="email",
        recipient_email=recipient_email,
        subject=subject,
        body=body,
        biz_type=biz_type,
        biz_key=biz_key,
        status="pending",
        attempts=0,
        scheduled_at=scheduled_at or now,
        created_at=now,
    )
    db.add(n)
    db.flush()
    return n


def resolve_recipients(
    db: Session,
    spec: dict | None,
    scope_type: str | None = None,
    scope_id: str | None = None,
) -> list[UserAccount]:
    """解析收件人：{"roles": [...]} 按 scope 成员角色；{"user_ids": [...]} 按用户 id。"""
    spec = spec or {}
    users: dict[str, UserAccount] = {}
    for uid in spec.get("user_ids") or []:
        u = db.get(UserAccount, uid)
        if u is not None and u.status == "active" and u.email:
            users[u.id] = u
    roles = set(spec.get("roles") or [])
    if roles and scope_type and scope_id:
        rows = db.scalars(
            select(ScopeMember).where(
                ScopeMember.scope_type == scope_type,
                ScopeMember.scope_id == scope_id,
                ScopeMember.role.in_(list(roles)),
            )
        )
        for r in rows:
            u = db.get(UserAccount, r.user_id)
            if u is not None and u.status == "active" and u.email:
                users[u.id] = u
    return list(users.values())


# ================================================================ 审批通知
def _approval_recipients(db: Session, rev: Revision) -> list[UserAccount]:
    users = member_service.scope_approvers(db, rev.scope_type, rev.scope_id)
    if not users:
        users = member_service.list_admins(db)
    return [u for u in users if u.email]


def notify_approval_submitted(db: Session, rev: Revision, approval: Approval, actor) -> None:
    key = f"approval:{approval.id}:submitted"
    subject = f"[VD] 待审批：{rev.scope_type} 版本 V{rev.rev_no} 已提交"
    body = (
        f"{actor.name if actor else '用户'} 提交了 {rev.scope_type}/{rev.scope_id} 的版本 V{rev.rev_no} 审批。\n"
        f"升版原因：{rev.reason or '（首发版，无）'}\n"
        f"提交说明：{approval.submit_comment or '（无）'}"
    )
    for u in _approval_recipients(db, rev):
        enqueue(db, recipient_email=u.email, subject=subject, body=body, biz_type="approval", biz_key=key)


def notify_approval_result(db: Session, rev: Revision, approval: Approval, result: str, actor, comment: str | None) -> None:
    if not approval.submitted_by:
        return
    u = db.get(UserAccount, approval.submitted_by)
    if u is None or not u.email:
        return
    label = "已通过" if result == "approved" else "已驳回"
    key = f"approval:{approval.id}:{result}"
    subject = f"[VD] 审批{label}：{rev.scope_type} 版本 V{rev.rev_no}"
    body = (
        f"{actor.name if actor else '审批人'} {label}了 {rev.scope_type}/{rev.scope_id} 的版本 V{rev.rev_no}。\n"
        f"审批意见：{comment or '（无）'}"
    )
    enqueue(db, recipient_email=u.email, subject=subject, body=body, biz_type="approval", biz_key=key)


def notify_approval_cancelled(db: Session, rev: Revision, approval: Approval, actor) -> None:
    key = f"approval:{approval.id}:cancelled"
    subject = f"[VD] 提交已撤销：{rev.scope_type} 版本 V{rev.rev_no}"
    body = f"{actor.name if actor else '提交人'} 撤销了 {rev.scope_type}/{rev.scope_id} 的版本 V{rev.rev_no} 的审批提交。"
    for u in _approval_recipients(db, rev):
        enqueue(db, recipient_email=u.email, subject=subject, body=body, biz_type="approval", biz_key=key)


# ================================================================ 到期提醒扫描
def _parse_date(text: str | None) -> datetime | None:
    if not text:
        return None
    s = str(text).strip()[:10]
    try:
        return datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        return None


def _current_project_revision(db: Session, project_id: str) -> Revision | None:
    rev = db.scalar(
        select(Revision)
        .where(
            Revision.scope_type == SCOPE_PROJECT,
            Revision.scope_id == project_id,
            Revision.status.in_(("draft", "pending_review")),
        )
        .order_by(Revision.rev_no.desc())
        .limit(1)
    )
    if rev is not None:
        return rev
    return db.scalar(
        select(Revision)
        .where(
            Revision.scope_type == SCOPE_PROJECT,
            Revision.scope_id == project_id,
            Revision.status == "published",
        )
        .order_by(Revision.rev_no.desc())
        .limit(1)
    )


def _due_items(db: Session, rule: ReminderRule) -> list[dict]:
    """解析某条规则命中的到期项：[{target_key, due_at, scope_type, scope_id, title, kind}]。"""
    from ..models import FormRow

    items: list[dict] = []
    now = utcnow()
    if rule.remind_type in ("node_due", "task_due"):
        form_key = FORM_PLANNING_MILESTONE if rule.remind_type == "node_due" else FORM_PLANNING_TASK
        date_field = "date" if rule.remind_type == "node_due" else "due_date"
        rows = db.scalars(
            select(FormRow).where(
                FormRow.form_key == form_key,
                or_(FormRow.sub_key == "", FormRow.sub_key.is_not(None)),
            )
        )
        seen_rev: dict[str, Revision | None] = {}
        for row in rows:
            if rule.scope_type and rule.scope_id:
                if rule.scope_type == SCOPE_PROJECT and row.revision_id:
                    pass
            rev = db.get(Revision, row.revision_id)
            if rev is None:
                continue
            if rule.scope_type and (rev.scope_type != rule.scope_type or rev.scope_id != rule.scope_id):
                continue
            if rev.scope_type != SCOPE_PROJECT:
                continue
            if rev.id not in seen_rev:
                seen_rev[rev.id] = _current_project_revision(db, rev.scope_id)
            if seen_rev[rev.id] is None or seen_rev[rev.id].id != rev.id:
                continue
            data = row.data or {}
            if rule.remind_type == "node_due" and data.get("state") != "date":
                continue
            due_at = _parse_date(data.get(date_field))
            if due_at is None:
                continue
            items.append(
                {
                    "target_key": f"{rev.scope_id}:{row.row_key}",
                    "due_at": due_at,
                    "scope_type": rev.scope_type,
                    "scope_id": rev.scope_id,
                    "title": row.row_key,
                    "kind": rule.remind_type,
                }
            )
    elif rule.remind_type == "approval_pending":
        approvals = db.scalars(select(Approval).where(Approval.status == "pending"))
        thresholds = sorted({int(x) for x in (rule.advance_days or [0])})
        threshold = thresholds[-1] if thresholds else 0
        for ap in approvals:
            rev = db.get(Revision, ap.revision_id)
            if rev is None:
                continue
            if rule.scope_type and (rev.scope_type != rule.scope_type or rev.scope_id != rule.scope_id):
                continue
            due_at = ap.submitted_at + timedelta(days=threshold)
            items.append(
                {
                    "target_key": f"approval:{ap.id}",
                    "due_at": due_at,
                    "scope_type": rev.scope_type,
                    "scope_id": rev.scope_id,
                    "title": f"审批待办 V{rev.rev_no}",
                    "kind": "approval_pending",
                    "approval_id": ap.id,
                }
            )
    return items


def scan_reminders(db: Session, now: datetime | None = None, *, commit: bool = True) -> dict:
    """扫描启用的提醒规则，命中窗口的到期项写入 outbox（幂等）。"""
    now = now or utcnow()
    rules = list(db.scalars(select(ReminderRule).where(ReminderRule.enabled.is_(True))))
    created = 0
    scanned = 0
    for rule in rules:
        scanned += 1
        advances = [int(x) for x in (rule.advance_days or [0])]
        for item in _due_items(db, rule):
            due_at: datetime = item["due_at"]
            for adv in advances:
                if rule.remind_type == "approval_pending":
                    remind_at = due_at
                    window_end = due_at + timedelta(days=1)
                    key_due = f"{due_at.date().isoformat()}"
                else:
                    remind_at = due_at - timedelta(days=adv)
                    window_end = due_at + timedelta(days=1)
                    key_due = f"{due_at.date().isoformat()}"
                if not (remind_at <= now <= window_end):
                    continue
                biz_key = f"reminder:{rule.id}:{item['target_key']}:{key_due}:{adv}"
                recipients = resolve_recipients(db, rule.recipients, item["scope_type"], item["scope_id"])
                subject = f"[VD] 到期提醒：{item['title']}（{due_at.date().isoformat()}）"
                body = (
                    f"提醒类型：{rule.remind_type}\n"
                    f"事项：{item['title']}\n"
                    f"到期时间：{due_at.date().isoformat()}\n"
                    f"提前提醒天数：{adv}"
                )
                for u in recipients:
                    n = enqueue(
                        db,
                        recipient_email=u.email,
                        subject=subject,
                        body=body,
                        biz_type="reminder",
                        biz_key=biz_key,
                        scheduled_at=remind_at,
                    )
                    if n is not None:
                        created += 1
    if commit:
        db.commit()
    return {"rules_scanned": scanned, "created": created}


# ================================================================ 发送 worker
def _default_sender(email: str, subject: str, body: str) -> dict:
    """默认发送器：配置了 SMTP 就真发，否则 dry-run（仅记录，不对外发信）。"""
    if not config.SMTP_HOST:
        return {"dry_run": True}
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = config.SMTP_FROM or (config.SMTP_USER or "vd@example.com")
    msg["To"] = email
    msg.set_content(body)
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as smtp:
        if config.SMTP_TLS:
            smtp.starttls()
        if config.SMTP_USER:
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(msg)
    return {"dry_run": False}


def run_worker(
    db: Session,
    *,
    now: datetime | None = None,
    sender=None,
    limit: int = 100,
    lock_timeout_seconds: int = LOCK_TIMEOUT_SECONDS,
    max_attempts: int = MAX_ATTEMPTS,
    commit: bool = True,
) -> dict:
    """认领并发送到期的 pending 通知；卡死的 sending 行超时回收。"""
    now = now or utcnow()
    sender = sender or _default_sender
    # 1) 回收超时未完成的 sending
    stale_before = now - timedelta(seconds=lock_timeout_seconds)
    db.execute(
        update(Notification)
        .where(Notification.status == "sending", Notification.locked_at < stale_before)
        .values(status="pending", locked_at=None)
    )
    # 2) 取到期 pending
    rows = list(
        db.scalars(
            select(Notification)
            .where(Notification.status == "pending", Notification.scheduled_at <= now)
            .order_by(Notification.scheduled_at, Notification.id)
            .limit(limit)
        )
    )
    result = {"claimed": 0, "sent": 0, "retried": 0, "failed": 0, "skipped": 0, "dry_run": not bool(config.SMTP_HOST)}
    for n in rows:
        res = db.execute(
            update(Notification)
            .where(Notification.id == n.id, Notification.status == "pending")
            .values(status="sending", locked_at=now)
        )
        if res.rowcount == 0:
            result["skipped"] += 1
            continue
        result["claimed"] += 1
        attempts = n.attempts + 1
        try:
            sender(n.recipient_email, n.subject, n.body)
            db.execute(
                update(Notification)
                .where(Notification.id == n.id)
                .values(status="sent", sent_at=utcnow(), attempts=attempts, locked_at=None, error=None)
            )
            result["sent"] += 1
        except Exception as exc:  # noqa: BLE001 - 发送失败要落库
            if attempts >= max_attempts:
                db.execute(
                    update(Notification)
                    .where(Notification.id == n.id)
                    .values(status="failed", attempts=attempts, locked_at=None, error=str(exc)[:500])
                )
                result["failed"] += 1
            else:
                db.execute(
                    update(Notification)
                    .where(Notification.id == n.id)
                    .values(status="pending", attempts=attempts, locked_at=None, error=str(exc)[:500])
                )
                result["retried"] += 1
    if commit:
        db.commit()
    return result
