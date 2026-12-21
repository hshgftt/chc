"""种子数据（v2）：用户账号、结构层、车辆库、演示项目与平台开发数据（走审批流生成已发布版 + 草稿克隆）。

用法：
  python -m app.seed.seed           # 幂等初始化（已有数据则跳过）
  python -m app.seed.seed --reset   # 删表重建并灌入
"""
from __future__ import annotations

import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionLocal, engine
from ..domains import SCOPE_PLATFORM, SCOPE_PROJECT, SCOPE_SUB_PROJECT, target_dataset
from ..models import (
    Base,
    Platform,
    Project,
    ReminderRule,
    Revision,
    SubProject,
    UserAccount,
    VehicleRef,
    new_id,
    utcnow,
)
from ..schemas.platform import SystemTargetSaveIn
from ..schemas.planning import PlanningSaveIn
from ..schemas.target import TargetSaveIn
from ..services import (
    member_service,
    planning_service,
    platform_service,
    revision_service,
    structure_service,
    system_target_service,
    target_service,
)

USERS = [
    ("admin", "管理员", "admin@vd.local", True),
    ("editor", "李编辑", "editor@vd.local", False),
    ("approver", "王审批", "approver@vd.local", False),
    ("viewer", "赵只读", "viewer@vd.local", False),
]


