"""目标矩阵服务（v2）：目标定义（sub_project scope）与平台目标（platform scope）共用。

存储映射：
- 指标行 = structure_row（体系目录 owner_key='__system__'，自定义指标 owner_key=scope_id、catalog_source='local'）；
- 列 = self（隐式） + vehicle_source（车型列：basic / other_basic / core_competitor / market_competitor / other_competitor）；
- 单元格 = metric_value（row_id × field_key='value' × dim_key='self' | 'vehicle:<vehicle_source.id>'）；
- 附加信息 = form_value(form_key='target.definition') + note(note_key='target.definition.summary')。

目标定义页的「车辆基本信息-本项目」列与驾驶风格由 revision_ref 引用的开发策划（project scope）revision 派生（只读）。
"""
from __future__ import annotations

import json
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..constants import ENTITY_ROLE_RANK, MARKET_POSITION_META, METRIC_FORMATS
from ..domains import (
    DOMAIN_TARGET_DEFINITION,
    FORM_PLANNING_SUB_PROJECT,
    FORM_PLANNING_VEHICLE_PARAM,
    FORM_PROJECT_PROFILE,
    FORM_TARGET_DEFINITION,
    NOTE_TARGET_DEFINITION_SUMMARY,
    SCOPE_PROJECT,
    SCOPE_SUB_PROJECT,
    TARGET_DATASET_BY_CODE,
    TARGET_DATASET_CODES,
    TARGET_DATASETS,
    TUNING_FORM_BY_KIND,
)
from ..errors import ConflictError, NotFoundError, ValidationError
from ..models import (
    MetricValue,
    Platform,
    Project,
    Revision,
    StructureRow,
    SubProject,
    VehicleRef,
    VehicleSource,
    iso,
    new_id,
)
from ..schemas.planning import VEHICLE_PARAM_FLOAT_FIELDS, VEHICLE_PARAM_TEXT_FIELDS
from ..schemas.target import TargetSaveIn
from . import member_service, ref_service, revision_service, rules, structure_service, value_service

VALID_FORMATS = {f["code"] for f in METRIC_FORMATS}
VEHICLE_BASIC_DATASET = "target.vehicle_basic"


