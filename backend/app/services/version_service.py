"""版本管控服务：活跃版 / 历史版两态版本层（data_version）。

业务语义（按 VD 需求文档核对）：
- **活跃版**永远只有一份，存在各业务原表里（matrix_cell / dataset_record / catalog_item /
  target_entity / project / sub_project 等）；
- **升版** = 把活跃版**归本页的字段**归档为一条只读历史版快照（data_version 新行，版本号递增），
  随后活跃版字段清空（默认）或继承上一版（inherit_prev=True，复制式升版）——
  归档的始终是「上一版」的内容，升版后页面上看到的是新活跃版（版本号 +1）；
- **活跃版升版原因**：记在 dataset_record `version.meta`（scope 维度）；首发 V1 无原因，
  V2 起必填，页面只在 活跃版版本号 >= 2 时展示；
- **历史版只读**：只能查看 / 恢复 / 导出，不可编辑保存；
- **只能升版不能直接改**：platform.basic（平台输入 + 晋阶节点）存在历史版后 PUT 保存被拒，
  必须走升版保存（写入本次变更 + 归档旧版 + 生成新活跃版）；
- **平台分区升版**：platform.target / platform.system_target 每个 scope 就是一个分区，
  只升指定分区，互不影响（无数据也可升版，复制最新版）。

scope 是业务域而不是页面：platform.basic / platform.target / platform.system_target /
planning / target.definition。新增分区只需在 SCOPES 登记 snapshot / write / clear。
"""
from __future__ import annotations

import copy
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..domains import (
    OWNER_PLATFORM,
    OWNER_PROJECT,
    OWNER_SUB_PROJECT,
    SCOPE_PLANNING,
    SCOPE_PLATFORM_BASIC,
    SCOPE_PLATFORM_SYSTEM_TARGET,
    SCOPE_PLATFORM_TARGET,
    SCOPE_TARGET_DEFINITION,
    TARGET_DATASET_CODES,
    DS_TARGET_DEFINITION,
)
from ..models import (
    CatalogItem,
    DataVersion,
    MatrixCell,
    Platform,
    Project,
    SubProject,
    TargetEntity,
)
from ..schemas.platform import PlatformBasicIn, SystemTargetSaveIn
from ..schemas.planning import PlanningSaveIn
from ..schemas.target import TargetSaveIn
from .store import get_cells, get_records, set_record

OWNER_MODELS = {"platform": Platform, "project": Project, "sub_project": SubProject}
DS_VERSION_META = "version.meta"  # 活跃版元信息：active{scope: 原因}, cleared{scope: true}

PLANNING_PROJECT_FIELDS = (
    "code", "name", "brand", "series", "is_export", "sales_regions", "product_director",
    "rd_manager", "project_supervisor", "performance_supervisor", "platform_id",
    "project_type", "project_type_note", "change_points", "improvement", "background",
    "driving_style", "market_position",
)
PLANNING_CLEARED_PROJECT = {
    "name": "（待填写）",
    "brand": None,
    "series": None,
    "is_export": None,
    "sales_regions": [],
    "product_director": None,
    "rd_manager": None,
    "project_supervisor": None,
    "performance_supervisor": None,
    "project_type": None,
    "project_type_note": None,
    "change_points": None,
    "improvement": {},
    "background": None,
    "driving_style": None,
    "market_position": None,
}


# ---------------------------------------------------------------- 工具
def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _check_owner(db: Session, owner_type: str, owner_id: int) -> None:
    model = OWNER_MODELS.get(owner_type)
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
    """已归档历史版的最大版本号；0 表示尚未升版（活跃版即首发 V1）。"""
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


def active_version(db: Session, owner_type: str, owner_id: int, scope: str) -> int:
    """当前活跃版版本号 = 历史版最大版本号 + 1。"""
    return latest_version(db, owner_type, owner_id, scope) + 1


def _meta(db: Session, owner_type: str, owner_id: int) -> dict:
    recs = get_records(db, owner_type, owner_id, DS_VERSION_META)
    return copy.deepcopy((recs[0].payload if recs else None) or {})


def active_reason(db: Session, owner_type: str, owner_id: int, scope: str) -> str | None:
    return (_meta(db, owner_type, owner_id).get("active") or {}).get(scope)


def is_cleared(db: Session, owner_type: str, owner_id: int, scope: str) -> bool:
    return bool((_meta(db, owner_type, owner_id).get("cleared") or {}).get(scope))


