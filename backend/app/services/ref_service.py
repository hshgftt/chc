"""引用服务（revision_ref）：目标定义（sub_project 版本线）引用开发策划（project 版本线）。

规则（设计文档 §4.3）：
- 草稿：follow_latest 实时解析被引用 scope 最新 published；pinned 按 ref_revision_id 读取（必须是已发布版）；
- 提交审批时冻结：ref_revision_id 写定为解析到的已发布版本、mode='pinned'、last_seen_revision_id = 该版本；
- 历史版（published）永远按冻结的 ref_revision_id 读取；
- 发布后自动开新草稿：ref 重置为 follow_latest、ref_revision_id=NULL、last_seen_revision_id=上一版冻结版本；
- 上游变化提示：草稿 follow_latest 读取时 resolved != last_seen_revision_id → upstream_changed；
  用户确认（confirm）或提交审批时更新 last_seen_revision_id。
"""
from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..domains import SCOPE_PROJECT, SCOPE_SUB_PROJECT
from ..errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from ..models import Project, Revision, RevisionRef, SubProject, iso, new_id, utcnow
from . import audit_service, member_service


def get_refs(db: Session, revision_id: str) -> list[RevisionRef]:
    return list(db.scalars(select(RevisionRef).where(RevisionRef.revision_id == revision_id)))


def get_ref(db: Session, revision_id: str, ref_scope_type: str, ref_scope_id: str) -> RevisionRef | None:
    return db.scalar(
        select(RevisionRef).where(
            RevisionRef.revision_id == revision_id,
            RevisionRef.ref_scope_type == ref_scope_type,
            RevisionRef.ref_scope_id == ref_scope_id,
        )
    )


def ensure_scope_refs(db: Session, revision: Revision) -> list[RevisionRef]:
    """按 scope 类型补齐默认引用声明（sub_project → project follow_latest）。幂等。"""
    if revision.scope_type == SCOPE_SUB_PROJECT:
        sp = db.get(SubProject, revision.scope_id)
        if sp is None:
            return get_refs(db, revision.id)
        existing = get_ref(db, revision.id, SCOPE_PROJECT, sp.project_id)
        if existing is None:
            db.add(
                RevisionRef(
                    id=new_id(),
                    revision_id=revision.id,
                    ref_scope_type=SCOPE_PROJECT,
                    ref_scope_id=sp.project_id,
                    ref_revision_id=None,
                    mode="follow_latest",
                    last_seen_revision_id=None,
                    created_at=utcnow(),
                    updated_at=utcnow(),
                )
            )
            db.flush()
    return get_refs(db, revision.id)


def resolve_ref(db: Session, ref: RevisionRef) -> Revision | None:
    """解析引用实际读取的 revision。"""
    from . import revision_service

    if ref.mode == "pinned":
        if not ref.ref_revision_id:
            return None
        return db.get(Revision, ref.ref_revision_id)
    return revision_service.latest_published(db, ref.ref_scope_type, ref.ref_scope_id)


def ref_status(db: Session, ref: RevisionRef) -> dict:
    resolved = resolve_ref(db, ref)
    changed = bool(
        ref.mode == "follow_latest"
        and resolved is not None
        and ref.last_seen_revision_id is not None
        and resolved.id != ref.last_seen_revision_id
    )
    last_seen = db.get(Revision, ref.last_seen_revision_id) if ref.last_seen_revision_id else None
    return {
        "id": ref.id,
        "ref_scope_type": ref.ref_scope_type,
        "ref_scope_id": ref.ref_scope_id,
        "mode": ref.mode,
        "ref_revision_id": ref.ref_revision_id,
        "resolved_revision_id": resolved.id if resolved else None,
        "resolved_rev_no": resolved.rev_no if resolved else None,
        "last_seen_revision_id": ref.last_seen_revision_id,
        "last_seen_rev_no": last_seen.rev_no if last_seen else None,
        "upstream_changed": changed,
    }


def list_ref_status(db: Session, revision: Revision) -> list[dict]:
    refs = ensure_scope_refs(db, revision)
    return [ref_status(db, r) for r in refs]