# ================================================================ 基础工具
def _fmt_value(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f"{v:.6g}"
    return str(v)


def _num(v):
    """form_value 文本 → 数值（整数优先转 int，供接口返回与前端契约一致）。"""
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return int(f) if f.is_integer() else f


def list_vehicles(db: Session, q: str | None = None) -> list[dict]:
    from sqlalchemy import or_

    stmt = select(VehicleRef).order_by(VehicleRef.vin, VehicleRef.id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(VehicleRef.full_name.like(like), VehicleRef.brand.like(like), VehicleRef.model.like(like))
        )
    return [v.serialize() for v in db.scalars(stmt)]


def get_vehicle_values(db: Session, vehicle_id: str) -> dict:
    v = db.get(VehicleRef, vehicle_id)
    if v is None:
        raise NotFoundError("车辆不存在")
    raw = v.raw or {}
    return {"vehicle": v.serialize(), "datasets": raw.get("datasets") or {}}


def _rows_by_dataset(db: Session, owner_key: str) -> dict[str, list[StructureRow]]:
    """某 scope 的目标指标行：体系目录行（owner_key='__system__'）+ 本地自定义行（owner_key=scope_id）。"""
    out: dict[str, list[StructureRow]] = {ds: [] for ds in TARGET_DATASET_CODES}
    system_rows = list(
        db.scalars(
            select(StructureRow)
            .where(
                StructureRow.owner_key == "__system__",
                StructureRow.module_key.in_(TARGET_DATASET_CODES),
                StructureRow.is_active.is_(True),
            )
            .order_by(StructureRow.module_key, StructureRow.sort_no)
        )
    )
    for r in system_rows:
        out.setdefault(r.module_key, []).append(r)
    if owner_key and owner_key != "__system__":
        local_rows = list(
            db.scalars(
                select(StructureRow)
                .where(
                    StructureRow.owner_key == owner_key,
                    StructureRow.catalog_source == "local",
                    StructureRow.module_key.in_(TARGET_DATASET_CODES),
                    StructureRow.is_active.is_(True),
                )
                .order_by(StructureRow.module_key, StructureRow.sort_no)
            )
        )
        for r in local_rows:
            out.setdefault(r.module_key, []).append(r)
    return out


def _vehicle_sources(db: Session, revision_id: str) -> list[tuple[VehicleSource, VehicleRef | None]]:
    rows = value_service.get_vehicle_sources(db, revision_id)
    rows.sort(key=lambda vs: (ENTITY_ROLE_RANK.get(vs.role, 99), vs.seq, vs.id))
    return [(vs, db.get(VehicleRef, vs.vehicle_id) if vs.vehicle_id else None) for vs in rows]


def load_definition(db: Session, revision_id: str) -> dict:
    fv = value_service.get_form_map(db, revision_id, FORM_TARGET_DEFINITION, "")

    def _json(key, default):
        raw = fv.get(key)
        if not raw:
            return default
        try:
            return json.loads(raw)
        except (ValueError, TypeError):
            return default

    notes = value_service.get_notes(db, revision_id, NOTE_TARGET_DEFINITION_SUMMARY)
    return {
        "market_position": fv.get("market_position") or None,
        "principles": fv.get("principles") or None,
        "data_sources": _json("data_sources", {}),
        "attachments": _json("attachments", []),
        "notes": (notes[0].content if notes else None) or None,
    }


# ================================================================ 读取矩阵
def get_target_matrix(
    db: Session,
    rev: Revision,
    *,
    self_name: str,
    owner_key: str,
    vehicle_basic_sources: dict | None = None,
    compare_vehicle_basic: bool = False,
    context: dict | None = None,
    extra: dict | None = None,
) -> dict:
    rows_by_ds = _rows_by_dataset(db, owner_key)
    vs_rows = _vehicle_sources(db, rev.id)
    mvs = value_service.get_metric_values(db, rev.id)
    mv_map: dict[tuple[str, str], MetricValue] = {(m.row_id, m.dim_key): m for m in mvs}

    # 实体列：self（隐式） + 车型列
    entities_out: list[dict] = [
        {"id": None, "key": "self", "role": "self", "vehicle_id": None, "name": self_name, "sort_order": 0}
    ]
    dim_by_entity_key: dict[str, str] = {"self": "self"}
    for vs, vehicle in vs_rows:
        key = f"e:{vs.id}"
        dim_by_entity_key[key] = f"vehicle:{vs.id}"
        entities_out.append(
            {
                "id": vs.id,
                "key": key,
                "role": vs.role,
                "vehicle_id": vs.vehicle_id,
                "name": vehicle.full_name if vehicle else "",
                "sort_order": vs.seq,
            }
        )
    entity_keys = [e["key"] for e in entities_out]

    cells: dict[str, dict[str, dict[str, dict]]] = {}
    for ds in TARGET_DATASET_CODES:
        for row in rows_by_ds.get(ds, []):
            mk = row.row_key
            for ent in entities_out:
                dim = dim_by_entity_key[ent["key"]]
                mv = mv_map.get((row.id, dim))
                if mv is not None:
                    cells.setdefault(ds, {}).setdefault(mk, {})[ent["key"]] = {
                        "raw_value": mv.text_value or "",
                        "format": mv.value_form,
                    }
    # 车辆基本信息-本项目列
    vb_cells = cells.setdefault(VEHICLE_BASIC_DATASET, {})
    if vehicle_basic_sources is not None:
        for row in rows_by_ds.get(VEHICLE_BASIC_DATASET, []):
            meta = (row.attrs or {}).get("meta") or {}
            src = meta.get("source")
            vb_cells.setdefault(row.row_key, {})["self"] = {
                "raw_value": _fmt_value(vehicle_basic_sources.get(src)) if src else "",
                "format": None,
            }
    else:
        for row in rows_by_ds.get(VEHICLE_BASIC_DATASET, []):
            vb_cells.setdefault(row.row_key, {}).setdefault("self", {"raw_value": "", "format": None})

    # 竞争力 / LACU / 车辆基本信息对比（读取时现算，不落库）
    self_ids = ["self"]
    core_ids = [f"e:{vs.id}" for vs, _ in vs_rows if vs.role == "core_competitor"]

    def _vals(ds: str, mk: str, ids: list[str]) -> list[str]:
        row = cells.get(ds, {}).get(mk, {})
        return [str((row.get(k) or {}).get("raw_value") or "") for k in ids]

    computed: dict[str, dict[str, dict]] = {}
    for ds_meta in TARGET_DATASETS:
        ds = ds_meta["code"]
        kind = ds_meta["kind"]
        if kind == "vehicle_basic":
            if compare_vehicle_basic:
                for row in rows_by_ds.get(ds, []):
                    sv = rules.parse_first_number((vb_cells.get(row.row_key, {}).get("self") or {}).get("raw_value"))
                    cv = rules.parse_first_number(next(iter(_vals(ds, row.row_key, core_ids)), None))
                    if sv is None or cv is None:
                        continue
                    computed.setdefault(ds, {})[row.row_key] = {
                        "compare": {"self": sv, "core": cv, "diff": round(sv - cv, 4)}
                    }
            continue
        for row in rows_by_ds.get(ds, []):
            attrs = row.attrs or {}
            entry: dict = {}
            self_vals = _vals(ds, row.row_key, self_ids)
            core_vals = _vals(ds, row.row_key, core_ids)
            if kind == "objective":
                comp = rules.judge_competitiveness(attrs.get("direction") or "higher", self_vals, core_vals)
                if comp:
                    entry["competitiveness"] = comp
            elif kind == "subjective":
                lacu = rules.judge_lacu(self_vals, core_vals)
                if lacu:
                    entry["lacu"] = lacu
            if entry:
                computed.setdefault(ds, {})[row.row_key] = entry

    bds_presets = None
    datasets_out: list[dict] = []
    for ds_meta in TARGET_DATASETS:
        ds = ds_meta["code"]
        rows = rows_by_ds.get(ds, [])
        groups: list[dict] = []
        seen_groups: set[str] = set()
        for r in rows:
            attrs = r.attrs or {}
            gc = attrs.get("group_code")
            if gc and gc not in seen_groups:
                seen_groups.add(gc)
                groups.append({"code": gc, "name": attrs.get("group_name") or gc})
        bds_scores: list[dict] = []
        if ds_meta["kind"] == "objective":
            if bds_presets is None:
                from ..seed.catalog_data import build_bds_presets

                bds_presets = build_bds_presets()
            bds_scores = [
                {"score": p["score"], "label": p["label"]} for p in bds_presets if p["dataset"] == ds
            ]
        datasets_out.append(
            {
                "code": ds,
                "title": ds_meta["title"],
                "kind": ds_meta["kind"],
                "groups": groups,
                "metrics": [
                    {
                        "metric_key": r.row_key,
                        "name": (r.attrs or {}).get("name") or r.row_key,
                        "unit": (r.attrs or {}).get("unit"),
                        "direction": (r.attrs or {}).get("direction") or "higher",
                        "group_code": (r.attrs or {}).get("group_code"),
                        "group_name": (r.attrs or {}).get("group_name"),
                        "default_format": (r.attrs or {}).get("default_format") or "plain",
                        "is_custom": r.catalog_source == "local",
                        "meta": (r.attrs or {}).get("meta") or {},
                    }
                    for r in rows
                ],
                "cells": cells.get(ds, {}),
                "computed": computed.get(ds, {}),
                "bds_scores": bds_scores,
            }
        )

    return {
        "context": context or {},
        "definition": load_definition(db, rev.id),
        "entities": entities_out,
        "datasets": datasets_out,
        "vehicles": [v.serialize() for v in db.scalars(select(VehicleRef).order_by(VehicleRef.vin, VehicleRef.id))],
        "options": {
            "market_positions": [{"code": k, **v} for k, v in MARKET_POSITION_META.items()],
            "metric_formats": METRIC_FORMATS,
        },
        "revision_id": rev.id,
        "rev_no": rev.rev_no,
        "status": rev.status,
        **(extra or {}),
    }


# ================================================================ 写入矩阵
def _sync_custom_metrics(db: Session, owner_key: str, payload_items) -> None:
    system_rows = list(
        db.scalars(
            select(StructureRow).where(
                StructureRow.owner_key == "__system__",
                StructureRow.module_key.in_(TARGET_DATASET_CODES),
                StructureRow.is_active.is_(True),
            )
        )
    )
    global_keys = {r.row_key for r in system_rows}
    group_names: dict[tuple[str, str], str] = {}
    for r in system_rows:
        attrs = r.attrs or {}
        if attrs.get("group_code"):
            group_names[(r.module_key, attrs["group_code"])] = attrs.get("group_name") or attrs["group_code"]

    existing = {
        r.row_key: r
        for r in db.scalars(
            select(StructureRow).where(
                StructureRow.owner_key == owner_key,
                StructureRow.catalog_source == "local",
                StructureRow.module_key.in_(TARGET_DATASET_CODES),
            )
        )
    }
    wanted: set[str] = set()
    for idx, cm in enumerate(payload_items):
        if not cm.metric_key.startswith("custom_"):
            raise ValidationError(f"自定义指标 key 必须以 custom_ 开头：{cm.metric_key}")
        if cm.dataset not in TARGET_DATASET_CODES:
            raise ValidationError(f"未知数据集：{cm.dataset}")
        if cm.metric_key in global_keys:
            raise ValidationError(f"指标 key 与体系指标冲突：{cm.metric_key}")
        if cm.metric_key in wanted:
            raise ValidationError(f"自定义指标 key 重复：{cm.metric_key}")
        name = (cm.name or "").strip()
        if not name:
            raise ValidationError("自定义指标名称不能为空")
        wanted.add(cm.metric_key)
        attrs = {
            "metric_key": cm.metric_key,
            "name": name,
            "unit": "分",
            "direction": "higher",
            "group_code": cm.group_code,
            "group_name": group_names.get((cm.dataset, cm.group_code)) or cm.group_code,
            "default_format": "plain",
            "is_custom": True,
            "meta": {},
        }
        row = existing.get(cm.metric_key)
        if row is None:
            row = StructureRow(
                id=new_id(),
                owner_key=owner_key,
                catalog_source="local",
                module_key=cm.dataset,
                section_key="",
                row_key=cm.metric_key,
                attrs=attrs,
                is_active=True,
                sort_no=max(900, cm.sort_order or 900) + idx,
            )
            db.add(row)
            existing[cm.metric_key] = row
        else:
            row.module_key = cm.dataset
            row.attrs = attrs
            row.is_active = True
            row.sort_no = max(900, cm.sort_order or 900) + idx
        db.flush()
    for key, row in list(existing.items()):
        if key not in wanted:
            db.delete(row)
    db.flush()


def save_target_matrix(
    db: Session,
    rev: Revision,
    payload: TargetSaveIn,
    *,
    owner_key: str,
    skip_vehicle_basic_self: bool = False,
    actor_id: str | None = None,
) -> None:
    """整页保存目标矩阵到指定草稿（覆盖该 revision 的全部目标指标值）。"""
    # 1) 附加信息
    definition = payload.definition
    value_service.upsert_form_values(
        db,
        rev.id,
        FORM_TARGET_DEFINITION,
        "",
        [
            {"field_key": "market_position", "value_text": definition.market_position},
            {"field_key": "principles", "value_text": definition.principles},
            {"field_key": "data_sources", "value_text": json.dumps(definition.data_sources or {}, ensure_ascii=False)},
            {"field_key": "attachments", "value_text": json.dumps(definition.attachments or [], ensure_ascii=False)},
        ],
        actor_id=actor_id,
    )
    value_service.upsert_note(
        db,
        rev.id,
        NOTE_TARGET_DEFINITION_SUMMARY,
        definition.notes,
        row_key="",
        actor_id=actor_id,
    )

    # 2) 自定义指标
    _sync_custom_metrics(db, owner_key, payload.custom_metrics)

    # 3) 车型列
    key_map = value_service.replace_vehicle_sources(
        db, rev.id, [e.model_dump() for e in payload.entities], actor_id=actor_id
    )
    dim_by_key: dict[str, str] = {"self": "self"}
    for key, vs in key_map.items():
        dim_by_key[key] = f"vehicle:{vs.id}"

    # 4) 单元格
    rows_by_ds = _rows_by_dataset(db, owner_key)
    allowed: dict[str, dict[str, str]] = {
        ds: {r.row_key: r.id for r in rows} for ds, rows in rows_by_ds.items()
    }
    all_row_ids = [r.id for rows in rows_by_ds.values() for r in rows]
    items: list[dict] = []
    unknown: list[str] = []
    for ds, rows in payload.cells.items():
        if ds not in allowed:
            raise ValidationError(f"未知数据集：{ds}")
        for mk, cols in rows.items():
            if mk not in allowed[ds]:
                unknown.append(f"{ds}/{mk}")
                continue
            row_id = allowed[ds][mk]
            for ekey, cell in cols.items():
                dim = dim_by_key.get(ekey)
                if dim is None:
                    raise ValidationError(f"未知实体列：{ekey}")
                # 子项目车辆基本信息「本项目」列只读（由引用开发策划派生），不落库
                if skip_vehicle_basic_self and ds == VEHICLE_BASIC_DATASET and dim == "self":
                    continue
                fmt = (cell.format or None) if dim == "self" else None
                if fmt is not None and fmt not in VALID_FORMATS:
                    raise ValidationError(f"未知目标形式：{fmt}")
                raw = rules.normalize_value(fmt, cell.raw_value)
                if not raw and fmt is None:
                    continue
                items.append(
                    {
                        "row_id": row_id,
                        "field_key": "value",
                        "dim_key": dim,
                        "value_form": fmt,
                        "text_value": raw,
                    }
                )
    if unknown:
        raise ValidationError("未知指标：" + ", ".join(unknown[:10]))

    if all_row_ids:
        db.execute(
            delete(MetricValue).where(MetricValue.revision_id == rev.id, MetricValue.row_id.in_(all_row_ids))
        )
        db.flush()
    if items:
        value_service.upsert_metric_values(db, rev.id, items, actor_id=actor_id, force=True)
    db.flush()


# ================================================================ 目标定义（sub_project scope）
def _referenced_sources(db: Session, pref: Revision | None, sp: SubProject) -> tuple[dict, dict]:
    """从被引用的开发策划 revision 读取本项目列派生源（只读引用，不复制数据）。"""
    sources: dict = {}
    context: dict = {"driving_style": None, "cg_height": None}
    if pref is None:
        return sources, context
    vp = value_service.get_form_map(db, pref.id, FORM_PLANNING_VEHICLE_PARAM, sp.id)
    for k, v in vp.items():
        sources[f"vehicle_param.{k}"] = _num(v) if k in VEHICLE_PARAM_FLOAT_FIELDS else (v or None)
    sub = value_service.get_form_map(db, pref.id, FORM_PLANNING_SUB_PROJECT, sp.id)
    sources["sub_project.front_suspension"] = sub.get("front_suspension") or None
    sources["sub_project.rear_suspension"] = sub.get("rear_suspension") or None
    wanted = {
        "tire": ("tire_front_supplier", "tire_front_model", "tire_rear_supplier", "tire_rear_model"),
        "damper": ("supplier", "damper_type"),
        "steering": ("steering_hw_supplier", "steering_model"),
    }
    for kind, fields in wanted.items():
        rows = value_service.get_form_rows(db, pref.id, TUNING_FORM_BY_KIND[kind], sp.id)
        for f in fields:
            key = f"tuning.{kind}.{f}"
            if sources.get(key) not in (None, ""):
                continue
            for r in rows:
                val = (r.data or {}).get(f)
                if val not in (None, ""):
                    sources[key] = val
                    break
    prof = value_service.get_form_map(db, pref.id, FORM_PROJECT_PROFILE, "")
    context["driving_style"] = prof.get("driving_style") or None
    context["cg_height"] = sources.get("vehicle_param.cg_height")
    return sources, context


def _sub_project_context(db: Session, sp: SubProject, pref: Revision | None, sources: dict) -> dict:
    project = db.get(Project, sp.project_id)
    platform = db.get(Platform, sp.platform_id) if sp.platform_id else None
    return {
        "id": sp.id,
        "name": sp.name,
        "project_id": sp.project_id,
        "project_code": project.code if project else None,
        "project_name": project.name if project else None,
        "platform_id": sp.platform_id,
        "platform_name": platform.name if platform else None,
        "front_suspension": sources.get("sub_project.front_suspension"),
        "rear_suspension": sources.get("sub_project.rear_suspension"),
        "referenced_project_revision_id": pref.id if pref else None,
        "referenced_project_rev_no": pref.rev_no if pref else None,
    }


def get_target_definition(
    db: Session,
    sub_project_id: str,
    revision_id: str | None = None,
    actor=None,
) -> dict:
    sp = db.get(SubProject, sub_project_id)
    if sp is None:
        raise LookupError("子项目不存在")
    if revision_id:
        rev = revision_service.get_revision(db, revision_id)
        if rev.scope_type != SCOPE_SUB_PROJECT or rev.scope_id != sp.id:
            raise ValidationError("版本不属于该子项目")
    else:
        rev = revision_service.current_revision(
            db, SCOPE_SUB_PROJECT, sp.id, actor.id if actor else None, create=True, commit=True
        )
    refs = ref_service.list_ref_status(db, rev)
    pref = ref_service.resolved_ref(db, rev, SCOPE_PROJECT, sp.project_id)
    sources, context = _referenced_sources(db, pref, sp)
    ctx = {
        "driving_style": context.get("driving_style"),
        "cg_height": context.get("cg_height"),
    }
    data = get_target_matrix(
        db,
        rev,
        self_name="本项目",
        owner_key=sp.id,
        vehicle_basic_sources=sources,
        context=ctx,
        extra={"sub_project": _sub_project_context(db, sp, pref, sources), "refs": refs},
    )
    data["context"]["market_position"] = data["definition"].get("market_position")
    data["refs"] = refs
    return data


def write_target_definition(
    db: Session, rev: Revision, sp: SubProject, payload: TargetSaveIn, actor_id: str | None = None
) -> None:
    save_target_matrix(
        db, rev, payload, owner_key=sp.id, skip_vehicle_basic_self=True, actor_id=actor_id
    )


def save_target_definition(db: Session, sub_project_id: str, payload: TargetSaveIn, actor=None) -> dict:
    sp = db.get(SubProject, sub_project_id)
    if sp is None:
        raise LookupError("子项目不存在")
    rev = revision_service.current_revision(db, SCOPE_SUB_PROJECT, sp.id, actor.id if actor else None)
    if rev.status != "draft":
        raise ConflictError("当前版本已提交审批或已发布，不可编辑")
    member_service.require_edit(db, actor, SCOPE_SUB_PROJECT, sp.id, DOMAIN_TARGET_DEFINITION)
    try:
        write_target_definition(db, rev, sp, payload, actor.id if actor else None)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_target_definition(db, sub_project_id)


def bds_fill(db: Session, sub_project_id: str, dataset: str, score: str, revision_id: str | None = None) -> dict:
    sp = db.get(SubProject, sub_project_id)
    if sp is None:
        raise LookupError("子项目不存在")
    if dataset not in TARGET_DATASET_CODES or TARGET_DATASET_BY_CODE[dataset]["kind"] != "objective":
        raise ValidationError("仅客观目标数据集支持 BDS 自动填充")
    from ..seed.catalog_data import build_bds_presets

    preset = next(
        (p for p in build_bds_presets() if p["dataset"] == dataset and p["score"] == score), None
    )
    if preset is None:
        raise ValidationError("该 BDS 分数没有预设目标值")
    values = dict(preset["values"])
    if dataset == "target.objective_handling":
        rev = (
            revision_service.get_revision(db, revision_id)
            if revision_id
            else revision_service.current_revision(db, SCOPE_SUB_PROJECT, sp.id, create=False)
        )
        pref = ref_service.resolved_ref(db, rev, SCOPE_PROJECT, sp.project_id) if rev is not None else None
        cg_val = None
        driving_style = None
        if pref is not None:
            vp = value_service.get_form_map(db, pref.id, FORM_PLANNING_VEHICLE_PARAM, sp.id)
            cg_val = _num(vp.get("cg_height"))
            prof = value_service.get_form_map(db, pref.id, FORM_PROJECT_PROFILE, "")
            driving_style = prof.get("driving_style")
        values.update(rules.derive_handling_metrics(cg_val, driving_style))
    return {"dataset": dataset, "score": score, "values": values}