def _patch_meta(
    db: Session,
    owner_type: str,
    owner_id: int,
    scope: str,
    *,
    reason: str | None = None,
    set_reason: bool = False,
    cleared: bool | None = None,
) -> None:
    if owner_type not in (OWNER_PLATFORM, OWNER_PROJECT):
        return
    meta = _meta(db, owner_type, owner_id)
    active = meta.setdefault("active", {})
    cleared_map = meta.setdefault("cleared", {})
    if set_reason:
        if reason:
            active[scope] = reason
        else:
            active.pop(scope, None)
    if cleared is True:
        cleared_map[scope] = True
    elif cleared is False:
        cleared_map.pop(scope, None)
    meta["active"] = active
    meta["cleared"] = cleared_map
    set_record(db, owner_type, owner_id, DS_VERSION_META, "main", meta)


def set_active_reason(db: Session, owner_type: str, owner_id: int, scope: str, reason: str | None) -> None:
    """写入 / 更新当前活跃版的升版原因（无提交，调用方负责 commit）。"""
    _patch_meta(db, owner_type, owner_id, scope, reason=(reason or "").strip() or None, set_reason=True)


def set_reason(db: Session, owner_type: str, owner_id: int, scope: str, reason: str) -> dict:
    """修改当前活跃版的升版原因（升版后补录 / 更正）。首发版 V1 无需原因。"""
    _scope_spec(scope, owner_type)
    _check_owner(db, owner_type, owner_id)
    if active_version(db, owner_type, owner_id, scope) < 2:
        raise ValueError("首发版（V1）无需填写升版原因")
    text = (reason or "").strip()
    if not text:
        raise ValueError("升版原因不能为空")
    set_active_reason(db, owner_type, owner_id, scope, text)
    db.commit()
    return {
        "scope": scope,
        "owner_type": owner_type,
        "owner_id": owner_id,
        "active_version": active_version(db, owner_type, owner_id, scope),
        "active_reason": text,
        "cleared": is_cleared(db, owner_type, owner_id, scope),
    }


def _clear_flag_on_write(db: Session, owner_type: str, owner_id: int, scope: str) -> None:
    """活跃版被重新填写保存后清除 cleared 标记（平台 / 项目级才有 version.meta）。"""
    if owner_type in (OWNER_PLATFORM, OWNER_PROJECT) and is_cleared(db, owner_type, owner_id, scope):
        _patch_meta(db, owner_type, owner_id, scope, cleared=False)


# ---------------------------------------------------------------- 各业务域：快照 / 回放 / 清空
def _target_payload(
    db: Session,
    owner_type: str,
    owner_id: int,
    *,
    sub_project_id: int | None = None,
    platform_id: int | None = None,
) -> dict:
    """目标矩阵（目标定义 / 平台目标）快照：与 TargetSaveIn 同构，恢复/预览时直接回放保存逻辑。"""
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
        # 是否已有业务内容（只含软件骨架、没有任何单元格 / 自定义指标 / 附加信息 = 空）
        "has_data": bool(cells_out or custom_out or (definition.get("principles") or {}) or
                         (definition.get("data_sources") or {}) or (definition.get("attachments") or []) or
                         definition.get("notes") or definition.get("market_position")),
    }


def _with_has_data(payload: dict) -> dict:
    """快照 / 提交内容是否带业务数据；旧快照（无 has_data 键）按「有内容」处理。"""
    if "has_data" in payload:
        return payload
    definition = payload.get("definition") or {}
    has_data = bool(
        payload.get("cells")
        or payload.get("custom_metrics")
        or definition.get("principles")
        or definition.get("data_sources")
        or definition.get("attachments")
        or definition.get("notes")
        or definition.get("market_position")
    )
    return {**payload, "has_data": has_data}


def _remap_target_payload(db: Session, owner_type: str, owner_id: int, payload: dict) -> dict:
    """把快照里的实体列按角色对齐到目标 owner 当前活跃版的实体列 id。

    快照里的 e:<id> 是动态主键，列被删 / 清空后活跃版 id 会变化（新 id 或缺失）。
    对齐规则：self 恒用当前 self 列；同角色列按顺序取当前活跃版同角色列，
    不够时按快照里的角色名补建（不落库，只用于回放写入，写入前由调用方保证已存在）。
    """
    from ..models import TargetEntity

    data = copy.deepcopy(payload or {})
    snap_entities = data.get("entities") or []
    live = list(
        db.scalars(
            select(TargetEntity)
            .where(TargetEntity.owner_type == owner_type, TargetEntity.owner_id == owner_id)
            .order_by(TargetEntity.id)
        )
    )
    live_by_role: dict[str, list[TargetEntity]] = {}
    for e in live:
        live_by_role.setdefault(e.role, []).append(e)
    used: set[int] = set()
    key_map: dict[str, str] = {}
    new_entities: list[dict] = []
    for idx, se in enumerate(snap_entities):
        candidates = [c for c in live_by_role.get(se["role"], []) if c.id not in used]
        target = candidates[0] if candidates else None
        if se["role"] == "self":
            target = next((c for c in live_by_role.get("self", []) if c.id not in used), None) or (live_by_role.get("self") or [None])[0]
        if target is None:
            # 活跃版同角色列不够：新建（补回被清空删掉的列）
            target = TargetEntity(owner_type=owner_type, owner_id=owner_id, role=se["role"], name=se.get("name") or "")
            db.add(target)
            db.flush()
        used.add(target.id)
        key_map[se["key"]] = f"e:{target.id}"
        new_entities.append({**se, "key": f"e:{target.id}"})
    if not any(e["role"] == "self" for e in new_entities):
        self_live = next((c for c in live_by_role.get("self", [])), None)
        if self_live is not None:
            new_entities.insert(0, {"key": f"e:{self_live.id}", "role": "self", "vehicle_id": None, "name": self_live.name or "", "sort_order": 0})
    cells_out: dict[str, dict[str, dict]] = {}
    for ds, rows in (data.get("cells") or {}).items():
        for mk, cols in (rows or {}).items():
            row_out = {}
            for ek, cell in (cols or {}).items():
                tk = key_map.get(ek)
                if tk is not None:
                    row_out[tk] = cell
            if row_out:
                cells_out.setdefault(ds, {})[mk] = row_out
    data["entities"] = new_entities
    data["cells"] = cells_out
    return data


