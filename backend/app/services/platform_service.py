"""平台结构层：同步「平台表格结构接口 v2.0」并提供查询/下拉选项。

结构接口只导出决定表头分组、页签、行数、行标识的结构字段；
纯数值、目标值/实测值、图片文件不在这里，落在通用数据层（matrix_cell / dataset_record）。
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import config
from ..models import Platform, PlatformModule, PlatformStructureRow

FIXTURE_PATH = config.SEED_DIR / "platform_fixture.json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def load_structure_payload() -> dict:
    """优先调真实接口（VD_STRUCTURE_API_URL），未配置时读本地 fixture。返回 data 节点。"""
    if config.STRUCTURE_API_URL:
        req = urllib.request.Request(
            config.STRUCTURE_API_URL,
            headers={"Accept": "application/json"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=config.STRUCTURE_API_TIMEOUT) as resp:  # noqa: S310
            body = json.loads(resp.read().decode("utf-8"))
    else:
        body = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    if isinstance(body, dict) and "data" in body and "platformList" not in body:
        return body["data"]
    return body


def _section_key(row: dict, section_fields: list[str]) -> str | None:
    if not section_fields:
        return None
    return "|".join(str(row.get(f, "")) for f in section_fields)


def _row_key(row: dict) -> str:
    return "|".join("" if row.get(k) is None else str(row.get(k)) for k in row.keys())


def sync_platforms(db: Session, payload: dict | None = None) -> dict:
    """把结构接口返回整份落库（平台、模块、结构行）。幂等：同 external_id 覆盖重建。"""
    data = payload if payload is not None else load_structure_payload()
    if isinstance(data, dict) and "data" in data and "platformList" not in data:
        data = data["data"]

    schema_version = str(data.get("schemaVersion") or "")
    platform_list = data.get("platformList") or []
    details_map = data.get("platformDetails") or {}

    synced_platforms = 0
    synced_rows = 0
    for item in platform_list:
        ext_id = int(item["platformId"])
        detail = details_map.get(str(ext_id)) or details_map.get(ext_id) or {}
        platform = db.scalar(select(Platform).where(Platform.external_id == ext_id))
        if platform is None:
            platform = Platform(external_id=ext_id, name=item.get("platformName") or f"平台{ext_id}")
            db.add(platform)

        tabs = detail.get("tabs") or item.get("tabs") or {}
        modules = detail.get("modules") or {}
        if not tabs:
            tabs = {k: v["tabs"] for k, v in modules.items() if isinstance(v, dict) and v.get("tabs")}

        platform.name = item.get("platformName") or detail.get("platformName") or platform.name
        platform.platform_type = item.get("platformType") or detail.get("platformType")
        platform.has_high_low = bool(item.get("hasHighLow", detail.get("hasHighLow", False)))
        platform.suspension_row_count = int(item.get("suspensionRowCount") or 0)
        platform.powertrain_row_count = int(item.get("powertrainRowCount") or 0)
        platform.suspension_schemes = list(item.get("suspensionSchemes") or [])
        platform.powertrain_schemes = list(item.get("powertrainSchemes") or [])
        platform.tabs = tabs
        platform.schema_version = schema_version
        platform.synced_at = _now()
        db.flush()

        # 覆盖重建模块与结构行
        db.execute(delete(PlatformStructureRow).where(PlatformStructureRow.platform_id == platform.id))
        db.execute(delete(PlatformModule).where(PlatformModule.platform_id == platform.id))

        for module_key, module in modules.items():
            if not isinstance(module, dict):
                continue
            rows = module.get("rows") or []
            section_fields = list(module.get("sectionFields") or [])
            sections_meta = [
                {"key": s.get("key"), "label": s.get("label") or s.get("key")}
                for s in (module.get("sections") or [])
                if isinstance(s, dict) and s.get("key") is not None
            ]
            meta: dict = {"sections": sections_meta}
            if module.get("tabs"):
                meta["tabs"] = module["tabs"]

            db.add(
                PlatformModule(
                    platform_id=platform.id,
                    module_key=module_key,
                    module_name=module.get("moduleName") or module_key,
                    row_count=int(module.get("rowCount") or len(rows)),
                    section_fields=section_fields,
                    group_keys=list(module.get("groupKeys") or []),
                    columns=module.get("columns"),
                    meta=meta,
                )
            )
            for idx, row in enumerate(rows):
                if not isinstance(row, dict):
                    continue
                db.add(
                    PlatformStructureRow(
                        platform_id=platform.id,
                        module_key=module_key,
                        section_key=_section_key(row, section_fields),
                        row_index=idx,
                        row_key=_row_key(row),
                        row_data=row,
                    )
                )
                synced_rows += 1
        synced_platforms += 1

    db.commit()
    return {
        "schema_version": schema_version,
        "platform_count": synced_platforms,
        "row_count": synced_rows,
        "synced_at": _now().isoformat(),
    }


def serialize_platform(p: Platform) -> dict:
    return {
        "id": p.id,
        "external_id": p.external_id,
        "name": p.name,
        "platform_type": p.platform_type,
        "has_high_low": p.has_high_low,
        "suspension_row_count": p.suspension_row_count,
        "powertrain_row_count": p.powertrain_row_count,
        "suspension_schemes": p.suspension_schemes or [],
        "powertrain_schemes": p.powertrain_schemes or [],
        "module_count": len(p.modules),
        "schema_version": p.schema_version,
        "synced_at": p.synced_at.isoformat() if p.synced_at else None,
    }


def list_platforms(db: Session) -> list[dict]:
    platforms = list(db.scalars(select(Platform).order_by(Platform.external_id)))
    return [serialize_platform(p) for p in platforms]


def get_structure(db: Session, platform_id: int) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    modules = list(
        db.scalars(
            select(PlatformModule).where(PlatformModule.platform_id == platform_id).order_by(PlatformModule.id)
        )
    )
    rows = list(
        db.scalars(
            select(PlatformStructureRow)
            .where(PlatformStructureRow.platform_id == platform_id)
            .order_by(PlatformStructureRow.module_key, PlatformStructureRow.row_index)
        )
    )
    rows_by_module: dict[str, list[PlatformStructureRow]] = {}
    for r in rows:
        rows_by_module.setdefault(r.module_key, []).append(r)

    out_modules: dict[str, dict] = {}
    for m in modules:
        mrows = rows_by_module.get(m.module_key, [])
        meta = m.meta or {}
        label_map = {s["key"]: s.get("label") or s["key"] for s in meta.get("sections") or []}
        # 分区：按实际存在的分区输出（哪个分区有数据就输出哪个）
        sections: list[dict] = []
        section_rows: dict[str, list[dict]] = {}
        for r in mrows:
            key = r.section_key if r.section_key is not None else "__all__"
            section_rows.setdefault(key, []).append(r.row_data)
        for key, rlist in section_rows.items():
            if key == "__all__" and not m.section_fields:
                continue
            sections.append(
                {"key": key, "label": label_map.get(key, key), "rowCount": len(rlist), "rows": rlist}
            )
        # 无分区字段的模块 sections 为空数组，按 rows 平铺
        module_out = {
            "moduleKey": m.module_key,
            "moduleName": m.module_name,
            "rowCount": m.row_count,
            "sectionFields": m.section_fields or [],
            "sections": sections if m.section_fields else [],
            "rows": [r.row_data for r in mrows],
            "groupKeys": m.group_keys or [],
        }
        if m.columns is not None:
            module_out["columns"] = m.columns
        if meta.get("tabs"):
            module_out["tabs"] = meta["tabs"]
        out_modules[m.module_key] = module_out

    return {
        "platform": serialize_platform(platform),
        "moduleOrder": [m.module_key for m in modules],
        "tabs": platform.tabs or {},
        "modules": out_modules,
    }


def get_platform_options(db: Session, platform_id: int | None) -> dict:
    """从平台结构 JSON 派生下拉选项（不同平台/不同悬架下的方案、减振器类型等）。"""
    if platform_id is None:
        return {"platform_id": None, "front_suspensions": [], "rear_suspensions": [], "damper_types": [], "steering_columns": []}
    platform = db.get(Platform, platform_id)
    if platform is None:
        return {"platform_id": platform_id, "front_suspensions": [], "rear_suspensions": [], "damper_types": [], "steering_columns": []}
    rows = list(
        db.scalars(
            select(PlatformStructureRow).where(
                PlatformStructureRow.platform_id == platform_id,
                PlatformStructureRow.module_key.in_(["suspension", "damper", "steeringColumn"]),
            ).order_by(PlatformStructureRow.module_key, PlatformStructureRow.row_index)
        )
    )
    front: list[str] = []
    rear: list[str] = []
    dampers: list[str] = []
    steering: list[str] = []

    def _add(bucket: list[str], value):
        if value is None:
            return
        text = str(value).strip()
        if text and text not in bucket:
            bucket.append(text)

    for r in rows:
        d = r.row_data or {}
        if r.module_key == "suspension":
            scheme = d.get("suspensionScheme")
            category = str(d.get("category") or "")
            if "前" in category:
                _add(front, scheme)
            elif "后" in category:
                _add(rear, scheme)
            else:
                _add(front, scheme)
        elif r.module_key == "damper":
            _add(dampers, d.get("damperType"))
        elif r.module_key == "steeringColumn":
            _add(steering, d.get("columnName"))

    return {
        "platform_id": platform_id,
        "platform_name": platform.name,
        "front_suspensions": front,
        "rear_suspensions": rear,
        "damper_types": dampers,
        "steering_columns": steering,
    }


def get_all_platform_options(db: Session) -> dict[str, dict]:
    platforms = list(db.scalars(select(Platform).order_by(Platform.external_id)))
    return {str(p.id): get_platform_options(db, p.id) for p in platforms}
