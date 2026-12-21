"""通用页面装配 / 批量写接口（页面配方引擎）。

- GET  .../pages/{page_key}?revision=current|latest|draft|<版本id>  → PageView（面板 + 行 + 单元格 + version）
- PUT  .../pages/{page_key}/cells    批量 upsert 指标单元格（带 version 乐观锁，冲突 409 STALE_VERSION）
- PUT  .../pages/{page_key}/form     批量 upsert 表单值（按配方翻译逻辑域 form_key）
- PUT  .../pages/{page_key}/sources  整体替换车型列（保留 e:<id> 列 id，dim_key 不漂移）
- POST .../pages/{page_key}/notes    写备注
- PUT  .../sub-projects/.../pages/{page_key}/pin  引用开发策划（pinned / follow_latest）
- POST .../sub-projects/.../pages/{page_key}/bds-fill  BDS 预设值写入草稿
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..domains import SCOPE_PLATFORM, SCOPE_SUB_PROJECT
from ..schemas.page import (
    BdsFillIn,
    CellBatchIn,
    FormBatchIn,
    NoteIn,
    PageView,
    RefPinIn,
    SourceIn,
)
from ..services import page_service
from .deps import get_current_user

router = APIRouter(tags=["pages"])


def _draft_revision(db: Session, scope_type: str, scope_id: str, user):
    rev = page_service.resolve_revision(db, scope_type, scope_id, "current", user)
    return rev


# ================================================================ 平台开发页
@router.get("/platforms/{platform_id}/pages/{page_key}", response_model=PageView)
def get_platform_page(
    platform_id: str,
    page_key: str,
    revision: str | None = Query(default="current", description="current / latest / draft / 版本 id"),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return page_service.build_platform_page(db, platform_id, page_key, revision, actor=user)


@router.put("/platforms/{platform_id}/pages/{page_key}/cells", response_model=PageView)
def put_platform_cells(
    platform_id: str,
    page_key: str,
    payload: CellBatchIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_PLATFORM, platform_id, user)
    rev_id = rev.id
    page_service.write_cells(db, rev, page_key, payload.items, user)
    return page_service.build_platform_page(db, platform_id, page_key, rev_id, actor=user)


@router.put("/platforms/{platform_id}/pages/{page_key}/form", response_model=PageView)
def put_platform_form(
    platform_id: str,
    page_key: str,
    payload: FormBatchIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_PLATFORM, platform_id, user)
    rev_id = rev.id
    page_service.write_form(db, rev, page_key, payload.items, user)
    return page_service.build_platform_page(db, platform_id, page_key, rev_id, actor=user)


@router.put("/platforms/{platform_id}/pages/{page_key}/sources", response_model=PageView)
def put_platform_sources(
    platform_id: str,
    page_key: str,
    sources: list[SourceIn],
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_PLATFORM, platform_id, user)
    rev_id = rev.id
    page_service.write_sources(db, rev, page_key, sources, user)
    return page_service.build_platform_page(db, platform_id, page_key, rev_id, actor=user)


@router.post("/platforms/{platform_id}/pages/{page_key}/notes", status_code=201)
def post_platform_note(
    platform_id: str,
    page_key: str,
    payload: NoteIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_PLATFORM, platform_id, user)
    return page_service.add_note(db, rev, page_key, payload, user)


# ================================================================ 子项目页（目标定义）
@router.get("/sub-projects/{sub_project_id}/pages/{page_key}", response_model=PageView)
def get_sub_project_page(
    sub_project_id: str,
    page_key: str,
    revision: str | None = Query(default="current", description="current / latest / draft / 版本 id"),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return page_service.build_sub_project_page(db, sub_project_id, page_key, revision, actor=user)


@router.put("/sub-projects/{sub_project_id}/pages/{page_key}/cells", response_model=PageView)
def put_sub_project_cells(
    sub_project_id: str,
    page_key: str,
    payload: CellBatchIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_SUB_PROJECT, sub_project_id, user)
    rev_id = rev.id
    page_service.write_cells(db, rev, page_key, payload.items, user)
    return page_service.build_sub_project_page(db, sub_project_id, page_key, rev_id, actor=user)


@router.put("/sub-projects/{sub_project_id}/pages/{page_key}/form", response_model=PageView)
def put_sub_project_form(
    sub_project_id: str,
    page_key: str,
    payload: FormBatchIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_SUB_PROJECT, sub_project_id, user)
    rev_id = rev.id
    page_service.write_form(db, rev, page_key, payload.items, user)
    return page_service.build_sub_project_page(db, sub_project_id, page_key, rev_id, actor=user)


@router.put("/sub-projects/{sub_project_id}/pages/{page_key}/sources", response_model=PageView)
def put_sub_project_sources(
    sub_project_id: str,
    page_key: str,
    sources: list[SourceIn],
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_SUB_PROJECT, sub_project_id, user)
    rev_id = rev.id
    page_service.write_sources(db, rev, page_key, sources, user)
    return page_service.build_sub_project_page(db, sub_project_id, page_key, rev_id, actor=user)


@router.post("/sub-projects/{sub_project_id}/pages/{page_key}/notes", status_code=201)
def post_sub_project_note(
    sub_project_id: str,
    page_key: str,
    payload: NoteIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_SUB_PROJECT, sub_project_id, user)
    return page_service.add_note(db, rev, page_key, payload, user)


@router.put("/sub-projects/{sub_project_id}/pages/{page_key}/pin")
def put_sub_project_pin(
    sub_project_id: str,
    page_key: str,
    payload: RefPinIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_SUB_PROJECT, sub_project_id, user)
    return page_service.pin_reference(db, rev, page_key, payload.ref_revision_id, user)


@router.post("/sub-projects/{sub_project_id}/pages/{page_key}/bds-fill")
def post_sub_project_bds_fill(
    sub_project_id: str,
    page_key: str,
    payload: BdsFillIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rev = _draft_revision(db, SCOPE_SUB_PROJECT, sub_project_id, user)
    return page_service.apply_bds(db, rev, page_key, payload.dataset, payload.score, user)