def _target_apply_payload(
    db: Session,
    owner_type: str,
    owner_id: int,
    payload: dict,
    *,
    self_name: str,
    skip_vehicle_basic_self: bool,
    sub_project_id: int | None = None,
    platform_id: int | None = None,
    commit: bool = True,
) -> None:
    from .target_service import save_target_matrix

    payload = _with_has_data(_remap_target_payload(db, owner_type, owner_id, payload))
    save_target_matrix(
        db,
        owner_type,
        owner_id,
        TargetSaveIn(**{k: v for k, v in (payload or {}).items() if k != "has_data"}),
        self_name=self_name,
        skip_vehicle_basic_self=skip_vehicle_basic_self,
        sub_project_id=sub_project_id,
        platform_id=platform_id,
        commit=commit,
    )


def _keep_entity_for_clear(ent: TargetEntity) -> bool:
    """清空式升版后活跃版仍保留的车型列：本平台/本项目 列 + 核心/市场竞品车（各限定一台）。

    基础车 / 其他基础车 / 其他竞品车属于可多选的辅助对比列，随活跃版清空。
    """
    return ent.role in ("self", "core_competitor", "market_competitor")


def _target_clear(
    db: Session,
    owner_type: str,
    owner_id: int,
    *,
    self_name: str,
    platform_id: int | None = None,
    sub_project_id: int | None = None,
) -> None:
    """清空活跃版目标矩阵（归本页字段）：

    - 目标单元格（全部指标数据集）清空；
    - 本 owner 的自定义目标指标删除（自定义指标属于本页字段）；
    - 车型列只保留 本平台/本项目 + 核心竞品 + 市场竞品，其余（基础车 / 其他基础车 / 其他竞品）删除；
    - 附加信息（目标定义原则 / 数据来源 / 附件 / 备注）清空。
    车辆基本信息里由平台方案 / 开发策划派生的本项目列在读取时现算，不在本表，无需处理。
    """
    db.execute(
        delete(MatrixCell).where(
            MatrixCell.owner_type == owner_type,
            MatrixCell.owner_id == owner_id,
            MatrixCell.dataset.in_(TARGET_DATASET_CODES),
        )
    )
    if sub_project_id is not None:
        owner_cond = CatalogItem.sub_project_id == sub_project_id
    else:
        owner_cond = CatalogItem.platform_id == platform_id
    db.execute(delete(CatalogItem).where(owner_cond, CatalogItem.dataset.in_(TARGET_DATASET_CODES)))
    ent_cond = [TargetEntity.owner_type == owner_type, TargetEntity.owner_id == owner_id]
    entities = list(db.scalars(select(TargetEntity).where(*ent_cond)))
    if not any(e.role == "self" for e in entities):
        db.add(TargetEntity(owner_type=owner_type, owner_id=owner_id, role="self", name=self_name, sort_order=0))
    drop_ids = [e.id for e in entities if not _keep_entity_for_clear(e)]
    if drop_ids:
        db.execute(
            delete(MatrixCell).where(
                MatrixCell.owner_type == owner_type,
                MatrixCell.owner_id == owner_id,
                MatrixCell.col_key.in_([str(i) for i in drop_ids]),
            )
        )
        db.execute(delete(TargetEntity).where(TargetEntity.id.in_(drop_ids)))
    set_record(db, owner_type, owner_id, DS_TARGET_DEFINITION, "main", {})
    db.flush()


