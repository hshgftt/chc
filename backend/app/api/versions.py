"""版本管控接口（通用快照版本层）。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.version import VersionCreateIn
from ..services import version_service

router = APIRouter(prefix="/versions", tags=["versions"])


@router.get("")
def list_versions(owner_type: str, owner_id: int, scope: str, db: Session = Depends(get_db)):
    """版本列表（不含快照内容），按版本号倒序。"""
    return version_service.list_versions(db, owner_type, owner_id, scope)


@router.post("")
def create_version(payload: VersionCreateIn, db: Session = Depends(get_db)):
    """升版：把当前工作区冻结为新版本。V2 起 reason 必填。"""
    return version_service.freeze(
        db, payload.owner_type, payload.owner_id, payload.scope, reason=payload.reason
    )


@router.get("/{version_id}")
def get_version(version_id: int, db: Session = Depends(get_db)):
    """版本详情（含快照内容）。"""
    return version_service.get_version(db, version_id)


@router.post("/{version_id}/restore")
def restore_version(version_id: int, db: Session = Depends(get_db)):
    """把历史版本回放进工作区（覆盖当前编辑态，不产生新版本）。"""
    return version_service.restore(db, version_id)
