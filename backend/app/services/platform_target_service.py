"""平台目标服务（v2）：复用目标矩阵服务，scope = platform。

- 列叫「本平台」，车辆基本信息本列可手填，并实时给出与核心竞品的对比；
- 竞争力 / LACU 读取时现算；
- 读写落在当前草稿 revision（platform scope 版本线），保存需草稿状态 + 编辑权限。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..domains import DOMAIN_PLATFORM_TARGET, SCOPE_PLATFORM
from ..errors import ConflictError, ValidationError
from ..models import Platform
from ..schemas.target import TargetSaveIn
from . import member_service, platform_service, revision_service, target_service


def _get_platform(db: Session, platform_id: str) -> Platform:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    return platform


def _resolve_revision(db: Session, platform: Platform, revision_id: str | None, actor):
    if revision_id:
        rev = revision_service.get_revision(db, revision_id)
        if rev.scope_type != SCOPE_PLATFORM or rev.scope_id != platform.id:
            raise ValidationError("版本不属于该平台")
        return rev
    return revision_service.current_revision(
        db, SCOPE_PLATFORM, platform.id, actor.id if actor else None, create=True, commit=True
    )


def get_platform_target(
    db: Session,
    platform_id: str,
    revision_id: str | None = None,
    actor=None,
) -> dict:
    platform = _get_platform(db, platform_id)
    rev = _resolve_revision(db, platform, revision_id, actor)
    basic = platform_service._load_basic(db, rev.id)
    data = target_service.get_target_matrix(
        db,
        rev,
        self_name="本平台",
        owner_key=platform.id,
        vehicle_basic_sources=None,
        compare_vehicle_basic=True,
        context={
            "driving_style": (basic.get("inputs") or {}).get("platform_scheme"),
            "team": basic.get("team") or {},
        },
        extra={"platform": platform_service._serialize_platform_brief(db, platform)},
    )
    data["refs"] = []
    return data


def save_platform_target(
    db: Session,
    platform_id: str,
    payload: TargetSaveIn,
    actor=None,
    revision_id: str | None = None,
) -> dict:
    platform = _get_platform(db, platform_id)
    if revision_id:
        rev = revision_service.get_revision(db, revision_id)
        if rev.scope_type != SCOPE_PLATFORM or rev.scope_id != platform.id:
            raise ValidationError("版本不属于该平台")
        if rev.status != "draft":
            raise ConflictError("当前版本已提交审批或已发布，不可编辑")
    else:
        rev = revision_service.current_revision(db, SCOPE_PLATFORM, platform.id, actor.id if actor else None)
        if rev.status != "draft":
            raise ConflictError("当前版本已提交审批或已发布，不可编辑")
    member_service.require_edit(db, actor, SCOPE_PLATFORM, platform.id, DOMAIN_PLATFORM_TARGET)
    try:
        target_service.save_target_matrix(
            db,
            rev,
            payload,
            owner_key=platform.id,
            skip_vehicle_basic_self=False,
            actor_id=actor.id if actor else None,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_platform_target(db, platform_id, revision_id=rev.id)