def _clear_flag_if_has_data(db: Session, owner_type: str, owner_id: int, scope: str, payload: dict) -> None:
    """活跃版被重新填写（有业务内容）后清除 cleared 标记；只提交结构骨架不算重新填写。"""
    if owner_type not in (OWNER_PLATFORM, OWNER_PROJECT):
        return
    if payload.get("has_data") and is_cleared(db, owner_type, owner_id, scope):
        _patch_meta(db, owner_type, owner_id, scope, cleared=False)


def clear_flag(db: Session, owner_type: str, owner_id: int, scope: str) -> None:
    """清除「升版后已清空」标记（活跃版被重新填写后调用，无提交）。"""
    if owner_type in (OWNER_PLATFORM, OWNER_PROJECT) and is_cleared(db, owner_type, owner_id, scope):
        _patch_meta(db, owner_type, owner_id, scope, cleared=False)


def has_target_data(payload) -> bool:
    """目标保存请求里是否有真正的业务内容（目标单元格 / 自定义指标 / 附加信息）。"""
    d = payload.definition
    return bool(
        payload.cells
        or payload.custom_metrics
        or d.principles
        or d.data_sources
        or d.attachments
        or d.notes
        or d.market_position
    )


# ---- 平台基本信息 ----
def _platform_basic_snapshot(db: Session, platform_id: int) -> dict:
    from . import platform_target_service

    basic = platform_target_service.get_platform_basic(db, platform_id)["basic"]
    return copy.deepcopy(basic)


def _platform_basic_write(db: Session, platform_id: int, payload: dict) -> None:
    from . import platform_target_service

    platform_target_service.write_platform_basic(
        db, platform_id, PlatformBasicIn(**copy.deepcopy(payload or {}))
    )
    db.commit()


def _platform_basic_clear(db: Session, platform_id: int, *, commit: bool = True) -> None:
    """清空活跃版基本信息：节点 / 输入文件 / 方案 / 原则 / 车辆全部清空。"""
    from . import platform_target_service

    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    empty = platform_target_service._empty_basic(platform)
    platform_target_service.write_platform_basic(db, platform_id, PlatformBasicIn(**empty))
    db.flush()
    if commit:
        db.commit()


# ---- 平台目标 ----
def _platform_target_snapshot(db: Session, platform_id: int) -> dict:
    return _target_payload(db, OWNER_PLATFORM, platform_id, platform_id=platform_id)


def _platform_target_write(db: Session, platform_id: int, payload: dict, *, commit: bool = True) -> None:
    _target_apply_payload(
        db, OWNER_PLATFORM, platform_id, payload,
        self_name="本平台", skip_vehicle_basic_self=False, platform_id=platform_id, commit=commit,
    )
    _clear_flag_if_has_data(db, OWNER_PLATFORM, platform_id, SCOPE_PLATFORM_TARGET, payload)


def _platform_target_clear(db: Session, platform_id: int, *, commit: bool = True) -> None:
    _target_clear(db, OWNER_PLATFORM, platform_id, self_name="本平台", platform_id=platform_id)
    if commit:
        db.commit()
    else:
        db.flush()


# ---- 系统&零部件性能目标 ----
def _system_target_snapshot(db: Session, platform_id: int) -> dict:
    """系统&零部件性能目标快照：只含「结构行 × 目标列」范围内的非空单元格。"""
    from .system_target_service import SYSTEM_MODULES, _module_rows, _parse_columns

    cells_out: dict[str, dict[str, dict[str, str]]] = {}
    for spec in SYSTEM_MODULES:
        srows, mod = _module_rows(db, platform_id, spec["module_key"])
        row_keys = {spec["row_key"](sr.row_data or {}) for sr in srows}
        col_keys = {c["key"] for c in _parse_columns(mod.columns if mod else None)}
        for c in get_cells(db, OWNER_PLATFORM, platform_id, [spec["dataset"]]):
            if c.row_key not in row_keys or c.col_key not in col_keys or not (c.raw_value or "").strip():
                continue
            cells_out.setdefault(spec["dataset"], {}).setdefault(c.row_key, {})[c.col_key] = c.raw_value
    return {"cells": cells_out}


def _system_target_write(db: Session, platform_id: int, payload: dict) -> None:
    from .system_target_service import save_system_target

    cells = copy.deepcopy((payload or {}).get("cells") or {})
    save_system_target(db, platform_id, SystemTargetSaveIn(cells=cells))
    has_value = any(
        (v or "").strip() for rows in cells.values() for cols in rows.values() for v in cols.values()
    )
    if has_value and is_cleared(db, OWNER_PLATFORM, platform_id, SCOPE_PLATFORM_SYSTEM_TARGET):
        _patch_meta(db, OWNER_PLATFORM, platform_id, SCOPE_PLATFORM_SYSTEM_TARGET, cleared=False)
        db.commit()


