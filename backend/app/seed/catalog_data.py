"""指标目录种子数据（体系常量）。

指标清单来自需求文档《VD业务字段分类清单》《VD业务规则与计算逻辑清单》，
以数据形式灌入 metric_def 表；后续增删指标只改数据（或走导入），不动表结构。
"""
from __future__ import annotations

# ---------------------------------------------------------------- 车辆基本信息
VEHICLE_BASIC_GROUPS = [
    {"code": "dimension", "name": "尺寸"},
    {"code": "load", "name": "载荷与质量"},
    {"code": "dynamics", "name": "动力学参数"},
    {"code": "chassis", "name": "悬架配置"},
    {"code": "powertrain", "name": "动力总成"},
    {"code": "tire", "name": "轮胎"},
    {"code": "damper", "name": "减振器"},
    {"code": "steering", "name": "转向系统"},
]

# (metric_key, name, unit, group_code, source) —— source 表示本项目列从开发策划哪个数据派生
VEHICLE_BASIC_METRICS = [
    ("wheelbase", "轴距", "mm", "dimension", "vehicle_param.wheelbase"),
    ("track_width", "轮距", "mm", "dimension", "vehicle_param.track_width"),
    ("front_axle_load", "前轴荷-半载", "kg", "load", "vehicle_param.front_axle_load"),
    ("rear_axle_load", "后轴荷-半载", "kg", "load", "vehicle_param.rear_axle_load"),
    ("total_mass", "设计质量-半载", "kg", "load", "vehicle_param.design_mass"),
    ("front_axle_ratio", "前轴荷占比", "%", "load", "vehicle_param.front_axle_ratio"),
    ("cg_height", "质心高", "mm", "dynamics", "vehicle_param.cg_height"),
    ("cg_y", "质心Y坐标", "mm", "dynamics", "vehicle_param.cg_y"),
    ("ydi", "横摆动态指数 YDI", "-", "dynamics", "vehicle_param.ydi"),
    ("pdi", "俯仰动态指数 PDI", "-", "dynamics", "vehicle_param.pdi"),
    ("front_suspension", "前悬", "", "chassis", "sub_project.front_suspension"),
    ("rear_suspension", "后悬", "", "chassis", "sub_project.rear_suspension"),
    ("drive_type", "驱动方式", "", "powertrain", "vehicle_param.drive_type"),
    ("energy_type", "能源类型", "", "powertrain", "vehicle_param.energy_type"),
    ("ev_range", "纯电续航", "km", "powertrain", "vehicle_param.ev_range"),
    ("accel_0_100", "百公里加速", "s", "powertrain", "vehicle_param.accel_0_100"),
    ("front_tire_supplier", "前轮胎供应商", "", "tire", "tuning.tire.tire_front_supplier"),
    ("front_tire_spec", "前轮胎规格", "", "tire", "tuning.tire.tire_front_model"),
    ("rear_tire_supplier", "后轮胎供应商", "", "tire", "tuning.tire.tire_rear_supplier"),
    ("rear_tire_spec", "后轮胎规格", "", "tire", "tuning.tire.tire_rear_model"),
    ("damper_supplier", "减振器供应商", "", "damper", "tuning.damper.supplier"),
    ("damper_type", "减振器类型", "", "damper", "tuning.damper.damper_type"),
    ("steering_supplier", "转向系统供应商", "", "steering", "tuning.steering.steering_hw_supplier"),
    ("steering_type", "转向类型", "", "steering", "tuning.steering.steering_model"),
    ("rear_steering_supplier", "后轮转向供应商", "", "steering", "vehicle_param.rear_steering_supplier"),
    ("rear_steering_type", "后轮转向类型", "", "steering", "vehicle_param.rear_steering_type"),
    ("rear_steering_max_angle", "后轮转向最大角度", "°", "steering", "vehicle_param.rear_steering_max_angle"),
]

# ---------------------------------------------------------------- 主观目标
SUBJECTIVE_L1 = [
    ("comfort", "舒适性能"),
    ("handling", "操控性能"),
    ("steering", "转向性能"),
]

SUBJECTIVE_L2_GROUPS = [
    {"code": "comfort", "name": "舒适性能"},
    {"code": "handling", "name": "操控性能"},
    {"code": "steering", "name": "转向性能"},
]

