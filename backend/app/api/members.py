"""成员权限接口：用户列表 / scope 成员指派 / 移除。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.version import MemberAssignIn
from ..services import member_service
from .deps import get_current_user

router = APIRouter(tags=["members"])


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    return {"items": member_service.list_users(db)}


@router.get("/members")
def list_members(scope_type: str, scope_id: str, db: Session = Depends(get_db)):
    return {"items": member_service.list_members(db, scope_type, scope_id)}


@router.post("/members")
def assign_member(
    payload: MemberAssignIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    row = member_service.assign(
        db, user, payload.scope_type, payload.scope_id, payload.user_id, payload.role, payload.domain_key
    )
    return {
        "id": row.id,
        "scope_type": row.scope_type,
        "scope_id": row.scope_id,
        "domain_key": row.domain_key,
        "user_id": row.user_id,
        "role": row.role,
    }


@router.delete("/members/{member_id}")
def remove_member(
    member_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    member_service.remove(db, user, member_id)
    return {"ok": True}
