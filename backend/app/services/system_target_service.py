"""系统&零部件性能目标服务（v2，scope = platform）。

结构驱动：
- 行来自结构层 structure_row（owner_key = platform.id，module_key = kc / bushing / bushingStiffness / bushingParam / bushingHydraulic）；
- 列来自 structure_module.columns（kc 为前/后悬架方案列；衬套子表为方向/目标列）；
- 目标值落 metric_value：row_id = structure_row.id，field_key = 'value'，dim_key = 列键（col_key）。

保存按数据集整组替换：只动请求体里出现的 dataset（dataset = "system.<module_key>"），未提交的模块保持原值。
"""
from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..domains import DOMAIN_PLATFORM_SYSTEM_TARGET, SCOPE_PLATFORM, SYSTEM_MODULES
from ..errors import ConflictError, ValidationError
from ..models import MetricValue, Platform, StructureModule, StructureRow
from ..schemas.platform import SystemTargetSaveIn
from . import member_service, platform_service, revision_service, value_service

MODULE_BY_DATASET = {f"system.{m['module_key']}": m for m in SYSTEM_MODULES}


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "是" if v else "否"
    return str(v)


def _parse_columns(columns) -> list[dict]:
    """把结构接口的 columns 统一解析为 [{key,label,input,options,width}]。"""
    out: list[dict] = []
    if not columns:
        return out
    if isinstance(columns, dict):
        # KC：{front: ["前悬架|单球头麦弗逊"], rear: ["后悬架|..."]}
        for side, label_prefix in (("front", "前悬架"), ("rear", "后悬架")):
            items = columns.get(side)
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        col = dict(item)
                        col.setdefault("key", str(item.get("scheme") or item.get("label") or ""))
                        col.setdefault("label", str(item.get("label") or col["key"]))
                        out.append(col)
                    else:
                        text = str(item)
                        label = text.replace("|", " · ") if "|" in text else f"{label_prefix} · {text}"
                        out.append({"key": f"{side}::{text}", "label": label, "input": "text"})
        # 其它 dict 形式：{scheme: [...]}
        if not out:
            for prefix, items in columns.items():
                if isinstance(items, list):
                    for item in items:
                        text = str(item)
                        out.append({"key": f"{prefix}::{text}", "label": f"{prefix} · {text}", "input": "text"})
    elif isinstance(columns, list):
        for item in columns:
            if isinstance(item, str):
                out.append({"key": item, "label": item, "input": "text"})
            elif isinstance(item, dict):
                col = dict(item)
                col.setdefault("key", str(col.get("label") or ""))
                col.setdefault("label", col["key"])
                col.setdefault("input", "text")
                out.append(col)
    return [c for c in out if c.get("key")]


def _module_rows(db: Session, platform_id: str, module_key: str) -> tuple[list[StructureRow], StructureModule | None]:
    rows = list(
        db.scalars(
            select(StructureRow)
            .where(
                StructureRow.owner_key == platform_id,
                StructureRow.module_key == module_key,
                StructureRow.is_active.is_(True),
            )
            .order_by(StructureRow.sort_no, StructureRow.id)
        )
    )
    mod = db.scalar(
        select(StructureModule).where(
            StructureModule.owner_key == platform_id, StructureModule.module_key == module_key
        )
    )
    return rows, mod


def _resolve_revision(db: Session, platform: Platform, revision_id: str | None, actor):
    if revision_id:
        rev = revision_service.get_revision(db, revision_id)
        if rev.scope_type != SCOPE_PLATFORM or rev.scope_id != platform.id:
            raise ValidationError("版本不属于该平台")
        return rev
    return revision_service.current_revision(
        db, SCOPE_PLATFORM, platform.id, actor.id if actor else None, create=True, commit=True
    )