SUBJECTIVE_L2 = [
    ("comfort", "body_vertical", "车体垂向运动", ["跳动位移", "俯仰平衡", "唐突感", "晃动"]),
    ("comfort", "vibration_comfort", "振动舒适性", ["隔振性能", "行驶质感", "方向盘振动", "结构件振动"]),
    ("comfort", "impact_comfort", "冲击舒适性", ["冲击感", "余振", "触顶/触底"]),
    ("handling", "maneuverability", "机动性", ["方向盘角度需求", "转弯直径"]),
    ("handling", "straight_stability", "直线稳定性", ["颠簸转向", "跑偏", "加速循迹能力", "制动循迹能力"]),
    ("handling", "undulation_control", "起伏控制", ["垂向位移", "垂向收敛"]),
    ("handling", "accel_pitch", "加速俯仰", ["加速抬头角", "俯仰收敛"]),
    ("handling", "brake_pitch", "制动俯仰", ["制动点头角", "俯仰收敛", "制动窜动"]),
    ("handling", "roll_control", "侧倾控制", ["侧倾角", "侧倾速率", "侧倾平衡", "侧倾晃动"]),
    ("handling", "steering_response", "转向响应", ["中心区响应", "非中心区响应", "响应线性度", "响应延迟"]),
    ("handling", "limit_stability", "极限稳定性", ["抓地力水平", "侧倾控制", "转向响应", "横摆稳定性", "极限预测性能", "修正能力"]),
    ("handling", "understeer_character", "不足/过度转向特性", ["稳态-过度/不足转向", "瞬态-过度/不足转向"]),
    ("steering", "steering_force", "转向力", ["泊车轻便性", "中心感", "中心区", "非中心区", "随车速增益", "随转角增益", "对称性"]),
    ("steering", "returnability", "回正", ["回正速度", "线性度", "退出感", "拽手感", "超调收敛性", "残留角", "对称性"]),
    ("steering", "texture", "质感", ["摩擦感", "阻尼感", "细腻感", "保舵力矩波动", "慢打力矩波动", "换向力矩波动"]),
    ("steering", "end_protection", "末端保护", ["行程感", "保护厚度", "末端粘滞"]),
]

# ---------------------------------------------------------------- 客观：平顺性
RIDE_POINTS = [
    ("driver_seat", "主驾座椅"),
    ("rear_seat", "后排座椅"),
    ("driver_rail", "主驾导轨"),
    ("rear_rail", "后排导轨"),
    ("driver_cushion", "主驾坐垫"),
    ("rear_cushion", "后排坐垫"),
]

RIDE_IMPACT = [
    ("impact_driver_rail_x_max_acc_30", "主驾导轨 X 向最大加速度@30km/h", "m/s²"),
    ("impact_rear_rail_x_max_acc_30", "后排导轨 X 向最大加速度@30km/h", "m/s²"),
    ("impact_driver_rail_z_max_acc_30", "主驾导轨 Z 向最大加速度@30km/h", "m/s²"),
    ("impact_rear_rail_z_max_acc_30", "后排导轨 Z 向最大加速度@30km/h", "m/s²"),
    ("impact_driver_cushion_z_max_acc_30", "主驾坐垫 Z 向最大加速度@30km/h", "m/s²"),
    ("impact_rear_cushion_z_max_acc_30", "后排坐垫 Z 向最大加速度@30km/h", "m/s²"),
    ("impact_driver_rail_z_vdv_30", "主驾导轨 Z 向振动剂量值@30km/h", "m/s^1.75"),
    ("impact_rear_rail_z_vdv_30", "后排导轨 Z 向振动剂量值@30km/h", "m/s^1.75"),
]

# ---------------------------------------------------------------- 客观：操稳
HANDLING_GROUPS = [
    {"code": "handling_maneuver", "name": "机动性能"},
    {"code": "handling_roll", "name": "侧倾控制"},
    {"code": "handling_accel_pitch", "name": "加速俯仰"},
    {"code": "handling_brake_pitch", "name": "制动俯仰"},
    {"code": "handling_vertical", "name": "垂向控制"},
    {"code": "handling_response", "name": "转向响应"},
    {"code": "handling_limit", "name": "极限稳定性"},
]

