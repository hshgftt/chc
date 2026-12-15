"""种子数据：指标目录、BDS 预设、车辆库、平台结构 fixture、演示项目。

用法：
  python -m app.seed.seed           # 幂等初始化（已有数据则跳过）
  python -m app.seed.seed --reset   # 清库重建
"""
from __future__ import annotations

import sys

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import SessionLocal, engine
from ..domains import (
    DS_PLATFORM_BASIC,
    DS_PROCESS_CONTROL,
    DS_PROJECT_NODE,
    DS_SUPPORT_FILE,
    DS_TARGET_DEFINITION,
    DS_TUNING_PLAN,
    DS_VEHICLE_PARAM,
    DS_WORK_STAGE,
    OWNER_PLATFORM,
    OWNER_PROJECT,
    OWNER_SUB_PROJECT,
    OWNER_VEHICLE,
    SCOPE_PLANNING,
    SCOPE_PLATFORM_BASIC,
    SCOPE_PLATFORM_SYSTEM_TARGET,
    SCOPE_PLATFORM_TARGET,
    SCOPE_TARGET_DEFINITION,
    TARGET_DATASET_CODES,
    VEHICLE_DATASET_PREFIX,
    target_dataset,
    vehicle_dataset,
)
from ..models import (
    Base,
    BdsPreset,
    CatalogItem,
    DatasetRecord,
    MatrixCell,
    Platform,
    PlatformModule,
    PlatformStructureRow,
    Project,
    SubProject,
    TargetEntity,
    Vehicle,
)
from ..services import platform_service, version_service
from .catalog_data import build_bds_presets, build_catalog


def seed_catalog(db: Session) -> int:
    if db.scalar(
        select(CatalogItem.id)
        .where(CatalogItem.sub_project_id.is_(None), CatalogItem.platform_id.is_(None))
        .limit(1)
    ):
        return 0
    count = 0
    for sheet in build_catalog():
        for idx, m in enumerate(sheet["metrics"]):
            db.add(
                CatalogItem(
                    sub_project_id=None,
                    dataset=m["dataset"],
                    group_code=m.get("group_code"),
                    group_name=m.get("group_name"),
                    metric_key=m["metric_key"],
                    name=m["name"],
                    unit=m.get("unit"),
                    direction=m.get("direction") or "higher",
                    default_format=m.get("default_format") or "plain",
                    sort_order=idx,
                    meta=m.get("meta") or {},
                )
            )
            count += 1
    db.commit()
    return count


def seed_bds_presets(db: Session) -> int:
    if db.scalar(select(BdsPreset.id).limit(1)):
        return 0
    presets = build_bds_presets()
    for p in presets:
        db.add(
            BdsPreset(
                dataset=p["dataset"],
                score=p["score"],
                label=p["label"],
                values=p["values"],
                sort_order=p["sort_order"],
            )
        )
    db.commit()
    return len(presets)


def seed_platforms(db: Session) -> dict:
    if db.scalar(select(Platform.id).limit(1)):
        return {"platform_count": 0, "row_count": 0, "skipped": True}
    return platform_service.sync_platforms(db)


# ---------------------------------------------------------------- 车辆库
VEHICLES = [
    ("星河", "星耀S7", 2025, "长续航Pro", "VIN0001"),
    ("远航", "远航L6", 2024, "四驱旗舰", "VIN0002"),
    ("云驰", "云驰C9", 2025, "标准版", "VIN0003"),
    ("启明", "启明T5", 2024, "运动版", "VIN0004"),
    ("青岚", "青岚M3", 2023, "舒适版", "VIN0005"),
]