def seed_users(db: Session) -> dict[str, UserAccount]:
    out: dict[str, UserAccount] = {}
    for emp_no, name, email, is_admin in USERS:
        u = db.scalar(select(UserAccount).where(UserAccount.employee_no == emp_no))
        if u is None:
            u = UserAccount(
                id=new_id(),
                employee_no=emp_no,
                name=name,
                email=email,
                is_admin=is_admin,
                status="active",
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            db.add(u)
            db.flush()
        out[emp_no] = u
    db.commit()
    return out


# ---------------------------------------------------------------- 车辆库
VEHICLES = [
    ("星河", "星耀S7", 2025, "长续航Pro", "VIN0001"),
    ("远航", "远航L6", 2024, "四驱旗舰", "VIN0002"),
    ("云驰", "云驰C9", 2025, "标准版", "VIN0003"),
    ("启明", "启明T5", 2024, "运动版", "VIN0004"),
    ("青岚", "青岚M3", 2023, "舒适版", "VIN0005"),
]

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

VEHICLE_VARIANTS = [
    {"objective_handling": {"moose_test_speed": "76"}, "objective_steering": {"force_avg_90deg_standstill_10": "2.5"}},
    {"subjective_l1": {"comfort": "7.9", "handling": "7.7"}, "objective_ride": {"ride_cement_driver_seat_rms_60": "0.48"}},
    {"subjective_l1": {"comfort": "7.2", "handling": "7.1", "steering": "7.0"}, "objective_handling": {"maneuver_turning_diameter": "11.9", "moose_test_speed": "72"}},
    {"subjective_l1": {"comfort": "7.4", "handling": "7.8", "steering": "7.6"}, "objective_steering": {"force_avg_90deg_standstill_10": "2.2"}},
    {"subjective_l1": {"comfort": "7.5", "handling": "7.2", "steering": "7.1"}},
]


def seed_vehicles(db: Session) -> int:
    if db.scalar(select(VehicleRef.id).limit(1)):
        return 0
    for idx, (brand, model, year, trim, vin) in enumerate(VEHICLES):
        full_name = f"{brand}-{model}-{year}-{trim}-{vin}"
        values: dict[str, dict[str, str]] = {k: dict(v) for k, v in BASE_VEHICLE_METRICS.items()}
        for ds, patch in VEHICLE_VARIANTS[idx].items():
            values[ds].update(patch)
        datasets: dict[str, dict[str, str]] = {}
        for suffix, metric_map in values.items():
            datasets[target_dataset(suffix)] = {k: v for k, v in metric_map.items() if v != ""}
        db.add(
            VehicleRef(
                id=new_id(),
                full_name=full_name,
                brand=brand,
                model=model,
                model_year=year,
                config=trim,
                vin=vin,
                source="seed",
                raw={"datasets": datasets},
            )
        )
    db.commit()
    return len(VEHICLES)


def _assign(db: Session, admin: UserAccount, scope_type: str, scope_id: str, user: UserAccount, role: str, domain_key: str = "") -> None:
    member_service.assign(db, admin, scope_type, scope_id, user.id, role, domain_key)


def _approve_flow(db: Session, rev_id: str, editor: UserAccount, approver: UserAccount, comment: str = "初始化演示数据") -> Revision:
    sub = revision_service.submit_for_approval(db, rev_id, editor, reason=None, submit_comment=comment, commit=True)
    res = revision_service.approve(db, sub["approval"].id, approver, "同意", commit=True)
    return res["revision"]


# ---------------------------------------------------------------- 演示项目（开发策划 + 目标定义）
def _planning_payload(pa: Platform, pb: Platform, sp1: SubProject, sp2: SubProject) -> dict:
    from ..constants import PROCESS_STAGES, PROJECT_NODES, WORK_STAGES

    vp1 = {
        "wheelbase": 2920, "track_width": 1620, "front_axle_load": 1050, "rear_axle_load": 1000,
        "design_mass": 2100, "front_axle_ratio": 51.22, "cg_height": 520, "cg_y": 5, "iyy": 3200000, "izz": 2800000,
        "ydi": 0.92, "pdi": 0.88, "steering_supplier": "供应商S", "steering_type": "DP-EPS",
        "rear_steering_supplier": None, "rear_steering_type": "无", "energy_type": "纯电",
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

    tp1 = [
        {
            "kind": "damper", "damper_type": "传统阀系", "supplier": "供应商D",
            "result": {"mode": "new", "attachments": []}, "logic": "全新阀系调校",
        },
        {
            "kind": "spring_stabilizer", "spring_type": "螺旋弹簧", "spring_supplier": "供应商P",
            "stabilizer_type": "普通稳定杆", "stabilizer_supplier": "供应商P",
            "result": {"mode": "new", "attachments": []}, "logic": "按平台方案全新开发",
        },
        {
            "kind": "tire", "tire_front_model": "245/45 R19", "tire_front_supplier": "供应商T",
            "tire_rear_model": "275/40 R19", "tire_rear_supplier": "供应商T",
            "result": {"mode": "new", "attachments": []}, "logic": "低滚阻静音胎方案",
        },
        {
            "kind": "steering", "steering_model": "DP-EPS", "steering_hw_supplier": "供应商S",
            "steering_sw_supplier": "供应商W",
            "result": {"mode": "same_as", "same_as_sub_project_id": sp2.id, "attachments": []},
            "logic": "沿用四驱性能版转向调校",
        },
    ]

    stages: dict = {}
    for i, st in enumerate(WORK_STAGES):
        if i < 12:
            stages[st["key"]] = {"state": "yes", "ref": None}
        elif i == 14:
            stages[st["key"]] = {"state": "same_as", "ref": sp2.id}
        else:
            stages[st["key"]] = {"state": "no", "ref": None}

    node_dates = {
        "styling_plan": "2026-03-31", "a_data": "2026-06-30", "b_data": "2026-09-30",
        "process_dev": "2026-12-31", "s0": "2027-02-28", "s1": "2027-05-31",
    }
    nodes: dict = {}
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

    pcs = []
    for stage in PROCESS_STAGES:
        items = {}
        for i, item in enumerate(stage["items"]):
            items[item["key"]] = {"state": "yes" if i < max(1, len(stage["items"]) - 2) else "no", "ref": None}
        pcs.append({"stage_code": stage["code"], "category": "I", "items": items})

    return {
        "project": {
            "code": "VP1",
            "name": "示例车型项目",
            "brand": "王朝",
            "series": "汉",
            "is_export": False,
            "sales_regions": ["中国"],
            "product_director": "张总监",
            "rd_manager": "李经理",
            "project_supervisor": "王主管",
            "performance_supervisor": "赵主管",
            "platform_id": pa.id,
            "project_type": "全新平台车型",
            "project_type_note": "",
            "change_points": "新增后轮转向配置，前悬架改为单球头麦弗逊",
            "improvement": {"has": True, "directions": ["操控性能提升", "舒适性能提升"], "other": ""},
            "background": "面向中大型轿车市场，兼顾操控与舒适。",
            "driving_style": "运动型",
            "market_position": "A",
        },
        "sub_projects": [
            {
                "id": sp1.id,
                "name": sp1.name,
                "platform_id": pa.id,
                "front_suspension": "单球头麦弗逊",
                "rear_suspension": "上单下双球头双横臂",
                "vehicle_param": vp1,
                "tuning_plans": tp1,
                "work_stage": {"category": "I", "stages": stages},
                "project_node": {"nodes": nodes},
                "process_controls": pcs,
            },
            {
                "id": sp2.id,
                "name": sp2.name,
                "platform_id": pb.id,
                "front_suspension": "双叉臂",
                "rear_suspension": "五连杆",
                "vehicle_param": vp2,
                "tuning_plans": [],
                "work_stage": {"category": "II", "stages": {}},
                "project_node": {"nodes": {}},
                "process_controls": [],
            },
        ],
        "support_files": [
            {"file_type": "输入文件", "file_no": "IN-001", "file_name": "平台输入文件.pdf", "attachment": None},
            {"file_type": "计算报告", "file_no": "CAL-001", "file_name": "整车性能计算报告.docx", "attachment": None},
        ],
    }


def _target_definition_payload(vehicles: list[VehicleRef], sp_name: str, core_idx: int, extra_idxs: list[int]) -> dict:
    core_v = vehicles[core_idx]
    other_vs = [vehicles[i] for i in extra_idxs]
    entities = [{"key": "self", "role": "self", "vehicle_id": None, "name": "本项目", "sort_order": 0}]
    if other_vs:
        b = other_vs[0]
        entities.append({"key": "basic", "role": "basic", "vehicle_id": b.id, "name": b.full_name, "sort_order": 0})
    entities.append({"key": "core", "role": "core_competitor", "vehicle_id": core_v.id, "name": core_v.full_name, "sort_order": 0})
    for idx, mv in enumerate(other_vs[1:]):
        role = "market_competitor" if idx == 0 else "other_competitor"
        entities.append({"key": role, "role": role, "vehicle_id": mv.id, "name": mv.full_name, "sort_order": idx})

    cells: dict[str, dict[str, dict[str, dict]]] = {}
    custom_metrics: list[dict] = []

    def _self(dataset: str, values: dict[str, str], fmt: str | None = None) -> None:
        for k, v in values.items():
            cells.setdefault(dataset, {}).setdefault(k, {})["self"] = {"raw_value": v, "format": fmt}

    if sp_name == "长续航版":
        _self("target.subjective_l1", {"comfort": "8.1", "handling": "7.8", "steering": "7.5"})
        _self(
            "target.subjective_l2",
            {
                "body_vertical": "8.0", "vibration_comfort": "8.1", "impact_comfort": "7.9",
                "maneuverability": "7.9", "straight_stability": "7.8", "undulation_control": "7.7",
                "accel_pitch": "7.8", "brake_pitch": "7.8", "roll_control": "7.9",
                "steering_response": "7.8", "limit_stability": "7.6", "understeer_character": "7.8",
                "steering_force": "7.5", "returnability": "7.5", "texture": "7.4", "end_protection": "7.6",
            },
        )
        for k, v in {
            "maneuver_turning_diameter": ("≤11.2", "lte"),
            "roll_gradient_0_3g": ("≤5.2", "lte"),
            "accel_pitch_gradient": ("≤3.6", "lte"),
            "brake_pitch_gradient": ("≤3.0", "lte"),
            "moose_test_speed": ("≥78", "gte"),
            "steering_linear_sensitivity": ("(1.27,1.47)", "plain"),
        }.items():
            cells.setdefault("target.objective_handling", {}).setdefault(k, {})["self"] = {
                "raw_value": v[0], "format": v[1],
            }
        for k, v in {"impact_driver_rail_z_max_acc_30": "≤6.5", "ride_cement_driver_seat_rms_60": "≤0.46"}.items():
            cells.setdefault("target.objective_ride", {}).setdefault(k, {})["self"] = {"raw_value": v, "format": "lte"}
        for k, v in {"force_avg_90deg_standstill_10": "≤2.1", "residual_angle_high_speed": "≤3.5"}.items():
            cells.setdefault("target.objective_steering", {}).setdefault(k, {})["self"] = {"raw_value": v, "format": "lte"}
        custom_metrics.append(
            {
                "metric_key": "custom_demo01",
                "dataset": "target.subjective_l2",
                "group_code": "handling",
                "name": "转向中心感（自定义）",
                "sort_order": 901,
            }
        )
        cells.setdefault("target.subjective_l2", {}).setdefault("custom_demo01", {})["self"] = {
            "raw_value": "7.9", "format": None,
        }

    # 竞品 / 基础车列：从车辆库带入
    v_by_key = {v.id: v for v in vehicles}
    for ent in entities:
        if ent["role"] == "self" or not ent.get("vehicle_id"):
            continue
        vehicle = v_by_key.get(ent["vehicle_id"])
        if vehicle is None:
            continue
        for ds_code, metric_map in ((vehicle.raw or {}).get("datasets") or {}).items():
            for metric_key, raw_value in metric_map.items():
                cells.setdefault(ds_code, {}).setdefault(metric_key, {})[ent["key"]] = {
                    "raw_value": raw_value, "format": None,
                }

    return {
        "definition": {
            "market_position": "A" if sp_name == "长续航版" else "L",
            "principles": "以核心竞品为基准，操控性能达到同级领先水平；舒适性能不低于核心竞品。",
            "data_sources": {
                "subjective_source": "VD 主观评价数据库",
                "handling_source": "操稳客观测试报告",
                "ride_source": "平顺性客观测试报告",
            },
            "attachments": [],
            "notes": "",
        },
        "entities": entities,
        "cells": cells,
        "custom_metrics": custom_metrics,
    }


def seed_demo_project(db: Session, users: dict[str, UserAccount]) -> str | None:
    if db.scalar(select(Project.id).limit(1)):
        return None
    pa = db.scalar(select(Platform).where(Platform.external_platform_id == 1))
    pb = db.scalar(select(Platform).where(Platform.external_platform_id == 2))
    if pa is None or pb is None:
        return None
    vehicles = list(db.scalars(select(VehicleRef).order_by(VehicleRef.vin, VehicleRef.id)))
    if len(vehicles) < 5:
        return None
    admin, editor, approver = users["admin"], users["editor"], users["approver"]
    now = utcnow()
    project = Project(
        id=new_id(), code="VP1", name="示例车型项目", platform_id=pa.id, owner_id=admin.id,
        created_at=now, updated_at=now,
    )
    db.add(project)
    db.flush()
    sp1 = SubProject(id=new_id(), project_id=project.id, name="长续航版", platform_id=pa.id, seq=0)
    sp2 = SubProject(id=new_id(), project_id=project.id, name="四驱性能版", platform_id=pb.id, seq=1)
    db.add_all([sp1, sp2])
    db.commit()

    _assign(db, admin, SCOPE_PROJECT, project.id, admin, "owner")
    _assign(db, admin, SCOPE_PROJECT, project.id, editor, "editor")
    _assign(db, admin, SCOPE_PROJECT, project.id, approver, "approver")
    for sp in (sp1, sp2):
        _assign(db, admin, SCOPE_SUB_PROJECT, sp.id, admin, "owner")
        _assign(db, admin, SCOPE_SUB_PROJECT, sp.id, editor, "editor")
        _assign(db, admin, SCOPE_SUB_PROJECT, sp.id, approver, "approver")

    payload = PlanningSaveIn.model_validate(_planning_payload(pa, pb, sp1, sp2))
    planning_service.save_planning(db, project.id, payload, actor=editor)
    rev = revision_service.current_revision(db, SCOPE_PROJECT, project.id, editor.id)
    _approve_flow(db, rev.id, editor, approver)

    # 子项目目标定义：引用已发布的开发策划 V1；提交时冻结引用，通过后自动开新草稿（follow_latest）
    for sp, core_idx, extra in ((sp1, 0, [1, 2, 3]), (sp2, 2, [])):
        rev = revision_service.current_revision(db, SCOPE_SUB_PROJECT, sp.id, editor.id)
        tpayload = TargetSaveIn.model_validate(_target_definition_payload(vehicles, sp.name, core_idx, extra))
        target_service.write_target_definition(db, rev, sp, tpayload, editor.id)
        db.commit()
        _approve_flow(db, rev.id, editor, approver)
    return project.id


# ---------------------------------------------------------------- 平台开发（基本信息 / 平台目标 / 系统目标）
def _platform_basic_payload(vehicles: list[VehicleRef]) -> dict:
    return {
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
            "suspension_schemes": [],
            "powertrain_schemes": [],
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
    }


def _platform_target_payload(vehicles: list[VehicleRef]) -> dict:
    entities = [
        {"key": "self", "role": "self", "vehicle_id": None, "name": "本平台", "sort_order": 0},
        {"key": "basic", "role": "basic", "vehicle_id": vehicles[0].id, "name": vehicles[0].full_name, "sort_order": 0},
        {"key": "core", "role": "core_competitor", "vehicle_id": vehicles[1].id, "name": vehicles[1].full_name, "sort_order": 0},
        {"key": "market", "role": "market_competitor", "vehicle_id": vehicles[2].id, "name": vehicles[2].full_name, "sort_order": 0},
        {"key": "other", "role": "other_competitor", "vehicle_id": vehicles[3].id, "name": vehicles[3].full_name, "sort_order": 0},
    ]
    cells: dict[str, dict[str, dict[str, dict]]] = {}

    def _self(dataset: str, values: dict[str, str], fmt: str | None = None) -> None:
        for k, v in values.items():
            cells.setdefault(dataset, {}).setdefault(k, {})["self"] = {"raw_value": v, "format": fmt}

    _self(
        "target.vehicle_basic",
        {
            "front_suspension": "单球头麦弗逊", "rear_suspension": "上单下双球头双横臂",
            "front_axle_load": "1080", "rear_axle_load": "1020", "total_mass": "2150",
            "front_axle_ratio": "51.43", "cg_height": "528",
        },
    )
    _self("target.subjective_l1", {"comfort": "7.9", "handling": "7.8", "steering": "7.5"})
    _self(
        "target.objective_handling",
        {
            "maneuver_turning_diameter": "≤11.4",
            "roll_gradient_0_3g": "≤5.3",
            "accel_pitch_gradient": "≤3.7",
            "brake_pitch_gradient": "≤3.1",
        },
        "lte",
    )
    _self("target.objective_handling", {"moose_test_speed": "≥77"}, "gte")
    _self("target.objective_handling", {"steering_linear_sensitivity": "(1.28,1.48)"}, "plain")
    _self("target.objective_ride", {"impact_driver_rail_z_max_acc_30": "≤6.6", "ride_cement_driver_seat_rms_60": "≤0.47"}, "lte")
    _self("target.objective_steering", {"force_avg_90deg_standstill_10": "≤2.2", "residual_angle_high_speed": "≤3.6"}, "lte")
    custom_metrics = [
        {
            "metric_key": "custom_platform01",
            "dataset": "target.subjective_l2",
            "group_code": "handling",
            "name": "悬架目标示例",
            "sort_order": 950,
        }
    ]
    cells.setdefault("target.subjective_l2", {}).setdefault("custom_platform01", {})["self"] = {
        "raw_value": "7.8", "format": None,
    }

    v_by_id = {v.id: v for v in vehicles}
    for ent in entities:
        if ent["role"] == "self" or not ent.get("vehicle_id"):
            continue
        vehicle = v_by_id.get(ent["vehicle_id"])
        if vehicle is None:
            continue
        for ds_code, metric_map in ((vehicle.raw or {}).get("datasets") or {}).items():
            for metric_key, raw_value in metric_map.items():
                cells.setdefault(ds_code, {}).setdefault(metric_key, {})[ent["key"]] = {
                    "raw_value": raw_value, "format": None,
                }
    return {
        "definition": {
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
        "entities": entities,
        "cells": cells,
        "custom_metrics": custom_metrics,
    }


def _system_target_cells(db: Session, pa: Platform) -> dict[str, dict[str, dict[str, str]]]:
    rows_by_mod: dict[str, list] = {}
    cols_by_mod: dict[str, list[dict]] = {}
    for spec in system_target_service.SYSTEM_MODULES:
        srows, mod = system_target_service._module_rows(db, pa.id, spec["module_key"])
        rows_by_mod[spec["module_key"]] = srows
        cols_by_mod[spec["module_key"]] = system_target_service._parse_columns(mod.columns if mod else None)

    cells: dict[str, dict[str, dict[str, str]]] = {}

    def add(module_key: str, row_key: str, col_key: str, value) -> None:
        if value is None or str(value).strip() == "":
            return
        cells.setdefault(f"system.{module_key}", {}).setdefault(row_key, {})[col_key] = str(value)

    kc_vals = {
        "TOE": ("0.12", "0.15"), "CAM": ("-0.50", "-1.20"), "WCR": ("28.5", "32.0"),
        "RST": ("0.05", "0.08"), "RCH": ("95", "118"), "SR": ("15.2", None),
        "LFS": ("0.10", "0.12"), "LC": ("0.35", "0.42"), "LGFS": ("0.06", "0.07"), "ATS": ("0.03", "0.04"),
    }
    kc_cols = cols_by_mod["kc"]
    front_cols = [c["key"] for c in kc_cols if c["key"].startswith("front::")]
    rear_cols = [c["key"] for c in kc_cols if c["key"].startswith("rear::")]
    for sr in rows_by_mod["kc"]:
        vals = kc_vals.get(str((sr.attrs or {}).get("englishAbbr") or ""))
        if not vals:
            continue
        if front_cols:
            add("kc", sr.row_key, front_cols[0], vals[0])
        if rear_cols:
            add("kc", sr.row_key, rear_cols[0], vals[1])

    for sr in rows_by_mod["bushing"]:
        data = sr.attrs or {}
        comfort = str(data.get("comfort") or "")
        add("bushing", sr.row_key, "target_status", "舒适型衬套" if comfort == "舒适" else "操控型衬套")
        add("bushing", sr.row_key, "note", f"供应商 {data.get('supplier') or '—'}，线性段 {data.get('linearLength') or '—'} mm")
        add("bushing", sr.row_key, "confirm", "达成" if sr.row_key in ("BU_F_01", "BU_F_03", "BU_R_01") else "未确认")

    for idx, sr in enumerate(rows_by_mod["bushingStiffness"]):
        data = sr.attrs or {}
        label = str(data.get("label") or "")
        base = 1100 + (idx // 2) * 70
        factor = 1.0 if label == "静刚度" else 1.25
        vals = {
            "X": int(base * factor), "Y": int(base * factor), "Z": int(base * 0.8 * factor),
            "TX": 45, "TY": 45, "TZ": 30,
        }
        for k, v in vals.items():
            add("bushingStiffness", sr.row_key, k, v)
        add("bushingStiffness", sr.row_key, "confirm", "达成" if label == "静刚度" else "未确认")

    param_vals = {"BST": "±35", "PLF": "450", "LRS": "±3", "LRE": "±12"}
    for sr in rows_by_mod["bushingParam"]:
        ab = str((sr.attrs or {}).get("englishAbbr") or "")
        add("bushingParam", sr.row_key, "target", param_vals.get(ab, ""))
        add("bushingParam", sr.row_key, "confirm", "达成" if ab in ("BST", "PLF") else "未确认")

    hyd_vals = {"0.1": ("850", "8"), "0.5": ("920", "11"), "1.0": ("1100", "15")}
    for sr in rows_by_mod["bushingHydraulic"]:
        amp = str((sr.attrs or {}).get("amplitude") or "")
        ds, da = hyd_vals.get(amp, ("", ""))
        add("bushingHydraulic", sr.row_key, "dynamic_stiffness", ds)
        add("bushingHydraulic", sr.row_key, "damping_angle", da)
        add("bushingHydraulic", sr.row_key, "confirm", "达成" if amp == "0.1" else "未确认")
    return cells


def seed_platform_development(db: Session, users: dict[str, UserAccount]) -> dict:
    platforms = list(db.scalars(select(Platform).order_by(Platform.sort_no, Platform.external_platform_id)))
    vehicles = list(db.scalars(select(VehicleRef).order_by(VehicleRef.vin, VehicleRef.id)))
    if not platforms or len(vehicles) < 5:
        return {"platform_basic": 0, "platform_targets": 0}
    admin, editor, approver = users["admin"], users["editor"], users["approver"]
    result = {"platform_basic": 0, "platform_targets": 0}

    pa = platforms[0]
    pb = platforms[1] if len(platforms) > 1 else None
    if db.scalar(select(Revision.id).where(Revision.scope_type == SCOPE_PLATFORM, Revision.scope_id == pa.id).limit(1)) is None:
        _assign(db, admin, SCOPE_PLATFORM, pa.id, admin, "owner")
        _assign(db, admin, SCOPE_PLATFORM, pa.id, editor, "editor")
        _assign(db, admin, SCOPE_PLATFORM, pa.id, approver, "approver")
        rev = revision_service.create_draft(db, SCOPE_PLATFORM, pa.id, editor.id)
        db.commit()
        basic = _platform_basic_payload(vehicles)
        # 悬架/动力总成方案选项来自结构行
        schemes = structure_service.structure_schemes(db, pa.id)
        basic["inputs"]["suspension_schemes"] = schemes["suspension_schemes"]
        basic["inputs"]["powertrain_schemes"] = schemes["powertrain_schemes"]
        platform_service.write_platform_basic(db, rev, basic, editor.id)
        target_service.save_target_matrix(
            db,
            rev,
            TargetSaveIn.model_validate(_platform_target_payload(vehicles)),
            owner_key=pa.id,
            skip_vehicle_basic_self=False,
            actor_id=editor.id,
        )
        db.flush()
        sys_payload = SystemTargetSaveIn.model_validate({"cells": _system_target_cells(db, pa)})
        system_target_service.save_system_target(db, pa.id, sys_payload, actor=editor)
        rev = revision_service.current_revision(db, SCOPE_PLATFORM, pa.id, editor.id)
        _approve_flow(db, rev.id, editor, approver)
        result["platform_basic"] = 1
        result["platform_targets"] = 1

    if pb is not None:
        if db.scalar(select(Revision.id).where(Revision.scope_type == SCOPE_PLATFORM, Revision.scope_id == pb.id).limit(1)) is None:
            _assign(db, admin, SCOPE_PLATFORM, pb.id, admin, "owner")
            revision_service.create_draft(db, SCOPE_PLATFORM, pb.id, admin.id)
            db.commit()
    return result


def seed_reminders(db: Session, users: dict[str, UserAccount]) -> int:
    if db.scalar(select(ReminderRule.id).limit(1)):
        return 0
    admin = users["admin"]
    rule = ReminderRule(
        id=new_id(),
        scope_type=None,
        scope_id=None,
        remind_type="node_due",
        advance_days=[30, 7, 1],
        recipients={"roles": ["owner", "editor"]},
        enabled=True,
        created_by=admin.id,
        created_at=utcnow(),
    )
    db.add(rule)
    db.commit()
    return 1


def seed_all(db: Session) -> dict:
    users = seed_users(db)
    if db.scalar(select(Platform.id).limit(1)) is None:
        platforms = structure_service.sync_platforms(db)
    else:
        platforms = {"skipped": True}
    system_structure = structure_service.ensure_system_structure(db)
    vehicles = seed_vehicles(db)
    demo_project_id = seed_demo_project(db, users)
    platform_dev = seed_platform_development(db, users)
    reminders = seed_reminders(db, users)
    return {
        "users": len(users),
        "platforms": platforms,
        "system_structure": system_structure,
        "vehicles": vehicles,
        "demo_project_id": demo_project_id,
        "platform_development": platform_dev,
        "reminders": reminders,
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
