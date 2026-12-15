"""开发策划服务：项目/子项目的聚合读写。

存储位置：
- project / sub_project 表：身份与关系字段；
- dataset_record：整车参数、调校策划、工作阶段、项目节点、进程管控、支撑文件；
  逻辑数据集编码见 domains.py。页面改版只改数据集的组合，不改表。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import PLANNING_CONSTANTS
from ..domains import (
    DS_PROCESS_CONTROL,
    DS_PROJECT_NODE,
    DS_SUPPORT_FILE,
    DS_TUNING_PLAN,
    DS_VEHICLE_PARAM,
    DS_WORK_STAGE,
    OWNER_PROJECT,
    OWNER_SUB_PROJECT,
)
from ..models import Platform, Project, SubProject
from ..schemas.planning import (
    PlanningSaveIn,
    ProjectIn,
    VEHICLE_PARAM_FLOAT_FIELDS,
    VEHICLE_PARAM_TEXT_FIELDS,
)
from . import platform_service
from .store import delete_owner_data, get_records_multi, replace_records, set_record

SUB_DATASETS = [
    DS_VEHICLE_PARAM,
    DS_TUNING_PLAN,
    DS_WORK_STAGE,
    DS_PROJECT_NODE,
    DS_PROCESS_CONTROL,
]


def empty_vehicle_param() -> dict:
    data: dict = {f: None for f in VEHICLE_PARAM_FLOAT_FIELDS}
    data.update({f: None for f in VEHICLE_PARAM_TEXT_FIELDS})
    return data


def _serialize_project(p: Project, platform_name: str | None) -> dict:
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "brand": p.brand,
        "series": p.series,
        "is_export": p.is_export,
        "sales_regions": p.sales_regions or [],
        "product_director": p.product_director,
        "rd_manager": p.rd_manager,
        "project_supervisor": p.project_supervisor,
        "performance_supervisor": p.performance_supervisor,
        "platform_id": p.platform_id,
        "platform_name": platform_name,
        "project_type": p.project_type,
        "project_type_note": p.project_type_note,
        "change_points": p.change_points,
        "improvement": p.improvement or {"has": None, "directions": [], "other": ""},
        "background": p.background,
        "driving_style": p.driving_style,
        "market_position": p.market_position,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def get_planning(db: Session, project_id: int) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise LookupError("项目不存在")

    platform_ids = {p.id: p.name for p in db.scalars(select(Platform))}
    subs = list(
        db.scalars(
            select(SubProject).where(SubProject.project_id == project_id).order_by(SubProject.sort_order, SubProject.id)
        )
    )
    sub_ids = [s.id for s in subs]

    # 一次取回所有子项目记录，按 (owner_id, dataset) 分组
    grouped: dict[tuple[int, str], list] = {}
    for rec in get_records_multi(db, OWNER_SUB_PROJECT, sub_ids, SUB_DATASETS):
        grouped.setdefault((rec.owner_id, rec.dataset), []).append(rec)

    def _single(sub_id: int, dataset: str):
        recs = grouped.get((sub_id, dataset)) or []
        return recs[0].payload if recs else None

    sub_out = []
    for idx, sp in enumerate(subs):
        vp = empty_vehicle_param()
        vp.update(_single(sp.id, DS_VEHICLE_PARAM) or {})

        ws = _single(sp.id, DS_WORK_STAGE) or {"category": None, "stages": {}}
        pn = _single(sp.id, DS_PROJECT_NODE) or {"nodes": {}}

        tuning_plans = [
            {"record_key": r.record_key, **(r.payload or {})}
            for r in grouped.get((sp.id, DS_TUNING_PLAN), [])
        ]
        process_controls = [
            {
                "record_key": r.record_key,
                "stage_code": (r.payload or {}).get("stage_code"),
                "category": (r.payload or {}).get("category"),
                "items": (r.payload or {}).get("items") or {},
            }
            for r in grouped.get((sp.id, DS_PROCESS_CONTROL), [])
        ]
        sub_out.append(
            {
                "id": sp.id,
                "name": sp.name,
                "platform_id": sp.platform_id,
                "platform_name": platform_ids.get(sp.platform_id),
                "front_suspension": sp.front_suspension,
                "rear_suspension": sp.rear_suspension,
                "sort_order": idx,
                "vehicle_param": vp,
                "tuning_plans": tuning_plans,
                "work_stage": {"category": ws.get("category"), "stages": ws.get("stages") or {}},
                "project_node": {"nodes": pn.get("nodes") or {}},
                "process_controls": process_controls,
            }
        )

    support_files = [
        {"record_key": r.record_key, **(r.payload or {})}
        for r in _project_records(db, project_id, DS_SUPPORT_FILE)
    ]

    return {
        "project": _serialize_project(project, platform_ids.get(project.platform_id)),
        "sub_projects": sub_out,
        "support_files": support_files,
        "constants": PLANNING_CONSTANTS,
        "platform_options": platform_service.get_all_platform_options(db),
    }


def _project_records(db: Session, project_id: int, dataset: str):
    from ..models import DatasetRecord

    return list(
        db.scalars(
            select(DatasetRecord)
            .where(
                DatasetRecord.owner_type == OWNER_PROJECT,
                DatasetRecord.owner_id == project_id,
                DatasetRecord.dataset == dataset,
            )
            .order_by(DatasetRecord.sort_order, DatasetRecord.id)
        )
    )


def _normalize_improvement(imp: dict | None) -> dict:
    imp = imp or {}
    has = imp.get("has")
    directions = list(imp.get("directions") or []) if has is True else []
    other = (imp.get("other") or "").strip()
    if has is False and other:
        pass
    return {"has": has, "directions": directions, "other": other}


def _apply_project_fields(project: Project, data: dict) -> None:
    for field in (
        "name", "brand", "series", "is_export", "sales_regions", "product_director",
        "rd_manager", "project_supervisor", "performance_supervisor", "platform_id",
        "project_type", "project_type_note", "change_points", "background",
        "driving_style", "market_position",
    ):
        if field in data:
            setattr(project, field, data[field])
    project.sales_regions = list(project.sales_regions or [])
    if "improvement" in data:
        project.improvement = _normalize_improvement(data["improvement"])


def save_planning(db: Session, project_id: int, payload: PlanningSaveIn, *, commit: bool = True) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise LookupError("项目不存在")

    pdata = payload.project.model_dump()
    new_code = (pdata.get("code") or "").strip()
    if new_code and new_code != project.code:
        exists = db.scalar(select(Project).where(Project.code == new_code, Project.id != project_id))
        if exists:
            raise ValueError(f"项目代号已存在：{new_code}")
        project.code = new_code
    if pdata.get("platform_id") is not None and db.get(Platform, pdata["platform_id"]) is None:
        raise ValueError("所选平台不存在")
    _apply_project_fields(project, pdata)
    db.flush()

    # ---- 子项目同步 ----
    existing = {sp.id: sp for sp in project.sub_projects}
    kept_ids: set[int] = set()

    for idx, sp_in in enumerate(payload.sub_projects):
        if sp_in.id is not None:
            sp = existing.get(sp_in.id)
            if sp is None:
                raise ValueError(f"子项目不存在：{sp_in.id}")
        else:
            sp = SubProject(project_id=project.id, name=sp_in.name)
            db.add(sp)
            db.flush()
        kept_ids.add(sp.id)

        if sp_in.platform_id is not None and db.get(Platform, sp_in.platform_id) is None:
            raise ValueError("子项目所选平台不存在")
        sp.name = sp_in.name.strip()
        sp.platform_id = sp_in.platform_id
        sp.front_suspension = sp_in.front_suspension
        sp.rear_suspension = sp_in.rear_suspension
        sp.sort_order = idx
        db.flush()

        # 整车参数（单例）：前/后轴荷都有值时后端重算前轴荷占比，保证口径一致
        vp = sp_in.vehicle_param.model_dump()
        front, rear = vp.get("front_axle_load"), vp.get("rear_axle_load")
        if front and rear and front + rear > 0:
            vp["front_axle_ratio"] = round(front / (front + rear) * 100, 2)
        set_record(db, OWNER_SUB_PROJECT, sp.id, DS_VEHICLE_PARAM, "main", vp)

        # 调校策划（列表）
        replace_records(
            db, OWNER_SUB_PROJECT, sp.id, DS_TUNING_PLAN,
            [(None, plan.model_dump()) for plan in sp_in.tuning_plans],
        )

        # 工作阶段策划（单例）
        if sp_in.work_stage is not None:
            ws = sp_in.work_stage
            set_record(
                db, OWNER_SUB_PROJECT, sp.id, DS_WORK_STAGE, "main",
                {
                    "category": ws.category,
                    "stages": {k: cell.model_dump() for k, cell in ws.stages.items()},
                },
            )

        # 项目节点（单例）
        if sp_in.project_node is not None:
            pn = sp_in.project_node
            set_record(
                db, OWNER_SUB_PROJECT, sp.id, DS_PROJECT_NODE, "main",
                {"nodes": {k: cell.model_dump() for k, cell in pn.nodes.items()}},
            )

        # 进程管控表（每子项目 × 阶段一张）
        pc_items: list[tuple[str, dict]] = []
        seen_stage: set[str] = set()
        for pc in sp_in.process_controls:
            if pc.stage_code in seen_stage:
                continue
            seen_stage.add(pc.stage_code)
            pc_items.append(
                (
                    pc.stage_code,
                    {
                        "stage_code": pc.stage_code,
                        "category": pc.category,
                        "items": {k: cell.model_dump() for k, cell in pc.items.items()},
                    },
                )
            )
        replace_records(db, OWNER_SUB_PROJECT, sp.id, DS_PROCESS_CONTROL, pc_items)

    # 删除被移除的子项目及其多态数据
    removed = [sid for sid in existing if sid not in kept_ids]
    if removed:
        delete_owner_data(db, OWNER_SUB_PROJECT, removed)
        for sid in removed:
            db.delete(existing[sid])

    # 支撑文件（项目级列表）
    replace_records(
        db, OWNER_PROJECT, project.id, DS_SUPPORT_FILE,
        [(None, sf.model_dump()) for sf in payload.support_files],
    )

    if commit:
        db.commit()
    else:
        db.flush()
    return get_planning(db, project_id)


def list_projects(db: Session) -> list[dict]:
    projects = list(db.scalars(select(Project).order_by(Project.id.desc())))
    platforms = {p.id: p.name for p in db.scalars(select(Platform))}
    out = []
    for p in projects:
        out.append(
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "brand": p.brand,
                "series": p.series,
                "platform_id": p.platform_id,
                "platform_name": platforms.get(p.platform_id),
                "sub_project_count": len(p.sub_projects),
                "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            }
        )
    return out


def create_project(db: Session, payload: ProjectIn) -> dict:
    code = (payload.code or "").strip()
    if not code:
        raise ValueError("项目代号不能为空")
    if db.scalar(select(Project).where(Project.code == code)):
        raise ValueError(f"项目代号已存在：{code}")
    if payload.platform_id is not None and db.get(Platform, payload.platform_id) is None:
        raise ValueError("所选平台不存在")
    project = Project(code=code)
    data = payload.model_dump()
    _apply_project_fields(project, data)
    db.add(project)
    db.commit()
    db.refresh(project)
    return get_planning(db, project.id)


def delete_project(db: Session, project_id: int) -> None:
    project = db.get(Project, project_id)
    if project is None:
        raise LookupError("项目不存在")
    sub_ids = [sp.id for sp in project.sub_projects]
    delete_owner_data(db, OWNER_SUB_PROJECT, sub_ids)
    delete_owner_data(db, OWNER_PROJECT, [project_id])
    db.delete(project)
    db.commit()
