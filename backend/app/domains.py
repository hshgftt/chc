"""逻辑域 / 页面配方 / 目标数据集（v2）。

原则：数据键是逻辑域（form_key / note_key / domain_key / module_key / row_key / field_key），
不是页面。页面只是视图配方（PAGE_RECIPES，代码常量），页面重排 / 拆分 / 改版只改配方，数据零迁移。
"""
from __future__ import annotations

# ---------------- scope（版本线边界，全系统统一词表） ----------------
SCOPE_PLATFORM = "platform"
SCOPE_PROJECT = "project"
SCOPE_SUB_PROJECT = "sub_project"
SCOPE_TYPES = (SCOPE_PLATFORM, SCOPE_PROJECT, SCOPE_SUB_PROJECT)

# ---------------- 逻辑域（scope_member.domain_key / 权限判定） ----------------
DOMAIN_PLATFORM_BASIC = "platform.basic"
DOMAIN_PLATFORM_TARGET = "platform.target"
DOMAIN_PLATFORM_SYSTEM_TARGET = "platform.system_target"
DOMAIN_PLANNING = "planning"
DOMAIN_TARGET_DEFINITION = "target.definition"

# ---------------- form_key（form_value / form_row 的逻辑域） ----------------
FORM_PLATFORM_BASIC = "platform.basic"
FORM_PLATFORM_BASIC_NODE = "platform.basic.node"
FORM_PLATFORM_BASIC_INPUT_FILE = "platform.basic.input_file"

FORM_PROJECT_PROFILE = "project.profile"
FORM_PLANNING_SUB_PROJECT = "planning.sub_project"
FORM_PLANNING_VEHICLE_PARAM = "planning.vehicle_param"
FORM_PLANNING_WORK_STAGE = "planning.work_stage"
FORM_PLANNING_MILESTONE = "planning.milestone"
FORM_PLANNING_PROCESS_CONTROL = "planning.process_control"
FORM_PLANNING_SUPPORT_FILE = "planning.support_file"
FORM_PLANNING_TASK = "planning.task"

FORM_TARGET_DEFINITION = "target.definition"

# 调校策划：kind → form_key（逐行表单，一行一个策划）
TUNING_FORM_BY_KIND = {
    "damper": "planning.tuning.damper",
    "spring_stabilizer": "planning.tuning.spring_stabilizer",
    "tire": "planning.tuning.tire",
    "steering": "planning.tuning.steering",
}
TUNING_KIND_BY_FORM = {v: k for k, v in TUNING_FORM_BY_KIND.items()}

# ---------------- note_key ----------------
NOTE_TARGET_DEFINITION_SUMMARY = "target.definition.summary"

# ---------------- 目标数据集（矩阵行来自 structure_row，列来自 vehicle_source / self） ----------------
TARGET_DATASETS = [
    {"code": "target.vehicle_basic", "suffix": "vehicle_basic", "title": "车辆基本信息", "kind": "vehicle_basic"},
    {"code": "target.subjective_l1", "suffix": "subjective_l1", "title": "主观一级目标定义", "kind": "subjective"},
    {"code": "target.subjective_l2", "suffix": "subjective_l2", "title": "主观二级目标定义", "kind": "subjective"},
    {"code": "target.objective_ride", "suffix": "objective_ride", "title": "平顺性客观目标定义", "kind": "objective"},
    {"code": "target.objective_handling", "suffix": "objective_handling", "title": "操稳客观目标定义", "kind": "objective"},
    {"code": "target.objective_steering", "suffix": "objective_steering", "title": "转向客观目标定义", "kind": "objective"},
]
TARGET_DATASET_CODES = [d["code"] for d in TARGET_DATASETS]
TARGET_DATASET_BY_CODE = {d["code"]: d for d in TARGET_DATASETS}

# 车辆库基准指标（存 vehicle_ref.raw["datasets"]，dataset 用 target.* 同构编码）
VEHICLE_DATASET_PREFIX = "vehicle."
VEHICLE_DATASET_SUFFIXES = [d["suffix"] for d in TARGET_DATASETS]


def target_dataset(suffix: str) -> str:
    return "target." + suffix


def vehicle_dataset(suffix: str) -> str:
    return VEHICLE_DATASET_PREFIX + suffix


# ---------------- 系统&零部件性能目标模块规格（结构驱动：行来自 structure_row） ----------------
# info_fields: 行信息字段（key, label）；row_key: 语义行键（稳定，用于同步时生成 row_key）；section_key: 分区键
SYSTEM_MODULES: list[dict] = [
    {
        "module_key": "kc",
        "domain": DOMAIN_PLATFORM_SYSTEM_TARGET,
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
        "domain": DOMAIN_PLATFORM_SYSTEM_TARGET,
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
        "domain": DOMAIN_PLATFORM_SYSTEM_TARGET,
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
        "domain": DOMAIN_PLATFORM_SYSTEM_TARGET,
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
        "domain": DOMAIN_PLATFORM_SYSTEM_TARGET,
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
SYSTEM_MODULE_BY_KEY = {m["module_key"]: m for m in SYSTEM_MODULES}

# ---------------- 页面配方（代码常量，不落表） ----------------
PAGE_RECIPES: dict[str, dict] = {
    "platform_basic": {
        "scope_type": SCOPE_PLATFORM,
        "domains": [DOMAIN_PLATFORM_BASIC],
        "sections": [{"key": "basic", "form_key": FORM_PLATFORM_BASIC, "upgrade_only": True}],
    },
    "platform_target": {
        "scope_type": SCOPE_PLATFORM,
        "domains": [DOMAIN_PLATFORM_TARGET],
        "metric_modules": TARGET_DATASET_CODES,
    },
    "system_target": {
        "scope_type": SCOPE_PLATFORM,
        "domains": [DOMAIN_PLATFORM_SYSTEM_TARGET],
        "metric_modules": [m["module_key"] for m in SYSTEM_MODULES],
    },
    "development_planning": {
        "scope_type": SCOPE_PROJECT,
        "domains": [DOMAIN_PLANNING],
        "forms": [
            FORM_PROJECT_PROFILE,
            FORM_PLANNING_SUB_PROJECT,
            FORM_PLANNING_VEHICLE_PARAM,
            FORM_PLANNING_WORK_STAGE,
            FORM_PLANNING_MILESTONE,
            FORM_PLANNING_PROCESS_CONTROL,
            FORM_PLANNING_SUPPORT_FILE,
            *TUNING_FORM_BY_KIND.values(),
        ],
    },
    "target_definition": {
        "scope_type": SCOPE_SUB_PROJECT,
        "domains": [DOMAIN_TARGET_DEFINITION],
        "metric_module": "target",
        "note_key": NOTE_TARGET_DEFINITION_SUMMARY,
        "refs": [
            {
                "ref_scope_type": SCOPE_PROJECT,
                "fields": [
                    {"form_key": FORM_PLANNING_VEHICLE_PARAM, "fields": ["wheelbase", "cg_height"]},
                    {"form_key": FORM_PROJECT_PROFILE, "fields": ["driving_style"]},
                ],
            }
        ],
    },
}

# 目标定义引用字段（写目标定义时这些字段只读，由被引用 revision 派生，不落目标定义值表）
TARGET_DEFINITION_REF_FORM_KEYS = {FORM_PLANNING_VEHICLE_PARAM, FORM_PROJECT_PROFILE, FORM_PLANNING_SUB_PROJECT}
