"""结构层服务：接口 JSON → structure_module / structure_row / structure_field，及结构查询。

- 同步幂等 upsert：auto_label / auto_unit / attrs / columns / meta 等基线按接口更新；label_override / unit_override 不覆盖；
- 接口消失的行 / 字段置 is_active=false（不物理删除，历史值仍引用 row_id）；
- row_key 稳定性规则（设计文档 §4.8）：系统模块用语义行键；其它模块用不可变身份字段哈希，
  重复行追加 #2/#3；禁止包含 sort_no / 显示名等可变字段。
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..domains import SYSTEM_MODULE_BY_KEY, TARGET_DATASETS
from ..models import Platform, StructureField, StructureModule, StructureRow, iso, new_id, utcnow

FIXTURE_PATH = config.SEED_DIR / "platform_fixture.json"

# 字段中文标签（接口未给字段级 label 时的兜底；本地可在 structure_field.label_override 覆盖）
FIELD_LABELS: dict[str, str] = {
    "category": "分类",
    "suspensionType": "悬架类型",
    "suspensionScheme": "悬架方案",
    "trackWidth": "轮距",
    "damperType": "减振器类型",
    "columnName": "转向管柱",
    "ptName": "动力总成",
    "ptType": "动力总成类型",
    "section": "分区",
    "condition": "工况",
    "indexName": "指标名称",
    "englishName": "英文名称",
    "englishAbbr": "缩写",
    "unit": "单位",
    "code": "编号",
    "name": "名称",
    "nameEn": "英文名称",
    "abbr": "缩写",
    "supplier": "供应商",
    "hydraulic": "液压",
    "bearing": "轴承",
    "linearLength": "线性段长度",
    "comfort": "舒适/操控",
    "designLimit": "设计限位",
    "legendCount": "图例数",
    "label": "标签",
    "directionNote": "方向说明",
    "bushingCode": "衬套编号",
    "bushingName": "衬套名称",
    "paramType": "参数类型",
    "amplitude": "振幅",
    "frequency": "频率1",
    "frequency2": "频率2",
    "scheme": "方案",
    "hardpoint": "硬点",
    "block": "区块",
    "rowKey": "行键",
    "metric": "指标",
    "sub": "子项",
    "speedFixed": "速度固定",
    "isDefaultCondition": "默认工况",
    "value": "数值",
    "note": "说明",
    "confirm": "达成确认",
    "target": "目标值",
    "target_status": "目标状态",
}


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


def _section_key(row: dict, section_fields: list[str]) -> str:
    if not section_fields:
        return ""
    return "|".join("" if row.get(f) is None else str(row.get(f)) for f in section_fields)


def _compute_row_key(module_key: str, row: dict, section_key: str, used: set[str]) -> str:
    spec = SYSTEM_MODULE_BY_KEY.get(module_key)
    if spec is not None:
        base = spec["row_key"](row) or f"{module_key}:{section_key}"
    else:
        identity = json.dumps(row, sort_keys=True, ensure_ascii=False, default=str)
        digest = hashlib.sha1(identity.encode("utf-8")).hexdigest()[:8]
        base = f"{module_key}:{section_key}:{digest}"
    key = base
    n = 2
    while key in used:
        key = f"{base}#{n}"
        n += 1
    used.add(key)
    return key


def _infer_value_type(values: list) -> str:
    vals = [v for v in values if v not in (None, "")]
    if not vals:
        return "text"
    if all(isinstance(v, bool) for v in vals):
        return "bool"
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        return "number"
    return "text"


def _column_keys(columns) -> list[str]:
    out: list[str] = []
    if isinstance(columns, dict):
        for items in columns.values():
            if isinstance(items, list):
                for item in items:
                    key = item.get("key") if isinstance(item, dict) else str(item)
                    if key and key not in out:
                        out.append(key)
    elif isinstance(columns, list):
        for item in columns:
            key = item.get("key") if isinstance(item, dict) else str(item)
            if key and key not in out:
                out.append(key)
    return out


def _column_labels(columns) -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(columns, dict):
        for prefix, items in columns.items():
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        key = item.get("key") or item.get("label") or ""
                        out.setdefault(str(key), str(item.get("label") or key))
                    else:
                        text = str(item)
                        out.setdefault(f"{prefix}::{text}", text)
    elif isinstance(columns, list):
        for item in columns:
            if isinstance(item, dict):
                key = item.get("key") or item.get("label") or ""
                out.setdefault(str(key), str(item.get("label") or key))
    return out


def sync_platforms(db: Session, payload: dict | None = None, *, commit: bool = True) -> dict:
    """把结构接口返回整份幂等落库：platform / structure_module / structure_row / structure_field。"""
    data = payload if payload is not None else load_structure_payload()
    if isinstance(data, dict) and "data" in data and "platformList" not in data:
        data = data["data"]
    schema_version = str(data.get("schemaVersion") or "")
    platform_list = data.get("platformList") or []
    details_map = data.get("platformDetails") or {}

    synced_platforms = 0
    synced_rows = 0
    synced_fields = 0
    for pidx, item in enumerate(platform_list):
        ext_id = int(item["platformId"])
        detail = details_map.get(str(ext_id)) or details_map.get(ext_id) or {}
        platform = db.scalar(select(Platform).where(Platform.external_platform_id == ext_id))
        if platform is None:
            platform = Platform(
                id=new_id(),
                code=f"P{ext_id}",
                name=item.get("platformName") or f"平台{ext_id}",
                external_platform_id=ext_id,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            db.add(platform)
        platform.name = item.get("platformName") or detail.get("platformName") or platform.name
        platform.platform_type = item.get("platformType") or detail.get("platformType")
        platform.has_high_low = bool(item.get("hasHighLow", detail.get("hasHighLow", False)))
        platform.sort_no = pidx
        platform.updated_at = utcnow()
        db.flush()

        owner_key = platform.id
        modules = detail.get("modules") or {}
        tabs = detail.get("tabs") or item.get("tabs") or {}

        existing_modules = {
            m.module_key: m for m in db.scalars(select(StructureModule).where(StructureModule.owner_key == owner_key))
        }
        existing_rows = {
            (r.module_key, r.section_key, r.row_key): r
            for r in db.scalars(
                select(StructureRow).where(
                    StructureRow.owner_key == owner_key, StructureRow.catalog_source == "platform"
                )
            )
        }
        existing_fields = {
            (f.module_key, f.field_key): f
            for f in db.scalars(select(StructureField).where(StructureField.owner_key == owner_key))
        }
        seen_rows: set[str] = set()
        seen_fields: set[str] = set()

        for midx, (module_key, module) in enumerate(modules.items()):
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
            mod_tabs = module.get("tabs") or tabs.get(module_key)
            if mod_tabs:
                meta["tabs"] = mod_tabs
            columns = module.get("columns")

            mod = existing_modules.get(module_key)
            if mod is None:
                mod = StructureModule(
                    id=new_id(),
                    owner_key=owner_key,
                    platform_id=platform.id,
                    module_key=module_key,
                )
                db.add(mod)
                existing_modules[module_key] = mod
            mod.platform_id = platform.id
            mod.module_name = module.get("moduleName") or module_key
            mod.section_fields = section_fields
            mod.group_keys = list(module.get("groupKeys") or [])
            mod.columns = columns
            mod.meta = meta
            mod.sort_no = midx
            db.flush()

            used_keys: set[str] = set()
            # 字段：行属性并集 + 列定义
            field_values: dict[str, list] = {}
            field_order: list[str] = []
            for ridx, row in enumerate(rows):
                if not isinstance(row, dict):
                    continue
                skey = _section_key(row, section_fields)
                rkey = _compute_row_key(module_key, row, skey, used_keys)
                r = existing_rows.get((module_key, skey, rkey))
                if r is None:
                    r = StructureRow(
                        id=new_id(),
                        owner_key=owner_key,
                        catalog_source="platform",
                        platform_id=platform.id,
                        module_key=module_key,
                        section_key=skey,
                        row_key=rkey,
                    )
                    db.add(r)
                    existing_rows[(module_key, skey, rkey)] = r
                r.attrs = row
                r.catalog_version = schema_version or None
                r.is_active = True
                r.sort_no = ridx
                seen_rows.add(r.id)
                synced_rows += 1
                for k, v in row.items():
                    if k not in field_values:
                        field_values[k] = []
                        field_order.append(k)
                    field_values[k].append(v)
            col_labels = _column_labels(columns)
            for k in _column_keys(columns):
                if k not in field_values:
                    field_values[k] = []
                    field_order.append(k)

            for fidx, fkey in enumerate(field_order):
                f = existing_fields.get((module_key, fkey))
                if f is None:
                    f = StructureField(id=new_id(), owner_key=owner_key, module_key=module_key, field_key=fkey)
                    db.add(f)
                    existing_fields[(module_key, fkey)] = f
                f.auto_label = FIELD_LABELS.get(fkey) or col_labels.get(fkey) or fkey
                f.auto_unit = None
                f.value_type = _infer_value_type(field_values.get(fkey, []))
                f.is_active = True
                f.sort_no = fidx
                seen_fields.add(f.id)
                synced_fields += 1

        # 接口消失的行 / 字段置 is_active=false
        for r in existing_rows.values():
            if r.id not in seen_rows:
                r.is_active = False
        for f in existing_fields.values():
            if f.id not in seen_fields:
                f.is_active = False
        synced_platforms += 1

    if commit:
        db.commit()
    else:
        db.flush()
    return {
        "schema_version": schema_version,
        "platform_count": synced_platforms,
        "row_count": synced_rows,
        "field_count": synced_fields,
        "synced_at": iso(utcnow()),
    }


# ================================================================ 结构查询
def serialize_platform(db: Session, p: Platform) -> dict:
    rows = list(
        db.scalars(
            select(StructureRow).where(
                StructureRow.owner_key == p.id, StructureRow.is_active.is_(True)
            ).order_by(StructureRow.module_key, StructureRow.sort_no)
        )
    )
    susp = [r for r in rows if r.module_key == "suspension"]
    power = [r for r in rows if r.module_key == "powertrain"]
    susp_schemes: list[str] = []
    for r in susp:
        d = r.attrs or {}
        scheme = d.get("suspensionScheme")
        cat = str(d.get("category") or "")
        label = f"{cat} · {scheme}" if cat and scheme else (scheme or "")
        if label and label not in susp_schemes:
            susp_schemes.append(label)
    power_schemes: list[str] = []
    for r in power:
        d = r.attrs or {}
        pt = d.get("ptName") or d.get("ptType")
        cat = str(d.get("category") or "")
        label = f"{cat} · {pt}" if cat and pt else (pt or "")
        if label and label not in power_schemes:
            power_schemes.append(label)
    module_keys = set(
        db.scalars(
            select(StructureModule.module_key).where(StructureModule.owner_key == p.id)
        )
    )
    schema_version = next((r.catalog_version for r in rows if r.catalog_version), None)
    return {
        "id": p.id,
        "code": p.code,
        "external_id": p.external_platform_id,
        "name": p.name,
        "platform_type": p.platform_type,
        "has_high_low": p.has_high_low,
        "suspension_row_count": len(susp),
        "powertrain_row_count": len(power),
        "suspension_schemes": susp_schemes,
        "powertrain_schemes": power_schemes,
        "module_count": len(module_keys),
        "schema_version": schema_version,
        "synced_at": iso(p.updated_at),
    }


def list_platforms(db: Session) -> list[dict]:
    platforms = list(
        db.scalars(select(Platform).order_by(Platform.sort_no, Platform.external_platform_id, Platform.id))
    )
    return [serialize_platform(db, p) for p in platforms]


def get_structure(db: Session, platform_id: str) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")
    modules = list(
        db.scalars(
            select(StructureModule).where(StructureModule.owner_key == platform.id).order_by(StructureModule.sort_no, StructureModule.id)
        )
    )
    rows = list(
        db.scalars(
            select(StructureRow)
            .where(StructureRow.owner_key == platform.id, StructureRow.is_active.is_(True))
            .order_by(StructureRow.module_key, StructureRow.sort_no)
        )
    )
    rows_by_module: dict[str, list[StructureRow]] = {}
    for r in rows:
        rows_by_module.setdefault(r.module_key, []).append(r)

    out_modules: dict[str, dict] = {}
    tabs_out: dict = {}
    for m in modules:
        mrows = rows_by_module.get(m.module_key, [])
        meta = m.meta or {}
        if meta.get("tabs"):
            tabs_out[m.module_key] = meta["tabs"]
        label_map = {s["key"]: s.get("label") or s["key"] for s in meta.get("sections") or []}
        sections: list[dict] = []
        section_rows: dict[str, list[dict]] = {}
        for r in mrows:
            key = r.section_key if r.section_key else "__all__"
            section_rows.setdefault(key, []).append(r.attrs or {})
        for key, rlist in section_rows.items():
            if key == "__all__" and not m.section_fields:
                continue
            sections.append({"key": key, "label": label_map.get(key, key), "rowCount": len(rlist), "rows": rlist})
        module_out = {
            "moduleKey": m.module_key,
            "moduleName": m.module_name,
            "rowCount": len(mrows),
            "sectionFields": m.section_fields or [],
            "sections": sections if m.section_fields else [],
            "rows": [r.attrs or {} for r in mrows],
            "groupKeys": m.group_keys or [],
        }
        if m.columns is not None:
            module_out["columns"] = m.columns
        if meta.get("tabs"):
            module_out["tabs"] = meta["tabs"]
        out_modules[m.module_key] = module_out

    return {
        "platform": serialize_platform(db, platform),
        "moduleOrder": [m.module_key for m in modules],
        "tabs": tabs_out,
        "modules": out_modules,
    }


def get_platform_options(db: Session, platform_id: str | None) -> dict:
    """从结构行派生下拉选项（不同平台 / 不同悬架下的方案、减振器类型等）。"""
    empty = {"platform_id": None, "front_suspensions": [], "rear_suspensions": [], "damper_types": [], "steering_columns": []}
    if platform_id is None:
        return empty
    platform = db.get(Platform, platform_id)
    if platform is None:
        return {**empty, "platform_id": platform_id}
    rows = list(
        db.scalars(
            select(StructureRow)
            .where(
                StructureRow.owner_key == platform.id,
                StructureRow.is_active.is_(True),
                StructureRow.module_key.in_(["suspension", "damper", "steeringColumn"]),
            )
            .order_by(StructureRow.module_key, StructureRow.sort_no)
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
        d = r.attrs or {}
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
        "platform_id": platform.id,
        "platform_name": platform.name,
        "front_suspensions": front,
        "rear_suspensions": rear,
        "damper_types": dampers,
        "steering_columns": steering,
    }


def get_all_platform_options(db: Session) -> dict[str, dict]:
    platforms = list(db.scalars(select(Platform).order_by(Platform.sort_no, Platform.external_platform_id)))
    return {str(p.id): get_platform_options(db, p.id) for p in platforms}


def structure_schemes(db: Session, platform_id: str) -> dict[str, list[str]]:
    """平台基本信息页的悬架 / 动力总成方案选项（从结构行派生）。"""
    rows = list(
        db.scalars(
            select(StructureRow)
            .where(
                StructureRow.owner_key == platform_id,
                StructureRow.is_active.is_(True),
                StructureRow.module_key.in_(["suspension", "powertrain"]),
            )
            .order_by(StructureRow.module_key, StructureRow.sort_no)
        )
    )
    out: dict[str, list[str]] = {"suspension_schemes": [], "powertrain_schemes": []}
    for r in rows:
        d = r.attrs or {}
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


# ================================================================ 体系指标目录 → structure_row(system)
def ensure_system_structure(db: Session, *, commit: bool = True) -> dict:
    """把体系指标目录（catalog_data.build_catalog）灌成 structure_module / structure_row / structure_field。"""
    from ..seed.catalog_data import build_catalog

    owner_key = "__system__"
    existing_rows = {
        (r.module_key, r.row_key): r
        for r in db.scalars(select(StructureRow).where(StructureRow.owner_key == owner_key))
    }
    existing_fields = {
        (f.module_key, f.field_key): f
        for f in db.scalars(select(StructureField).where(StructureField.owner_key == owner_key))
    }
    existing_modules = {
        m.module_key: m for m in db.scalars(select(StructureModule).where(StructureModule.owner_key == owner_key))
    }
    created_rows = 0
    created_fields = 0
    for sheet in build_catalog():
        dataset = sheet["dataset"]
        title = next((d["title"] for d in TARGET_DATASETS if d["code"] == dataset), dataset)
        kind = next((d["kind"] for d in TARGET_DATASETS if d["code"] == dataset), "subjective")
        mod = existing_modules.get(dataset)
        if mod is None:
            mod = StructureModule(
                id=new_id(),
                owner_key=owner_key,
                module_key=dataset,
                module_name=title,
                section_fields=[],
                group_keys=[],
                columns=None,
                meta={"kind": kind, "groups": sheet.get("groups") or []},
                sort_no=len(existing_modules),
            )
            db.add(mod)
            existing_modules[dataset] = mod
        for idx, m in enumerate(sheet["metrics"]):
            r = existing_rows.get((dataset, m["metric_key"]))
            attrs = {
                "metric_key": m["metric_key"],
                "name": m["name"],
                "unit": m.get("unit"),
                "direction": m.get("direction") or "higher",
                "group_code": m.get("group_code"),
                "group_name": m.get("group_name"),
                "default_format": m.get("default_format") or "plain",
                "is_custom": False,
                "meta": m.get("meta") or {},
            }
            if r is None:
                r = StructureRow(
                    id=new_id(),
                    owner_key=owner_key,
                    catalog_source="system",
                    platform_id=None,
                    module_key=dataset,
                    section_key="",
                    row_key=m["metric_key"],
                    attrs=attrs,
                    is_active=True,
                    sort_no=idx,
                )
                db.add(r)
                existing_rows[(dataset, m["metric_key"])] = r
                created_rows += 1
            else:
                r.attrs = attrs
                r.is_active = True
                r.sort_no = idx
            f = existing_fields.get((dataset, "value"))
            if f is None:
                f = StructureField(
                    id=new_id(),
                    owner_key=owner_key,
                    module_key=dataset,
                    field_key="value",
                    auto_label="数值",
                    auto_unit=m.get("unit"),
                    value_type="number" if kind != "subjective" or True else "text",
                    direction=m.get("direction") or "higher",
                    is_active=True,
                    sort_no=0,
                )
                db.add(f)
                existing_fields[(dataset, "value")] = f
                created_fields += 1
    if commit:
        db.commit()
    else:
        db.flush()
    return {"rows_created": created_rows, "fields_created": created_fields}


def system_module_rows(db: Session, module_key: str) -> list[StructureRow]:
    return list(
        db.scalars(
            select(StructureRow)
            .where(
                StructureRow.owner_key == "__system__",
                StructureRow.module_key == module_key,
                StructureRow.is_active.is_(True),
            )
            .order_by(StructureRow.sort_no)
        )
    )


def system_module(db: Session, module_key: str) -> StructureModule | None:
    return db.scalar(
        select(StructureModule).where(StructureModule.owner_key == "__system__", StructureModule.module_key == module_key)
    )
