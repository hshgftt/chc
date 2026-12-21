"""页面配方（视图常量）：页面只描述摆哪些面板、哪些字段、能不能编辑，不定义表结构。

- 平台开发 8 个页面共享一条平台版本轨（scope=platform）；
- 目标定义页挂在子项目版本轨（scope=sub_project）；
- 表单字段写入 form_value 的逻辑域（form_key），指标单元格写入 metric_value；
- 换布局 / 加一列 / 加一张表 = 改这个文件；指标加减 = 改结构层数据；均不动数据库。
"""
from __future__ import annotations

from .constants import (
    DOC_ITEMS,
    LAYOUT_DOCS,
    LAYOUT_FIELD_BY_DIM,
    LAYOUT_FORM,
    LAYOUT_METRIC_BY_DIM,
    LAYOUT_PLACEHOLDER,
    LAYOUT_SOURCES,
    MARKET_POSITIONS,
    PLATFORM_TEAM_ROLES,
    SIM_BASIC_GROUPS,
    SIM_EXT_GROUPS,
)
from .domains import (
    DOMAIN_PLATFORM_BASIC,
    DOMAIN_PLATFORM_SYSTEM_TARGET,
    DOMAIN_PLATFORM_TARGET,
    DOMAIN_TARGET_DEFINITION,
    FORM_PLATFORM_BASIC,
    FORM_TARGET_DEFINITION,
    SCOPE_PLATFORM,
    SCOPE_SUB_PROJECT,
    SYSTEM_MODULES,
)

SYSTEM_MODULE_LABELS = {
    "kc": "悬架K&C特性",
    "bushing": "衬套/悬置状态",
    "bushingStiffness": "衬套刚度",
    "bushingParam": "衬套参数",
    "bushingHydraulic": "液压衬套",
}

TARGET_PANELS = [
    {"key": "vehicle_basic", "label": "车辆基本信息", "layout": LAYOUT_METRIC_BY_DIM, "dataset": "target.vehicle_basic"},
    {"key": "subj_l1", "label": "主观一级目标定义", "layout": LAYOUT_METRIC_BY_DIM, "dataset": "target.subjective_l1", "judge": "lacu"},
    {"key": "subj_l2", "label": "主观二级目标定义", "layout": LAYOUT_METRIC_BY_DIM, "dataset": "target.subjective_l2", "judge": "lacu"},
    {"key": "obj_ride", "label": "平顺性客观目标定义", "layout": LAYOUT_METRIC_BY_DIM, "dataset": "target.objective_ride", "judge": "competitiveness"},
    {"key": "obj_handling", "label": "操稳客观目标定义", "layout": LAYOUT_METRIC_BY_DIM, "dataset": "target.objective_handling", "judge": "competitiveness"},
    {"key": "obj_steering", "label": "转向客观目标定义", "layout": LAYOUT_METRIC_BY_DIM, "dataset": "target.objective_steering", "judge": "competitiveness"},
]


def _text(
    field_key: str,
    label: str,
    *,
    form: str = "text",
    unit: str | None = None,
    options: list | None = None,
    readonly: bool = False,
    placeholder: str | None = None,
) -> dict:
    return {
        "field_key": field_key,
        "label": label,
        "form": form,
        "unit": unit,
        "options": options or [],
        "readonly": readonly,
        "placeholder": placeholder,
    }


def _form_panel(
    key: str,
    label: str,
    section_key: str,
    fields: list[dict],
    *,
    hint: str | None = None,
    form_key: str | None = None,
) -> dict:
    return {
        "key": key,
        "label": label,
        "layout": LAYOUT_FORM,
        "section_key": section_key,
        "form_key": form_key or f"platform.{key}",
        "form_fields": fields,
        "hint": hint,
    }


