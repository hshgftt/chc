"""版本管控接口（活跃版 / 历史版两态版本层）。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.version import VersionCreateIn, VersionReasonIn
from ..services import version_service

router = APIRouter(prefix="/versions", tags=["versions"])


@router.get("")
def list_versions(owner_type: str, owner_id: int, scope: str, db: Session = Depends(get_db)):
    """版本列表（不含快照内容），按版本号倒序。含 active_version / active_reason / items（历史版）。"""
    return version_service.list_versions(db, owner_type, owner_id, scope)


@router.post("")
def create_version(payload: VersionCreateIn, db: Session = Depends(get_db)):
    """升版：把当前活跃版归档为只读历史版。V2 起 reason 必填；inherit_prev=True 为复制式升版。"""
    return version_service.upgrade(
        db,
        payload.owner_type,
        payload.owner_id,
        payload.scope,
        reason=payload.reason,
        inherit_prev=payload.inherit_prev,
    )


@router.put("/reason")
def update_active_reason(payload: VersionReasonIn, db: Session = Depends(get_db)):
    """修改当前活跃版的升版原因（V2 起）。"""
    return version_service.set_reason(
        db, payload.owner_type, payload.owner_id, payload.scope, payload.reason or ""
    )


@router.get("/latest-preview")
def preview_latest_version(owner_type: str, owner_id: int, scope: str, db: Session = Depends(get_db)):
    """最近一条历史版的只读预览（页面进入「历史版只读模式」时用）。"""
    row = version_service.latest_row(db, owner_type, owner_id, scope)
    if row is None:
        raise LookupError("尚无历史版")
    return version_service.preview(db, row.id)


@router.get("/{version_id}")
def get_version(version_id: int, db: Session = Depends(get_db)):
    """版本详情（含快照内容）。"""
    return version_service.get_version(db, version_id)


@router.get("/{version_id}/preview")
def preview_version(version_id: int, db: Session = Depends(get_db)):
    """历史版只读预览（与最新读取接口同构的视图数据，不改动活跃版）。"""
    return version_service.preview(db, version_id)


@router.post("/{version_id}/restore")
def restore_version(version_id: int, db: Session = Depends(get_db)):
    """把历史版快照覆盖回活跃版当前内容（不产生新版本）。"""
    return version_service.restore(db, version_id)