def _system_target_clear(db: Session, platform_id: int, *, commit: bool = True) -> None:
    db.execute(
        delete(MatrixCell).where(
            MatrixCell.owner_type == OWNER_PLATFORM,
            MatrixCell.owner_id == platform_id,
            MatrixCell.dataset.like("system.%"),
        )
    )
    db.flush()
    if commit:
        db.commit()


# ---- 开发策划（项目 + 子项目 + 支撑文件，整页一起升版） ----
def _planning_payload(db: Session, project_id: int) -> dict:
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


def _planning_write(db: Session, project_id: int, payload: dict, *, commit: bool = True) -> None:
    from .planning_service import save_planning

    data = copy.deepcopy(payload or {})
    existing = set(db.scalars(select(SubProject.id).where(SubProject.project_id == project_id)))
    for sp in data.get("sub_projects") or []:
        # 子项目已被删除时按新增处理（历史 id 不复用）
        if sp.get("id") is not None and sp["id"] not in existing:
            sp["id"] = None
    base = {
        "project": data.get("project") or {},
        "sub_projects": data.get("sub_projects") or [],
        "support_files": data.get("support_files") or [],
    }
    save_planning(db, project_id, PlanningSaveIn(**base), commit=commit)
    project = db.get(Project, project_id)
    has_data = bool(
        (base["project"].get("name") or "") not in ("", "（待填写）")
        or base["sub_projects"]
        or base["support_files"]
    )
    if has_data and is_cleared(db, OWNER_PROJECT, project_id, SCOPE_PLANNING):
        _patch_meta(db, OWNER_PROJECT, project_id, SCOPE_PLANNING, cleared=False)


def _planning_clear(db: Session, project_id: int, *, commit: bool = True) -> None:
    """清空开发策划活跃版：项目业务字段归零、子项目全部删除、支撑文件清空；业务键（代号/平台）保留。"""
    _planning_write(
        db, project_id, {"project": dict(PLANNING_CLEARED_PROJECT), "sub_projects": [], "support_files": []},
        commit=commit,
    )


# ---- 目标定义 ----
def _target_definition_snapshot(db: Session, sub_project_id: int) -> dict:
    return _target_payload(db, OWNER_SUB_PROJECT, sub_project_id, sub_project_id=sub_project_id)


def _target_definition_write(db: Session, sub_project_id: int, payload: dict, *, commit: bool = True) -> None:
    _target_apply_payload(
        db, OWNER_SUB_PROJECT, sub_project_id, payload,
        self_name="本项目", skip_vehicle_basic_self=True, sub_project_id=sub_project_id, commit=commit,
    )
    _clear_flag_if_has_data(db, OWNER_SUB_PROJECT, sub_project_id, SCOPE_TARGET_DEFINITION, payload)


def _target_definition_clear(db: Session, sub_project_id: int, *, commit: bool = True) -> None:
    _target_clear(db, OWNER_SUB_PROJECT, sub_project_id, self_name="本项目", sub_project_id=sub_project_id)
    if commit:
        db.commit()
    else:
        db.flush()


SCOPES: dict[str, dict] = {
    SCOPE_PLATFORM_BASIC: {
        "label": "平台基本信息",
        "owner_type": OWNER_PLATFORM,
        "group": "平台分区",
        "snapshot": _platform_basic_snapshot,
        "write": _platform_basic_write,
        "clear": _platform_basic_clear,
        "inherit_default": True,  # 只能升版不能改：保存即升版，新活跃版以本次保存为准
    },
    SCOPE_PLATFORM_TARGET: {
        "label": "平台目标",
        "owner_type": OWNER_PLATFORM,
        "group": "平台分区",
        "snapshot": _platform_target_snapshot,
        "write": _platform_target_write,
        "clear": _platform_target_clear,
    },
    SCOPE_PLATFORM_SYSTEM_TARGET: {
        "label": "系统&零部件性能目标",
        "owner_type": OWNER_PLATFORM,
        "group": "平台分区",
        "snapshot": _system_target_snapshot,
        "write": _system_target_write,
        "clear": _system_target_clear,
    },
    SCOPE_PLANNING: {
        "label": "开发策划",
        "owner_type": OWNER_PROJECT,
        "group": "整页",
        "snapshot": _planning_payload,
        "write": _planning_write,
        "clear": _planning_clear,
    },
    SCOPE_TARGET_DEFINITION: {
        "label": "目标定义",
        "owner_type": OWNER_SUB_PROJECT,
        "group": "子项目单轨",
        "snapshot": _target_definition_snapshot,
        "write": _target_definition_write,
        "clear": _target_definition_clear,
    },
}


def _scope_spec(scope: str, owner_type: str | None = None) -> dict:
    spec = SCOPES.get(scope)
    if spec is None:
        raise ValueError(f"未知版本域：{scope}")
    if owner_type is not None and spec["owner_type"] != owner_type:
        raise ValueError(f"版本域 {scope} 的主体类型应为 {spec['owner_type']}，收到 {owner_type}")
    return spec