# 车辆库基准指标（第一台车为基准，其余车按 variant 偏移）
BASE_VEHICLE_METRICS: dict[str, dict[str, str]] = {
    "vehicle_basic": {
        "wheelbase": "2915", "track_width": "1615", "front_axle_load": "1060", "rear_axle_load": "1010",
        "total_mass": "2130", "front_axle_ratio": "51.2", "cg_height": "525", "cg_y": "4",
        "ydi": "0.91", "pdi": "0.87", "front_suspension": "单球头麦弗逊", "rear_suspension": "上单下双球头双横臂",
        "drive_type": "后驱", "energy_type": "纯电", "ev_range": "700", "accel_0_100": "6.1",
        "front_tire_supplier": "供应商T", "front_tire_spec": "245/45 R19",
        "rear_tire_supplier": "供应商T", "rear_tire_spec": "275/40 R19",
        "damper_supplier": "供应商D", "damper_type": "普通减振器",
        "steering_supplier": "供应商S", "steering_type": "DP-EPS",
        "rear_steering_supplier": "", "rear_steering_type": "无", "rear_steering_max_angle": "",
    },
    "subjective_l1": {"comfort": "7.6", "handling": "7.5", "steering": "7.4"},
    "subjective_l2": {
        "body_vertical": "7.6", "vibration_comfort": "7.5", "impact_comfort": "7.5",
        "maneuverability": "7.5", "straight_stability": "7.6", "undulation_control": "7.4",
        "accel_pitch": "7.5", "brake_pitch": "7.5", "roll_control": "7.6",
        "steering_response": "7.5", "limit_stability": "7.4", "understeer_character": "7.5",
        "steering_force": "7.4", "returnability": "7.4", "texture": "7.3", "end_protection": "7.5",
    },
    "objective_ride": {
        "impact_driver_rail_z_max_acc_30": "7.2", "impact_rear_rail_z_max_acc_30": "7.6",
        "ride_cement_driver_seat_rms_60": "0.52", "ride_cement_driver_seat_rms_100": "0.62",
        "ride_asphalt_driver_seat_rms_60": "0.39", "ride_asphalt_driver_seat_rms_100": "0.48",
    },
    "objective_handling": {
        "maneuver_turning_diameter": "11.6", "roll_gradient_0_3g": "5.5", "accel_pitch_gradient": "3.9",
        "brake_pitch_gradient": "3.3", "moose_test_speed": "75", "steering_linear_sensitivity": "(1.3,1.5)",
        "understeer_0_3g": "(1.7,2.3)", "yaw_rate_overshoot_0_3g_80": "16.0",
    },
    "objective_steering": {
        "force_avg_90deg_standstill_10": "2.4", "force_avg_180deg_10kmh_90": "2.0", "force_0_1g_40": "1.6",
        "center_torque_hysteresis_100": "0.78", "residual_angle_low_speed": "7.0", "residual_angle_high_speed": "4.2",
    },
}

# 每台车相对基准的偏移（用于制造差异）
VEHICLE_VARIANTS = [
    {"objective_handling": {"moose_test_speed": "76"}, "objective_steering": {"force_avg_90deg_standstill_10": "2.5"}},
    {"subjective_l1": {"comfort": "7.9", "handling": "7.7"}, "objective_ride": {"ride_cement_driver_seat_rms_60": "0.48"}},
    {"subjective_l1": {"comfort": "7.2", "handling": "7.1", "steering": "7.0"}, "objective_handling": {"maneuver_turning_diameter": "11.9", "moose_test_speed": "72"}},
    {"subjective_l1": {"comfort": "7.4", "handling": "7.8", "steering": "7.6"}, "objective_steering": {"force_avg_90deg_standstill_10": "2.2"}},
    {"subjective_l1": {"comfort": "7.5", "handling": "7.2", "steering": "7.1"}},
]


def seed_vehicles(db: Session) -> int:
    if db.scalar(select(Vehicle.id).limit(1)):
        return 0
    for idx, (brand, model, year, trim, vin) in enumerate(VEHICLES):
        full_name = f"{brand}-{model}-{year}-{trim}-{vin}"
        v = Vehicle(brand=brand, model=model, year=year, trim=trim, vin=vin, full_name=full_name)
        db.add(v)
        db.flush()
        values: dict[str, dict[str, str]] = {k: dict(v) for k, v in BASE_VEHICLE_METRICS.items()}
        for ds, patch in VEHICLE_VARIANTS[idx].items():
            values[ds].update(patch)
        for suffix, metric_map in values.items():
            for metric_key, raw_value in metric_map.items():
                if raw_value == "":
                    continue
                db.add(
                    MatrixCell(
                        owner_type=OWNER_VEHICLE,
                        owner_id=v.id,
                        dataset=vehicle_dataset(suffix),
                        row_key=metric_key,
                        col_key="value",
                        raw_value=raw_value,
                    )
                )
    db.commit()
    return len(VEHICLES)


