"""平台开发服务：平台基本信息（dataset_record）与平台目标（matrix_cell，owner=platform）。

- 基本信息：开发节点、开发团队、平台输入信息（输入文件 / 悬架方案 / 动力总成方案 / 平台方案 /
  三项设计原则 / 基础车 / 核心竞品 / 市场竞品 / 其它参考车），落 platform.basic 单条记录；
- 平台目标：复用目标矩阵服务（get_target_matrix / save_target_matrix），列叫「本平台」，
  车辆基本信息本列可手填，并实时给出与核心竞品的对比；竞争力 / LACU 读取时现算。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domains import DS_PLATFORM_BASIC, OWNER_PLATFORM, SCOPE_PLATFORM_BASIC
from ..models import Platform, PlatformStructureRow, Vehicle
from ..schemas.platform import PlatformBasicIn
from ..schemas.target import TargetSaveIn
from . import version_service
from .store import get_records, set_record
from .target_service import get_target_matrix, save_target_matrix, serialize_vehicle

DEFAULT_TEAM_KEYS = [
    "platform_director",
    "platform_rd_manager",
    "platform_vd_supervisor",
    "chassis_platform_supervisor",
    "chassis_platform_manager",
]


def _structure_schemes(db: Session, platform_id: int) -> dict[str, list[str]]:
    """从平台结构行派生悬架方案 / 动力总成方案标签（接口 JSON 驱动，不写死）。"""
    rows = list(
        db.scalars(
            select(PlatformStructureRow)
            .where(
                PlatformStructureRow.platform_id == platform_id,
                PlatformStructureRow.module_key.in_(["suspension", "powertrain"]),
            )
            .order_by(PlatformStructureRow.module_key, PlatformStructureRow.row_index)
        )
    )
    out: dict[str, list[str]] = {"suspension_schemes": [], "powertrain_schemes": []}
    for r in rows:
        d = r.row_data or {}
        if r.module_key == "suspension":
            scheme = d.get("suspensionScheme")
            cat = str(d.get("category") or "")
            label = f"{cat} · {scheme}" if cat and scheme else (scheme or "")
            if label and label not in out["suspension_schemes"]:
                out["suspension_schemes"].append(label)
        else:
            pt = d.get("ptName") or d.get("ptType")
            cat = str(d.get("category") or "")
            label = f"{cat} · {pt}" if cat and pt else (pt or "")
            if label and label not in out["powertrain_schemes"]:
                out["powertrain_schemes"].append(label)
    return out


def _empty_basic(platform: Platform) -> dict:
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


def get_platform_basic(db: Session, platform_id: int) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    recs = get_records(db, OWNER_PLATFORM, platform_id, DS_PLATFORM_BASIC)
    payload = (recs[0].payload if recs else None) or _empty_basic(platform)
    # 补齐缺省键，保证前端拿到稳定结构
    base = _empty_basic(platform)
    team = {**base["team"], **(payload.get("team") or {})}
    inputs = {**base["inputs"], **(payload.get("inputs") or {})}
    inputs["principles"] = {**base["inputs"]["principles"], **(inputs.get("principles") or {})}
    derived = _structure_schemes(db, platform_id)
    return {
        "platform": {
            "id": platform.id,
            "external_id": platform.external_id,
            "name": platform.name,
            "platform_type": platform.platform_type,
            "has_high_low": platform.has_high_low,
            "suspension_schemes": platform.suspension_schemes or [],
            "powertrain_schemes": platform.powertrain_schemes or [],
        },
        "team_keys": DEFAULT_TEAM_KEYS,
        "basic": {"team": team, "nodes": payload.get("nodes") or [], "inputs": inputs},
        # 选项来自平台结构接口 JSON（不同平台 / 不同悬架不同）
        "options": derived,
        "vehicles": [serialize_vehicle(v) for v in db.scalars(select(Vehicle).order_by(Vehicle.id))],
    }


def write_platform_basic(db: Session, platform_id: int, payload: PlatformBasicIn) -> None:
    """只写工作区（不校验版本锁、不提交），供首次发布 / 升版 / 版本恢复共用。"""
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    data = payload.model_dump()
    # 清理空值节点
    data["nodes"] = [n for n in data.get("nodes") or [] if (n.get("name") or "").strip()]
    set_record(db, OWNER_PLATFORM, platform_id, DS_PLATFORM_BASIC, "main", data)
    db.flush()


def save_platform_basic(db: Session, platform_id: int, payload: PlatformBasicIn) -> dict:
    """首次保存：写工作区并自动发布为 V1。已发布后不允许直接改，必须走 upgrade_platform_basic。"""
    if version_service.latest_version(db, OWNER_PLATFORM, platform_id, SCOPE_PLATFORM_BASIC) >= 1:
        raise ValueError("平台输入与晋阶节点已发布，只能通过「升版」修改（需填写升版原因）")
    write_platform_basic(db, platform_id, payload)
    db.commit()
    version_service.freeze(db, OWNER_PLATFORM, platform_id, SCOPE_PLATFORM_BASIC, reason=None)
    return get_platform_basic(db, platform_id)


def upgrade_platform_basic(db: Session, platform_id: int, payload: PlatformBasicIn, reason: str) -> dict:
    """升版：把本次变更写入工作区并冻结为新版本（升版原因必填）。"""
    text = (reason or "").strip()
    if not text:
        raise ValueError("升版必须填写升版原因")
    write_platform_basic(db, platform_id, payload)
    db.commit()
    version_service.freeze(db, OWNER_PLATFORM, platform_id, SCOPE_PLATFORM_BASIC, reason=text)
    return get_platform_basic(db, platform_id)


def get_platform_target(db: Session, platform_id: int) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    basic_recs = get_records(db, OWNER_PLATFORM, platform_id, DS_PLATFORM_BASIC)
    basic = (basic_recs[0].payload if basic_recs else None) or {}
    data = get_target_matrix(
        db,
        OWNER_PLATFORM,
        platform_id,
        self_name="本平台",
        vehicle_basic_sources=None,
        vehicle_basic_self_editable=True,
        compare_vehicle_basic=True,
        platform_id=platform_id,
        context={
            "driving_style": (basic.get("inputs") or {}).get("platform_scheme"),
            "team": basic.get("team") or {},
        },
        owner_meta={
            "platform": {
                "id": platform.id,
                "external_id": platform.external_id,
                "name": platform.name,
                "platform_type": platform.platform_type,
                "has_high_low": platform.has_high_low,
                "suspension_schemes": platform.suspension_schemes or [],
                "powertrain_schemes": platform.powertrain_schemes or [],
            },
        },
    )
    return data


def save_platform_target(db: Session, platform_id: int, payload: TargetSaveIn) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    save_target_matrix(
        db,
        OWNER_PLATFORM,
        platform_id,
        payload,
        self_name="本平台",
        skip_vehicle_basic_self=False,
        platform_id=platform_id,
    )
    return get_platform_target(db, platform_id)
