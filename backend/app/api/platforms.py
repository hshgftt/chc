from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.platform import PlatformBasicIn, PlatformBasicUpgradeIn, SystemTargetSaveIn
from ..schemas.target import TargetSaveIn
from ..services import platform_service, platform_target_service, system_target_service

router = APIRouter(prefix="/platforms", tags=["platforms"])


@router.get("")
def list_platforms(db: Session = Depends(get_db)):
    return {"items": platform_service.list_platforms(db)}


@router.post("/sync")
def sync_platforms(db: Session = Depends(get_db)):
    """从外部结构接口（或本地 fixture）同步平台、模块与结构行。"""
    return platform_service.sync_platforms(db)


@router.get("/{platform_id}/structure")
def get_structure(platform_id: int, db: Session = Depends(get_db)):
    return platform_service.get_structure(db, platform_id)


@router.get("/{platform_id}/options")
def get_options(platform_id: int, db: Session = Depends(get_db)):
    return platform_service.get_platform_options(db, platform_id)


# ---------------- 平台开发：基本信息 / 平台目标 ----------------
@router.get("/{platform_id}/basic")
def get_platform_basic(platform_id: int, db: Session = Depends(get_db)):
    return platform_target_service.get_platform_basic(db, platform_id)


@router.put("/{platform_id}/basic")
def save_platform_basic(platform_id: int, payload: PlatformBasicIn, db: Session = Depends(get_db)):
    """首次保存（自动发布 V1）；已发布后返回 400，必须走 /basic/upgrade。"""
    return platform_target_service.save_platform_basic(db, platform_id, payload)


@router.post("/{platform_id}/basic/upgrade")
def upgrade_platform_basic(platform_id: int, payload: PlatformBasicUpgradeIn, db: Session = Depends(get_db)):
    """升版保存：写入本次变更并冻结为新版本（升版原因必填）。"""
    basic = PlatformBasicIn(team=payload.team, nodes=payload.nodes, inputs=payload.inputs)
    return platform_target_service.upgrade_platform_basic(
        db, platform_id, basic, payload.reason, inherit_prev=payload.inherit_prev
    )


@router.get("/{platform_id}/target")
def get_platform_target(platform_id: int, db: Session = Depends(get_db)):
    return platform_target_service.get_platform_target(db, platform_id)


@router.put("/{platform_id}/target")
def save_platform_target(platform_id: int, payload: TargetSaveIn, db: Session = Depends(get_db)):
    return platform_target_service.save_platform_target(db, platform_id, payload)


# ---------------- 系统&零部件性能目标（KC / 衬套） ----------------
@router.get("/{platform_id}/system-target")
def get_system_target(platform_id: int, db: Session = Depends(get_db)):
    return system_target_service.get_system_target(db, platform_id)


@router.put("/{platform_id}/system-target")
def save_system_target(platform_id: int, payload: SystemTargetSaveIn, db: Session = Depends(get_db)):
    return system_target_service.save_system_target(db, platform_id, payload)