# ---------------------------------------------------------------- 演示项目
def seed_demo_project(db: Session) -> int:
    if db.scalar(select(Project.id).limit(1)):
        return 0
    platform_a = db.scalar(select(Platform).where(Platform.external_id == 1))
    platform_b = db.scalar(select(Platform).where(Platform.external_id == 2))
    if platform_a is None:
        return 0

    project = Project(
        code="VP1",
        name="示例车型项目",
        brand="王朝",
        series="汉",
        is_export=False,
        sales_regions=["中国"],
        product_director="张总监",
        rd_manager="李经理",
        project_supervisor="王主管",
        performance_supervisor="赵主管",
        platform_id=platform_a.id,
        project_type="全新平台车型",
        project_type_note="",
        change_points="新增后轮转向配置，前悬架改为单球头麦弗逊",
        improvement={"has": True, "directions": ["操控性能提升", "舒适性能提升"], "other": ""},
        background="面向中大型轿车市场，兼顾操控与舒适。",
        driving_style="运动型",
        market_position="A",
    )
    db.add(project)
    db.flush()

    sp1 = SubProject(project_id=project.id, name="长续航版", platform_id=platform_a.id,
                     front_suspension="单球头麦弗逊", rear_suspension="上单下双球头双横臂", sort_order=0)
    sp2 = SubProject(project_id=project.id, name="四驱性能版", platform_id=platform_b.id,
                     front_suspension="双叉臂", rear_suspension="五连杆", sort_order=1)
    db.add_all([sp1, sp2])
    db.flush()

    # 整车参数
    vp1 = {
        "wheelbase": 2920, "track_width": 1620, "front_axle_load": 1050, "rear_axle_load": 1000,
        "design_mass": 2100, "front_axle_ratio": 51.22, "cg_height": 520, "cg_y": 5, "iyy": 3200000, "izz": 2800000,
        "ydi": 0.92, "pdi": 0.88, "steering_supplier": "供应商S", "steering_type": "DP-EPS",
        "rear_steering_supplier": "", "rear_steering_type": "无", "energy_type": "纯电",
        "drive_type": "后驱", "accel_0_100": 5.9, "ev_range": 715,
        "front_mount_layout": "三点式", "front_mount_type": "液压",
        "rear_mount_layout": "三点式", "rear_mount_type": "橡胶",
    }
    vp2 = {
        "wheelbase": 2960, "track_width": 1650, "front_axle_load": 1120, "rear_axle_load": 1030,
        "design_mass": 2210, "front_axle_ratio": 52.09, "cg_height": 530, "cg_y": 3, "iyy": 3450000, "izz": 2950000,
        "ydi": 0.95, "pdi": 0.9, "steering_supplier": "供应商S", "steering_type": "DP-EPS",
        "rear_steering_supplier": "供应商R", "rear_steering_type": "填写", "rear_steering_max_angle": 5,
        "energy_type": "混动", "drive_type": "四驱", "accel_0_100": 4.3, "ev_range": 210,
        "front_mount_layout": "四点式", "front_mount_type": "液压",
        "rear_mount_layout": "四点式", "rear_mount_type": "液压",
    }

    def _rec(owner_id, dataset, key, payload, order=0):
        db.add(DatasetRecord(owner_type=OWNER_SUB_PROJECT, owner_id=owner_id, dataset=dataset,
                             record_key=key, payload=payload, sort_order=order))

    for sp, vp in ((sp1, vp1), (sp2, vp2)):
        _rec(sp.id, DS_VEHICLE_PARAM, "main", vp)

    _rec(sp1.id, DS_TUNING_PLAN, "tp_1", {
        "kind": "damper", "damper_type": "传统阀系", "supplier": "供应商D",
        "result": {"mode": "new", "attachments": []}, "logic": "全新阀系调校",
    }, 0)
    _rec(sp1.id, DS_TUNING_PLAN, "tp_2", {
        "kind": "spring_stabilizer", "spring_type": "螺旋弹簧", "spring_supplier": "供应商P",
        "stabilizer_type": "普通稳定杆", "stabilizer_supplier": "供应商P",
        "result": {"mode": "new", "attachments": []}, "logic": "按平台方案全新开发",
    }, 1)
    _rec(sp1.id, DS_TUNING_PLAN, "tp_3", {
        "kind": "tire", "tire_front_model": "245/45 R19", "tire_front_supplier": "供应商T",
        "tire_rear_model": "275/40 R19", "tire_rear_supplier": "供应商T",
        "result": {"mode": "new", "attachments": []}, "logic": "低滚阻静音胎方案",
    }, 2)
    _rec(sp1.id, DS_TUNING_PLAN, "tp_4", {
        "kind": "steering", "steering_model": "DP-EPS", "steering_hw_supplier": "供应商S",
        "steering_sw_supplier": "供应商W", "result": {"mode": "same_as", "same_as_sub_project_id": sp2.id, "attachments": []},
        "logic": "沿用四驱性能版转向调校",
    }, 3)

    from ..constants import PROCESS_STAGES, PROJECT_NODES, WORK_STAGES

    stages = {}
    for i, st in enumerate(WORK_STAGES):
        if i < 12:
            stages[st["key"]] = {"state": "yes", "ref": None}
        elif i == 14:
            stages[st["key"]] = {"state": "same_as", "ref": sp2.id}
        else:
            stages[st["key"]] = {"state": "no", "ref": None}
    _rec(sp1.id, DS_WORK_STAGE, "main", {"category": "I", "stages": stages})
    _rec(sp2.id, DS_WORK_STAGE, "main", {"category": "II", "stages": {}})

    node_dates = {
        "styling_plan": "2026-03-31", "a_data": "2026-06-30", "b_data": "2026-09-30",
        "process_dev": "2026-12-31", "s0": "2027-02-28", "s1": "2027-05-31",
    }
    nodes = {}
    for n in PROJECT_NODES:
        key = n["key"]
        if key in node_dates:
            nodes[key] = {"state": "date", "date": node_dates[key], "ref": None}
        elif key == "s2":
            nodes[key] = {"state": "same_as", "date": None, "ref": sp2.id}
        elif key == "s3":
            nodes[key] = {"state": "na", "date": None, "ref": None}
        elif key == "p1":
            nodes[key] = {"state": "date", "date": "2027-10-31", "ref": None}
        else:
            nodes[key] = {"state": "date", "date": "2028-01-31", "ref": None}
    _rec(sp1.id, DS_PROJECT_NODE, "main", {"nodes": nodes})
    _rec(sp2.id, DS_PROJECT_NODE, "main", {"nodes": {}})

    for order, stage in enumerate(PROCESS_STAGES):
        items = {}
        for i, item in enumerate(stage["items"]):
            items[item["key"]] = {"state": "yes" if i < max(1, len(stage["items"]) - 2) else "no", "ref": None}
        _rec(sp1.id, DS_PROCESS_CONTROL, stage["code"],
             {"stage_code": stage["code"], "category": "I", "items": items}, order)

    for order, sf in enumerate([
        {"file_type": "输入文件", "file_no": "IN-001", "file_name": "平台输入文件.pdf", "attachment": None},
        {"file_type": "计算报告", "file_no": "CAL-001", "file_name": "整车性能计算报告.docx", "attachment": None},
    ]):
        db.add(DatasetRecord(owner_type=OWNER_PROJECT, owner_id=project.id, dataset=DS_SUPPORT_FILE,
                             record_key=f"sf_{order+1}", payload=sf, sort_order=order))

    db.flush()
    _seed_target_definition(db, sp1, core_vehicle_idx=0, extra_vehicle_idx=[1, 2, 3])
    _seed_target_definition(db, sp2, core_vehicle_idx=2, extra_vehicle_idx=[])
    db.commit()
    return project.id


