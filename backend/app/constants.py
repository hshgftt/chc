"""业务常量：枚举、阶段、节点、进程管控清单。

这里只放「体系定义」而不是指标清单——指标目录在数据库 metric_def 表里，可由种子/导入维护。
"""
from __future__ import annotations

# ---------------- 开发策划：基础枚举 ----------------
BRANDS = ["王朝", "海洋", "腾势", "仰望", "方程豹"]
PROJECT_TYPES = ["全新平台车型", "平台衍生车型", "改款车型", "出口车型", "其他"]
MARKET_POSITIONS = ["L", "A", "C", "U"]
MARKET_POSITION_META = {
    "L": {"label": "领先", "color": "#16a34a"},
    "A": {"label": "优势", "color": "#2563eb"},
    "C": {"label": "持平", "color": "#d97706"},
    "U": {"label": "不足", "color": "#dc2626"},
}
IMPROVEMENT_DIRECTIONS = ["操控性能提升", "舒适性能提升", "转向性能提升"]

STEERING_TYPES = ["C-EPS", "DP-EPS", "R-EPS", "线控转向"]
ENERGY_TYPES = ["纯电", "混动"]
DRIVE_TYPES = ["前驱", "后驱", "四驱"]
MOUNT_LAYOUTS = ["三点式", "四点式"]
MOUNT_TYPES = ["液压", "橡胶"]
REAR_STEERING_TYPES = ["填写", "无"]

# 开发策划页用「传统阀系」，平台侧用「普通减振器」，比较时归一化
DAMPER_TYPES = ["传统阀系", "云辇C", "云辇M", "云辇A", "云辇P", "云辇X", "云辇X+A", "云辇X+P"]
DAMPER_TYPE_ALIAS = {"传统阀系": "普通减振器", "普通减振器": "传统阀系"}
SPRING_TYPES = ["螺旋弹簧", "空气弹簧"]
STABILIZER_TYPES = ["普通稳定杆", "主动稳定杆"]
SUPPORT_FILE_TYPES = ["输入文件", "计算报告", "标准规范", "其它"]

TUNING_KINDS = [
    {"code": "damper", "label": "减振器调校策划"},
    {"code": "spring_stabilizer", "label": "弹簧&稳定杆开发策划"},
    {"code": "tire", "label": "轮胎调校策划"},
    {"code": "steering", "label": "转向调校策划"},
]
TUNING_RESULT_MODES = [
    {"code": "new", "label": "全新调校"},
    {"code": "borrow", "label": "借用"},
    {"code": "same_as", "label": "视同"},
    {"code": "other", "label": "其它"},
]

# ---------------- 工作阶段策划（20 项） ----------------
WORK_STAGES = [
    {"key": "subjective_target", "label": "整车主观性能目标定义", "group": "目标定义"},
    {"key": "objective_target", "label": "整车客观性能目标定义", "group": "目标定义"},
    {"key": "system_target", "label": "系统目标定义", "group": "目标分解"},
    {"key": "component_target", "label": "零部件目标定义", "group": "目标分解"},
    {"key": "n_sim", "label": "N版仿真", "group": "仿真"},
    {"key": "ab_sim", "label": "A/B版仿真", "group": "仿真"},
    {"key": "tire_virtual", "label": "轮胎虚拟调校", "group": "虚拟调校"},
    {"key": "suspension_virtual", "label": "悬架虚拟调校", "group": "虚拟调校"},
    {"key": "suspension_calibration", "label": "悬架标定", "group": "虚拟调校"},
    {"key": "steering_calibration", "label": "转向标定", "group": "虚拟调校"},
    {"key": "real_vehicle_verify", "label": "实车验证", "group": "实车调校"},
    {"key": "tire_tuning_eval", "label": "轮胎调校评价", "group": "实车调校"},
    {"key": "suspension_tuning_eval", "label": "悬架调校评价", "group": "实车调校"},
    {"key": "steering_tuning_eval", "label": "转向调校评价", "group": "实车调校"},
    {"key": "kc_test", "label": "K&C测试", "group": "性能验收"},
    {"key": "ride_test", "label": "平顺性测试", "group": "性能验收"},
    {"key": "handling_test", "label": "转向操稳测试", "group": "性能验收"},
    {"key": "damper_seal_eval", "label": "减振封口件评价", "group": "性能验收"},
    {"key": "steering_limit_eval", "label": "转向极限样件验证", "group": "性能验收"},
    {"key": "mass_production_eval", "label": "量产一致性评价", "group": "性能验收"},
]