def _list_payload(db: Session, owner_type: str, owner_id: int, scope: str) -> dict:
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
    active = latest + 1
    return {
        "owner_type": owner_type,
        "owner_id": owner_id,
        "scope": scope,
        "scope_label": SCOPES[scope]["label"],
        "group": SCOPES[scope].get("group"),
        "latest_version": latest,  # 历史版最大版本号（0 = 未升版过）
        "active_version": active,  # 当前活跃版版本号
        "active_reason": active_reason(db, owner_type, owner_id, scope) if active >= 2 else None,
        "cleared": is_cleared(db, owner_type, owner_id, scope),
        "items": items,
    }


def list_versions(db: Session, owner_type: str, owner_id: int, scope: str) -> dict:
    """版本列表（不含快照内容），按版本号倒序。历史版只读；最新版 = 最新归档的历史版。"""
    _scope_spec(scope, owner_type)
    _check_owner(db, owner_type, owner_id)
    return _list_payload(db, owner_type, owner_id, scope)


def archive_active(
    db: Session,
    owner_type: str,
    owner_id: int,
    scope: str,
    *,
    reason: str | None = None,
    inherit_prev: bool = False,
    created_by: str = "system",
    commit: bool = True,
    require_reason: bool | None = None,
) -> dict:
    """把当前活跃版归档为一条只读历史版（不产生新内容，只是冻结）。

    - 历史版版本号 = 已有历史版最大号 + 1（V1 首发原因可空，V2 起 reason 必填）；
    - 归档后活跃版：inherit_prev=True 保持不变（复制式升版，新活跃版版本号 = 归档版本号 + 1）；
      inherit_prev=False 清空（清空式升版，需重新填写）；
    - 活跃版升版原因写入新活跃版（V>=2 才有）。
    """
    spec = _scope_spec(scope, owner_type)
    latest = latest_version(db, owner_type, owner_id, scope)
    text = (reason or "").strip()
    if require_reason is None:
        require_reason = latest >= 1
    if require_reason and not text:
        raise ValueError("升版必须填写升版原因")
    payload = spec["snapshot"](db, owner_id)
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
    db.flush()
    keep_active = inherit_prev or bool(spec.get("inherit_default"))
    if keep_active:
        # 复制式：归档后活跃版保留内容；新活跃版原因 = 本次升版原因（归档版本的 reason 保留在历史版行上）
        _patch_meta(db, owner_type, owner_id, scope, reason=row.reason, set_reason=True, cleared=False)
    else:
        # 清空式：归档后活跃版字段清空，新活跃版原因为空
        spec["clear"](db, owner_id, commit=False)
        _patch_meta(db, owner_type, owner_id, scope, reason=None, set_reason=True, cleared=True)
    if commit:
        db.commit()
        db.refresh(row)
    out = _serialize(row)
    out["active_version"] = row.version + 1
    out["active_reason"] = active_reason(db, owner_type, owner_id, scope)
    out["cleared"] = is_cleared(db, owner_type, owner_id, scope)
    return out


def upgrade(
    db: Session,
    owner_type: str,
    owner_id: int,
    scope: str,
    *,
    reason: str | None = None,
    inherit_prev: bool = False,
    created_by: str = "system",
) -> dict:
    """升版接口 POST /api/versions：归档当前活跃版；默认清空活跃版，inherit_prev=True 则继承。"""
    _scope_spec(scope, owner_type)
    _check_owner(db, owner_type, owner_id)
    was_cleared = is_cleared(db, owner_type, owner_id, scope)
    out = archive_active(
        db, owner_type, owner_id, scope, reason=reason, inherit_prev=inherit_prev, created_by=created_by
    )
    out["was_cleared"] = was_cleared
    return out