def _seed_target_definition(db: Session, sp: SubProject, core_vehicle_idx: int, extra_vehicle_idx: list[int]) -> None:
    vehicles = list(db.scalars(select(Vehicle).order_by(Vehicle.id)))
    core_v = vehicles[core_vehicle_idx]
    other_vs = [vehicles[i] for i in extra_vehicle_idx]

    db.add(
        DatasetRecord(
            owner_type=OWNER_SUB_PROJECT, owner_id=sp.id, dataset=DS_TARGET_DEFINITION, record_key="main",
            payload={
                "market_position": "A" if sp.name == "长续航版" else "L",
                "principles": "以核心竞品为基准，操控性能达到同级领先水平；舒适性能不低于核心竞品。",
                "data_sources": {"subjective_source": "VD 主观评价数据库", "handling_source": "操稳客观测试报告", "ride_source": "平顺性客观测试报告"},
                "attachments": [], "notes": "",
            },
            sort_order=0,
        )
    )

    self_ent = TargetEntity(owner_type=OWNER_SUB_PROJECT, owner_id=sp.id, role="self", name="本项目", sort_order=0)
    db.add(self_ent)
    db.flush()
    entities: list[TargetEntity] = [self_ent]

    if other_vs:
        b = other_vs[0]
        entities.append(TargetEntity(owner_type=OWNER_SUB_PROJECT, owner_id=sp.id, role="basic", vehicle_id=b.id, name=b.full_name, sort_order=0))
    entities.append(TargetEntity(owner_type=OWNER_SUB_PROJECT, owner_id=sp.id, role="core_competitor", vehicle_id=core_v.id, name=core_v.full_name, sort_order=0))
    for idx, mv in enumerate(other_vs[1:]):
        role = "market_competitor" if idx == 0 else "other_competitor"
        entities.append(TargetEntity(owner_type=OWNER_SUB_PROJECT, owner_id=sp.id, role=role, vehicle_id=mv.id, name=mv.full_name, sort_order=idx))
    db.add_all(entities)
    db.flush()

    def _cell(dataset, row_key, col_key, raw_value, fmt=None):
        db.add(MatrixCell(owner_type=OWNER_SUB_PROJECT, owner_id=sp.id, dataset=dataset,
                          row_key=row_key, col_key=col_key, raw_value=raw_value, metric_format=fmt))

    self_key = str(self_ent.id)
    if sp.name == "长续航版":
        # 本项目主观目标
        for k, v in {"comfort": "8.1", "handling": "7.8", "steering": "7.5"}.items():
            _cell("target.subjective_l1", k, self_key, v)
        for k, v in {
            "body_vertical": "8.0", "vibration_comfort": "8.1", "impact_comfort": "7.9",
            "maneuverability": "7.9", "straight_stability": "7.8", "undulation_control": "7.7",
            "accel_pitch": "7.8", "brake_pitch": "7.8", "roll_control": "7.9",
            "steering_response": "7.8", "limit_stability": "7.6", "understeer_character": "7.8",
            "steering_force": "7.5", "returnability": "7.5", "texture": "7.4", "end_protection": "7.6",
        }.items():
            _cell("target.subjective_l2", k, self_key, v)
        # 本项目客观目标
        for k, v in {
            "maneuver_turning_diameter": "11.2", "roll_gradient_0_3g": "5.2",
            "accel_pitch_gradient": "3.6", "brake_pitch_gradient": "3.0", "moose_test_speed": "78",
            "steering_linear_sensitivity": "(1.27,1.47)",
        }.items():
            fmt = "lte" if v.replace(".", "").isdigit() and k not in ("moose_test_speed",) else None
            if k == "moose_test_speed":
                _cell("target.objective_handling", k, self_key, "≥" + v, "gte")
            elif fmt == "lte" and k in ("maneuver_turning_diameter", "roll_gradient_0_3g", "accel_pitch_gradient", "brake_pitch_gradient"):
                _cell("target.objective_handling", k, self_key, "≤" + v, "lte")
            else:
                _cell("target.objective_handling", k, self_key, v, "plain")
        for k, v in {"impact_driver_rail_z_max_acc_30": "6.5", "ride_cement_driver_seat_rms_60": "0.46"}.items():
            _cell("target.objective_ride", k, self_key, "≤" + v, "lte")
        for k, v in {"force_avg_90deg_standstill_10": "2.1", "residual_angle_high_speed": "3.5"}.items():
            _cell("target.objective_steering", k, self_key, "≤" + v, "lte")
        # 自定义目标（主观二级：操控）
        db.add(CatalogItem(sub_project_id=sp.id, dataset="target.subjective_l2", group_code="handling",
                           group_name="操控性能", metric_key="custom_demo01", name="转向中心感（自定义）",
                           unit="分", direction="higher", default_format="plain", sort_order=901, meta={}))
        db.flush()
        _cell("target.subjective_l2", "custom_demo01", self_key, "7.9")

    # 竞品/基础车列：从车辆库带入指标（与前端选车后的行为一致）
    for ent in entities:
        if ent.role == "self" or ent.vehicle_id is None:
            continue
        rows = list(db.scalars(select(MatrixCell).where(MatrixCell.owner_type == OWNER_VEHICLE, MatrixCell.owner_id == ent.vehicle_id)))
        for r in rows:
            if not r.dataset.startswith(VEHICLE_DATASET_PREFIX):
                continue
            suffix = r.dataset[len(VEHICLE_DATASET_PREFIX):]
            _cell(target_dataset(suffix), r.row_key, str(ent.id), r.raw_value)


