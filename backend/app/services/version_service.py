"""版本管控服务：通用快照版本层（data_version）。

语义（统一一种，替代旧版「活跃版归档后清空 / 分区复制」两套互相矛盾的做法）：
- 工作区（matrix_cell / dataset_record / catalog_item / target_entity）始终是「当前编辑态」；
- 升版 = 把当前工作区按 scope 冻结为一条不可变快照，版本号 scope 内递增（max + 1）；
- 首发版（V1）升版原因可空，V2 起升版原因必填；
- 历史版本只读，可查看摘要或「恢复」——恢复就是把快照回放进工作区（复用各业务域既有保存函数）；
- 平台基本信息（平台输入 + 晋阶节点）额外启用「只能升版不能直接改」：存在版本后 PUT 保存被拒，
  必须走 POST /platforms/{id}/basic/upgrade（写工作区 + 冻结新版本，原因必填）。

scope 是业务域而不是页面：platform.basic / platform.target / platform.system_target /
target.definition / planning。
"""
from __future__ import annotations

import copy
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..domains import (
    DS_TARGET_DEFINITION,
    OWNER_PLATFORM,
    OWNER_PROJECT,
    OWNER_SUB_PROJECT,
    SCOPE_PLANNING,
    SCOPE_PLATFORM_BASIC,
    SCOPE_PLATFORM_SYSTEM_TARGET,
    SCOPE_PLATFORM_TARGET,
    SCOPE_TARGET_DEFINITION,
    TARGET_DATASET_CODES,
)
from ..models import CatalogItem, DataVersion, Platform, Project, SubProject, TargetEntity
from ..schemas.platform import PlatformBasicIn, SystemTargetSaveIn
from ..schemas.planning import PlanningSaveIn
from ..schemas.target import TargetSaveIn
from .store import get_cells, get_records

PLANNING_PROJECT_FIELDS = (
    "code", "name", "brand", "series", "is_export", "sales_regions", "product_director",
    "rd_manager", "project_supervisor", "performance_supervisor", "platform_id",
    "project_type", "project_type_note", "change_points", "improvement", "background",
    "driving_style", "market_position",
)


# ---------------------------------------------------------------- 工具
def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _check_owner(db: Session, owner_type: str, owner_id: int) -> None:
    model = {"platform": Platform, "project": Project, "sub_project": SubProject}.get(owner_type)
    if model is None:
        raise ValueError(f"未知主体类型：{owner_type}")
    if db.get(model, owner_id) is None:
        raise LookupError("主体不存在")


def _serialize(v: DataVersion, *, detail: bool = False) -> dict:
    out = {
        "id": v.id,
        "owner_type": v.owner_type,
        "owner_id": v.owner_id,
        "scope": v.scope,
        "version": v.version,
        "reason": v.reason,
        "created_by": v.created_by,
        "created_at": _iso(v.created_at),
    }
    if detail:
        out["payload"] = v.payload or {}
    return out


def latest_version(db: Session, owner_type: str, owner_id: int, scope: str) -> int:
    return int(
        db.scalar(
            select(func.max(DataVersion.version)).where(
                DataVersion.owner_type == owner_type,
                DataVersion.owner_id == owner_id,
                DataVersion.scope == scope,
            )
        )
        or 0
    )


# ---------------------------------------------------------------- 各业务域快照 / 回放
def _target_snapshot(
    db: Session,
    owner_type: str,
    owner_id: int,
    *,
    sub_project_id: int | None = None,
    platform_id: int | None = None,
) -> dict:
    """目标矩阵（目标定义 / 平台目标）快照：与 TargetSaveIn 同构，恢复时直接回放保存逻辑。"""
    recs = get_records(db, owner_type, owner_id, DS_TARGET_DEFINITION)
    raw_def = (recs[0].payload if recs else {}) or {}
    definition = {
        "market_position": raw_def.get("market_position"),
        "principles": raw_def.get("principles"),
        "data_sources": raw_def.get("data_sources") or {},
        "attachments": raw_def.get("attachments") or [],
        "notes": raw_def.get("notes"),
    }
    entities = list(
        db.scalars(
            select(TargetEntity)
            .where(TargetEntity.owner_type == owner_type, TargetEntity.owner_id == owner_id)
            .order_by(TargetEntity.id)
        )
    )
    entities_out = [
        {
            "key": f"e:{e.id}",
            "role": e.role,
            "vehicle_id": e.vehicle_id,
            "name": e.name or "",
            "sort_order": e.sort_order or 0,
        }
        for e in entities
    ]
    cells_out: dict[str, dict[str, dict[str, dict]]] = {}
    for c in get_cells(db, owner_type, owner_id, TARGET_DATASET_CODES):
        cells_out.setdefault(c.dataset, {}).setdefault(c.row_key, {})[f"e:{c.col_key}"] = {
            "raw_value": c.raw_value,
            "format": c.metric_format,
        }
    owner_cond = (
        CatalogItem.sub_project_id == sub_project_id
        if sub_project_id is not None
        else CatalogItem.platform_id == platform_id
    )
    custom = list(
        db.scalars(
            select(CatalogItem)
            .where(owner_cond, CatalogItem.dataset.in_(TARGET_DATASET_CODES))
            .order_by(CatalogItem.sort_order, CatalogItem.id)
        )
    )
    custom_out = [
        {
            "metric_key": m.metric_key,
            "dataset": m.dataset,
            "group_code": m.group_code,
            "name": m.name,
            "sort_order": m.sort_order or 950,
        }
        for m in custom
    ]
    return {
        "definition": definition,
        "entities": entities_out,
        "cells": cells_out,
        "custom_metrics": custom_out,
    }