# ------------------------------------------------------------------ 平台开发
PLATFORM_BASIC = {
    "page_key": "platform-basic",
    "title": "基本信息",
    "scope": SCOPE_PLATFORM,
    "domains": [DOMAIN_PLATFORM_BASIC],
    "panels": [
        _form_panel(
            "team",
            "开发团队",
            "team",
            [_text(f"team.{code}", label) for code, label in PLATFORM_TEAM_ROLES],
            form_key=FORM_PLATFORM_BASIC,
        ),
        _form_panel(
            "input",
            "平台输入信息",
            "input",
            [
                _text("inputs.platform_scheme", "平台方案说明", form="textarea", placeholder="平台方案说明"),
                _text("inputs.principles.modal", "模态设计原则", form="textarea"),
                _text("inputs.principles.handling", "操控性能设计原则", form="textarea"),
                _text("inputs.principles.comfort", "舒适性能设计原则", form="textarea"),
            ],
            hint="平台方案由悬架方案与动力总成方案派生；三项原则指导基础 / 拓展仿真方案。",
            form_key=FORM_PLATFORM_BASIC,
        ),
        {
            "key": "sources",
            "label": "参考车型",
            "layout": LAYOUT_SOURCES,
            "roles": ["basic", "other_basic", "core_competitor", "market_competitor", "other_competitor"],
            "hint": "参考车型按平台版本冻结；其它参考车仅在页面显示。",
        },
    ],
}

PLATFORM_TARGET = {
    "page_key": "platform-target",
    "title": "平台目标",
    "scope": SCOPE_PLATFORM,
    "domains": [DOMAIN_PLATFORM_TARGET],
    "panels": [
        _form_panel(
            "position",
            "平台性能定位与目标定义原则",
            "position",
            [
                _text(
                    "market_position",
                    "平台性能定位",
                    form="select",
                    options=[{"value": v, "label": v} for v in MARKET_POSITIONS],
                ),
                _text("principles", "目标定义原则", form="textarea", placeholder="基于平台设定原则确定目标口径"),
            ],
            form_key=FORM_TARGET_DEFINITION,
        ),
        {
            **TARGET_PANELS[0],
            "label": "车辆基本信息（平台方案 vs 竞品）",
            "hint": "本平台列可手填；竞品列来自车型库；对比结果实时计算。",
        },
        *TARGET_PANELS[1:],
    ],
}

PLATFORM_SYSTEM_PARTS = {
    "page_key": "platform-system-parts",
    "title": "系统&零部件性能目标",
    "scope": SCOPE_PLATFORM,
    "domains": [DOMAIN_PLATFORM_SYSTEM_TARGET],
    "panels": [
        {
            "key": f"parts_{spec['module_key']}",
            "label": SYSTEM_MODULE_LABELS.get(spec["module_key"], spec["module_key"]),
            "layout": LAYOUT_FIELD_BY_DIM,
            "module_key": spec["module_key"],
            "hint": "行来自平台结构接口，列来自模块结构定义；目标值落通用值层。",
        }
        for spec in SYSTEM_MODULES
    ],
}


def _sim_panel(key: str, label: str) -> dict:
    fields = [
        _text("scheme", "仿真方案", form="textarea", placeholder="由平台方案自动生成，可补充说明"),
        _text(
            "decompose",
            "分解方式",
            form="select",
            options=[
                {"value": "single", "label": "不分解，出一份"},
                {"value": "hl", "label": "按高低车分解"},
                {"value": "track", "label": "按轮距分解"},
                {"value": "damper", "label": "按减振器配置分解"},
            ],
        ),
        _text("result", "仿真结果导入", form="textarea", placeholder="Adams 结果处理后填入"),
        _text("verdict", "合规性判断", form="textarea", placeholder="超限项与结论"),
    ]
    return _form_panel(key, label, key, fields, form_key=f"platform.sim.{key}")


PLATFORM_SIM_BASIC = {
    "page_key": "platform-sim-basic",
    "title": "基础性能仿真设计",
    "scope": SCOPE_PLATFORM,
    "domains": [f"platform.sim.{key}" for key, _label in SIM_BASIC_GROUPS],
    "panels": [_sim_panel(key, label) for key, label in SIM_BASIC_GROUPS],
}

PLATFORM_SIM_EXT = {
    "page_key": "platform-sim-ext",
    "title": "拓展性能仿真设计",
    "scope": SCOPE_PLATFORM,
    "domains": [f"platform.sim.{key}" for key, _label in SIM_EXT_GROUPS],
    "panels": [_sim_panel(key, label) for key, label in SIM_EXT_GROUPS],
}

