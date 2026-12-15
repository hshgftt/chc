"""目标矩阵服务：指标（catalog_item）× 列（target_entity）× 单元格（matrix_cell）。

同一套逻辑同时服务两个业务主体（owner）：
- 目标定义页：owner = sub_project（列叫「本项目」，车辆基本信息本列由开发策划派生、只读）；
- 平台目标页：owner = platform（列叫「本平台」，车辆基本信息可手填并附带与核心竞品的对比）。

- 指标行来自 catalog_item（全局体系指标 + 子项目/平台自定义目标）；
- 列来自 target_entity（owner_type / owner_id 多态）；
- 单元格来自 matrix_cell，定位键 (owner_type, owner_id, dataset, row_key, col_key=str(entity.id))；
- 竞争力 ●/▲ 与 LACU 不落库，读取时现算。
"""
from __future__ import annotations

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from ..constants import ENTITY_ROLE_RANK, MARKET_POSITION_META, METRIC_FORMATS
from ..domains import (
    DS_PROJECT_NODE,
    DS_TARGET_DEFINITION,
    DS_TUNING_PLAN,
    DS_VEHICLE_PARAM,
    OWNER_SUB_PROJECT,
    OWNER_VEHICLE,
    TARGET_DATASET_BY_CODE,
    TARGET_DATASET_CODES,
    TARGET_DATASETS,
    VEHICLE_DATASET_PREFIX,
    target_dataset,
)
from ..models import (
    BdsPreset,
    CatalogItem,
    MatrixCell,
    Platform,
    Project,
    SubProject,
    TargetEntity,
    Vehicle,
)
from ..schemas.target import TargetSaveIn
from .rules import (
    derive_handling_metrics,
    judge_competitiveness,
    judge_lacu,
    normalize_value,
    parse_first_number,
)
from .store import get_cells, get_records, replace_cells, set_record

VALID_FORMATS = {f["code"] for f in METRIC_FORMATS}
VEHICLE_BASIC_DATASET = "target.vehicle_basic"