def _target_apply(
    db: Session,
    owner_type: str,
    owner_id: int,
    payload: dict,
    *,
    self_name: str,
    skip_vehicle_basic_self: bool,
    sub_project_id: int | None = None,
    platform_id: int | None = None,
) -> None:
    from .target_service import save_target_matrix

    save_target_matrix(
        db,
        owner_type,
        owner_id,
        TargetSaveIn(**copy.deepcopy(payload or {})),
        self_name=self_name,
        skip_vehicle_basic_self=skip_vehicle_basic_self,
        sub_project_id=sub_project_id,
        platform_id=platform_id,
    )


def _platform_basic_snapshot(db: Session, platform_id: int) -> dict:
    from . import platform_target_service

    basic = platform_target_service.get_platform_basic(db, platform_id)["basic"]
    return copy.deepcopy(basic)


def _platform_basic_apply(db: Session, platform_id: int, payload: dict) -> None:
    from . import platform_target_service

    platform_target_service.write_platform_basic(
        db, platform_id, PlatformBasicIn(**copy.deepcopy(payload or {}))
    )
    db.commit()


def _platform_target_snapshot(db: Session, platform_id: int) -> dict:
    return _target_snapshot(db, OWNER_PLATFORM, platform_id, platform_id=platform_id)


def _platform_target_apply(db: Session, platform_id: int, payload: dict) -> None:
    _target_apply(
        db, OWNER_PLATFORM, platform_id, payload,
        self_name="本平台", skip_vehicle_basic_self=False, platform_id=platform_id,
    )


def _system_target_snapshot(db: Session, platform_id: int) -> dict:
    cells_out: dict[str, dict[str, dict[str, str]]] = {}
    for c in get_cells(db, OWNER_PLATFORM, platform_id):
        if not c.dataset.startswith("system."):
            continue
        cells_out.setdefault(c.dataset, {}).setdefault(c.row_key, {})[c.col_key] = c.raw_value
    return {"cells": cells_out}


def _system_target_apply(db: Session, platform_id: int, payload: dict) -> None:
    from .system_target_service import save_system_target

    save_system_target(db, platform_id, SystemTargetSaveIn(cells=copy.deepcopy((payload or {}).get("cells") or {})))


def _planning_snapshot(db: Session, project_id: int) -> dict:
    from .planning_service import get_planning

    data = get_planning(db, project_id)
    p = data["project"]
    subs_out = []
    for sp in data["sub_projects"]:
        subs_out.append(
            {
                "id": sp["id"],
                "name": sp["name"],
                "platform_id": sp.get("platform_id"),
                "front_suspension": sp.get("front_suspension"),
                "rear_suspension": sp.get("rear_suspension"),
                "vehicle_param": copy.deepcopy(sp.get("vehicle_param") or {}),
                "tuning_plans": [
                    {k: v for k, v in plan.items() if k != "record_key"}
                    for plan in sp.get("tuning_plans") or []
                ],
                "work_stage": copy.deepcopy(sp.get("work_stage") or {"category": None, "stages": {}}),
                "project_node": copy.deepcopy(sp.get("project_node") or {"nodes": {}}),
                "process_controls": [
                    {
                        "stage_code": pc.get("stage_code"),
                        "category": pc.get("category"),
                        "items": copy.deepcopy(pc.get("items") or {}),
                    }
                    for pc in sp.get("process_controls") or []
                ],
            }
        )
    files_out = [
        {k: v for k, v in f.items() if k != "record_key"} for f in data.get("support_files") or []
    ]
    return {
        "project": {k: copy.deepcopy(p.get(k)) for k in PLANNING_PROJECT_FIELDS},
        "sub_projects": subs_out,
        "support_files": files_out,
    }


def _planning_apply(db: Session, project_id: int, payload: dict) -> None:
    from .planning_service import save_planning

    data = copy.deepcopy(payload or {})
    existing = set(db.scalars(select(SubProject.id).where(SubProject.project_id == project_id)))
    for sp in data.get("sub_projects") or []:
        # 子项目已被删除时按新增处理（历史 id 不复用）
        if sp.get("id") is not None and sp["id"] not in existing:
            sp["id"] = None
    save_planning(db, project_id, PlanningSaveIn(**data))


