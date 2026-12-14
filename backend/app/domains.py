"""逻辑数据集注册表。

dataset 是「业务数据域」，不是页面：
- 一个页面可以由多个 dataset 拼出来；页面组件改版只改前端与这里的组合，不改库表。
- 结构驱动的数据（衬套、硬点、K&C…）的行来自接口 JSON（platform_structure_row），
  固定体系数据（主客观指标）的行来自 catalog_item，两者共用同一套 matrix_cell 存储。
"""
from __future__ import annotations

# owner_type
OWNER_PLATFORM = "platform"
OWNER_PROJECT = "project"
OWNER_SUB_PROJECT = "sub_project"
OWNER_VEHICLE = "vehicle"

# ---------------- 开发策划（行记录，存 dataset_record） ----------------
DS_SUPPORT_FILE = "planning.support_file"  # owner=project，列表
DS_VEHICLE_PARAM = "planning.vehicle_param"  # owner=sub_project，单条 record_key='main'
DS_TUNING_PLAN = "planning.tuning_plan"  # owner=sub_project，列表
DS_WORK_STAGE = "planning.work_stage"  # owner=sub_project，单条 record_key='main'
DS_PROJECT_NODE = "planning.project_node"  # owner=sub_project，单条 record_key='main'
DS_PROCESS_CONTROL = "planning.process_control"  # owner=sub_project，列表（record_key=stage_code）

# ---------------- 目标定义（矩阵单元格，存 matrix_cell） ----------------
DS_TARGET_DEFINITION = "target.definition"  # owner=sub_project / platform，单条 record_key='main'

# ---------------- 平台开发（行记录，存 dataset_record，owner=platform） ----------------
DS_PLATFORM_BASIC = "platform.basic"  # 基本信息：开发节点 / 团队 / 平台输入信息 / 平台方案三原则

# ---------------- 版本管控（快照，存 data_version） ----------------
# scope = 业务域，不是页面；每个 scope 有自己的快照构建与回放逻辑（见 services/version_service.py）
SCOPE_PLATFORM_BASIC = "platform.basic"  # owner=platform，平台输入与晋阶节点（只能升版不能直接改）
SCOPE_PLATFORM_TARGET = "platform.target"  # owner=platform，平台目标
SCOPE_PLATFORM_SYSTEM_TARGET = "platform.system_target"  # owner=platform，系统&零部件性能目标
SCOPE_PLANNING = "planning"  # owner=project，开发策划（项目 + 子项目 + 支撑文件）
SCOPE_TARGET_DEFINITION = "target.definition"  # owner=sub_project，目标定义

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

# 车辆库指标 dataset = "vehicle." + suffix，例如 vehicle.objective_ride
VEHICLE_DATASET_PREFIX = "vehicle."
VEHICLE_DATASET_SUFFIXES = [d["suffix"] for d in TARGET_DATASETS]


def vehicle_dataset(suffix: str) -> str:
    return VEHICLE_DATASET_PREFIX + suffix


def target_dataset(suffix: str) -> str:
    return "target." + suffix