def resolved_ref(db: Session, revision: Revision, ref_scope_type: str, ref_scope_id: str) -> Revision | None:
    ref = get_ref(db, revision.id, ref_scope_type, ref_scope_id)
    if ref is None:
        ensure_scope_refs(db, revision)
        ref = get_ref(db, revision.id, ref_scope_type, ref_scope_id)
    return resolve_ref(db, ref) if ref is not None else None


def set_ref_mode(
    db: Session,
    revision_id: str,
    ref_scope_type: str,
    ref_scope_id: str,
    mode: str,
    ref_revision_id: str | None,
    actor,
) -> dict:
    """草稿切换引用模式：follow_latest 或 pinned（必须指向被引用 scope 的已发布版本）。"""
    rev = db.get(Revision, revision_id)
    if rev is None:
        raise NotFoundError("版本不存在")
    if rev.status != "draft":
        raise ConflictError("待审批 / 已发布版本不可修改引用模式")
    member_service.require_edit(db, actor, rev.scope_type, rev.scope_id, "")
    if mode not in ("follow_latest", "pinned"):
        raise ValidationError("引用模式只能是 follow_latest 或 pinned")
    ensure_scope_refs(db, rev)
    ref = get_ref(db, rev.id, ref_scope_type, ref_scope_id)
    if ref is None:
        raise NotFoundError("引用记录不存在")
    if mode == "pinned":
        if not ref_revision_id:
            raise ValidationError("pinned 模式必须指定 ref_revision_id")
        target = db.get(Revision, ref_revision_id)
        if target is None:
            raise NotFoundError("被引用版本不存在")
        if target.scope_type != ref_scope_type or target.scope_id != ref_scope_id:
            raise ValidationError("ref_revision_id 与被引用 scope 不匹配")
        if target.status != "published":
            raise ValidationError("只能钉住已发布版本")
        ref.mode = "pinned"
        ref.ref_revision_id = target.id
    else:
        ref.mode = "follow_latest"
        ref.ref_revision_id = None
    ref.updated_at = utcnow()
    audit_service.log(
        db,
        "revision",
        rev.id,
        "ref_changed",
        actor_id=actor.id if actor else None,
        payload={"ref_scope_type": ref_scope_type, "ref_scope_id": ref_scope_id, "mode": ref.mode, "ref_revision_id": ref.ref_revision_id},
    )
    db.commit()
    return ref_status(db, ref)


def confirm_ref(db: Session, revision_id: str, ref_scope_type: str, ref_scope_id: str, actor) -> dict:
    """确认上游变化：把 last_seen_revision_id 更新为当前解析到的版本（读取本身不写库，确认才写）。"""
    rev = db.get(Revision, revision_id)
    if rev is None:
        raise NotFoundError("版本不存在")
    if rev.status != "draft":
        raise ConflictError("只有草稿可以确认引用版本")
    member_service.require_edit(db, actor, rev.scope_type, rev.scope_id, "")
    ensure_scope_refs(db, rev)
    ref = get_ref(db, rev.id, ref_scope_type, ref_scope_id)
    if ref is None:
        raise NotFoundError("引用记录不存在")
    resolved = resolve_ref(db, ref)
    if resolved is None:
        raise ValidationError("被引用数据尚未发布")
    ref.last_seen_revision_id = resolved.id
    ref.updated_at = utcnow()
    db.commit()
    return ref_status(db, ref)


def freeze_refs(db: Session, revision: Revision, actor=None) -> None:
    """提交审批时冻结：解析当前引用版本并写定为 pinned。未发布 → 400。"""
    refs = ensure_scope_refs(db, revision)
    for ref in refs:
        resolved = resolve_ref(db, ref)
        if resolved is None:
            raise ValidationError("被引用数据（开发策划）尚未发布，无法提交审批")
        ref.mode = "pinned"
        ref.ref_revision_id = resolved.id
        ref.last_seen_revision_id = resolved.id
        ref.updated_at = utcnow()
    db.flush()
