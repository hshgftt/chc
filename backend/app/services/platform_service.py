"""平台开发服务：结构查询（委托 structure_service）+ 平台基本信息（platform.basic 逻辑域）。

平台基本信息是「只能升版不能直接改」的逻辑域（upgrade_only）：
- 保存 = 写入草稿值 + 提交审批（V2 起升版原因必填），审批通过才发布生效；
- 值层落点：team / inputs 标量走 form_value(form_key='platform.basic')；
  晋阶节点走 form_row(form_key='platform.basic.node')；输入文件走 form_row(form_key='platform.basic.input_file')。
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domains import (
    DOMAIN_PLATFORM_BASIC,
    FORM_PLATFORM_BASIC,
    FORM_PLATFORM_BASIC_INPUT_FILE,
    FORM_PLATFORM_BASIC_NODE,
    SCOPE_PLATFORM,
)
from ..errors import ConflictError, ValidationError
from ..models import Platform, VehicleRef
from ..schemas.platform import PlatformBasicIn
from . import member_service, revision_service, structure_service, value_service

DEFAULT_TEAM_KEYS = [
    "platform_director",
    "platform_rd_manager",
    "platform_vd_supervisor",
    "chassis_platform_supervisor",
    "chassis_platform_manager",
]
LIST_INPUT_KEYS = [
    "suspension_schemes",
    "powertrain_schemes",
    "basic_vehicles",
    "core_competitors",
    "market_competitors",
    "other_references",
]
PRINCIPLE_KEYS = ["modal", "handling", "comfort"]


def list_platforms(db: Session) -> list[dict]:
    return structure_service.list_platforms(db)


def sync_platforms(db: Session, payload: dict | None = None) -> dict:
    return structure_service.sync_platforms(db, payload)


def get_structure(db: Session, platform_id: str) -> dict:
    return structure_service.get_structure(db, platform_id)


def get_platform_options(db: Session, platform_id: str | None) -> dict:
    return structure_service.get_platform_options(db, platform_id)


def get_all_platform_options(db: Session) -> dict[str, dict]:
    return structure_service.get_all_platform_options(db)


def _empty_basic() -> dict:
    return {
        "team": {k: None for k in DEFAULT_TEAM_KEYS},
        "nodes": [],
        "inputs": {
            "input_files": [],
            "suspension_schemes": [],
            "powertrain_schemes": [],
            "platform_scheme": None,
            "principles": {"modal": None, "handling": None, "comfort": None},
            "basic_vehicles": [],
            "core_competitors": [],
            "market_competitors": [],
            "other_references": [],
        },
    }


def _serialize_platform_brief(db: Session, platform: Platform) -> dict:
    schemes = structure_service.structure_schemes(db, platform.id)
    return {
        "id": platform.id,
        "external_id": platform.external_platform_id,
        "name": platform.name,
        "platform_type": platform.platform_type,
        "has_high_low": platform.has_high_low,
        "suspension_schemes": schemes["suspension_schemes"],
        "powertrain_schemes": schemes["powertrain_schemes"],
    }


def _load_basic(db: Session, revision_id: str) -> dict:
    base = _empty_basic()
    fv = value_service.get_form_map(db, revision_id, FORM_PLATFORM_BASIC, "")
    team = {}
    for k in DEFAULT_TEAM_KEYS:
        v = fv.get(f"team.{k}")
        team[k] = v if v not in ("", None) else None
    inputs = base["inputs"]
    inputs["platform_scheme"] = fv.get("inputs.platform_scheme") or None
    inputs["principles"] = {k: (fv.get(f"inputs.principles.{k}") or None) for k in PRINCIPLE_KEYS}
    for k in LIST_INPUT_KEYS:
        raw = fv.get(f"inputs.{k}")
        if raw:
            try:
                inputs[k] = json.loads(raw)
            except (ValueError, TypeError):
                inputs[k] = []
        else:
            inputs[k] = []
    nodes = [
        {
            "name": (r.data or {}).get("name") or "",
            "plan_date": (r.data or {}).get("plan_date"),
            "actual_date": (r.data or {}).get("actual_date"),
        }
        for r in value_service.get_form_rows(db, revision_id, FORM_PLATFORM_BASIC_NODE, "")
    ]
    input_files = [
        {
            "file_no": (r.data or {}).get("file_no"),
            "file_name": (r.data or {}).get("file_name"),
            "attachment": (r.data or {}).get("attachment"),
        }
        for r in value_service.get_form_rows(db, revision_id, FORM_PLATFORM_BASIC_INPUT_FILE, "")
    ]
    inputs["input_files"] = input_files
    return {"team": team, "nodes": nodes, "inputs": inputs}


def get_platform_basic(
    db: Session,
    platform_id: str,
    revision_id: str | None = None,
    actor=None,
) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    if revision_id:
        rev = revision_service.get_revision(db, revision_id)
        if rev.scope_type != SCOPE_PLATFORM or rev.scope_id != platform.id:
            raise ValidationError("版本不属于该平台")
    else:
        rev = revision_service.current_revision(
            db, SCOPE_PLATFORM, platform.id, actor.id if actor else None, create=True, commit=True
        )
    basic = _load_basic(db, rev.id)
    return {
        "platform": _serialize_platform_brief(db, platform),
        "team_keys": DEFAULT_TEAM_KEYS,
        "basic": basic,
        "options": structure_service.structure_schemes(db, platform.id),
        "vehicles": [v.serialize() for v in db.scalars(select(VehicleRef).order_by(VehicleRef.vin, VehicleRef.id))],
        "revision_id": rev.id,
        "rev_no": rev.rev_no,
        "status": rev.status,
    }


def write_platform_basic(db: Session, rev, payload: PlatformBasicIn | dict, actor_id: str | None = None) -> None:
    """把平台基本信息写入指定草稿（不校验权限、不提交）。"""
    data = payload.model_dump() if hasattr(payload, "model_dump") else dict(payload)
    team = data.get("team") or {}
    inputs = data.get("inputs") or {}
    items: list[dict] = []
    for k in DEFAULT_TEAM_KEYS:
        v = team.get(k)
        items.append({"field_key": f"team.{k}", "value_text": v if v not in ("",) else None})
    items.append({"field_key": "inputs.platform_scheme", "value_text": inputs.get("platform_scheme") or None})
    principles = inputs.get("principles") or {}
    for k in PRINCIPLE_KEYS:
        items.append({"field_key": f"inputs.principles.{k}", "value_text": principles.get(k) or None})
    for k in LIST_INPUT_KEYS:
        items.append(
            {
                "field_key": f"inputs.{k}",
                "value_text": json.dumps(list(inputs.get(k) or []), ensure_ascii=False),
            }
        )
    value_service.upsert_form_values(db, rev.id, FORM_PLATFORM_BASIC, "", items, actor_id=actor_id)

    nodes = [n for n in (data.get("nodes") or []) if (n.get("name") or "").strip()]
    value_service.replace_form_rows(
        db,
        rev.id,
        FORM_PLATFORM_BASIC_NODE,
        "",
        [
            (
                f"n{idx + 1:02d}",
                {"name": n.get("name"), "plan_date": n.get("plan_date"), "actual_date": n.get("actual_date")},
            )
            for idx, n in enumerate(nodes)
        ],
        actor_id=actor_id,
    )
    input_files = [
        f
        for f in (inputs.get("input_files") or [])
        if (f.get("file_no") or "").strip() or (f.get("file_name") or "").strip()
    ]
    value_service.replace_form_rows(
        db,
        rev.id,
        FORM_PLATFORM_BASIC_INPUT_FILE,
        "",
        [
            (
                f"f{idx + 1:02d}",
                {"file_no": f.get("file_no"), "file_name": f.get("file_name"), "attachment": f.get("attachment")},
            )
            for idx, f in enumerate(input_files)
        ],
        actor_id=actor_id,
    )


def save_platform_basic_draft(
    db: Session,
    platform_id: str,
    payload: PlatformBasicIn,
    actor=None,
    revision_id: str | None = None,
) -> dict:
    """只写草稿（不提交审批），供后续通过版本接口统一提交。"""
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    if revision_id:
        rev = revision_service.get_revision(db, revision_id)
        if rev.scope_type != SCOPE_PLATFORM or rev.scope_id != platform.id:
            raise ValidationError("版本不属于该平台")
    else:
        rev = revision_service.current_revision(db, SCOPE_PLATFORM, platform.id, actor.id if actor else None)
    if rev.status != "draft":
        raise ConflictError("当前版本已提交审批或已发布，不可编辑")
    member_service.require_edit(db, actor, SCOPE_PLATFORM, platform.id, DOMAIN_PLATFORM_BASIC)
    try:
        write_platform_basic(db, rev, payload, actor.id if actor else None)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_platform_basic(db, platform_id, revision_id=rev.id)


def save_platform_basic(
    db: Session,
    platform_id: str,
    payload: PlatformBasicIn,
    actor=None,
    reason: str | None = None,
    submit_comment: str | None = None,
) -> dict:
    """保存平台基本信息（upgrade_only）：写草稿 + 提交审批（V2 起原因必填）。"""
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    rev = revision_service.current_revision(db, SCOPE_PLATFORM, platform.id, actor.id if actor else None)
    if rev.status != "draft":
        raise ConflictError("当前版本已提交审批或已发布，不可编辑")
    member_service.require_edit(db, actor, SCOPE_PLATFORM, platform.id, DOMAIN_PLATFORM_BASIC)
    reason_text = (reason or "").strip()
    if rev.rev_no >= 2 and not reason_text:
        raise ValidationError("升版必须填写升版原因")
    try:
        write_platform_basic(db, rev, payload, actor.id if actor else None)
        revision_service.submit_for_approval(
            db,
            rev.id,
            actor,
            reason=reason_text,
            submit_comment=submit_comment,
            domain_key=DOMAIN_PLATFORM_BASIC,
            commit=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_platform_basic(db, platform_id)