WORK_STAGE_CATEGORIES = [
    {"code": "I", "label": "Ⅰ类", "tooltip": "平台车型全新开发、设计与调校全流程"},
    {"code": "II", "label": "Ⅱ类", "tooltip": "平台基础上增加轴荷/轮距/轴距或新增供应商、配置变化"},
    {"code": "III", "label": "Ⅲ类", "tooltip": "直接借用改造型、不动底盘（轴荷变化 50kg 内）、仅确认验证"},
]

# ---------------- 项目节点（10 项） ----------------
PROJECT_NODES = [
    {"key": "styling_plan", "label": "造型及方案阶段"},
    {"key": "a_data", "label": "A版数据"},
    {"key": "b_data", "label": "B版数据"},
    {"key": "process_dev", "label": "过程开发"},
    {"key": "s0", "label": "S0试制"},
    {"key": "s1", "label": "S1试制"},
    {"key": "s2", "label": "S2试制"},
    {"key": "s3", "label": "S3试制"},
    {"key": "p1", "label": "P1"},
    {"key": "sop", "label": "SOP"},
]

# ---------------- 进程管控表（6 张子表） ----------------
PROCESS_STAGES = [
    {
        "code": "n_version",
        "label": "N版",
        "items": [
            {"key": "vd_vehicle_target", "label": "VD整车性能目标"},
            {"key": "vd_design_verification_report", "label": "VD性能设计验证报告"},
            {"key": "vd_feasibility_report", "label": "VD性能可行性分析报告"},
            {"key": "vd_system_component_target", "label": "VD系统/零部件性能目标"},
            {"key": "dvp_001", "label": "VD性能设计验证计划 DVP&R-001"},
            {"key": "qgg_self_eval", "label": "QGG自评"},
        ],
    },
    {
        "code": "ab_version",
        "label": "A/B版",
        "items": [
            {"key": "chassis_tuning_plan", "label": "底盘调校匹配计划"},
            {"key": "vd_design_verification_report", "label": "VD性能设计验证报告"},
            {"key": "vd_feasibility_report", "label": "VD性能可行性分析报告"},
            {"key": "cloud_calibration_report", "label": "云辇软件虚拟标定报告"},
            {"key": "steering_calibration_report", "label": "转向软件虚拟标定报告"},
            {"key": "first_tuning_sample_list", "label": "1st调校样件清单"},
            {"key": "dvp_002", "label": "VD性能设计验证计划 DVP&R-002"},
            {"key": "qgf_e_self_eval", "label": "QGF/E自评"},
        ],
    },
    {
        "code": "process_dev",
        "label": "过程开发",
        "items": [
            {"key": "s0_component_control_list", "label": "S0阶段零部件管控清单"},
            {"key": "tuning_vehicle_checklist", "label": "调校车状态点检表"},
            {"key": "s0_vehicle_verification_report", "label": "S0阶段VD性能实车验证报告"},
            {"key": "dvp_003", "label": "VD性能设计验证计划 DVP&R-003"},
            {"key": "qgd_self_eval_s1", "label": "QGD自评-S1准入"},
        ],
    },
    {
        "code": "s1",
        "label": "S1",
        "items": [
            {"key": "s1_component_control_list", "label": "S1阶段零部件管控清单"},
            {"key": "s1_vehicle_verification_report", "label": "S1阶段VD性能实车验证报告"},
            {"key": "tire_tuning_status_report", "label": "轮胎调校匹配状态报告"},
            {"key": "suspension_tuning_status_report", "label": "悬架调校匹配状态报告"},
            {"key": "steering_tuning_status_report", "label": "转向调校匹配状态报告"},
            {"key": "s1_design_verification_report", "label": "S1阶段设计验证报告"},
            {"key": "d_state_release_report", "label": "D状态发布报告"},
            {"key": "dvp_004", "label": "VD性能设计验证计划 DVP&R-004"},
            {"key": "qgc_self_eval_s2", "label": "QGC自评-S2准入"},
        ],
    },
    {
        "code": "s2",
        "label": "S2",
        "items": [
            {"key": "s2_component_control_list", "label": "S2阶段VD零部件管控清单"},
            {"key": "damper_seal_sample_eval_report", "label": "减振器封口样件评价报告"},
            {"key": "steering_limit_sample_eval_report", "label": "转向系统极限公差样件评价报告"},
            {"key": "dvp_005", "label": "VD性能设计验证计划 DVP&R-005"},
            {"key": "qgb_self_eval_s3", "label": "QGB自评-S3准入"},
        ],
    },
    {
        "code": "mass_production",
        "label": "量产一致性确认",
        "items": [
            {"key": "p1_component_control_list", "label": "P1阶段VD零部件管控清单"},
            {"key": "qg_p1_self_eval", "label": "QG-P1自评-小批量验证准入"},
            {"key": "mass_production_verification_report", "label": "VD性能量产一致性验证报告"},
            {"key": "vd_performance_approval_report", "label": "VD性能认可报告"},
            {"key": "qga_self_eval_sop", "label": "QGA自评-SOP准入"},
        ],
    },
]