def get_system_target(
    db: Session,
    platform_id: str,
    revision_id: str | None = None,
    actor=None,
) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    rev = _resolve_revision(db, platform, revision_id, actor)

    mvs = value_service.get_metric_values(db, rev.id)
    mv_map: dict[str, dict[str, str]] = {}
    for m in mvs:
        if m.field_key != "value":
            continue
        mv_map.setdefault(m.row_id, {})[m.dim_key] = m.text_value or ""

    modules_out: list[dict] = []
    for spec in SYSTEM_MODULES:
        module_key = spec["module_key"]
        srows, mod = _module_rows(db, platform.id, module_key)
        target_columns = _parse_columns(mod.columns if mod else None)
        col_keys = {c["key"] for c in target_columns}

        sections: dict[str, dict] = {}
        for sr in srows:
            data = sr.attrs or {}
            row_key = sr.row_key
            sec_key = sr.section_key or "all"
            if sec_key not in sections:
                label = (spec.get("section_labels") or {}).get(sec_key) or sec_key.replace("|", " · ")
                sections[sec_key] = {"key": sec_key, "label": label, "rows": []}
            stored = mv_map.get(sr.id, {})
            sections[sec_key]["rows"].append(
                {
                    "row_key": row_key,
                    "row_id": sr.id,
                    "row_index": sr.sort_no,
                    "data": {k: _fmt(data.get(k)) for k, _ in spec["info_fields"]},
                    "raw": data,
                    "cells": {ck: stored.get(ck, "") for ck in col_keys},
                }
            )

        modules_out.append(
            {
                "module_key": module_key,
                "module_name": mod.module_name if mod else module_key,
                "dataset": f"system.{module_key}",
                "info_fields": [{"key": k, "label": lb} for k, lb in spec["info_fields"]],
                "target_columns": target_columns,
                "sections": list(sections.values()),
                "row_count": len(srows),
            }
        )

    return {
        "platform": {
            "id": platform.id,
            "external_id": platform.external_platform_id,
            "name": platform.name,
            "platform_type": platform.platform_type,
        },
        "modules": modules_out,
        "revision_id": rev.id,
        "rev_no": rev.rev_no,
        "status": rev.status,
    }


def save_system_target(
    db: Session,
    platform_id: str,
    payload: SystemTargetSaveIn,
    actor=None,
    revision_id: str | None = None,
) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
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
    member_service.require_edit(db, actor, SCOPE_PLATFORM, platform.id, DOMAIN_PLATFORM_SYSTEM_TARGET)

    # 允许的 (row_key → row_id, col_key) 集合
    allowed: dict[str, tuple[dict[str, str], set[str]]] = {}
    module_row_ids: dict[str, list[str]] = {}
    for spec in SYSTEM_MODULES:
        dataset = f"system.{spec['module_key']}"
        srows, mod = _module_rows(db, platform.id, spec["module_key"])
        allowed[dataset] = ({r.row_key: r.id for r in srows}, {c["key"] for c in _parse_columns(mod.columns if mod else None)})
        module_row_ids[dataset] = [r.id for r in srows]

    per_dataset: dict[str, list[dict]] = {}
    for dataset, rows in payload.cells.items():
        if dataset not in allowed:
            raise ValidationError(f"未知数据集：{dataset}")
        row_map, col_keys = allowed[dataset]
        bucket = per_dataset.setdefault(dataset, [])
        for row_key, cols in rows.items():
            if row_key not in row_map:
                raise ValidationError(f"未知结构行：{dataset}/{row_key}")
            for col_key, value in cols.items():
                if col_key not in col_keys:
                    raise ValidationError(f"未知目标列：{dataset}/{col_key}")
                raw = (value or "").strip() if isinstance(value, str) else ("" if value is None else str(value))
                if not raw:
                    continue
                bucket.append(
                    {
                        "row_id": row_map[row_key],
                        "field_key": "value",
                        "dim_key": col_key,
                        "value_form": None,
                        "text_value": raw,
                    }
                )

    try:
        for dataset, items in per_dataset.items():
            rids = module_row_ids[dataset]
            if rids:
                db.execute(
                    delete(MetricValue).where(MetricValue.revision_id == rev.id, MetricValue.row_id.in_(rids))
                )
                db.flush()
            if items:
                value_service.upsert_metric_values(db, rev.id, items, actor_id=actor.id if actor else None, force=True)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_system_target(db, platform_id, revision_id=rev.id)