def _fmt_value(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f"{v:.6g}"
    return str(v)


def serialize_vehicle(v: Vehicle) -> dict:
    return {
        "id": v.id,
        "full_name": v.full_name,
        "brand": v.brand,
        "model": v.model,
        "year": v.year,
        "trim": v.trim,
        "vin": v.vin,
    }


def list_vehicles(db: Session, q: str | None = None) -> list[dict]:
    stmt = select(Vehicle).order_by(Vehicle.id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(Vehicle.full_name.like(like), Vehicle.brand.like(like), Vehicle.model.like(like))
        )
    return [serialize_vehicle(v) for v in db.scalars(stmt)]


def get_vehicle_values(db: Session, vehicle_id: int) -> dict:
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise LookupError("车辆不存在")
    out: dict[str, dict[str, str]] = {}
    for c in get_cells(db, OWNER_VEHICLE, vehicle_id):
        if not c.dataset.startswith(VEHICLE_DATASET_PREFIX):
            continue
        suffix = c.dataset[len(VEHICLE_DATASET_PREFIX):]
        out.setdefault(target_dataset(suffix), {})[c.row_key] = c.raw_value
    return {"vehicle": serialize_vehicle(vehicle), "datasets": out}


def _vehicle_basic_sources(db: Session, sp: SubProject) -> dict[str, object]:
    """子项目「车辆基本信息」本项目列的派生源：开发策划的整车参数 + 调校策划。"""
    vp_records = get_records(db, OWNER_SUB_PROJECT, sp.id, DS_VEHICLE_PARAM)
    vp = (vp_records[0].payload if vp_records else {}) or {}
    plans = [r.payload or {} for r in get_records(db, OWNER_SUB_PROJECT, sp.id, DS_TUNING_PLAN)]

    def _first(kind: str, field: str):
        for p in plans:
            if p.get("kind") == kind and p.get(field) not in (None, ""):
                return p.get(field)
        return None

    sources: dict[str, object] = {f"vehicle_param.{k}": v for k, v in vp.items()}
    sources["sub_project.front_suspension"] = sp.front_suspension
    sources["sub_project.rear_suspension"] = sp.rear_suspension
    for field in ("tire_front_supplier", "tire_front_model", "tire_rear_supplier", "tire_rear_model"):
        sources[f"tuning.tire.{field}"] = _first("tire", field)
    sources["tuning.damper.supplier"] = _first("damper", "supplier")
    sources["tuning.damper.damper_type"] = _first("damper", "damper_type")
    sources["tuning.steering.steering_hw_supplier"] = _first("steering", "steering_hw_supplier")
    sources["tuning.steering.steering_model"] = _first("steering", "steering_model")
    return sources


def _load_catalog(
    db: Session, datasets: list[str], sub_project_id: int | None = None, platform_id: int | None = None
) -> list[CatalogItem]:
    """全局体系指标 + 指定 owner 的自定义指标（全局在前，自定义在后）。"""
    cond = and_global = CatalogItem.sub_project_id.is_(None) & CatalogItem.platform_id.is_(None)
    if sub_project_id is not None:
        cond = or_(and_global, CatalogItem.sub_project_id == sub_project_id)
    if platform_id is not None:
        cond = or_(and_global, CatalogItem.platform_id == platform_id)
    items = list(
        db.scalars(
            select(CatalogItem)
            .where(CatalogItem.dataset.in_(datasets), cond)
            .order_by(CatalogItem.sort_order, CatalogItem.id)
        )
    )
    return [i for i in items if i.sub_project_id is None and i.platform_id is None] + [
        i for i in items if i.sub_project_id is not None or i.platform_id is not None
    ]


def _ensure_self_entity(
    db: Session, owner_type: str, owner_id: int, self_name: str
) -> tuple[TargetEntity, bool]:
    self_ent = db.scalar(
        select(TargetEntity).where(
            TargetEntity.owner_type == owner_type,
            TargetEntity.owner_id == owner_id,
            TargetEntity.role == "self",
        )
    )
    if self_ent is not None:
        return self_ent, False
    self_ent = TargetEntity(owner_type=owner_type, owner_id=owner_id, role="self", name=self_name, sort_order=0)
    db.add(self_ent)
    db.flush()
    return self_ent, True


def get_target_matrix(
    db: Session,
    owner_type: str,
    owner_id: int,
    *,
    self_name: str = "本项目",
    vehicle_basic_sources: dict[str, object] | None = None,
    vehicle_basic_self_editable: bool = False,
    compare_vehicle_basic: bool = False,
    sub_project_id: int | None = None,
    platform_id: int | None = None,
    context: dict | None = None,
    owner_meta: dict | None = None,
    commit: bool = True,
) -> dict:
    """读取任意 owner 的目标矩阵。

    vehicle_basic_sources 非空时，车辆基本信息 self 列由上游派生并覆盖（只读）；
    否则该列按 matrix_cell 原值返回（可编辑，如平台目标页）。
    """
    self_ent, created = _ensure_self_entity(db, owner_type, owner_id, self_name)
    entities = list(
        db.scalars(
            select(TargetEntity).where(
                TargetEntity.owner_type == owner_type, TargetEntity.owner_id == owner_id
            )
        )
    )
    entities.sort(key=lambda e: (ENTITY_ROLE_RANK.get(e.role, 99), e.sort_order, e.id))

    definition_rec = get_records(db, owner_type, owner_id, DS_TARGET_DEFINITION)
    definition = definition_rec[0].payload if definition_rec else {}
    definition = {
        "market_position": definition.get("market_position"),
        "principles": definition.get("principles"),
        "data_sources": definition.get("data_sources") or {},
        "attachments": definition.get("attachments") or [],
        "notes": definition.get("notes"),
    }

    catalog = _load_catalog(db, TARGET_DATASET_CODES, sub_project_id=sub_project_id, platform_id=platform_id)
    catalog_by_ds: dict[str, list[CatalogItem]] = {ds: [] for ds in TARGET_DATASET_CODES}
    for item in catalog:
        catalog_by_ds.setdefault(item.dataset, []).append(item)

    cells: dict[str, dict[str, dict[str, dict]]] = {}
    for c in get_cells(db, owner_type, owner_id, TARGET_DATASET_CODES):
        cells.setdefault(c.dataset, {}).setdefault(c.row_key, {})[f"e:{c.col_key}"] = {
            "raw_value": c.raw_value,
            "format": c.metric_format,
        }

    self_key = f"e:{self_ent.id}"
    vb_cells = cells.setdefault(VEHICLE_BASIC_DATASET, {})
    if vehicle_basic_sources is not None:
        for item in catalog_by_ds.get(VEHICLE_BASIC_DATASET, []):
            src = (item.meta or {}).get("source")
            vb_cells.setdefault(item.metric_key, {})[self_key] = {
                "raw_value": _fmt_value(vehicle_basic_sources.get(src)) if src else "",
                "format": None,
            }
    else:
        # 可编辑：保证每行 self 单元格存在，前端直接输入
        for item in catalog_by_ds.get(VEHICLE_BASIC_DATASET, []):
            vb_cells.setdefault(item.metric_key, {}).setdefault(self_key, {"raw_value": "", "format": None})

    self_ids = [str(e.id) for e in entities if e.role == "self"]
    core_ids = [str(e.id) for e in entities if e.role == "core_competitor"]
    computed: dict[str, dict[str, dict]] = {}

    def _vals(ds: str, mk: str, ids: list[str]) -> list[str]:
        row = cells.get(ds, {}).get(mk, {})
        return [str((row.get(f"e:{i}") or {}).get("raw_value") or "") for i in ids]

    for ds_meta in TARGET_DATASETS:
        ds = ds_meta["code"]
        kind = ds_meta["kind"]
        if kind == "vehicle_basic":
            if compare_vehicle_basic:
                for item in catalog_by_ds.get(ds, []):
                    sv = parse_first_number((vb_cells.get(item.metric_key, {}).get(self_key) or {}).get("raw_value"))
                    cv = parse_first_number(next(iter(_vals(ds, item.metric_key, core_ids)), None))
                    if sv is None or cv is None:
                        continue
                    diff = round(sv - cv, 4)
                    computed.setdefault(ds, {})[item.metric_key] = {
                        "compare": {"self": sv, "core": cv, "diff": diff}
                    }
            continue
        for item in catalog_by_ds.get(ds, []):
            entry: dict = {}
            self_vals = _vals(ds, item.metric_key, self_ids)
            core_vals = _vals(ds, item.metric_key, core_ids)
            if kind == "objective":
                comp = judge_competitiveness(item.direction, self_vals, core_vals)
                if comp:
                    entry["competitiveness"] = comp
            elif kind == "subjective":
                lacu = judge_lacu(self_vals, core_vals)
                if lacu:
                    entry["lacu"] = lacu
            if entry:
                computed.setdefault(ds, {})[item.metric_key] = entry

    datasets_out = []
    for ds_meta in TARGET_DATASETS:
        ds = ds_meta["code"]
        metrics = catalog_by_ds.get(ds, [])
        groups: list[dict] = []
        seen_groups: set[str] = set()
        for m in metrics:
            if m.group_code and m.group_code not in seen_groups:
                seen_groups.add(m.group_code)
                groups.append({"code": m.group_code, "name": m.group_name or m.group_code})

        bds_scores: list[dict] = []
        if ds_meta["kind"] == "objective":
            bds_scores = [
                {"score": b.score, "label": b.label}
                for b in db.scalars(
                    select(BdsPreset).where(BdsPreset.dataset == ds).order_by(BdsPreset.sort_order, BdsPreset.id)
                )
            ]

        datasets_out.append(
            {
                "code": ds,
                "title": ds_meta["title"],
                "kind": ds_meta["kind"],
                "groups": groups,
                "metrics": [
                    {
                        "metric_key": m.metric_key,
                        "name": m.name,
                        "unit": m.unit,
                        "direction": m.direction,
                        "group_code": m.group_code,
                        "group_name": m.group_name,
                        "default_format": m.default_format,
                        "is_custom": m.sub_project_id is not None or m.platform_id is not None,
                        "meta": m.meta or {},
                    }
                    for m in metrics
                ],
                "cells": cells.get(ds, {}),
                "computed": computed.get(ds, {}),
                "bds_scores": bds_scores,
            }
        )

    if created:
        if commit:
            db.commit()
        else:
            db.flush()

    return {
        "context": context or {},
        "definition": definition,
        "entities": [
            {
                "id": e.id,
                "key": f"e:{e.id}",
                "role": e.role,
                "vehicle_id": e.vehicle_id,
                "name": e.name,
                "sort_order": e.sort_order,
            }
            for e in entities
        ],
        "datasets": datasets_out,
        "vehicles": [serialize_vehicle(v) for v in db.scalars(select(Vehicle).order_by(Vehicle.id))],
        "options": {
            "market_positions": [{"code": k, **v} for k, v in MARKET_POSITION_META.items()],
            "metric_formats": METRIC_FORMATS,
        },
        **(owner_meta or {}),
    }


def _sync_custom_metrics(
    db: Session,
    payload_items,
    *,
    sub_project_id: int | None = None,
    platform_id: int | None = None,
) -> None:
    owner_cond = (
        CatalogItem.sub_project_id == sub_project_id
        if sub_project_id is not None
        else CatalogItem.platform_id == platform_id
    )
    existing = {
        item.metric_key: item
        for item in db.scalars(
            select(CatalogItem).where(owner_cond, CatalogItem.dataset.in_(TARGET_DATASET_CODES))
        )
    }
    global_cond = CatalogItem.sub_project_id.is_(None) & CatalogItem.platform_id.is_(None)
    group_names = {
        (i.dataset, i.group_code): i.group_name
        for i in db.scalars(
            select(CatalogItem).where(global_cond, CatalogItem.dataset.in_(TARGET_DATASET_CODES))
        )
        if i.group_code
    }
    global_keys = set(
        db.scalars(
            select(CatalogItem.metric_key).where(global_cond, CatalogItem.dataset.in_(TARGET_DATASET_CODES))
        )
    )

    wanted: set[str] = set()
    for idx, cm in enumerate(payload_items):
        if not cm.metric_key.startswith("custom_"):
            raise ValueError(f"自定义指标 key 必须以 custom_ 开头：{cm.metric_key}")
        if cm.dataset not in TARGET_DATASET_CODES:
            raise ValueError(f"未知数据集：{cm.dataset}")
        if cm.metric_key in global_keys:
            raise ValueError(f"指标 key 与体系指标冲突：{cm.metric_key}")
        if cm.metric_key in wanted:
            raise ValueError(f"自定义指标 key 重复：{cm.metric_key}")
        name = (cm.name or "").strip()
        if not name:
            raise ValueError("自定义指标名称不能为空")
        wanted.add(cm.metric_key)
        row = existing.get(cm.metric_key)
        if row is None:
            row = CatalogItem(
                sub_project_id=sub_project_id,
                platform_id=platform_id,
                dataset=cm.dataset,
                metric_key=cm.metric_key,
                name=name,
            )
            db.add(row)
        row.dataset = cm.dataset
        row.name = name
        row.group_code = cm.group_code
        row.group_name = group_names.get((cm.dataset, cm.group_code)) or cm.group_code
        row.unit = "分"
        row.direction = "higher"
        row.default_format = "plain"
        row.sort_order = max(900, cm.sort_order or 900) + idx
        row.meta = {}

    for key, row in existing.items():
        if key not in wanted:
            db.delete(row)
    db.flush()


def save_target_matrix(
    db: Session,
    owner_type: str,
    owner_id: int,
    payload: TargetSaveIn,
    *,
    self_name: str = "本项目",
    skip_vehicle_basic_self: bool = False,
    sub_project_id: int | None = None,
    platform_id: int | None = None,
    commit: bool = True,
) -> None:
    # 1) 附加信息
    set_record(
        db, owner_type, owner_id, DS_TARGET_DEFINITION, "main",
        payload.definition.model_dump(),
    )

    # 2) 自定义指标
    _sync_custom_metrics(db, payload.custom_metrics, sub_project_id=sub_project_id, platform_id=platform_id)
    db.flush()

    # 3) 实体列
    existing = {
        e.id: e
        for e in db.scalars(
            select(TargetEntity).where(
                TargetEntity.owner_type == owner_type, TargetEntity.owner_id == owner_id
            )
        )
    }
    key_to_entity: dict[str, TargetEntity] = {}
    kept: set[int] = set()
    for idx, ent in enumerate(payload.entities):
        ent_id: int | None = None
        if ent.key.startswith("e:") and ent.key[2:].isdigit():
            ent_id = int(ent.key[2:])
        obj: TargetEntity | None = None
        if ent_id is not None:
            obj = existing.get(ent_id)
            if obj is None:
                raise ValueError(f"实体列不存在：{ent.key}")
        else:
            obj = TargetEntity(owner_type=owner_type, owner_id=owner_id, role=ent.role, name=ent.name or "")
            db.add(obj)
            db.flush()
        obj.role = ent.role
        obj.vehicle_id = ent.vehicle_id
        obj.name = ent.name or ""
        obj.sort_order = ent.sort_order if ent.sort_order is not None else idx
        key_to_entity[ent.key] = obj
        kept.add(obj.id)

    # 保证 self 列存在
    if not any(e.role == "self" for e in key_to_entity.values()):
        self_ent = next((e for e in existing.values() if e.role == "self"), None)
        if self_ent is None:
            self_ent = TargetEntity(owner_type=owner_type, owner_id=owner_id, role="self", name=self_name, sort_order=0)
            db.add(self_ent)
            db.flush()
        kept.add(self_ent.id)

    removed = [eid for eid in existing if eid not in kept]
    if removed:
        db.execute(
            delete(MatrixCell).where(
                MatrixCell.owner_type == owner_type,
                MatrixCell.owner_id == owner_id,
                MatrixCell.col_key.in_([str(i) for i in removed]),
            )
        )
        for eid in removed:
            db.delete(existing[eid])

    # 4) 单元格
    allowed: dict[str, set[str]] = {ds: set() for ds in TARGET_DATASET_CODES}
    conds = [CatalogItem.sub_project_id.is_(None) & CatalogItem.platform_id.is_(None)]
    if sub_project_id is not None:
        conds.append(CatalogItem.sub_project_id == sub_project_id)
    if platform_id is not None:
        conds.append(CatalogItem.platform_id == platform_id)
    for ds, mk in db.execute(
        select(CatalogItem.dataset, CatalogItem.metric_key).where(
            CatalogItem.dataset.in_(TARGET_DATASET_CODES), or_(*conds)
        )
    ):
        allowed[ds].add(mk)

    cells_out: list[dict] = []
    unknown: list[str] = []
    for ds, rows in payload.cells.items():
        if ds not in allowed:
            raise ValueError(f"未知数据集：{ds}")
        for mk, cols in rows.items():
            if mk not in allowed[ds]:
                unknown.append(f"{ds}/{mk}")
                continue
            for ekey, cell in cols.items():
                entity = key_to_entity.get(ekey)
                if entity is None:
                    raise ValueError(f"未知实体列：{ekey}")
                # 子项目车辆基本信息「本项目」列只读，由开发策划派生，不落库
                if skip_vehicle_basic_self and ds == VEHICLE_BASIC_DATASET and entity.role == "self":
                    continue
                fmt = (cell.format or None) if entity.role == "self" else None
                if fmt is not None and fmt not in VALID_FORMATS:
                    raise ValueError(f"未知目标形式：{fmt}")
                raw = normalize_value(fmt, cell.raw_value)
                if not raw and fmt is None:
                    continue
                cells_out.append(
                    {
                        "dataset": ds,
                        "row_key": mk,
                        "col_key": str(entity.id),
                        "raw_value": raw,
                        "metric_format": fmt,
                    }
                )
    if unknown:
        raise ValueError("未知指标：" + ", ".join(unknown[:10]))

    replace_cells(db, owner_type, owner_id, TARGET_DATASET_CODES, cells_out)
    if commit:
        db.commit()
    else:
        db.flush()


# ---------------------------------------------------------------- 子项目目标定义
def get_target_definition(db: Session, sub_project_id: int, *, commit: bool = True) -> dict:
    sp = db.get(SubProject, sub_project_id)
    if sp is None:
        raise LookupError("子项目不存在")
    project = db.get(Project, sp.project_id)
    platform = db.get(Platform, sp.platform_id) if sp.platform_id else None
    sources = _vehicle_basic_sources(db, sp)
    data = get_target_matrix(
        db,
        OWNER_SUB_PROJECT,
        sub_project_id,
        self_name="本项目",
        vehicle_basic_sources=sources,
        sub_project_id=sub_project_id,
        context={
            "driving_style": project.driving_style if project else None,
            "cg_height": sources.get("vehicle_param.cg_height"),
        },
        owner_meta={
            "sub_project": {
                "id": sp.id,
                "name": sp.name,
                "project_id": sp.project_id,
                "project_code": project.code if project else None,
                "project_name": project.name if project else None,
                "platform_id": sp.platform_id,
                "platform_name": platform.name if platform else None,
                "front_suspension": sp.front_suspension,
                "rear_suspension": sp.rear_suspension,
            },
        },
        commit=commit,
    )
    data["context"]["market_position"] = data["definition"].get("market_position")
    return data


def save_target_definition(db: Session, sub_project_id: int, payload: TargetSaveIn) -> dict:
    sp = db.get(SubProject, sub_project_id)
    if sp is None:
        raise LookupError("子项目不存在")
    save_target_matrix(
        db,
        OWNER_SUB_PROJECT,
        sub_project_id,
        payload,
        self_name="本项目",
        skip_vehicle_basic_self=True,
        sub_project_id=sub_project_id,
    )
    # 活跃版被重新填写 → 清除「升版后已清空」标记（子项目级无 version.meta，这里是空操作占位）
    return get_target_definition(db, sub_project_id)


def bds_fill(db: Session, sub_project_id: int, dataset: str, score: str) -> dict:
    sp = db.get(SubProject, sub_project_id)
    if sp is None:
        raise LookupError("子项目不存在")
    if dataset not in TARGET_DATASET_CODES or TARGET_DATASET_BY_CODE[dataset]["kind"] != "objective":
        raise ValueError("仅客观目标数据集支持 BDS 自动填充")
    preset = db.scalar(select(BdsPreset).where(BdsPreset.dataset == dataset, BdsPreset.score == score))
    if preset is None:
        raise ValueError("该 BDS 分数没有预设目标值")
    values = dict(preset.values or {})
    if dataset == "target.objective_handling":
        # 衍生指标必须由质心高度 + 驾驶风格现场计算并覆盖 BDS 原始值（结果为空也覆盖）
        project = db.get(Project, sp.project_id)
        vp_records = get_records(db, OWNER_SUB_PROJECT, sp.id, DS_VEHICLE_PARAM)
        vp = (vp_records[0].payload if vp_records else {}) or {}
        cg = vp.get("cg_height")
        try:
            cg_val = float(cg) if cg not in (None, "") else None
        except (TypeError, ValueError):
            cg_val = None
        values.update(derive_handling_metrics(cg_val, project.driving_style if project else None))
    return {"dataset": dataset, "score": score, "values": values}


__all__ = [
    "list_vehicles",
    "get_vehicle_values",
    "get_target_matrix",
    "save_target_matrix",
    "get_target_definition",
    "save_target_definition",
    "bds_fill",
    "DS_PROJECT_NODE",
]