# ---------------- 目标定义 ----------------
ENTITY_ROLES = [
    {"code": "self", "label": "本项目", "rank": 0},
    {"code": "basic", "label": "基础车", "rank": 1},
    {"code": "other_basic", "label": "其他基础车", "rank": 1.5},
    {"code": "core_competitor", "label": "核心竞品", "rank": 2},
    {"code": "market_competitor", "label": "市场竞品", "rank": 3},
    {"code": "other_competitor", "label": "其他竞品", "rank": 4},
]
ENTITY_ROLE_RANK = {r["code"]: r["rank"] for r in ENTITY_ROLES}

# 目标定义当前由前端组合展示的五个逻辑数据集（dataset 编码见 domains.py）
# 这些是业务数据域而不是页面：换组件/换布局不需要动后端与库表
TARGET_DATASETS = [
    {"code": "target.vehicle_basic", "suffix": "vehicle_basic", "title": "车辆基本信息", "kind": "vehicle_basic"},
    {"code": "target.subjective_l1", "suffix": "subjective_l1", "title": "主观一级目标定义", "kind": "subjective"},
    {"code": "target.subjective_l2", "suffix": "subjective_l2", "title": "主观二级目标定义", "kind": "subjective"},
    {"code": "target.objective_ride", "suffix": "objective_ride", "title": "平顺性客观目标定义", "kind": "objective"},
    {"code": "target.objective_handling", "suffix": "objective_handling", "title": "操稳客观目标定义", "kind": "objective"},
    {"code": "target.objective_steering", "suffix": "objective_steering", "title": "转向客观目标定义", "kind": "objective"},
]

# 目标定义附加信息（dataset_record）
TARGET_DEFINITION_DATASET = "target.definition"

# 目标形式（metricFormat）
METRIC_FORMATS = [
    {"code": "plain", "label": "数值"},
    {"code": "lte", "label": "≤ 不大于"},
    {"code": "gte", "label": "≥ 不小于"},
    {"code": "pm", "label": "± 公差"},
    {"code": "range", "label": "区间"},
    {"code": "formula_gte", "label": "公式+下限"},
]