def _apply_isolated(db: Session, owner_type: str, owner_id: int, payload: dict) -> dict:
    """读取目标快照的只读视图（纯读，不落任何数据），结构与 get_target_matrix 同构。

    快照里的实体 id 是动态自增主键，与活跃版可能已不一致（列被删 / 清空会换新 id），
    所以不能直接回放 save_target_matrix；这里：
    1. 用活跃版结构（车型列 / 指标目录 / 上下文 / BDS 评分）为底；
    2. 车型列 = 快照里的实体列（按角色对齐到活跃版列，保持快照顺序）；
    3. 自定义指标 = 快照里的自定义指标；
    4. 单元格 = 快照值（按角色对齐后的列 key）；
    5. 竞争力 / LACU 等计算列用 rules 按快照值现算。
    """
    from ..domains import TARGET_DATASETS
    from .platform_target_service import get_platform_target
    from .rules import judge_competitiveness, judge_lacu
    from .target_service import VEHICLE_BASIC_DATASET, get_target_definition

    if owner_type == OWNER_PLATFORM:
        live = get_platform_target(db, owner_id, commit=False)
    else:
        live = get_target_definition(db, owner_id, commit=False)

    snapshot_entities = payload.get("entities") or []
    snapshot_cells = payload.get("cells") or {}
    snapshot_custom = payload.get("custom_metrics") or []
    snapshot_definition = payload.get("definition") or {}
    live_entities = live.get("entities") or []
    self_key = next((e["key"] for e in live_entities if e["role"] == "self"), None)
    live_by_role: dict[str, list[dict]] = {}
    for e in live_entities:
        live_by_role.setdefault(e["role"], []).append(e)

    # 快照实体列 → 新列 key（同角色对齐；self 恒用活跃版 self 列 key）
    entities_out: list[dict] = []
    key_map: dict[str, str] = {}
    used_targets: set[str] = set()
    for idx, se in enumerate(snapshot_entities):
        candidates = live_by_role.get(se["role"]) or []
        target = next((c for c in candidates if c["key"] not in used_targets), None)
        if se["role"] == "self" and self_key:
            target = next((c for c in candidates if c["key"] == self_key), None) or candidates[0] if candidates else None
        if target is None:
            target = {"key": f"v:{idx}", "role": se["role"], "vehicle_id": se.get("vehicle_id"), "name": se.get("name") or ""}
        key_map[se["key"]] = target["key"]
        used_targets.add(target["key"])
        entities_out.append(
            {
                "id": target.get("id"),
                "key": target["key"],
                "role": se["role"],
                "vehicle_id": se.get("vehicle_id"),
                "name": se.get("name") or target.get("name") or "",
                "sort_order": se.get("sort_order", idx),
            }
        )

    snapshot_custom_by_ds: dict[str, list[dict]] = {}
    for cm in snapshot_custom:
        snapshot_custom_by_ds.setdefault(cm["dataset"], []).append(cm)
    live_metrics_by_key = {
        (ds["code"], m["metric_key"]): m
        for ds in live.get("datasets") or []
        for m in ds.get("metrics") or []
    }

    self_ids = [e["key"] for e in entities_out if e["role"] == "self"]
    core_ids = [e["key"] for e in entities_out if e["role"] == "core_competitor"]

    datasets_out = []
    for ds in live.get("datasets") or []:
        code = ds["code"]
        meta = next((d for d in TARGET_DATASETS if d["code"] == code), None)
        kind = meta["kind"] if meta else ds.get("kind")
        # 指标目录：体系指标保留 + 快照自定义指标（按快照定义）
        metrics = [m for m in ds.get("metrics") or [] if not m.get("is_custom")]
        for cm in snapshot_custom_by_ds.get(code, []):
            base = live_metrics_by_key.get((code, cm["metric_key"]))
            if base is not None:
                metrics.append({**base, **cm, "is_custom": True})
            else:
                metrics.append(
                    {
                        "metric_key": cm["metric_key"], "name": cm["name"], "unit": "分",
                        "direction": "higher", "group_code": cm.get("group_code"),
                        "group_name": cm.get("group_code"), "default_format": "plain",
                        "is_custom": True, "meta": {},
                    }
                )
        cells_out: dict[str, dict[str, dict]] = {}
        for mk, cols in (snapshot_cells.get(code) or {}).items():
            row_out: dict[str, dict] = {}
            for ek, cell in (cols or {}).items():
                tk = key_map.get(ek)
                if tk is not None:
                    row_out[tk] = {"raw_value": cell.get("raw_value"), "format": cell.get("format")}
            if row_out:
                cells_out[mk] = row_out

        computed_out: dict[str, dict] = {}
        if code != VEHICLE_BASIC_DATASET and kind in ("objective", "subjective"):
            for m in metrics:
                vals = cells_out.get(m["metric_key"]) or {}

                def _pick(ids: list[str]) -> list[str]:
                    return [str((vals.get(i) or {}).get("raw_value") or "") for i in ids]

                entry: dict = {}
                if kind == "objective":
                    comp = judge_competitiveness(m.get("direction"), _pick(self_ids), _pick(core_ids))
                    if comp:
                        entry["competitiveness"] = comp
                else:
                    lacu = judge_lacu(_pick(self_ids), _pick(core_ids))
                    if lacu:
                        entry["lacu"] = lacu
                if entry:
                    computed_out[m["metric_key"]] = entry
        datasets_out.append({**ds, "metrics": metrics, "cells": cells_out, "computed": computed_out})

    definition = {
        "market_position": snapshot_definition.get("market_position"),
        "principles": snapshot_definition.get("principles"),
        "data_sources": snapshot_definition.get("data_sources") or {},
        "attachments": snapshot_definition.get("attachments") or [],
        "notes": snapshot_definition.get("notes"),
    }
    out = {**live, "definition": definition, "entities": entities_out, "datasets": datasets_out}
    if out.get("context") is not None:
        out["context"]["market_position"] = definition.get("market_position")
    return out