HANDLING_METRICS = [
    ("maneuver_turning_diameter", "外前轮最小转弯直径", "m", "handling_maneuver", "lower"),
    ("roll_gradient_0_3g", "0.3g 侧倾梯度", "°/g", "handling_roll", "lower"),
    ("roll_yaw_rate_step_0_3g_80", "0.3g角阶跃侧倾角速度@80km/h", "°/s", "handling_roll", "lower"),
    ("roll_oscillation_pulse_0_3g_120", "0.3g角脉冲晃动次数@120km/h", "次", "handling_roll", "lower"),
    ("accel_pitch_gradient", "加速稳态俯仰梯度", "°/g", "handling_accel_pitch", "lower"),
    ("accel_pitch_max_angle", "最大加速俯仰角", "°", "handling_accel_pitch", "lower"),
    ("accel_pitch_max_rate", "最大加速俯仰角速度", "°/s", "handling_accel_pitch", "lower"),
    ("brake_pitch_gradient", "制动稳态俯仰梯度", "°/g", "handling_brake_pitch", "lower"),
    ("brake_judder_count_5", "全力制动窜动次数@5km/h", "次", "handling_brake_pitch", "lower"),
    ("brake_max_dive_5", "全力制动最大俯角@5km/h", "°", "handling_brake_pitch", "lower"),
    ("brake_pitch_count_5", "全力制动俯仰次数@5km/h", "次", "handling_brake_pitch", "lower"),
    ("brake_max_dive_0_3g_3", "0.3g 制动最大俯角@3km/h", "°", "handling_brake_pitch", "lower"),
    ("front_vertical_peak_100", "前轴垂向位移最大峰值@100km/h高环起伏路", "mm", "handling_vertical", "lower"),
    ("rear_vertical_peak_100", "后轴垂向位移最大峰值@100km/h高环起伏路", "mm", "handling_vertical", "lower"),
    ("pitch_rate_peak_100", "俯仰角速度最大峰值@100km/h高环起伏路", "°/s", "handling_vertical", "lower"),
    ("steering_linear_sensitivity", "线性区转向灵敏度", "°/g", "handling_response", "plain"),
    ("lateral_acc_response_time_0_3g_80", "0.3g角阶跃侧向加速度响应时间@80km/h", "s", "handling_response", "lower"),
    ("yaw_rate_overshoot_0_3g_80", "0.3g角阶跃横摆角速度超调量@80km/h", "%", "handling_limit", "lower"),
    ("understeer_0_3g", "0.3g不足转向度", "°/g", "handling_limit", "plain"),
    ("understeer_0_5g", "0.5g不足转向度", "°/g", "handling_limit", "plain"),
    ("understeer_0_7g", "0.7g不足转向度", "°/g", "handling_limit", "plain"),
    ("moose_test_speed", "麋鹿通过速度", "km/h", "handling_limit", "higher"),
]

# ---------------------------------------------------------------- 客观：转向
STEERING_GROUPS = [
    {"code": "steering_force", "name": "转向力"},
    {"code": "steering_center", "name": "转向中位感"},
    {"code": "steering_return", "name": "回正性能"},
    {"code": "steering_disturbance", "name": "转向扰动"},
    {"code": "steering_fluctuation", "name": "转向波动"},
]

STEERING_METRICS = [
    ("force_avg_90deg_standstill_10", "±90°平均转向力@原地10°/s", "N·m", "steering_force", "lower"),
    ("force_90pct_max_standstill_400", "90%最大转向力@原地400°/s", "N·m", "steering_force", "lower"),
    ("force_avg_180deg_10kmh_90", "180°平均转向力@10km/h 90°/s", "N·m", "steering_force", "lower"),
    ("force_0_1g_40", "0.1g处转向力@40km/h", "N·m", "steering_force", "lower"),
    ("force_max_slope_40", "最大斜率@40km/h", "N·m/°", "steering_force", "lower"),
    ("force_gentle_slope_40", "平缓斜率@40km/h", "N·m/°", "steering_force", "lower"),
    ("force_0_1g_100", "0.1g处转向力@100km/h", "N·m", "steering_force", "lower"),
    ("force_max_slope_100", "最大斜率@100km/h", "N·m/°", "steering_force", "lower"),
    ("force_gentle_slope_100", "平缓斜率@100km/h", "N·m/°", "steering_force", "lower"),
    ("center_torque_hysteresis_100", "转向力矩转角迟滞@100km/h", "N·m", "steering_center", "lower"),
    ("center_response_hysteresis_100", "转向响应转角迟滞@100km/h", "°", "steering_center", "lower"),
    ("return_time_full_10", "全行程回正时间@10km/h", "s", "steering_return", "lower"),
    ("return_max_speed_full_10", "全行程回正最大转速@10km/h", "°/s", "steering_return", "higher"),
    ("residual_angle_low_speed", "转向盘残留角（低速回正）", "°", "steering_return", "lower"),
    ("residual_angle_high_speed", "转向盘残留角（高速回正）", "°", "steering_return", "lower"),
    ("disturbance_force_90pct_standstill_650", "90%最大转向力@原地650°/s", "N·m", "steering_disturbance", "lower"),
    ("disturbance_wheel_angle_pp_speedbump", "转向盘转角峰峰值（单轮20km/h过减速带）", "°", "steering_disturbance", "lower"),
    ("fluctuation_torque_standstill_10", "力矩波动@原地10°/s", "N·m", "steering_fluctuation", "lower"),
    ("fluctuation_center_standstill", "中心区换向力矩波动@原地", "N·m", "steering_fluctuation", "lower"),
    ("fluctuation_limit_standstill", "极限位置换向力矩波动@原地", "N·m", "steering_fluctuation", "lower"),
]