# ---------------------------------------------------------------- 平台开发（基本信息 / 平台目标）
def seed_platform_development(db: Session) -> dict:
    """为演示平台写入基本信息与平台目标（幂等：已有则跳过）。"""
    if db.scalar(select(DatasetRecord.id).where(DatasetRecord.dataset == DS_PLATFORM_BASIC).limit(1)):
        return {"platform_basic": 0, "platform_targets": 0}
    platforms = list(db.scalars(select(Platform).order_by(Platform.external_id)))
    vehicles = list(db.scalars(select(Vehicle).order_by(Vehicle.id)))
    if not platforms or len(vehicles) < 4:
        return {"platform_basic": 0, "platform_targets": 0}
    pa = platforms[0]
    db.add(
        DatasetRecord(
            owner_type=OWNER_PLATFORM, owner_id=pa.id, dataset=DS_PLATFORM_BASIC, record_key="main",
            payload={
                "team": {
                    "platform_director": "陈总监",
                    "platform_rd_manager": "周经理",
                    "platform_vd_supervisor": "吴主管",
                    "chassis_platform_supervisor": "郑主管",
                    "chassis_platform_manager": "王经理",
                },
                "nodes": [
                    {"name": "平台立项", "plan_date": "2025-09-30", "actual_date": "2025-09-28"},
                    {"name": "平台方案冻结", "plan_date": "2026-03-31", "actual_date": "2026-03-30"},
                    {"name": "平台目标冻结", "plan_date": "2026-06-30", "actual_date": None},
                    {"name": "平台验证完成", "plan_date": "2026-12-31", "actual_date": None},
                ],
                "inputs": {
                    "input_files": [
                        {"file_no": "PF-001", "file_name": "平台开发输入文件.pdf", "attachment": None},
                    ],
                    "suspension_schemes": list(pa.suspension_schemes or []),
                    "powertrain_schemes": list(pa.powertrain_schemes or []),
                    "platform_scheme": "前单球头麦弗逊 + 后上单下双球头双横臂，后驱纯电平台，兼顾操控与舒适。",
                    "principles": {
                        "modal": "车身一阶扭转模态不低于 35Hz，悬架硬点模态避开发动机/电机激励频率。",
                        "handling": "以核心竞品为基准，操稳目标整体不弱于竞品，转向响应线性度优先。",
                        "comfort": "平顺性目标不低于核心竞品，冲击舒适性重点优化。",
                    },
                    "basic_vehicles": [vehicles[0].id],
                    "core_competitors": [vehicles[1].id],
                    "market_competitors": [vehicles[2].id],
                    "other_references": [vehicles[3].id, vehicles[4].id],
                },
            },
            sort_order=0,
        )
    )
    db.flush()
    _seed_platform_target(db, pa, vehicles)
    db.commit()
    return {"platform_basic": 1, "platform_targets": 1}