PLATFORM_VIRTUAL_TUNING = {
    "page_key": "platform-virtual-tuning",
    "title": "虚拟调校",
    "scope": SCOPE_PLATFORM,
    "domains": [],
    "panels": [
        {
            "key": "virtual_tuning",
            "label": "虚拟调校",
            "layout": LAYOUT_PLACEHOLDER,
            "hint": "需求原文只有标题，具体内容待补充；口径确定后按同一套配方加面板即可。",
        }
    ],
}

PLATFORM_REAL_VEHICLE = {
    "page_key": "platform-real-vehicle",
    "title": "实车验证",
    "scope": SCOPE_PLATFORM,
    "domains": [],
    "panels": [
        {
            "key": "real_vehicle",
            "label": "实车验证",
            "layout": LAYOUT_PLACEHOLDER,
            "hint": "按需求保留入口，暂不开发具体内容。",
        }
    ],
}

PLATFORM_DOCS = {
    "page_key": "platform-docs",
    "title": "体系文件",
    "scope": SCOPE_PLATFORM,
    "domains": [],
    "panels": [
        {
            "key": "docs",
            "label": "体系文件（按最新版本导出/自动生成）",
            "layout": LAYOUT_DOCS,
            "doc_items": [{"code": code, "label": label, "source_page": src} for code, label, src in DOC_ITEMS],
        }
    ],
}

# ------------------------------------------------------------------ 目标定义（子项目版本轨）
TARGET_DEFINITION = {
    "page_key": "target-definition",
    "title": "目标定义",
    "scope": SCOPE_SUB_PROJECT,
    "domains": [DOMAIN_TARGET_DEFINITION],
    "panels": [
        _form_panel(
            "definition",
            "目标定义说明",
            "definition",
            [
                _text(
                    "market_position",
                    "市场定位",
                    form="select",
                    options=[{"value": v, "label": v} for v in MARKET_POSITIONS],
                ),
                _text("principles", "目标定义原则", form="textarea"),
            ],
            form_key=FORM_TARGET_DEFINITION,
        ),
        *TARGET_PANELS,
    ],
}

PLATFORM_VIEWS = {
    view["page_key"]: view
    for view in (
        PLATFORM_BASIC,
        PLATFORM_TARGET,
        PLATFORM_SYSTEM_PARTS,
        PLATFORM_SIM_BASIC,
        PLATFORM_SIM_EXT,
        PLATFORM_VIRTUAL_TUNING,
        PLATFORM_REAL_VEHICLE,
        PLATFORM_DOCS,
    )
}

VIEWS = {**PLATFORM_VIEWS, TARGET_DEFINITION["page_key"]: TARGET_DEFINITION}

# 前端路由页 key → 视图配方 page_key（平台下 8 个页面）
ROUTE_PAGE_KEY = {
    "basic": "platform-basic",
    "target": "platform-target",
    "system-target": "platform-system-parts",
    "sim-basic": "platform-sim-basic",
    "sim-extended": "platform-sim-ext",
    "virtual-tuning": "platform-virtual-tuning",
    "real-vehicle": "platform-real-vehicle",
    "documents": "platform-docs",
    **{v["page_key"]: v["page_key"] for v in PLATFORM_VIEWS.values()},
}


def get_view(page_key: str) -> dict:
    key = ROUTE_PAGE_KEY.get(page_key, page_key)
    if key not in VIEWS:
        raise LookupError(f"未定义的页面: {page_key}")
    return VIEWS[key]


def form_key_for(page_key: str, section_key: str | None) -> str:
    """把前端按 (page_key, section_key) 提交的表单翻译成值层逻辑域 form_key。"""
    section = section_key or ""
    view = VIEWS.get(ROUTE_PAGE_KEY.get(page_key, page_key))
    if view is not None:
        for panel in view["panels"]:
            if panel.get("layout") == LAYOUT_FORM and (panel.get("section_key") or "") == section:
                return panel.get("form_key") or f"{view['page_key']}.{panel['key']}"
    return f"{page_key}.{section}" if section else page_key