def _target_definition_snapshot(db: Session, sub_project_id: int) -> dict:
    return _target_snapshot(db, OWNER_SUB_PROJECT, sub_project_id, sub_project_id=sub_project_id)


def _target_definition_apply(db: Session, sub_project_id: int, payload: dict) -> None:
    _target_apply(
        db, OWNER_SUB_PROJECT, sub_project_id, payload,
        self_name="本项目", skip_vehicle_basic_self=True, sub_project_id=sub_project_id,
    )


SCOPES: dict[str, dict] = {
    SCOPE_PLATFORM_BASIC: {
        "label": "平台基本信息",
        "owner_type": OWNER_PLATFORM,
        "snapshot": _platform_basic_snapshot,
        "apply": _platform_basic_apply,
    },
    SCOPE_PLATFORM_TARGET: {
        "label": "平台目标",
        "owner_type": OWNER_PLATFORM,
        "snapshot": _platform_target_snapshot,
        "apply": _platform_target_apply,
    },
    SCOPE_PLATFORM_SYSTEM_TARGET: {
        "label": "系统&零部件性能目标",
        "owner_type": OWNER_PLATFORM,
        "snapshot": _system_target_snapshot,
        "apply": _system_target_apply,
    },
    SCOPE_PLANNING: {
        "label": "开发策划",
        "owner_type": OWNER_PROJECT,
        "snapshot": _planning_snapshot,
        "apply": _planning_apply,
    },
    SCOPE_TARGET_DEFINITION: {
        "label": "目标定义",
        "owner_type": OWNER_SUB_PROJECT,
        "snapshot": _target_definition_snapshot,
        "apply": _target_definition_apply,
    },
}


def _scope_spec(scope: str, owner_type: str | None = None) -> dict:
    spec = SCOPES.get(scope)
    if spec is None:
        raise ValueError(f"未知版本域：{scope}")
    if owner_type is not None and spec["owner_type"] != owner_type:
        raise ValueError(f"版本域 {scope} 的主体类型应为 {spec['owner_type']}，收到 {owner_type}")
    return spec


# ---------------------------------------------------------------- 对外服务
def list_versions(db: Session, owner_type: str, owner_id: int, scope: str) -> dict:
    _scope_spec(scope, owner_type)
    _check_owner(db, owner_type, owner_id)
    rows = list(
        db.scalars(
            select(DataVersion)
            .where(
                DataVersion.owner_type == owner_type,
                DataVersion.owner_id == owner_id,
                DataVersion.scope == scope,
            )
            .order_by(DataVersion.version.desc())
        )
    )
    latest = rows[0].version if rows else 0
    items = []
    for r in rows:
        item = _serialize(r)
        item["is_latest"] = r.version == latest
        items.append(item)
    return {
        "owner_type": owner_type,
        "owner_id": owner_id,
        "scope": scope,
        "scope_label": SCOPES[scope]["label"],
        "latest_version": latest,
        "items": items,
    }


def freeze(
    db: Session,
    owner_type: str,
    owner_id: int,
    scope: str,
    *,
    reason: str | None = None,
    created_by: str = "system",
) -> dict:
    """把当前工作区冻结为新版本。V2 起必须填写升版原因。"""
    spec = _scope_spec(scope, owner_type)
    _check_owner(db, owner_type, owner_id)
    latest = latest_version(db, owner_type, owner_id, scope)
    text = (reason or "").strip()
    if latest >= 1 and not text:
        raise ValueError("升版必须填写升版原因")
    payload: dict = spec["snapshot"](db, owner_id)
    row = DataVersion(
        owner_type=owner_type,
        owner_id=owner_id,
        scope=scope,
        version=latest + 1,
        reason=text or None,
        payload=payload,
        created_by=created_by,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    out = _serialize(row)
    out["is_latest"] = True
    return out


def get_version(db: Session, version_id: int) -> dict:
    row = db.get(DataVersion, version_id)
    if row is None:
        raise LookupError("版本不存在")
    out = _serialize(row, detail=True)
    out["is_latest"] = row.version == latest_version(db, row.owner_type, row.owner_id, row.scope)
    return out


def restore(db: Session, version_id: int) -> dict:
    """把历史版本快照回放进工作区（覆盖当前编辑态，不产生新版本）。"""
    row = db.get(DataVersion, version_id)
    if row is None:
        raise LookupError("版本不存在")
    spec = _scope_spec(row.scope, row.owner_type)
    _check_owner(db, row.owner_type, row.owner_id)
    spec["apply"](db, row.owner_id, row.payload or {})
    return {
        "restored": True,
        "version": row.version,
        "scope": row.scope,
        "owner_type": row.owner_type,
        "owner_id": row.owner_id,
        "latest_version": latest_version(db, row.owner_type, row.owner_id, row.scope),
    }