def _seed_platform_target(db: Session, platform: Platform, vehicles: list[Vehicle]) -> None:
    db.add(
        DatasetRecord(
            owner_type=OWNER_PLATFORM, owner_id=platform.id, dataset=DS_TARGET_DEFINITION, record_key="main",
            payload={
                "market_position": "A",
                "principles": "以核心竞品为基准，平台目标整体达到 A 级及以上；无竞争力指标需在晋阶前说明原因。",
                "data_sources": {
                    "subjective_source": "VD 主观评价数据库",
                    "handling_source": "平台操稳客观测试报告",
                    "ride_source": "平台平顺性客观测试报告",
                },
                "attachments": [],
                "notes": "",
            },
            sort_order=0,
        )
    )
    self_ent = TargetEntity(owner_type=OWNER_PLATFORM, owner_id=platform.id, role="self", name="本平台", sort_order=0)
    db.add(self_ent)
    db.flush()
    entities = [self_ent]
    for role, v in (
        ("basic", vehicles[0]),
        ("core_competitor", vehicles[1]),
        ("market_competitor", vehicles[2]),
        ("other_competitor", vehicles[3]),
    ):
        ent = TargetEntity(owner_type=OWNER_PLATFORM, owner_id=platform.id, role=role, vehicle_id=v.id, name=v.full_name, sort_order=0)
        db.add(ent)
        entities.append(ent)
    db.flush()

    def _cell(dataset, row_key, col_key, raw_value, fmt=None):
        db.add(MatrixCell(owner_type=OWNER_PLATFORM, owner_id=platform.id, dataset=dataset,
                          row_key=row_key, col_key=col_key, raw_value=raw_value, metric_format=fmt))

    self_key = str(self_ent.id)
    # 车辆基本信息：平台层手填的 7 项
    for k, v in {
        "front_suspension": "单球头麦弗逊", "rear_suspension": "上单下双球头双横臂",
        "front_axle_load": "1080", "rear_axle_load": "1020", "total_mass": "2150",
        "front_axle_ratio": "51.43", "cg_height": "528",
    }.items():
        _cell("target.vehicle_basic", k, self_key, v)
    # 主观一级目标
    for k, v in {"comfort": "7.9", "handling": "7.8", "steering": "7.5"}.items():
        _cell("target.subjective_l1", k, self_key, v)
    # 客观目标（带 ≤ / ≥ 前缀体现方向）
    for k, v in {
        "maneuver_turning_diameter": "≤11.4", "roll_gradient_0_3g": "≤5.3",
        "accel_pitch_gradient": "≤3.7", "brake_pitch_gradient": "≤3.1",
    }.items():
        _cell("target.objective_handling", k, self_key, v, "lte")
    _cell("target.objective_handling", "moose_test_speed", self_key, "≥77", "gte")
    _cell("target.objective_handling", "steering_linear_sensitivity", self_key, "(1.28,1.48)", "plain")
    _cell("target.objective_ride", "impact_driver_rail_z_max_acc_30", self_key, "≤6.6", "lte")
    _cell("target.objective_ride", "ride_cement_driver_seat_rms_60", self_key, "≤0.47", "lte")
    _cell("target.objective_steering", "force_avg_90deg_standstill_10", self_key, "≤2.2", "lte")
    _cell("target.objective_steering", "residual_angle_high_speed", self_key, "≤3.6", "lte")
    # 平台自定义目标（主观二级）
    db.add(CatalogItem(platform_id=platform.id, dataset="target.subjective_l2", group_code="handling",
                       group_name="操控性能", metric_key="custom_platform01", name="悬架目标示例",
                       unit="分", direction="higher", default_format="plain", sort_order=950, meta={}))
    db.flush()
    _cell("target.subjective_l2", "custom_platform01", self_key, "7.8")

    # 竞品 / 基础车列：从车辆库带入
    for ent in entities:
        if ent.role == "self" or ent.vehicle_id is None:
            continue
        rows = list(db.scalars(select(MatrixCell).where(MatrixCell.owner_type == OWNER_VEHICLE, MatrixCell.owner_id == ent.vehicle_id)))
        for r in rows:
            if not r.dataset.startswith(VEHICLE_DATASET_PREFIX):
                continue
            suffix = r.dataset[len(VEHICLE_DATASET_PREFIX):]
            _cell(target_dataset(suffix), r.row_key, str(ent.id), r.raw_value)