PLANNING_CONSTANTS = {
    "brands": BRANDS,
    "project_types": PROJECT_TYPES,
    "market_positions": [{"code": k, **v} for k, v in MARKET_POSITION_META.items()],
    "improvement_directions": IMPROVEMENT_DIRECTIONS,
    "steering_types": STEERING_TYPES,
    "energy_types": ENERGY_TYPES,
    "drive_types": DRIVE_TYPES,
    "mount_layouts": MOUNT_LAYOUTS,
    "mount_types": MOUNT_TYPES,
    "rear_steering_types": REAR_STEERING_TYPES,
    "damper_types": DAMPER_TYPES,
    "spring_types": SPRING_TYPES,
    "stabilizer_types": STABILIZER_TYPES,
    "support_file_types": SUPPORT_FILE_TYPES,
    "tuning_kinds": TUNING_KINDS,
    "tuning_result_modes": TUNING_RESULT_MODES,
    "work_stages": WORK_STAGES,
    "work_stage_categories": WORK_STAGE_CATEGORIES,
    "project_nodes": PROJECT_NODES,
    "process_stages": PROCESS_STAGES,
}

# ---------------- 平台开发页面配方（视图常量，不落表） ----------------
# 页面只描述「摆哪些面板、哪些字段、能不能编辑」，数据全部落在值层通用表里。
LAYOUT_METRIC_BY_DIM = "metric_by_dim"   # 行=指标，列=维度（目标矩阵）
LAYOUT_FIELD_BY_DIM = "field_by_dim"     # 行=结构实例，列=字段×维度（系统&零部件）
LAYOUT_SOURCES = "sources"               # 车型来源面板
LAYOUT_FORM = "form"                     # 表单面板（form_value）
LAYOUT_DOCS = "docs"                     # 体系文件清单（按最新发布版本）
LAYOUT_PLACEHOLDER = "placeholder"       # 保留入口

PLATFORM_TEAM_ROLES = [
    ("platform_director", "平台总监"),
    ("platform_rd_manager", "平台研发经理"),
    ("platform_vd_supervisor", "平台VD主管"),
    ("chassis_platform_supervisor", "底盘平台主管"),
    ("chassis_platform_manager", "底盘平台经理"),
]

SIM_BASIC_GROUPS = [
    ("kc", "K&C仿真方案"),
    ("modal", "模态仿真方案"),
]
SIM_EXT_GROUPS = [
    ("spring", "弹簧"),
    ("stabilizer", "稳定杆"),
    ("tire", "轮胎"),
    ("damper", "阻尼"),
    ("handling", "操控性能仿真"),
    ("comfort", "舒适性能仿真"),
]

DOC_ITEMS = [
    ("whole_target", "整车性能目标", "platform-target"),
    ("system_component_target", "系统&零部件性能目标", "platform-system-parts"),
    ("basic_design_report", "基础性能设计验证报告", "platform-sim-basic"),
    ("ext_design_report", "拓展性能设计验证报告", "platform-sim-ext"),
    ("virtual_tuning_report", "虚拟调校报告", "platform-virtual-tuning"),
    ("feasibility_report", "可行性分析报告", None),
    ("dvp", "DVP", None),
]

PLATFORM_PAGES = [
    ("basic", "基本信息", "platform-basic"),
    ("target", "平台目标", "platform-target"),
    ("system-target", "系统&零部件性能目标", "platform-system-parts"),
    ("sim-basic", "基础性能仿真设计", "platform-sim-basic"),
    ("sim-extended", "拓展性能仿真设计", "platform-sim-ext"),
    ("virtual-tuning", "虚拟调校", "platform-virtual-tuning"),
    ("real-vehicle", "实车验证", "platform-real-vehicle"),
    ("documents", "体系文件", "platform-docs"),
]

ROLE_LABELS = {
    "self": "本平台",
    "basic": "基础车",
    "other_basic": "其他基础车",
    "core_competitor": "核心竞品",
    "market_competitor": "市场竞品",
    "other_competitor": "其他竞品",
}
