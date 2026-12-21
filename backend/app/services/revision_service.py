"""版本与审批服务（revision / approval）：草稿、克隆升版、提交审批、审批通过 / 驳回 / 撤销、历史恢复。

状态机（设计文档 §4.1）：
  draft ──submit(editor)──▶ pending_review ──approve(approver, 非提交人)──▶ published
    ▲                             │                                            │
    └──────── reject / cancel ───┘                                            └─ 自动开新草稿 rev_no+1 = 克隆上一版

要点：
- 每个 scope 同时最多一条 draft / pending_review（部分唯一索引 uq_revision_one_draft 兜底）；
- 升版 = 审批通过发布当前草稿 + 自动克隆上一版开新草稿（不提供清空 / 继承开关）；
- 状态迁移一律用条件更新（WHERE status=旧状态），影响 0 行 → 409；
- 禁止自审：提交人不能审批自己提交的版本；
- 提交审批时冻结引用版本（ref_service.freeze_refs），发布后新草稿引用重置 follow_latest。
"""
from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..domains import SCOPE_PROJECT, SCOPE_SUB_PROJECT, SCOPE_TYPES
from ..errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from ..models import (
    Approval,
    Attachment,
    FormRow,
    FormValue,
    MetricValue,
    Note,
    Platform,
    Project,
    Revision,
    RevisionRef,
    SubProject,
    VehiclePartChoice,
    VehicleSource,
    iso,
    new_id,
    utcnow,
)
from . import audit_service, member_service, ref_service, value_service

SCOPE_MODELS = {"platform": Platform, "project": Project, "sub_project": SubProject}


# ================================================================ 查询
def get_revision(db: Session, revision_id: str) -> Revision:
    rev = db.get(Revision, revision_id)
    if rev is None:
        raise NotFoundError("版本不存在")
    return rev


def validate_scope(db: Session, scope_type: str, scope_id: str) -> None:
    if scope_type not in SCOPE_TYPES:
        raise ValidationError(f"未知 scope_type：{scope_type}")
    model = SCOPE_MODELS[scope_type]
    if db.get(model, scope_id) is None:
        raise NotFoundError("主体不存在")


def latest_published(db: Session, scope_type: str, scope_id: str) -> Revision | None:
    return db.scalar(
        select(Revision)
        .where(
            Revision.scope_type == scope_type,
            Revision.scope_id == scope_id,
            Revision.status == "published",
        )
        .order_by(Revision.rev_no.desc())
        .limit(1)
    )


def published_revisions(db: Session, scope_type: str, scope_id: str) -> list[Revision]:
    return list(
        db.scalars(
            select(Revision)
            .where(
                Revision.scope_type == scope_type,
                Revision.scope_id == scope_id,
                Revision.status == "published",
            )
            .order_by(Revision.rev_no.desc())
        )
    )


def next_rev_no(db: Session, scope_type: str, scope_id: str) -> int:
    cur = db.scalar(
        select(func.max(Revision.rev_no)).where(Revision.scope_type == scope_type, Revision.scope_id == scope_id)
    )
    return int(cur or 0) + 1


def pending_approval_for(db: Session, revision_id: str) -> Approval | None:
    return db.scalar(
        select(Approval)
        .where(Approval.revision_id == revision_id, Approval.status == "pending")
        .order_by(Approval.created_at.desc(), Approval.id.desc())
        .limit(1)
    )


def latest_approval_for(db: Session, revision_id: str) -> Approval | None:
    return db.scalar(
        select(Approval)
        .where(Approval.revision_id == revision_id)
        .order_by(Approval.created_at.desc(), Approval.id.desc())
        .limit(1)
    )