# ---------------------------------------------------------------- 系统&零部件性能目标（KC / 衬套）
def seed_platform_system_targets(db: Session) -> int:
    """为演示平台写入 KC 与衬套目标值（结构行来自 fixture，行键与接口服务一致）。"""
    if db.scalar(select(MatrixCell.id).where(MatrixCell.dataset.like("system.%")).limit(1)):
        return 0
    pa = db.scalar(select(Platform).where(Platform.external_id == 1))
    if pa is None:
        return 0
    from ..services.system_target_service import SYSTEM_MODULES, _parse_columns

    count = 0

    def add(dataset: str, row_key: str, col_key: str, value) -> None:
        nonlocal count
        if value is None or str(value).strip() == "":
            return
        db.add(
            MatrixCell(
                owner_type=OWNER_PLATFORM, owner_id=pa.id, dataset=dataset,
                row_key=row_key, col_key=col_key, raw_value=str(value),
            )
        )
        count += 1

    rows_by_mod: dict[str, list[tuple[str, dict]]] = {}
    cols_by_mod: dict[str, list[dict]] = {}
    for spec in SYSTEM_MODULES:
        srows = list(
            db.scalars(
                select(PlatformStructureRow)
                .where(PlatformStructureRow.platform_id == pa.id, PlatformStructureRow.module_key == spec["module_key"])
                .order_by(PlatformStructureRow.row_index)
            )
        )
        rows_by_mod[spec["module_key"]] = [(spec["row_key"](sr.row_data or {}), sr.row_data or {}) for sr in srows]
        mod = db.scalar(
            select(PlatformModule).where(
                PlatformModule.platform_id == pa.id, PlatformModule.module_key == spec["module_key"]
            )
        )
        cols_by_mod[spec["module_key"]] = _parse_columns(mod.columns if mod else None)

    # KC：前/后悬架方案列的目标值
    kc_vals = {
        "TOE": ("0.12", "0.15"), "CAM": ("-0.50", "-1.20"), "WCR": ("28.5", "32.0"),
        "RST": ("0.05", "0.08"), "RCH": ("95", "118"), "SR": ("15.2", None),
        "LFS": ("0.10", "0.12"), "LC": ("0.35", "0.42"), "LGFS": ("0.06", "0.07"), "ATS": ("0.03", "0.04"),
    }
    kc_cols = cols_by_mod["kc"]
    front_cols = [c["key"] for c in kc_cols if c["key"].startswith("front::")]
    rear_cols = [c["key"] for c in kc_cols if c["key"].startswith("rear::")]
    for rk, data in rows_by_mod["kc"]:
        vals = kc_vals.get(str(data.get("englishAbbr") or ""))
        if not vals:
            continue
        if front_cols:
            add("system.kc", rk, front_cols[0], vals[0])
        if rear_cols:
            add("system.kc", rk, rear_cols[0], vals[1])

    # 衬套目标（状态说明）
    for rk, data in rows_by_mod["bushing"]:
        comfort = str(data.get("comfort") or "")
        add("system.bushing", rk, "target_status", "舒适型衬套" if comfort == "舒适" else "操控型衬套")
        add("system.bushing", rk, "note", f"供应商 {data.get('supplier') or '—'}，线性段 {data.get('linearLength') or '—'} mm")
        add("system.bushing", rk, "confirm", "达成" if rk in ("BU_F_01", "BU_F_03", "BU_R_01") else "未确认")

    # 衬套刚度（静/动刚度六向）
    for idx, (rk, data) in enumerate(rows_by_mod["bushingStiffness"]):
        label = str(data.get("label") or "")
        base = 1100 + (idx // 2) * 70
        factor = 1.0 if label == "静刚度" else 1.25
        vals = {
            "X": int(base * factor), "Y": int(base * factor), "Z": int(base * 0.8 * factor),
            "TX": 45, "TY": 45, "TZ": 30,
        }
        for k, v in vals.items():
            add("system.bushingStiffness", rk, k, v)
        add("system.bushingStiffness", rk, "confirm", "达成" if label == "静刚度" else "未确认")

    # 衬套参数（限位/预载/线性段）
    param_vals = {"BST": "±35", "PLF": "450", "LRS": "±3", "LRE": "±12"}
    for rk, data in rows_by_mod["bushingParam"]:
        ab = str(data.get("englishAbbr") or "")
        add("system.bushingParam", rk, "target", param_vals.get(ab, ""))
        add("system.bushingParam", rk, "confirm", "达成" if ab in ("BST", "PLF") else "未确认")

    # 液压衬套（动刚度 / 阻尼角）
    hyd_vals = {"0.1": ("850", "8"), "0.5": ("920", "11"), "1.0": ("1100", "15")}
    for rk, data in rows_by_mod["bushingHydraulic"]:
        amp = str(data.get("amplitude") or "")
        ds, da = hyd_vals.get(amp, ("", ""))
        add("system.bushingHydraulic", rk, "dynamic_stiffness", ds)
        add("system.bushingHydraulic", rk, "damping_angle", da)
        add("system.bushingHydraulic", rk, "confirm", "达成" if amp == "0.1" else "未确认")

    db.commit()
    return count


def seed_platform_versions(db: Session) -> int:
    """为演示平台写入初始历史版（归档 V1）：
    - 平台基本信息（平台输入与晋阶节点）：强制归档 V1（只能在升版时修改）；
    - 平台目标 / 系统&零部件目标：归档 V1 后活跃版继承同一份内容（复制式），页面直接可看可改；
    - 开发策划 / 目标定义：同样归档 V1 并复制内容（演示库直接带一份历史版可对比）。
    幂等：该 scope 已有历史版则跳过。
    """
    pa = db.scalar(select(Platform).order_by(Platform.external_id).limit(1))
    if pa is None:
        return 0
    count = 0
    if version_service.latest_version(db, OWNER_PLATFORM, pa.id, SCOPE_PLATFORM_BASIC) == 0:
        version_service.archive_active(
            db, OWNER_PLATFORM, pa.id, SCOPE_PLATFORM_BASIC, reason=None, inherit_prev=True, created_by="seed"
        )
        count += 1
    for scope in (SCOPE_PLATFORM_TARGET, SCOPE_PLATFORM_SYSTEM_TARGET):
        if version_service.latest_version(db, OWNER_PLATFORM, pa.id, scope) == 0:
            version_service.archive_active(
                db, OWNER_PLATFORM, pa.id, scope, reason=None, inherit_prev=True, created_by="seed"
            )
            count += 1
    # 演示项目：开发策划 + 子项目目标定义
    project = db.get(Project, 1)
    if project is not None:
        if version_service.latest_version(db, OWNER_PROJECT, project.id, SCOPE_PLANNING) == 0:
            version_service.archive_active(
                db, OWNER_PROJECT, project.id, SCOPE_PLANNING, reason=None, inherit_prev=True, created_by="seed"
            )
            count += 1
        for sp in project.sub_projects:
            if version_service.latest_version(db, OWNER_SUB_PROJECT, sp.id, SCOPE_TARGET_DEFINITION) == 0:
                version_service.archive_active(
                    db, OWNER_SUB_PROJECT, sp.id, SCOPE_TARGET_DEFINITION,
                    reason=None, inherit_prev=True, created_by="seed",
                )
                count += 1
    return count


def seed_all(db: Session) -> dict:
    return {
        "catalog_items": seed_catalog(db),
        "bds_presets": seed_bds_presets(db),
        "platforms": seed_platforms(db),
        "vehicles": seed_vehicles(db),
        "demo_project_id": seed_demo_project(db),
        "platform_development": seed_platform_development(db),
        "system_targets": seed_platform_system_targets(db),
        "platform_versions": seed_platform_versions(db),
    }


def reset_and_seed() -> dict:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        return seed_all(db)


def ensure_seed() -> dict:
    """建表并在空库时灌入种子数据。"""
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        return seed_all(db)


if __name__ == "__main__":
    if "--reset" in sys.argv:
        result = reset_and_seed()
    else:
        result = ensure_seed()
    print("seed done:", result)
