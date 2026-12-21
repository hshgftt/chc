"""开发策划服务（v2）：项目 / 子项目聚合读写，值层落在 project scope 的当前 revision。

存储映射（页面无关逻辑域，见 domains.py）：
- project 实体表：code / name / platform_id / owner_id；其余项目资料进 form_value(form_key='project.profile', sub_key='')；
- sub_project 实体表：project_id / name / platform_id / seq；前/后悬架进 form_value('planning.sub_project', sub_key=sp.id)；
- 整车参数 → form_value('planning.vehicle_param', sub_key=sp.id)（前轴荷占比后端重算）；
- 调校策划 → form_row('planning.tuning.<kind>', sub_key=sp.id)（一行一个策划，sort_no 保留全局顺序）；
- 工作阶段 → form_value('planning.work_stage', sub_key=sp.id, field_key='category') + form_row(同 form_key, row_key=阶段键)；
- 项目节点 → form_row('planning.milestone', sub_key=sp.id, row_key=节点键, data={state,date,ref})；
- 进程管控 → form_row('planning.process_control', sub_key=sp.id, row_key=stage_code)；
- 支撑文件 → form_row('planning.support_file', sub_key='', row_key='sf_xx')。
"""
from __future__ import annotations

import json

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..constants import PLANNING_CONSTANTS, WORK_STAGES
from ..domains import (
    DOMAIN_PLANNING,
    FORM_PLANNING_MILESTONE,
    FORM_PLANNING_PROCESS_CONTROL,
    FORM_PLANNING_SUB_PROJECT,
    FORM_PLANNING_SUPPORT_FILE,
    FORM_PLANNING_VEHICLE_PARAM,
    FORM_PLANNING_WORK_STAGE,
    FORM_PROJECT_PROFILE,
    SCOPE_PROJECT,
    SCOPE_SUB_PROJECT,
    TUNING_FORM_BY_KIND,
)
from ..errors import ConflictError, NotFoundError, ValidationError
from ..models import (
    Approval,
    FormRow,
    FormValue,
    Platform,
    Project,
    Revision,
    RevisionRef,
    ScopeMember,
    StructureRow,
    SubProject,
    UserAccount,
    iso,
    new_id,
    utcnow,
)
from ..schemas.planning import (
    PlanningSaveIn,
    ProjectIn,
    SubProjectIn,
    VEHICLE_PARAM_FLOAT_FIELDS,
    VEHICLE_PARAM_TEXT_FIELDS,
)
from . import member_service, revision_service, structure_service, value_service

PROFILE_FIELDS = [
    "brand",
    "series",
    "is_export",
    "sales_regions",
    "product_director",
    "rd_manager",
    "project_supervisor",
    "performance_supervisor",
    "project_type",
    "project_type_note",
    "change_points",
    "improvement",
    "background",
    "driving_style",
    "market_position",
]
PROFILE_JSON_FIELDS = {"is_export", "sales_regions", "improvement"}
TUNING_FORMS = list(TUNING_FORM_BY_KIND.values())


def empty_vehicle_param() -> dict:
    data: dict = {f: None for f in VEHICLE_PARAM_FLOAT_FIELDS}
    data.update({f: None for f in VEHICLE_PARAM_TEXT_FIELDS})
    return data


