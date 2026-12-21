from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.platform import PlatformBasicIn, PlatformBasicSaveIn, SystemTargetSaveIn
from ..schemas.target import TargetSaveIn
from ..services import (
    platform_service,
    platform_target_service,
    system_target_service,
)
from .deps import get_current_user

router = APIRouter(prefix="/platforms", tags=["platforms"])


@router.get("")
def list_platforms(db: Session = Depends(get_db)):
    return {"items": platform_service.list_platforms(db)}


@router.post("/sync")
def sync_platforms(db: Session = Depends(get_db)):
    """从外部结构接口（或本地 fixture）同步平台、模块与结构行。"""
    return platform_service.sync_platforms(db)


@router.get("/{platform_id}/structure")
def get_structure(platform_id: str, db: Session = Depends(get_db)):
    return platform_service.get_structure(db, platform_id)


@router.get("/{platform_id}/options")
def get_options(platform_id: str, db: Session = Depends(get_db)):
    return platform_service.get_platform_options(db, platform_id)


# ---------------- 平台开发：基本信息 / 平台目标 ----------------
@router.get("/{platform_id}/basic")
def get_platform_basic(
    platform_id: str,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return platform_service.get_platform_basic(db, platform_id, revision_id=revision_id, actor=user)


@router.put("/{platform_id}/basic")
def save_platform_basic(
    platform_id: str,
    payload: PlatformBasicSaveIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """平台基本信息「只能升版不能直接改」：保存 = 写草稿 + 提交审批（V2 起原因必填）。"""
    return platform_service.save_platform_basic(
        db,
        platform_id,
        payload,
        actor=user,
        reason=payload.reason,
        submit_comment=payload.submit_comment,
    )


@router.put("/{platform_id}/basic/draft")
def save_platform_basic_draft(
    platform_id: str,
    payload: PlatformBasicIn,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """只写草稿（不提交审批），供后续通过版本接口统一提交。"""
    return platform_service.save_platform_basic_draft(db, platform_id, payload, actor=user, revision_id=revision_id)


@router.get("/{platform_id}/target")
def get_platform_target(
    platform_id: str,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return platform_target_service.get_platform_target(db, platform_id, revision_id=revision_id, actor=user)


@router.put("/{platform_id}/target")
def save_platform_target(
    platform_id: str,
    payload: TargetSaveIn,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return platform_target_service.save_platform_target(db, platform_id, payload, actor=user, revision_id=revision_id)


# ---------------- 系统&零部件性能目标（KC / 衬套） ----------------
@router.get("/{platform_id}/system-target")
def get_system_target(
    platform_id: str,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return system_target_service.get_system_target(db, platform_id, revision_id=revision_id, actor=user)


@router.put("/{platform_id}/system-target")
def save_system_target(
    platform_id: str,
    payload: SystemTargetSaveIn,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return system_target_service.save_system_target(db, platform_id, payload, actor=user, revision_id=revision_id)