def _metric(sheet, key, name, unit="", group=None, direction="higher", fmt="plain", meta=None):
    return {
        "sheet_code": sheet,
        "group_code": group,
        "metric_key": key,
        "name": name,
        "unit": unit or None,
        "direction": direction,
        "default_format": fmt,
        "meta": meta or {},
    }


def build_catalog() -> list[dict]:
    """返回 {sheet_code, groups, metrics} 列表。"""
    sheets: list[dict] = []

    # 车辆基本信息（本项目列只读，由开发策划派生）
    vb_metrics = []
    for key, name, unit, group, source in VEHICLE_BASIC_METRICS:
        vb_metrics.append(
            _metric("vehicle_basic", key, name, unit, group, "plain", "plain", {"source": source})
        )
    sheets.append({"sheet_code": "vehicle_basic", "groups": VEHICLE_BASIC_GROUPS, "metrics": vb_metrics})

    # 主观一级
    sheets.append(
        {
            "sheet_code": "subjective_l1",
            "groups": [],
            "metrics": [
                _metric("subjective_l1", key, name, "分", None, "higher", "plain", {"children": []})
                for key, name in SUBJECTIVE_L1
            ],
        }
    )

    # 主观二级
    sheets.append(
        {
            "sheet_code": "subjective_l2",
            "groups": SUBJECTIVE_L2_GROUPS,
            "metrics": [
                _metric("subjective_l2", key, name, "分", group, "higher", "plain", {"children": children})
                for group, key, name, children in SUBJECTIVE_L2
            ],
        }
    )

    # 平顺性
    ride_groups = [
        {"code": "ride_impact", "name": "冲击舒适性"},
        {"code": "ride_cement", "name": "水泥路振动舒适性"},
        {"code": "ride_asphalt", "name": "沥青路振动舒适性"},
    ]
    ride_metrics = [
        _metric("objective_ride", key, name, unit, "ride_impact", "lower")
        for key, name, unit in RIDE_IMPACT
    ]
    for point_key, point_name in RIDE_POINTS:
        for speed, suffix in (("60", "60km/h"), ("100", "100km/h"), ("comb", "60与100km/h综合")):
            ride_metrics.append(
                _metric(
                    "objective_ride",
                    f"ride_cement_{point_key}_rms_{speed}",
                    f"{point_name}综合总加权加速度 RMS@{suffix}",
                    "m/s²",
                    "ride_cement",
                    "lower",
                )
            )
    for point_key, point_name in RIDE_POINTS:
        for speed in ("60", "100"):
            ride_metrics.append(
                _metric(
                    "objective_ride",
                    f"ride_asphalt_{point_key}_rms_{speed}",
                    f"{point_name}综合总加权加速度 RMS@{speed}km/h",
                    "m/s²",
                    "ride_asphalt",
                    "lower",
                )
            )
    sheets.append({"sheet_code": "objective_ride", "groups": ride_groups, "metrics": ride_metrics})

    # 操稳
    sheets.append(
        {
            "sheet_code": "objective_handling",
            "groups": HANDLING_GROUPS,
            "metrics": [
                _metric("objective_handling", key, name, unit, group, direction)
                for key, name, unit, group, direction in HANDLING_METRICS
            ],
        }
    )

    # 转向
    sheets.append(
        {
            "sheet_code": "objective_steering",
            "groups": STEERING_GROUPS,
            "metrics": [
                _metric("objective_steering", key, name, unit, group, direction)
                for key, name, unit, group, direction in STEERING_METRICS
            ],
        }
    )

    # 补上分组名，并统一成最终 catalog_item 结构（dataset 用 target.* 编码）
    for sheet in sheets:
        names = {g["code"]: g["name"] for g in sheet["groups"]}
        sheet["dataset"] = "target." + sheet["sheet_code"]
        for m in sheet["metrics"]:
            m["dataset"] = sheet["dataset"]
            m["group_name"] = names.get(m["group_code"]) if m["group_code"] else None
    return sheets


