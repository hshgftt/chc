"""系统&零部件性能目标服务（owner=platform）。

结构驱动：行来自平台结构接口同步落库的结构行（platform_structure_row），
列来自结构模块的 columns 定义（kc 为前/后悬架方案列；衬套子表为方向/目标列）。
目标值落 matrix_cell：dataset = "system.<module_key>"，row_key = 语义行键，col_key = 列键。

本轮实现 KC 与衬套四个子表（bushing / bushingStiffness / bushingParam / bushingHydraulic）；
其余模块沿用同一套机制，只需在 SYSTEM_MODULES 里登记配置。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domains import OWNER_PLATFORM
from ..models import Platform, PlatformModule, PlatformStructureRow
from ..schemas.platform import SystemTargetSaveIn
from .store import get_cells, replace_cells

SYSTEM_MODULES: list[dict] = [
    {
        "module_key": "kc",
        "dataset": "system.kc",
        "info_fields": [
            ("condition", "工况"),
            ("indexName", "指标名称"),
            ("englishAbbr", "缩写"),
            ("unit", "单位"),
        ],
        "section_key": lambda r: str(r.get("section") or "all"),
        "row_key": lambda r: f"{r.get('section', '')}|{r.get('condition', '')}|{r.get('englishAbbr', '')}",
        "section_labels": {"K": "K特性", "C": "C特性"},
    },
    {
        "module_key": "bushing",
        "dataset": "system.bushing",
        "info_fields": [
            ("code", "编号"),
            ("name", "衬套名称"),
            ("supplier", "供应商"),
            ("hydraulic", "液压"),
            ("bearing", "轴承"),
            ("linearLength", "线性段长度 (mm)"),
            ("comfort", "舒适/操控"),
            ("designLimit", "设计限位"),
        ],
        "section_key": lambda r: f"{r.get('category', '')}|{r.get('suspensionScheme', '')}",
        "row_key": lambda r: str(r.get("code") or ""),
        "section_labels": {},
    },
    {
        "module_key": "bushingStiffness",
        "dataset": "system.bushingStiffness",
        "info_fields": [
            ("bushingCode", "衬套编号"),
            ("bushingName", "衬套名称"),
            ("directionNote", "方向说明"),
        ],
        "section_key": lambda r: str(r.get("label") or "all"),
        "row_key": lambda r: f"{r.get('bushingCode', '')}|{r.get('label', '')}",
        "section_labels": {"静刚度": "静刚度", "动刚度": "动刚度"},
    },
    {
        "module_key": "bushingParam",
        "dataset": "system.bushingParam",
        "info_fields": [
            ("bushingName", "衬套名称"),
            ("paramType", "参数类型"),
            ("indexName", "参数名称"),
            ("unit", "单位"),
        ],
        "section_key": lambda r: str(r.get("bushingCode") or "all"),
        "row_key": lambda r: f"{r.get('bushingCode', '')}|{r.get('paramType', '')}|{r.get('englishAbbr', '')}",
        "section_labels": {},
    },
    {
        "module_key": "bushingHydraulic",
        "dataset": "system.bushingHydraulic",
        "info_fields": [
            ("bushingName", "衬套名称"),
            ("amplitude", "振幅 (mm)"),
            ("frequency", "频率1 (Hz)"),
            ("frequency2", "频率2 (Hz)"),
        ],
        "section_key": lambda r: str(r.get("bushingCode") or "all"),
        "row_key": lambda r: f"{r.get('bushingCode', '')}|{r.get('amplitude', '')}",
        "section_labels": {},
    },
]

MODULE_BY_KEY = {m["module_key"]: m for m in SYSTEM_MODULES}
ALL_DATASETS = [m["dataset"] for m in SYSTEM_MODULES]


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "是" if v else "否"
    return str(v)


def _parse_columns(columns) -> list[dict]:
    """把结构接口的 columns 统一解析为 [{key,label,input,options,width}]。"""
    out: list[dict] = []
    if not columns:
        return out
    if isinstance(columns, dict):
        # KC：{front: ["前悬架|单球头麦弗逊"], rear: ["后悬架|..."]}
        for side, label_prefix in (("front", "前悬架"), ("rear", "后悬架")):
            items = columns.get(side)
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        col = dict(item)
                        col.setdefault("key", str(item.get("scheme") or item.get("label") or ""))
                        col.setdefault("label", str(item.get("label") or col["key"]))
                        out.append(col)
                    else:
                        text = str(item)
                        label = text.replace("|", " · ") if "|" in text else f"{label_prefix} · {text}"
                        out.append({"key": f"{side}::{text}", "label": label, "input": "text"})
        # 其它 dict 形式：{scheme: [...]}
        if not out:
            for prefix, items in columns.items():
                if isinstance(items, list):
                    for item in items:
                        text = str(item)
                        out.append({"key": f"{prefix}::{text}", "label": f"{prefix} · {text}", "input": "text"})
    elif isinstance(columns, list):
        for item in columns:
            if isinstance(item, str):
                out.append({"key": item, "label": item, "input": "text"})
            elif isinstance(item, dict):
                col = dict(item)
                col.setdefault("key", str(col.get("label") or ""))
                col.setdefault("label", col["key"])
                col.setdefault("input", "text")
                out.append(col)
    return [c for c in out if c.get("key")]


def _module_rows(db: Session, platform_id: int, module_key: str):
    rows = list(
        db.scalars(
            select(PlatformStructureRow)
            .where(
                PlatformStructureRow.platform_id == platform_id,
                PlatformStructureRow.module_key == module_key,
            )
            .order_by(PlatformStructureRow.row_index)
        )
    )
    mod = db.scalar(
        select(PlatformModule).where(
            PlatformModule.platform_id == platform_id, PlatformModule.module_key == module_key
        )
    )
    return rows, mod


def get_system_target(db: Session, platform_id: int) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")

    cells = get_cells(db, OWNER_PLATFORM, platform_id, ALL_DATASETS)
    cell_map: dict[str, dict[str, dict[str, str]]] = {}
    for c in cells:
        cell_map.setdefault(c.dataset, {}).setdefault(c.row_key, {})[c.col_key] = c.raw_value

    modules_out: list[dict] = []
    for spec in SYSTEM_MODULES:
        module_key = spec["module_key"]
        dataset = spec["dataset"]
        srows, mod = _module_rows(db, platform_id, module_key)
        target_columns = _parse_columns(mod.columns if mod else None)
        col_keys = {c["key"] for c in target_columns}

        sections: dict[str, dict] = {}
        for idx, sr in enumerate(srows):
            data = sr.row_data or {}
            row_key = spec["row_key"](data) or f"row_{idx}"
            sec_key = spec["section_key"](data)
            if sec_key not in sections:
                label = (spec.get("section_labels") or {}).get(sec_key) or sec_key.replace("|", " · ")
                sections[sec_key] = {"key": sec_key, "label": label, "rows": []}
            stored = cell_map.get(dataset, {}).get(row_key, {})
            sections[sec_key]["rows"].append(
                {
                    "row_key": row_key,
                    "row_index": sr.row_index,
                    "data": {k: _fmt(data.get(k)) for k, _ in spec["info_fields"]},
                    "raw": data,
                    "cells": {ck: stored.get(ck, "") for ck in col_keys},
                }
            )

        modules_out.append(
            {
                "module_key": module_key,
                "module_name": mod.module_name if mod else module_key,
                "dataset": dataset,
                "info_fields": [{"key": k, "label": lb} for k, lb in spec["info_fields"]],
                "target_columns": target_columns,
                "sections": list(sections.values()),
                "row_count": len(srows),
            }
        )

    return {
        "platform": {
            "id": platform.id,
            "external_id": platform.external_id,
            "name": platform.name,
            "platform_type": platform.platform_type,
        },
        "modules": modules_out,
    }


def save_system_target(db: Session, platform_id: int, payload: SystemTargetSaveIn) -> dict:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise LookupError("平台不存在")

    # 允许的 (row_key, col_key) 集合
    allowed: dict[str, tuple[set[str], set[str]]] = {}
    for spec in SYSTEM_MODULES:
        srows, mod = _module_rows(db, platform_id, spec["module_key"])
        row_keys = {spec["row_key"](sr.row_data or {}) for sr in srows}
        col_keys = {c["key"] for c in _parse_columns(mod.columns if mod else None)}
        allowed[spec["dataset"]] = (row_keys, col_keys)

    # 按数据集分别整组替换：只动请求体里出现的 dataset，未提交的模块保持原值
    per_dataset: dict[str, list[dict]] = {}
    for dataset, rows in payload.cells.items():
        if dataset not in allowed:
            raise ValueError(f"未知数据集：{dataset}")
        row_keys, col_keys = allowed[dataset]
        bucket = per_dataset.setdefault(dataset, [])
        for row_key, cols in rows.items():
            if row_key not in row_keys:
                raise ValueError(f"未知结构行：{dataset}/{row_key}")
            for col_key, value in cols.items():
                if col_key not in col_keys:
                    raise ValueError(f"未知目标列：{dataset}/{col_key}")
                raw = (value or "").strip() if isinstance(value, str) else ("" if value is None else str(value))
                if not raw:
                    continue
                bucket.append(
                    {"dataset": dataset, "row_key": row_key, "col_key": col_key, "raw_value": raw}
                )

    for dataset, items in per_dataset.items():
        replace_cells(db, OWNER_PLATFORM, platform_id, [dataset], items)
    db.commit()
    return get_system_target(db, platform_id)