# ================================================================ 值层复制 / 清空
def copy_revision_values(
    db: Session,
    src_revision_id: str,
    dst_revision_id: str,
    actor_id: str | None = None,
) -> dict[str, int]:
    """把 src 版本的全部值层复制到 dst（克隆升版 / 恢复共用）。附件行复制并重映射 attachment_id。"""
    now = utcnow()
    counts: dict[str, int] = {}
    att_map: dict[str, str] = {}
    for a in db.scalars(select(Attachment).where(Attachment.revision_id == src_revision_id)):
        na = Attachment(
            id=new_id(),
            revision_id=dst_revision_id,
            storage_key=a.storage_key,
            file_name=a.file_name,
            mime=a.mime,
            size_bytes=a.size_bytes,
            uploaded_by=actor_id or a.uploaded_by,
            created_at=now,
        )
        db.add(na)
        att_map[a.id] = na.id
    counts["attachment"] = len(att_map)

    # 车型列先复制并记录新旧 id 映射：metric_value.dim_key='vehicle:<vehicle_source.id>' 必须同步重映射
    vs_map: dict[str, str] = {}
    for r in db.scalars(select(VehicleSource).where(VehicleSource.revision_id == src_revision_id)):
        nid = new_id()
        vs_map[r.id] = nid
        db.add(
            VehicleSource(
                id=nid,
                revision_id=dst_revision_id,
                role=r.role,
                seq=r.seq,
                vehicle_id=r.vehicle_id,
                attachment_id=att_map.get(r.attachment_id) if r.attachment_id else None,
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
        )
        counts["vehicle_source"] = counts.get("vehicle_source", 0) + 1

    for r in db.scalars(select(MetricValue).where(MetricValue.revision_id == src_revision_id)):
        dim = r.dim_key
        if dim.startswith("vehicle:"):
            old_vs = dim[len("vehicle:"):]
            if old_vs in vs_map:
                dim = f"vehicle:{vs_map[old_vs]}"
        db.add(
            MetricValue(
                id=new_id(),
                revision_id=dst_revision_id,
                row_id=r.row_id,
                field_key=r.field_key,
                dim_key=dim,
                value_form=r.value_form,
                num_min=r.num_min,
                num_max=r.num_max,
                text_value=r.text_value,
                unit=r.unit,
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
        )
        counts["metric_value"] = counts.get("metric_value", 0) + 1

    for r in db.scalars(select(FormValue).where(FormValue.revision_id == src_revision_id)):
        db.add(
            FormValue(
                id=new_id(),
                revision_id=dst_revision_id,
                form_key=r.form_key,
                sub_key=r.sub_key,
                field_key=r.field_key,
                value_text=r.value_text,
                num_value=r.num_value,
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
        )
        counts["form_value"] = counts.get("form_value", 0) + 1

    for r in db.scalars(select(FormRow).where(FormRow.revision_id == src_revision_id)):
        db.add(
            FormRow(
                id=new_id(),
                revision_id=dst_revision_id,
                form_key=r.form_key,
                sub_key=r.sub_key,
                row_key=r.row_key,
                sort_no=r.sort_no,
                data=r.data or {},
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
        )
        counts["form_row"] = counts.get("form_row", 0) + 1

    for r in db.scalars(select(Note).where(Note.revision_id == src_revision_id)):
        db.add(
            Note(
                id=new_id(),
                revision_id=dst_revision_id,
                note_key=r.note_key,
                row_key=r.row_key,
                content=r.content,
                attachment_id=att_map.get(r.attachment_id) if r.attachment_id else None,
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
        )
        counts["note"] = counts.get("note", 0) + 1

    for r in db.scalars(select(VehiclePartChoice).where(VehiclePartChoice.revision_id == src_revision_id)):
        db.add(
            VehiclePartChoice(
                id=new_id(),
                revision_id=dst_revision_id,
                sub_project_id=r.sub_project_id,
                module_key=r.module_key,
                row_id=r.row_id,
                seq=r.seq,
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
        )
        counts["vehicle_part_choice"] = counts.get("vehicle_part_choice", 0) + 1

    db.flush()
    return counts


def clear_revision_values(db: Session, revision_id: str) -> None:
    """清空某版本的全部值层与附件（恢复到草稿前用）。"""
    for model in (MetricValue, FormValue, FormRow, VehicleSource, Note, VehiclePartChoice, Attachment):
        db.execute(model.__table__.delete().where(model.revision_id == revision_id))
    db.flush()


# ================================================================ 草稿 / 克隆
def create_draft(
    db: Session,
    scope_type: str,
    scope_id: str,
    actor_id: str | None = None,
    *,
    based_on: Revision | None = None,
) -> Revision:
    """开新草稿：有来源版本则克隆其全部值层（含附件行、引用重置），否则空草稿。"""
    base = based_on if based_on is not None else latest_published(db, scope_type, scope_id)
    rev = Revision(
        id=new_id(),
        scope_type=scope_type,
        scope_id=scope_id,
        rev_no=next_rev_no(db, scope_type, scope_id),
        status="draft",
        based_on_revision_id=base.id if base is not None else None,
        created_by=actor_id,
        created_at=utcnow(),
    )
    db.add(rev)
    db.flush()
    if base is not None:
        copy_revision_values(db, base.id, rev.id, actor_id)
        now = utcnow()
        for ref in ref_service.get_refs(db, base.id):
            db.add(
                RevisionRef(
                    id=new_id(),
                    revision_id=rev.id,
                    ref_scope_type=ref.ref_scope_type,
                    ref_scope_id=ref.ref_scope_id,
                    ref_revision_id=None,
                    mode="follow_latest",
                    last_seen_revision_id=ref.ref_revision_id or ref.last_seen_revision_id,
                    created_at=now,
                    updated_at=now,
                )
            )
        db.flush()
    ref_service.ensure_scope_refs(db, rev)
    audit_service.log(
        db,
        "revision",
        rev.id,
        "draft_created",
        actor_id=actor_id,
        payload={"rev_no": rev.rev_no, "based_on_revision_id": rev.based_on_revision_id},
    )
    return rev


def current_revision(
    db: Session,
    scope_type: str,
    scope_id: str,
    actor_id: str | None = None,
    *,
    create: bool = True,
    commit: bool = False,
) -> Revision | None:
    """当前工作版本 = draft 或 pending_review；没有且 create=True 则开新草稿（克隆最新已发布版）。"""
    validate_scope(db, scope_type, scope_id)
    rev = db.scalar(
        select(Revision)
        .where(
            Revision.scope_type == scope_type,
            Revision.scope_id == scope_id,
            Revision.status.in_(("draft", "pending_review")),
        )
        .order_by(Revision.rev_no.desc())
        .limit(1)
    )
    if rev is not None:
        return rev
    if not create:
        return None
    rev = create_draft(db, scope_type, scope_id, actor_id)
    if commit:
        db.commit()
    return rev


def require_draft(db: Session, revision_id: str, actor, domain_key: str = "") -> Revision:
    """取草稿并校验编辑权限 + 状态（待审批 / 已发布不可写 → 409）。"""
    rev = get_revision(db, revision_id)
    if rev.status != "draft":
        raise ConflictError("当前版本已提交审批或已发布，不可编辑")
    member_service.require_edit(db, actor, rev.scope_type, rev.scope_id, domain_key)
    return rev


# ================================================================ 提交审批 / 审批 / 驳回 / 撤销
def submit_for_approval(
    db: Session,
    revision_id: str,
    actor,
    reason: str | None = None,
    submit_comment: str | None = None,
    domain_key: str = "",
    *,
    commit: bool = True,
) -> dict:
    rev = get_revision(db, revision_id)
    if rev.status != "draft":
        raise ConflictError("当前版本状态不可提交审批")
    member_service.require_submit(db, actor, rev.scope_type, rev.scope_id, domain_key)
    reason_text = (reason or "").strip()
    if rev.rev_no >= 2 and not reason_text:
        raise ValidationError("升版必须填写升版原因")
    # 冻结引用版本（未发布 → 400）
    ref_service.freeze_refs(db, rev, actor)
    res = db.execute(
        update(Revision)
        .where(Revision.id == rev.id, Revision.status == "draft")
        .values(status="pending_review", reason=reason_text or None)
    )
    if res.rowcount == 0:
        raise ConflictError("版本状态已变化，请刷新后重试")
    now = utcnow()
    approval = Approval(
        id=new_id(),
        revision_id=rev.id,
        status="pending",
        submit_comment=(submit_comment or "").strip() or None,
        submitted_by=actor.id if actor else None,
        submitted_at=now,
        created_at=now,
    )
    db.add(approval)
    db.flush()
    audit_service.log(
        db,
        "revision",
        rev.id,
        "submitted",
        actor_id=actor.id if actor else None,
        payload={"approval_id": approval.id, "reason": reason_text or None, "rev_no": rev.rev_no},
    )
    from . import notification_service

    notification_service.notify_approval_submitted(db, rev, approval, actor)
    if commit:
        db.commit()
        db.refresh(rev)
        db.refresh(approval)
    return {"revision": rev, "approval": approval}


def _load_pending_approval(db: Session, approval_id: str) -> tuple[Approval, Revision]:
    ap = db.get(Approval, approval_id)
    if ap is None:
        raise NotFoundError("审批记录不存在")
    rev = get_revision(db, ap.revision_id)
    return ap, rev


def approve(db: Session, approval_id: str, actor, comment: str | None = None, *, commit: bool = True) -> dict:
    ap, rev = _load_pending_approval(db, approval_id)
    if ap.status != "pending":
        raise ConflictError("审批已处理，请刷新")
    member_service.require_approve(db, actor, rev.scope_type, rev.scope_id, "")
    if actor is not None and actor.id == ap.submitted_by:
        raise ForbiddenError("禁止自审：提交人不能审批自己提交的版本")
    now = utcnow()
    res = db.execute(
        update(Approval)
        .where(Approval.id == ap.id, Approval.status == "pending")
        .values(status="approved", decision_comment=(comment or "").strip() or None, decided_by=actor.id if actor else None, decided_at=now)
    )
    if res.rowcount == 0:
        raise ConflictError("审批已被处理，请刷新")
    res = db.execute(
        update(Revision)
        .where(Revision.id == rev.id, Revision.status == "pending_review")
        .values(status="published", published_by=actor.id if actor else None, published_at=now)
    )
    if res.rowcount == 0:
        raise ConflictError("版本状态已变化，请刷新")
    db.flush()
    db.expire(rev)
    db.refresh(rev)
    # 引用版本已随提交冻结；这里再确保一次（幂等）
    ref_service.freeze_refs(db, rev, actor)
    # 自动开新草稿 rev_no+1 = 克隆上一版
    new_draft = create_draft(db, rev.scope_type, rev.scope_id, actor.id if actor else None, based_on=rev)
    audit_service.log(
        db,
        "revision",
        rev.id,
        "approved",
        actor_id=actor.id if actor else None,
        payload={"approval_id": ap.id, "comment": (comment or "").strip() or None},
    )
    audit_service.log(
        db,
        "revision",
        rev.id,
        "published",
        actor_id=actor.id if actor else None,
        payload={"rev_no": rev.rev_no},
    )
    from . import notification_service

    notification_service.notify_approval_result(db, rev, ap, "approved", actor, comment)
    if commit:
        db.commit()
        db.refresh(ap)
        db.refresh(new_draft)
    return {"revision": rev, "approval": ap, "new_draft": new_draft}


def reject(db: Session, approval_id: str, actor, comment: str | None = None, *, commit: bool = True) -> dict:
    ap, rev = _load_pending_approval(db, approval_id)
    if ap.status != "pending":
        raise ConflictError("审批已处理，请刷新")
    member_service.require_approve(db, actor, rev.scope_type, rev.scope_id, "")
    if actor is not None and actor.id == ap.submitted_by:
        raise ForbiddenError("禁止自审：提交人不能审批自己提交的版本")
    now = utcnow()
    res = db.execute(
        update(Approval)
        .where(Approval.id == ap.id, Approval.status == "pending")
        .values(status="rejected", decision_comment=(comment or "").strip() or None, decided_by=actor.id if actor else None, decided_at=now)
    )
    if res.rowcount == 0:
        raise ConflictError("审批已被处理，请刷新")
    res = db.execute(
        update(Revision).where(Revision.id == rev.id, Revision.status == "pending_review").values(status="draft")
    )
    if res.rowcount == 0:
        raise ConflictError("版本状态已变化，请刷新")
    audit_service.log(
        db,
        "revision",
        rev.id,
        "rejected",
        actor_id=actor.id if actor else None,
        payload={"approval_id": ap.id, "comment": (comment or "").strip() or None},
    )
    from . import notification_service

    notification_service.notify_approval_result(db, rev, ap, "rejected", actor, comment)
    if commit:
        db.commit()
        db.refresh(ap)
        db.refresh(rev)
    return {"revision": rev, "approval": ap}


def cancel_submit(db: Session, revision_id: str, actor, *, commit: bool = True) -> dict:
    rev = get_revision(db, revision_id)
    if rev.status != "pending_review":
        raise ConflictError("当前版本未处于待审批状态")
    ap = pending_approval_for(db, rev.id)
    if ap is None:
        raise ConflictError("未找到待处理的审批记录")
    allowed = member_service.is_admin(actor) or (actor is not None and actor.id == ap.submitted_by)
    if not allowed:
        member_service.require_manage(db, actor, rev.scope_type, rev.scope_id)
    now = utcnow()
    res = db.execute(
        update(Approval)
        .where(Approval.id == ap.id, Approval.status == "pending")
        .values(status="cancelled", decided_by=actor.id if actor else None, decided_at=now)
    )
    if res.rowcount == 0:
        raise ConflictError("审批已被处理，请刷新")
    res = db.execute(
        update(Revision).where(Revision.id == rev.id, Revision.status == "pending_review").values(status="draft")
    )
    if res.rowcount == 0:
        raise ConflictError("版本状态已变化，请刷新")
    audit_service.log(
        db,
        "revision",
        rev.id,
        "cancelled",
        actor_id=actor.id if actor else None,
        payload={"approval_id": ap.id},
    )
    from . import notification_service

    notification_service.notify_approval_cancelled(db, rev, ap, actor)
    if commit:
        db.commit()
        db.refresh(ap)
        db.refresh(rev)
    return {"revision": rev, "approval": ap}


# ================================================================ 历史版恢复
def restore_from_history(
    db: Session,
    history_revision_id: str,
    actor,
    refs_mode: str = "pinned",
    *,
    commit: bool = True,
) -> dict:
    """把历史版内容复制到当前草稿（覆盖草稿对应 scope 的全部值层；历史版不动、不产生新版本号）。"""
    hist = get_revision(db, history_revision_id)
    member_service.require_edit(db, actor, hist.scope_type, hist.scope_id, "")
    cur = current_revision(db, hist.scope_type, hist.scope_id, actor.id if actor else None)
    if cur is None:
        raise NotFoundError("当前草稿不存在")
    if cur.id == hist.id:
        raise ValidationError("不能把草稿恢复到自身")
    if cur.status != "draft":
        raise ConflictError("当前版本已提交审批，不可恢复历史版")
    if refs_mode not in ("pinned", "follow_latest"):
        raise ValidationError("refs_mode 只能是 pinned 或 follow_latest")
    clear_revision_values(db, cur.id)
    counts = copy_revision_values(db, hist.id, cur.id, actor.id if actor else None)
    # 引用：按历史版冻结版本恢复（pinned）或重置 follow_latest
    now = utcnow()
    hist_refs = ref_service.get_refs(db, hist.id)
    for ref in hist_refs:
        cur_ref = ref_service.get_ref(db, cur.id, ref.ref_scope_type, ref.ref_scope_id)
        frozen_id = ref.ref_revision_id
        if cur_ref is None:
            cur_ref = RevisionRef(
                id=new_id(),
                revision_id=cur.id,
                ref_scope_type=ref.ref_scope_type,
                ref_scope_id=ref.ref_scope_id,
                created_at=now,
                updated_at=now,
            )
            db.add(cur_ref)
        if refs_mode == "pinned" and frozen_id:
            cur_ref.mode = "pinned"
            cur_ref.ref_revision_id = frozen_id
            cur_ref.last_seen_revision_id = frozen_id
        else:
            cur_ref.mode = "follow_latest"
            cur_ref.ref_revision_id = None
            cur_ref.last_seen_revision_id = frozen_id or ref.last_seen_revision_id
        cur_ref.updated_at = now
    ref_service.ensure_scope_refs(db, cur)
    audit_service.log(
        db,
        "revision",
        cur.id,
        "restored_from",
        actor_id=actor.id if actor else None,
        payload={"from_revision_id": hist.id, "from_rev_no": hist.rev_no, "refs_mode": refs_mode},
    )
    if commit:
        db.commit()
        db.refresh(cur)
    return {"revision": cur, "from_revision": hist, "copied": counts}


# ================================================================ 版本列表（前端版本条）
def list_revisions(db: Session, scope_type: str, scope_id: str, actor=None) -> dict:
    validate_scope(db, scope_type, scope_id)
    cur = current_revision(db, scope_type, scope_id, actor.id if actor else None, create=True)
    all_revs = list(
        db.scalars(
            select(Revision)
            .where(Revision.scope_type == scope_type, Revision.scope_id == scope_id)
            .order_by(Revision.rev_no.desc())
        )
    )
    pubs = [r for r in all_revs if r.status == "published"]
    effective = pubs[0] if pubs else None
    cur_ap = pending_approval_for(db, cur.id) if cur is not None and cur.status == "pending_review" else None
    last_ap = latest_approval_for(db, cur.id) if cur is not None else None
    submitted_by = None
    if cur_ap is not None and cur_ap.submitted_by:
        from ..models import UserAccount

        u = db.get(UserAccount, cur_ap.submitted_by)
        submitted_by = {"id": u.id, "name": u.name, "employee_no": u.employee_no} if u else None
    refs = [ref_service.ref_status(db, r) for r in ref_service.ensure_scope_refs(db, cur)] if cur is not None else []
    db.commit()
    return {
        "scope_type": scope_type,
        "scope_id": scope_id,
        "current": {
            **cur.serialize(),
            "is_editable": cur.status == "draft",
            "refs": refs,
        },
        "current_approval": cur_ap.serialize() if cur_ap else None,
        "last_approval": last_ap.serialize() if last_ap else None,
        "submitted_by": submitted_by,
        "effective_revision_id": effective.id if effective else None,
        "effective_rev_no": effective.rev_no if effective else None,
        "published": [
            {
                **r.serialize(),
                "is_effective": effective is not None and r.id == effective.id,
            }
            for r in pubs
        ],
        "items": [
            {
                "id": r.id,
                "rev_no": r.rev_no,
                "status": r.status,
                "reason": r.reason,
                "created_at": iso(r.created_at),
                "published_at": iso(r.published_at),
                "is_effective": effective is not None and r.id == effective.id,
                "is_draft": r.status == "draft",
                "is_pending": r.status == "pending_review",
            }
            for r in all_revs
        ],
    }
