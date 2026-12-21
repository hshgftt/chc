"""审批接口：待审批列表 / 通过 / 驳回。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Approval, Revision, UserAccount
from ..schemas.version import ApprovalDecisionIn
from ..services import member_service, revision_service
from .deps import get_current_user

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("")
def list_approvals(
    status: str | None = "pending",
    scope_type: str | None = None,
    scope_id: str | None = None,
    mine: bool = False,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    stmt = (
        select(Approval, Revision)
        .join(Revision, Approval.revision_id == Revision.id)
        .order_by(Approval.created_at.desc())
    )
    if status:
        stmt = stmt.where(Approval.status == status)
    if scope_type:
        stmt = stmt.where(Revision.scope_type == scope_type)
    if scope_id:
        stmt = stmt.where(Revision.scope_id == scope_id)
    out = []
    for ap, rev in db.execute(stmt).all():
        can_decide = bool(
            ap.status == "pending"
            and ap.submitted_by != user.id
            and (
                member_service.is_admin(user)
                or member_service.ROLE_APPROVER
                in member_service.member_roles(db, user, rev.scope_type, rev.scope_id)
            )
        )
        if mine and not can_decide:
            continue
        submitter = db.get(UserAccount, ap.submitted_by) if ap.submitted_by else None
        out.append(
            {
                **ap.serialize(),
                "scope_type": rev.scope_type,
                "scope_id": rev.scope_id,
                "rev_no": rev.rev_no,
                "revision_status": rev.status,
                "reason": rev.reason,
                "revision": rev.serialize(),
                "submitted_by_name": submitter.name if submitter else None,
                "can_decide": can_decide,
            }
        )
    return {"items": out}


@router.post("/{approval_id}/approve")
def approve(
    approval_id: str,
    payload: ApprovalDecisionIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    res = revision_service.approve(db, approval_id, user, payload.comment)
    return {
        "revision": res["revision"].serialize(),
        "approval": res["approval"].serialize(),
        "new_draft": res["new_draft"].serialize(),
    }


@router.post("/{approval_id}/reject")
def reject(
    approval_id: str,
    payload: ApprovalDecisionIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    res = revision_service.reject(db, approval_id, user, payload.comment)
    return {"revision": res["revision"].serialize(), "approval": res["approval"].serialize()}