def build_bds_presets() -> list[dict]:
    """BDS 分数预设（演示数据）：分数越高目标越严。"""
    scores = ["6.0", "6.5", "7.0", "7.5", "8.0"]
    presets: list[dict] = []

    def _label(s: str) -> str:
        return f"{s} 分"

    for i, s in enumerate(scores):
        v = float(s)
        ride_vals = {
            "impact_driver_rail_x_max_acc_30": f"≤{9.6 - v * 0.55:.2f}",
            "impact_rear_rail_x_max_acc_30": f"≤{10.2 - v * 0.55:.2f}",
            "impact_driver_rail_z_max_acc_30": f"≤{11.0 - v * 0.6:.2f}",
            "impact_rear_rail_z_max_acc_30": f"≤{11.6 - v * 0.6:.2f}",
            "impact_driver_cushion_z_max_acc_30": f"≤{10.4 - v * 0.58:.2f}",
            "impact_rear_cushion_z_max_acc_30": f"≤{11.0 - v * 0.58:.2f}",
            "ride_cement_driver_seat_rms_60": f"≤{0.62 - v * 0.035:.3f}",
            "ride_cement_driver_seat_rms_100": f"≤{0.72 - v * 0.04:.3f}",
            "ride_cement_rear_seat_rms_60": f"≤{0.68 - v * 0.035:.3f}",
            "ride_cement_rear_seat_rms_100": f"≤{0.80 - v * 0.04:.3f}",
            "ride_asphalt_driver_seat_rms_60": f"≤{0.45 - v * 0.025:.3f}",
            "ride_asphalt_driver_seat_rms_100": f"≤{0.55 - v * 0.03:.3f}",
        }
        presets.append(
            {"dataset": "target.objective_ride", "score": s, "label": _label(s), "values": ride_vals, "sort_order": i}
        )

        handling_vals = {
            "maneuver_turning_diameter": f"≤{11.8 - (v - 6.0) * 0.1:.2f}",
            "roll_gradient_0_3g": f"≤{5.8 - (v - 6.0) * 0.25:.2f}",
            "accel_pitch_gradient": f"≤{4.2 - (v - 6.0) * 0.2:.2f}",
            "brake_pitch_gradient": f"≤{3.6 - (v - 6.0) * 0.18:.2f}",
            "yaw_rate_overshoot_0_3g_80": f"≤{18.0 - (v - 6.0) * 1.5:.1f}",
            "moose_test_speed": f"≥{72.0 + (v - 6.0) * 1.2:.1f}",
        }
        presets.append(
            {"dataset": "target.objective_handling", "score": s, "label": _label(s), "values": handling_vals, "sort_order": i}
        )

        steering_vals = {
            "force_avg_90deg_standstill_10": f"≤{2.6 - (v - 6.0) * 0.12:.2f}",
            "force_avg_180deg_10kmh_90": f"≤{2.2 - (v - 6.0) * 0.1:.2f}",
            "force_0_1g_40": f"≤{1.8 - (v - 6.0) * 0.08:.2f}",
            "center_torque_hysteresis_100": f"≤{0.85 - (v - 6.0) * 0.06:.2f}",
            "residual_angle_low_speed": f"≤{8.0 - (v - 6.0) * 0.8:.1f}",
            "residual_angle_high_speed": f"≤{5.0 - (v - 6.0) * 0.5:.1f}",
        }
        presets.append(
            {"dataset": "target.objective_steering", "score": s, "label": _label(s), "values": steering_vals, "sort_order": i}
        )
    return presets