def _num(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else f


def _text(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


# ================================================================ 项目资料（project.profile）
def _normalize_improvement(imp: dict | None) -> dict:
    imp = imp or {}
    has = imp.get("has")
    directions = list(imp.get("directions") or []) if has is True else []
    other = (imp.get("other") or "").strip()
    return {"has": has, "directions": directions, "other": other}


def _load_profile(db: Session, revision_id: str) -> dict:
    fv = value_service.get_form_map(db, revision_id, FORM_PROJECT_PROFILE, "")
    out: dict = {f: None for f in PROFILE_FIELDS}
    out["sales_regions"] = []
    out["improvement"] = {"has": None, "directions": [], "other": ""}
    out["is_export"] = None
    for f in PROFILE_FIELDS:
        raw = fv.get(f)
        if f in PROFILE_JSON_FIELDS:
            if raw not in (None, ""):
                try:
                    out[f] = json.loads(raw)
                except (ValueError, TypeError):
                    pass
        else:
            out[f] = raw if raw not in (None, "") else None
    if not isinstance(out.get("sales_regions"), list):
        out["sales_regions"] = []
    if not isinstance(out.get("improvement"), dict):
        out["improvement"] = {"has": None, "directions": [], "other": ""}
    return out


def _write_profile(db: Session, rev: Revision, data: dict, actor_id: str | None = None) -> None:
    items: list[dict] = []
    for f in PROFILE_FIELDS:
        if f not in data:
            continue
        v = data[f]
        if f == "improvement":
            v = _normalize_improvement(v)
        elif f == "sales_regions":
            v = list(v or [])
        items.append({"field_key": f, "value_text": _text(v)})
    value_service.upsert_form_values(db, rev.id, FORM_PROJECT_PROFILE, "", items, actor_id=actor_id)


def _serialize_project(project: Project, platform_name: str | None, profile: dict) -> dict:
    return {
        "id": project.id,
        "code": project.code,
        "name": project.name,
        "brand": profile.get("brand"),
        "series": profile.get("series"),
        "is_export": profile.get("is_export"),
        "sales_regions": profile.get("sales_regions") or [],
        "product_director": profile.get("product_director"),
        "rd_manager": profile.get("rd_manager"),
        "project_supervisor": profile.get("project_supervisor"),
        "performance_supervisor": profile.get("performance_supervisor"),
        "platform_id": project.platform_id,
        "platform_name": platform_name,
        "project_type": profile.get("project_type"),
        "project_type_note": profile.get("project_type_note"),
        "change_points": profile.get("change_points"),
        "improvement": profile.get("improvement") or {"has": None, "directions": [], "other": ""},
        "background": profile.get("background"),
        "driving_style": profile.get("driving_style"),
        "market_position": profile.get("market_position"),
        "updated_at": iso(project.updated_at),
    }


# ================================================================ 子项目值层
def _load_vehicle_param(db: Session, revision_id: str, sub_id: str) -> dict:
    fv = value_service.get_form_map(db, revision_id, FORM_PLANNING_VEHICLE_PARAM, sub_id)
    out = empty_vehicle_param()
    for f in VEHICLE_PARAM_FLOAT_FIELDS:
        out[f] = _num(fv.get(f))
    for f in VEHICLE_PARAM_TEXT_FIELDS:
        raw = fv.get(f)
        out[f] = raw if raw not in (None, "") else None
    return out


def _load_sub_values(db: Session, revision_id: str, sp: SubProject) -> dict:
    sub_fv = value_service.get_form_map(db, revision_id, FORM_PLANNING_SUB_PROJECT, sp.id)
    vp = _load_vehicle_param(db, revision_id, sp.id)

    # 调校策划：四类 form_key 统一按 sort_no 排序还原全局顺序
    tuning_rows: list[FormRow] = []
    for form_key in TUNING_FORMS:
        tuning_rows.extend(value_service.get_form_rows(db, revision_id, form_key, sp.id))
    tuning_rows.sort(key=lambda r: (r.sort_no, r.row_key))
    tuning_plans = [{"record_key": r.row_key, **(r.data or {})} for r in tuning_rows]

    ws_cat = value_service.get_form_map(db, revision_id, FORM_PLANNING_WORK_STAGE, sp.id).get("category") or None
    ws_rows = value_service.get_form_rows(db, revision_id, FORM_PLANNING_WORK_STAGE, sp.id)
    stages = {
        r.row_key: {"state": (r.data or {}).get("state"), "ref": (r.data or {}).get("ref")} for r in ws_rows
    }

    pn_rows = value_service.get_form_rows(db, revision_id, FORM_PLANNING_MILESTONE, sp.id)
    nodes = {
        r.row_key: {
            "state": (r.data or {}).get("state"),
            "date": (r.data or {}).get("date"),
            "ref": (r.data or {}).get("ref"),
        }
        for r in pn_rows
    }

    pc_rows = value_service.get_form_rows(db, revision_id, FORM_PLANNING_PROCESS_CONTROL, sp.id)
    process_controls = [
        {
            "record_key": r.row_key,
            "stage_code": (r.data or {}).get("stage_code") or r.row_key,
            "category": (r.data or {}).get("category"),
            "items": (r.data or {}).get("items") or {},
        }
        for r in pc_rows
    ]

    return {
        "front_suspension": sub_fv.get("front_suspension") or None,
        "rear_suspension": sub_fv.get("rear_suspension") or None,
        "vehicle_param": vp,
        "tuning_plans": tuning_plans,
        "work_stage": {"category": ws_cat, "stages": stages},
        "project_node": {"nodes": nodes},
        "process_controls": process_controls,
    }


def _stage_order_key(key: str) -> tuple[int, str]:
    for idx, st in enumerate(WORK_STAGES):
        if st["key"] == key:
            return idx, key
    return len(WORK_STAGES), key


def _write_sub_values(db: Session, rev: Revision, sp: SubProject, sp_in: SubProjectIn, actor_id: str | None) -> None:
    # 前/后悬架
    value_service.upsert_form_values(
        db,
        rev.id,
        FORM_PLANNING_SUB_PROJECT,
        sp.id,
        [
            {"field_key": "front_suspension", "value_text": sp_in.front_suspension},
            {"field_key": "rear_suspension", "value_text": sp_in.rear_suspension},
        ],
        actor_id=actor_id,
    )

    # 整车参数：前后轴荷都有值时后端重算前轴荷占比
    vp = sp_in.vehicle_param.model_dump()
    front, rear = vp.get("front_axle_load"), vp.get("rear_axle_load")
    if front and rear and front + rear > 0:
        vp["front_axle_ratio"] = round(front / (front + rear) * 100, 2)
    value_service.upsert_form_values(
        db,
        rev.id,
        FORM_PLANNING_VEHICLE_PARAM,
        sp.id,
        [{"field_key": f, "value_text": _text(vp.get(f))} for f in (*VEHICLE_PARAM_FLOAT_FIELDS, *VEHICLE_PARAM_TEXT_FIELDS)],
        actor_id=actor_id,
    )

    # 调校策划：先清空该子项目全部调校行，再按全局顺序写回（sort_no 保留跨类型顺序）
    for form_key in TUNING_FORMS:
        value_service.delete_form_rows(db, rev.id, form_key, sp.id)
    now = utcnow()
    for idx, plan in enumerate(sp_in.tuning_plans):
        form_key = TUNING_FORM_BY_KIND[plan.kind]
        data = plan.model_dump()
        data["kind"] = plan.kind
        db.add(
            FormRow(
                id=new_id(),
                revision_id=rev.id,
                form_key=form_key,
                sub_key=sp.id,
                row_key=f"tp_{idx + 1:02d}",
                sort_no=idx,
                data=data,
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
        )
    db.flush()

    # 工作阶段策划
    if sp_in.work_stage is not None:
        ws = sp_in.work_stage
        value_service.upsert_form_values(
            db,
            rev.id,
            FORM_PLANNING_WORK_STAGE,
            sp.id,
            [{"field_key": "category", "value_text": ws.category}],
            actor_id=actor_id,
        )
        stage_keys = sorted(ws.stages.keys(), key=_stage_order_key)
        value_service.replace_form_rows(
            db,
            rev.id,
            FORM_PLANNING_WORK_STAGE,
            sp.id,
            [(k, ws.stages[k].model_dump()) for k in stage_keys],
            actor_id=actor_id,
        )

    # 项目节点
    if sp_in.project_node is not None:
        pn = sp_in.project_node
        value_service.replace_form_rows(
            db,
            rev.id,
            FORM_PLANNING_MILESTONE,
            sp.id,
            [(k, cell.model_dump()) for k, cell in pn.nodes.items()],
            actor_id=actor_id,
        )

    # 进程管控表（每子项目 × 阶段一行）
    seen_stage: set[str] = set()
    pc_rows: list[tuple[str, dict]] = []
    for pc in sp_in.process_controls:
        if pc.stage_code in seen_stage:
            continue
        seen_stage.add(pc.stage_code)
        pc_rows.append(
            (
                pc.stage_code,
                {
                    "stage_code": pc.stage_code,
                    "category": pc.category,
                    "items": {k: cell.model_dump() for k, cell in pc.items.items()},
                },
            )
        )
    value_service.replace_form_rows(db, rev.id, FORM_PLANNING_PROCESS_CONTROL, sp.id, pc_rows, actor_id=actor_id)


def _load_support_files(db: Session, revision_id: str) -> list[dict]:
    rows = value_service.get_form_rows(db, revision_id, FORM_PLANNING_SUPPORT_FILE, "")
    return [{"record_key": r.row_key, **(r.data or {})} for r in rows]


# ================================================================ 读取
def get_planning(
    db: Session,
    project_id: str,
    revision_id: str | None = None,
    actor=None,
) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise NotFoundError("项目不存在")
    if revision_id:
        rev = revision_service.get_revision(db, revision_id)
        if rev.scope_type != SCOPE_PROJECT or rev.scope_id != project.id:
            raise ValidationError("版本不属于该项目")
    else:
        rev = revision_service.current_revision(
            db, SCOPE_PROJECT, project.id, actor.id if actor else None, create=True, commit=True
        )

    platform_ids = {p.id: p.name for p in db.scalars(select(Platform))}
    profile = _load_profile(db, rev.id)
    subs = list(
        db.scalars(select(SubProject).where(SubProject.project_id == project.id).order_by(SubProject.seq, SubProject.id))
    )
    sub_out = []
    for idx, sp in enumerate(subs):
        vals = _load_sub_values(db, rev.id, sp)
        sub_out.append(
            {
                "id": sp.id,
                "name": sp.name,
                "platform_id": sp.platform_id,
                "platform_name": platform_ids.get(sp.platform_id),
                "front_suspension": vals["front_suspension"],
                "rear_suspension": vals["rear_suspension"],
                "sort_order": idx,
                "vehicle_param": vals["vehicle_param"],
                "tuning_plans": vals["tuning_plans"],
                "work_stage": vals["work_stage"],
                "project_node": vals["project_node"],
                "process_controls": vals["process_controls"],
            }
        )

    return {
        "project": _serialize_project(project, platform_ids.get(project.platform_id), profile),
        "sub_projects": sub_out,
        "support_files": _load_support_files(db, rev.id),
        "constants": PLANNING_CONSTANTS,
        "platform_options": structure_service.get_all_platform_options(db),
        "revision_id": rev.id,
        "rev_no": rev.rev_no,
        "status": rev.status,
    }


# ================================================================ 写入
def _resolve_draft(db: Session, project: Project, revision_id: str | None) -> Revision:
    if revision_id:
        rev = revision_service.get_revision(db, revision_id)
        if rev.scope_type != SCOPE_PROJECT or rev.scope_id != project.id:
            raise ValidationError("版本不属于该项目")
    else:
        rev = revision_service.current_revision(db, SCOPE_PROJECT, project.id, None)
    if rev.status != "draft":
        raise ConflictError("当前版本已提交审批或已发布，不可编辑")
    return rev


def save_planning(
    db: Session,
    project_id: str,
    payload: PlanningSaveIn,
    actor=None,
    revision_id: str | None = None,
) -> dict:
    project = db.get(Project, project_id)
    if project is None:
        raise NotFoundError("项目不存在")
    rev = _resolve_draft(db, project, revision_id)
    member_service.require_edit(db, actor, SCOPE_PROJECT, project.id, DOMAIN_PLANNING)
    actor_id = actor.id if actor else None
    try:
        pdata = payload.project.model_dump()
        new_code = (pdata.get("code") or "").strip()
        if new_code and new_code != project.code:
            exists = db.scalar(select(Project).where(Project.code == new_code, Project.id != project.id))
            if exists is not None:
                raise ValidationError(f"项目代号已存在：{new_code}")
            project.code = new_code
        if pdata.get("platform_id") is not None and db.get(Platform, pdata["platform_id"]) is None:
            raise ValidationError("所选平台不存在")
        if "name" in pdata and pdata.get("name") is not None:
            project.name = pdata["name"]
        if "platform_id" in pdata:
            project.platform_id = pdata.get("platform_id")
        project.updated_at = utcnow()
        db.flush()
        _write_profile(db, rev, pdata, actor_id)

        # ---- 子项目同步 ----
        existing = {
            sp.id: sp for sp in db.scalars(select(SubProject).where(SubProject.project_id == project.id))
        }
        kept_ids: set[str] = set()
        for idx, sp_in in enumerate(payload.sub_projects):
            if sp_in.id:
                sp = existing.get(sp_in.id)
                if sp is None:
                    raise ValidationError(f"子项目不存在：{sp_in.id}")
            else:
                sp = SubProject(
                    id=new_id(),
                    project_id=project.id,
                    name=sp_in.name.strip(),
                    seq=idx,
                )
                db.add(sp)
                db.flush()
            kept_ids.add(sp.id)
            if sp_in.platform_id is not None and db.get(Platform, sp_in.platform_id) is None:
                raise ValidationError("子项目所选平台不存在")
            sp.name = sp_in.name.strip()
            sp.platform_id = sp_in.platform_id
            sp.seq = idx
            db.flush()
            _write_sub_values(db, rev, sp, sp_in, actor_id)

        removed = [sid for sid in existing if sid not in kept_ids]
        for sid in removed:
            _purge_sub_project(db, existing[sid], project_rev_id=rev.id)

        # 支撑文件（项目级列表）
        sf_rows: list[tuple[str, dict]] = []
        for idx, sf in enumerate(payload.support_files):
            data = sf.model_dump()
            sf_rows.append((f"sf_{idx + 1:02d}", data))
        value_service.replace_form_rows(db, rev.id, FORM_PLANNING_SUPPORT_FILE, "", sf_rows, actor_id=actor_id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_planning(db, project_id, revision_id=rev.id)


# ================================================================ 清理
def _delete_scope_revisions(db: Session, scope_type: str, scope_id: str) -> None:
    rev_ids = list(
        db.scalars(
            select(Revision.id).where(Revision.scope_type == scope_type, Revision.scope_id == scope_id)
        )
    )
    if not rev_ids:
        return
    db.execute(delete(Approval).where(Approval.revision_id.in_(rev_ids)))
    db.execute(delete(RevisionRef).where(RevisionRef.revision_id.in_(rev_ids)))
    for rid in rev_ids:
        revision_service.clear_revision_values(db, rid)
    db.execute(delete(Revision).where(Revision.id.in_(rev_ids)))
    db.flush()


def _purge_sub_project(db: Session, sp: SubProject, project_rev_id: str | None = None) -> None:
    """删除子项目及其在当前项目 revision 的值层、自身版本线与权限记录。"""
    if project_rev_id:
        db.execute(
            delete(FormValue).where(FormValue.revision_id == project_rev_id, FormValue.sub_key == sp.id)
        )
        db.execute(
            delete(FormRow).where(FormRow.revision_id == project_rev_id, FormRow.sub_key == sp.id)
        )
    _delete_scope_revisions(db, SCOPE_SUB_PROJECT, sp.id)
    db.execute(
        delete(ScopeMember).where(ScopeMember.scope_type == SCOPE_SUB_PROJECT, ScopeMember.scope_id == sp.id)
    )
    # 子项目自定义指标行
    db.execute(delete(StructureRow).where(StructureRow.owner_key == sp.id))
    db.delete(sp)
    db.flush()


def list_projects(db: Session) -> list[dict]:
    projects = list(
        db.scalars(select(Project).order_by(Project.created_at.desc(), Project.id.desc()))
    )
    platforms = {p.id: p.name for p in db.scalars(select(Platform))}
    sub_counts = {
        pid: cnt
        for pid, cnt in db.execute(
            select(SubProject.project_id, func.count(SubProject.id)).group_by(SubProject.project_id)
        )
    }
    out = []
    for p in projects:
        rev = revision_service.current_revision(db, SCOPE_PROJECT, p.id, None, create=False)
        if rev is None:
            rev = revision_service.latest_published(db, SCOPE_PROJECT, p.id)
        profile = _load_profile(db, rev.id) if rev is not None else _load_profile(db, "__none__")
        out.append(
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "brand": profile.get("brand"),
                "series": profile.get("series"),
                "platform_id": p.platform_id,
                "platform_name": platforms.get(p.platform_id),
                "sub_project_count": int(sub_counts.get(p.id, 0)),
                "updated_at": iso(p.updated_at),
                "revision_id": rev.id if rev else None,
                "rev_no": rev.rev_no if rev else None,
                "status": rev.status if rev else None,
            }
        )
    return out


def create_project(db: Session, payload: ProjectIn, actor=None) -> dict:
    code = (payload.code or "").strip()
    if not code:
        raise ValidationError("项目代号不能为空")
    if db.scalar(select(Project).where(Project.code == code)):
        raise ValidationError(f"项目代号已存在：{code}")
    if payload.platform_id is not None and db.get(Platform, payload.platform_id) is None:
        raise ValidationError("所选平台不存在")
    now = utcnow()
    project = Project(
        id=new_id(),
        code=code,
        name=payload.name or "",
        platform_id=payload.platform_id,
        owner_id=actor.id if actor else None,
        created_at=now,
        updated_at=now,
    )
    db.add(project)
    db.flush()
    actor_id = actor.id if actor else None
    if actor is not None:
        # 创建人默认成为该项目的 owner（否则非管理员创建后自己都无法编辑）
        db.add(
            ScopeMember(
                id=new_id(),
                scope_type=SCOPE_PROJECT,
                scope_id=project.id,
                domain_key="",
                user_id=actor.id,
                role="owner",
                created_by=actor.id,
                created_at=now,
            )
        )
        db.flush()
    try:
        rev = revision_service.create_draft(db, SCOPE_PROJECT, project.id, actor_id)
        _write_profile(db, rev, payload.model_dump(), actor_id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_planning(db, project.id, revision_id=rev.id)


def delete_project(db: Session, project_id: str) -> None:
    project = db.get(Project, project_id)
    if project is None:
        raise NotFoundError("项目不存在")
    subs = list(db.scalars(select(SubProject).where(SubProject.project_id == project.id)))
    for sp in subs:
        _purge_sub_project(db, sp)
    _delete_scope_revisions(db, SCOPE_PROJECT, project.id)
    db.execute(delete(ScopeMember).where(ScopeMember.scope_type == SCOPE_PROJECT, ScopeMember.scope_id == project.id))
    db.delete(project)
    db.commit()
