"""版本线 / 引用 / 审批接口（v2）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ConflictError, ValidationError
from ..models import Approval
from ..schemas.version import RefModeIn, RevisionRestoreIn, RevisionSubmitIn
from ..services import audit_service, ref_service, revision_service
from .deps import get_current_user

router = APIRouter(prefix="/revisions", tags=["revisions"])


@router.get("")
def list_revisions(
    scope_type: str,
    scope_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """某个 scope 版本线的当前版本 / 待审批 / 已发布历史 / 引用状态。"""
    return revision_service.list_revisions(db, scope_type, scope_id, actor=user)


@router.get("/{revision_id}")
def get_revision_detail(
    revision_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = revision_service.get_revision(db, revision_id)
    refs = ref_service.list_ref_status(db, rev)
    approvals = list(
        db.scalars(
            select(Approval).where(Approval.revision_id == rev.id).order_by(Approval.created_at.desc())
        )
    )
    pending = revision_service.pending_approval_for(db, rev.id)
    db.commit()
    return {
        **rev.serialize(),
        "refs": refs,
        "pending_approval": pending.serialize() if pending else None,
        "approvals": [a.serialize() for a in approvals],
    }


@router.post("/{revision_id}/submit")
def submit_revision(
    revision_id: str,
    payload: RevisionSubmitIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    res = revision_service.submit_for_approval(
        db,
        revision_id,
        user,
        reason=payload.reason,
        submit_comment=payload.submit_comment,
        domain_key=payload.domain_key,
    )
    return {"revision": res["revision"].serialize(), "approval": res["approval"].serialize()}


@router.post("/{revision_id}/cancel")
def cancel_revision(
    revision_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    res = revision_service.cancel_submit(db, revision_id, user)
    return {"revision": res["revision"].serialize(), "approval": res["approval"].serialize()}


@router.post("/{revision_id}/restore")
def restore_revision(
    revision_id: str,
    payload: RevisionRestoreIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """把历史版内容恢复到当前草稿（历史版不动、不产生新版本号）。"""
    cur = revision_service.get_revision(db, revision_id)
    if cur.status != "draft":
        raise ConflictError("当前版本已提交审批，不可恢复历史版")
    active = revision_service.current_revision(db, cur.scope_type, cur.scope_id, user.id)
    if active is None or active.id != cur.id:
        raise ValidationError("只能恢复到当前草稿版本")
    res = revision_service.restore_from_history(db, payload.from_revision_id, user, refs_mode=payload.refs_mode)
    return {
        "revision": res["revision"].serialize(),
        "from_revision": res["from_revision"].serialize(),
        "copied": res["copied"],
    }


@router.put("/{revision_id}/refs/{ref_scope_type}/{ref_scope_id}")
def set_ref_mode(
    revision_id: str,
    ref_scope_type: str,
    ref_scope_id: str,
    payload: RefModeIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return ref_service.set_ref_mode(
        db, revision_id, ref_scope_type, ref_scope_id, payload.mode, payload.ref_revision_id, user
    )


@router.post("/{revision_id}/refs/{ref_scope_type}/{ref_scope_id}/confirm")
def confirm_ref(
    revision_id: str,
    ref_scope_type: str,
    ref_scope_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return ref_service.confirm_ref(db, revision_id, ref_scope_type, ref_scope_id, user)


@router.get("/{revision_id}/audit")
def revision_audit(
    revision_id: str,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    return {"items": audit_service.list_events(db, "revision", revision_id, limit)}