def get_version(db: Session, version_id: int) -> dict:
    row = db.get(DataVersion, version_id)
    if row is None:
        raise LookupError("版本不存在")
    out = _serialize(row, detail=True)
    out["is_latest"] = row.version == latest_version(db, row.owner_type, row.owner_id, row.scope)
    return out


def restore(db: Session, version_id: int) -> dict:
    """把历史版快照内容写回活跃版（覆盖当前活跃版字段；不产生新版本，活跃版版本号不变）。

    历史版本身只读、不可修改；恢复后活跃版原因保留（由用户再改或重新升版）。
    """
    row = db.get(DataVersion, version_id)
    if row is None:
        raise LookupError("版本不存在")
    spec = _scope_spec(row.scope, row.owner_type)
    spec["write"](db, row.owner_id, copy.deepcopy(row.payload or {}))
    _clear_flag_on_write(db, row.owner_type, row.owner_id, row.scope)
    db.commit()
    return {
        "restored": True,
        "id": row.id,
        "version": row.version,
        "scope": row.scope,
        "owner_type": row.owner_type,
        "owner_id": row.owner_id,
        "active_version": active_version(db, row.owner_type, row.owner_id, row.scope),
        "active_reason": active_reason(db, row.owner_type, row.owner_id, row.scope),
        "cleared": is_cleared(db, row.owner_type, row.owner_id, row.scope),
    }


def preview(db: Session, version_id: int) -> dict:
    """历史版只读预览：返回与最新读取接口同构的视图数据，不改动活跃版。

    - platform.basic → {basic}；
    - planning → {planning}（PlanningSaveIn 同构结构）；
    - platform.target / target.definition → {target}（独立会话回放快照后走读取逻辑）；
    - platform.system_target → {system_target}（结构行照常读取，单元格按快照值覆盖）。
    """
    row = db.get(DataVersion, version_id)
    if row is None:
        raise LookupError("版本不存在")
    payload = copy.deepcopy(row.payload or {})
    scope = row.scope
    base = {"version": row.version, "scope": scope, "reason": row.reason, "created_at": _iso(row.created_at)}
    if scope == SCOPE_PLATFORM_BASIC:
        return {**base, "basic": _basic_with_defaults(db, row.owner_id, payload)}
    if scope == SCOPE_PLANNING:
        return {**base, "planning": payload}
    if scope == SCOPE_PLATFORM_SYSTEM_TARGET:
        from .system_target_service import get_system_target

        data = get_system_target(db, row.owner_id)
        # 结构行 / 列定义照常读取，单元格按快照值覆盖（快照里没有的列置空）
        pv = payload.get("cells") or {}
        for mod in data["modules"]:
            ds = mod["dataset"]
            for sec in mod["sections"]:
                for r in sec["rows"]:
                    vals = (pv.get(ds) or {}).get(r["row_key"]) or {}
                    for ck in list(r["cells"].keys()):
                        r["cells"][ck] = vals.get(ck) or ""
        return {**base, "system_target": data}
    if scope in (SCOPE_PLATFORM_TARGET, SCOPE_TARGET_DEFINITION):
        return {**base, "target": _apply_isolated(db, row.owner_type, row.owner_id, payload)}
    return {**base, "payload": payload}


def _basic_with_defaults(db: Session, platform_id: int, payload: dict) -> dict:
    """历史版基本信息按 get_platform_basic 的结构补齐缺省键。"""
    from . import platform_target_service

    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    base = platform_target_service._empty_basic(platform)
    data = payload or {}
    team = {**base["team"], **(data.get("team") or {})}
    inputs = {**base["inputs"], **(data.get("inputs") or {})}
    inputs["principles"] = {**base["inputs"]["principles"], **(inputs.get("principles") or {})}
    return {"team": team, "nodes": data.get("nodes") or [], "inputs": inputs}


def latest_row(db: Session, owner_type: str, owner_id: int, scope: str) -> DataVersion | None:
    """最近一条历史版（版本号最大者）。"""
    return db.scalar(
        select(DataVersion)
        .where(
            DataVersion.owner_type == owner_type,
            DataVersion.owner_id == owner_id,
            DataVersion.scope == scope,
        )
        .order_by(DataVersion.version.desc())
        .limit(1)
    )


def get_active_reason(db: Session, owner_type: str, owner_id: int, scope: str) -> str | None:
    """公开访问器：当前活跃版升版原因（V1 恒为 None）。"""
    if active_version(db, owner_type, owner_id, scope) < 2:
        return None
    return active_reason(db, owner_type, owner_id, scope)
