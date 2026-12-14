"""生成平台表格结构接口 v2.0 的本地样例 fixture（platform_fixture.json）。

真实环境设置 VD_STRUCTURE_API_URL 后由同步服务直接调接口；
本地开发/测试使用本 fixture，字段形状与《平台表格结构接口说明 v2.0》一致。
运行：python -m app.seed.build_fixture
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "platform_fixture.json"

MODULE_NAMES = {
    "suspension": "悬架基本信息",
    "powertrain": "动力总成基本信息",
    "damper": "减振器基本信息",
    "body": "车身指标",
    "bodyMount": "车身安装点",
    "seat": "座椅指标",
    "kc": "悬架K&C特性",
    "rigidModal": "刚体模态",
    "wheelAlignment": "初始四轮定位",
    "suspensionTravel": "悬架行程",
    "unsprungMass": "簧下质量",
    "structureImage": "结构示意图",
    "hardpoint": "基础硬点",
    "hardpointEvolution": "硬点演变",
    "bushing": "衬套目标",
    "bushingStiffness": "衬套刚度",
    "bushingParam": "衬套参数",
    "bushingHydraulic": "液压衬套",
    "ballJointTorque": "球头工作力矩",
    "structuralStiffness": "结构件刚度",
    "subframeMountStiffness": "副车架安装点刚度",
    "ptMountHardpoint": "悬置硬点",
    "ptMountInfo": "悬置目标",
    "ptMountStiffness": "悬置刚度",
    "ptMountParam": "悬置参数",
    "ptMountHydraulic": "液压悬置",
    "spring": "拓展性能-弹簧",
    "stabilizer": "拓展性能-稳定杆",
    "bumpStop": "拓展性能-缓冲体",
    "damperCell": "拓展性能-阻尼数据",
    "damperRow": "拓展性能-阻尼行定义",
    "tire": "拓展性能-轮胎",
    "steeringColumn": "前转向助力形式",
    "steeringTarget": "前转向目标",
    "rearSteeringTarget": "后转向目标",
}

SECTION_FIELDS = {
    "suspension": ["category"],
    "powertrain": ["category"],
    "damper": ["damperType"],
    "bodyMount": ["section"],
    "seat": ["section"],
    "kc": ["section"],
    "rigidModal": ["category"],
    "wheelAlignment": ["loadType"],
    "structureImage": ["category", "scheme"],
    "hardpoint": ["category", "suspensionScheme"],
    "hardpointEvolution": ["category", "suspensionScheme"],
    "bushing": ["category", "suspensionScheme"],
    "bushingStiffness": ["label"],
    "bushingParam": ["bushingCode", "paramType"],
    "bushingHydraulic": ["bushingCode"],
    "ballJointTorque": ["category", "scheme"],
    "structuralStiffness": ["category", "scheme"],
    "subframeMountStiffness": ["category", "suspensionScheme"],
    "ptMountHardpoint": ["category", "ptName"],
    "ptMountInfo": ["category", "ptName"],
    "ptMountStiffness": ["ptName"],
    "ptMountParam": ["ptName", "paramType"],
    "ptMountHydraulic": ["ptName"],
    "spring": ["springType"],
    "stabilizer": ["optionType"],
    "bumpStop": ["block"],
    "damperCell": ["damperType", "block"],
    "damperRow": ["damperType", "block"],
    "tire": ["position"],
}

GROUP_FIELDS = {
    "suspension": ["category", "suspensionType"],
    "powertrain": ["category"],
    "bodyMount": ["section"],
    "seat": ["section"],
    "kc": ["section"],
    "rigidModal": ["category"],
    "wheelAlignment": ["loadType"],
    "structureImage": ["category", "scheme"],
    "hardpoint": ["category", "suspensionScheme"],
    "hardpointEvolution": ["category", "suspensionScheme"],
    "bushing": ["category", "suspensionScheme"],
    "bushingStiffness": ["bushingCode"],
    "bushingParam": ["bushingCode", "paramType"],
    "bushingHydraulic": ["bushingCode"],
    "ballJointTorque": ["category", "scheme"],
    "structuralStiffness": ["category", "scheme"],
    "subframeMountStiffness": ["category", "suspensionScheme"],
    "ptMountHardpoint": ["category", "ptName"],
    "ptMountInfo": ["category", "ptName"],
    "ptMountStiffness": ["ptName"],
    "ptMountParam": ["ptName", "paramType"],
    "ptMountHydraulic": ["ptName"],
    "spring": ["springType"],
    "stabilizer": ["optionType"],
    "bumpStop": ["block"],
    "damperCell": ["damperType", "block"],
    "damperRow": ["damperType", "block"],
    "tire": ["position"],
}

SECTION_LABELS = {
    "front": "前悬架", "rear": "后悬架", "frame": "大车架", "third": "第三排",
    "K": "K特性", "C": "C特性", "static": "静刚度", "dynamic": "动刚度",
}


CONFIRM_OPTIONS = ["未确认", "达成", "未达成"]
CONFIRM_COL = {"key": "confirm", "label": "达成确认", "input": "select", "options": CONFIRM_OPTIONS}

# 衬套相关模块的目标列（结构接口只导出列定义，目标值/实测值本身不导出）
BUSHING_COLUMNS = [
    {"key": "target_status", "label": "目标状态", "input": "text"},
    CONFIRM_COL,
    {"key": "note", "label": "说明", "input": "text"},
]
BUSHING_STIFFNESS_COLUMNS = [
    {"key": d, "label": d, "input": "text", "width": 88} for d in ("X", "Y", "Z", "TX", "TY", "TZ")
] + [CONFIRM_COL]
BUSHING_PARAM_COLUMNS = [{"key": "target", "label": "目标值", "input": "text"}, CONFIRM_COL]
BUSHING_HYDRAULIC_COLUMNS = [
    {"key": "dynamic_stiffness", "label": "动刚度目标 (N/mm)", "input": "text"},
    {"key": "damping_angle", "label": "阻尼角目标 (°)", "input": "text"},
    CONFIRM_COL,
]


def _label(key: str) -> str:
    return SECTION_LABELS.get(key, key)


def _build_module(key: str, rows: list[dict], columns: dict | None = None, labels: dict | None = None) -> dict:
    sfields = SECTION_FIELDS.get(key, [])
    gfields = GROUP_FIELDS.get(key, [])
    sections: list[dict] = []
    if sfields:
        buckets: dict[str, list[dict]] = {}
        for r in rows:
            sk = "|".join(str(r.get(f, "")) for f in sfields)
            buckets.setdefault(sk, []).append(r)
        for sk, rlist in buckets.items():
            label = (labels or {}).get(sk) or " · ".join(_label(p) for p in sk.split("|"))
            sections.append({"key": sk, "label": label, "rowCount": len(rlist), "rows": rlist})
    group_keys: list[str] = []
    if gfields:
        for r in rows:
            gk = ">".join(str(r.get(f, "")) for f in gfields)
            if gk not in group_keys:
                group_keys.append(gk)
    mod = {
        "moduleKey": key,
        "moduleName": MODULE_NAMES[key],
        "rowCount": len(rows),
        "sectionFields": sfields,
        "sections": sections,
        "rows": rows,
        "groupKeys": group_keys,
    }
    if columns is not None:
        mod["columns"] = columns
    return mod


def _suspension(category: str, stype: str, scheme: str, track: str) -> dict:
    return {"category": category, "suspensionType": stype, "suspensionScheme": scheme, "trackWidth": track}


def _pt(category: str, name: str, ptype: str, mount: str) -> dict:
    return {"category": category, "ptName": name, "ptType": ptype, "mountType": mount}


def _index(name: str, en: str, abbr: str, unit: str, **extra) -> dict:
    d = {"indexName": name, "englishName": en, "englishAbbr": abbr, "unit": unit}
    d.update(extra)
    return d


def build_platform_a() -> dict:
    f_scheme = "单球头麦弗逊"
    r_scheme = "上单下双球头双横臂"
    modules: dict[str, dict] = {}

    modules["suspension"] = _build_module(
        "suspension",
        [
            _suspension("前悬架", "麦弗逊", f_scheme, "1560"),
            _suspension("后悬架", "多连杆", r_scheme, "1620"),
        ],
    )
    modules["powertrain"] = _build_module(
        "powertrain",
        [
            _pt("前动力总成", "电驱A", "永磁同步", "三点式"),
            _pt("后动力总成", "电驱B", "永磁同步", "三点式"),
        ],
    )
    modules["damper"] = _build_module(
        "damper", [{"damperType": "普通减振器"}, {"damperType": "云辇C"}, {"damperType": "云辇A"}]
    )
    modules["body"] = _build_module(
        "body",
        [
            _index("整车弯曲刚度", "Body Bending Stiffness", "BBS", "N·m/°", isFixed=True),
            _index("整车扭转刚度", "Body Torsional Stiffness", "BTS", "N·m/°", isFixed=True),
            _index("前悬减振器上安装点静刚度", "Front Damper Top Mount Stiffness", "FDTMS", "N/mm", isFixed=True),
            _index("后悬弹簧安装点静刚度", "Rear Spring Seat Stiffness", "RSSS", "N/mm", isFixed=True),
            _index("前副车架前安装点静刚度", "Front Subframe Front Mount Stiffness", "FSFMS", "N/mm", isFixed=False),
        ],
    )
    modules["bodyMount"] = _build_module(
        "bodyMount",
        [
            {"section": "front", "mountType": "减振器上安装点", **_index("前悬减振器上安装点", "Front Damper Top Mount", "FD", "N/mm")},
            {"section": "front", "mountType": "上摆臂前安装点", **_index("前悬上摆臂前安装点", "Front UCA Front Mount", "FUCAF", "N/mm")},
            {"section": "rear", "mountType": "减振器上安装点", **_index("后悬减振器上安装点", "Rear Damper Top Mount", "RD", "N/mm")},
            {"section": "rear", "mountType": "弹簧安装点", **_index("后悬弹簧安装点", "Rear Spring Mount", "RSM", "N/mm")},
            {"section": "frame", "mountType": "动力总成悬置安装点", **_index("前动力总成左前安装点", "Front PT Left Mount", "FPTL", "N/mm")},
        ],
    )
    modules["seat"] = _build_module(
        "seat",
        [
            {"section": "front", **_index("前座椅振动传递率峰值", "Front Seat Transmissibility Peak", "FSTP", "-")},
            {"section": "front", **_index("前座椅峰值频率", "Front Seat Peak Frequency", "FSPF", "Hz")},
            {"section": "rear", **_index("后座椅振动传递率峰值", "Rear Seat Transmissibility Peak", "RSTP", "-")},
            {"section": "rear", **_index("后座椅峰值频率", "Rear Seat Peak Frequency", "RSPF", "Hz")},
        ],
    )
    modules["kc"] = _build_module(
        "kc",
        [
            {"section": "K", "condition": "平行跳动", **_index("前束变化", "Toe Change", "TOE", "°", isDefaultCondition=True)},
            {"section": "K", "condition": "平行跳动", **_index("外倾变化", "Camber Change", "CAM", "°", isDefaultCondition=True)},
            {"section": "K", "condition": "平行跳动", **_index("轮心处悬架刚度", "Wheel Center Rate", "WCR", "N/mm", isDefaultCondition=True)},
            {"section": "K", "condition": "侧倾运动", **_index("侧倾转向", "Roll Steer", "RST", "°", isDefaultCondition=False)},
            {"section": "K", "condition": "侧倾运动", **_index("侧倾中心高度", "Roll Center Height", "RCH", "mm", isDefaultCondition=False)},
            {"section": "K", "condition": "转向运动", **_index("转向传动比@±45°", "Steering Ratio", "SR", "-", isDefaultCondition=False)},
            {"section": "C", "condition": "侧向力加载（同向）", **_index("侧向力转向", "Lateral Force Steer", "LFS", "°", isDefaultCondition=True)},
            {"section": "C", "condition": "侧向力加载（同向）", **_index("轮心侧向柔度", "Lateral Compliance", "LC", "mm/kN", isDefaultCondition=True)},
            {"section": "C", "condition": "纵向力加载（同向）", **_index("纵向力转向", "Longitudinal Force Steer", "LGFS", "°", isDefaultCondition=True)},
            {"section": "C", "condition": "回正力矩加载（同向）", **_index("回正力矩转向", "Aligning Torque Steer", "ATS", "°", isDefaultCondition=True)},
        ],
        columns={"front": [f"前悬架|{f_scheme}"], "rear": [f"后悬架|{r_scheme}"]},
        labels={"K": "K特性", "C": "C特性"},
    )
    modules["rigidModal"] = _build_module(
        "rigidModal",
        [
            {"category": "前悬架", **_index("前悬架一阶垂向模态", "Front Suspension Vertical Mode", "FSVM", "Hz", direction="Z", rowType="fixed")},
            {"category": "后悬架", **_index("后悬架一阶垂向模态", "Rear Suspension Vertical Mode", "RSVM", "Hz", direction="Z", rowType="fixed")},
            {"category": "方向盘", **_index("方向盘一阶模态", "Steering Wheel Mode 1", "SWM1", "Hz", direction="X", rowType="fixed")},
            {"category": "前动力总成", **_index("前动力总成 X 平动", "Front PT X Translation", "FPTX", "Hz", direction="X", rowType="powertrain")},
            {"category": "后动力总成", **_index("后动力总成 X 平动", "Rear PT X Translation", "RPTX", "Hz", direction="X", rowType="powertrain")},
        ],
        columns={"scheme": [f"前悬架·{f_scheme} × 后悬架·{r_scheme}"]},
    )
    modules["wheelAlignment"] = _build_module(
        "wheelAlignment",
        [
            {"loadType": "空载", **_index("前束角", "Toe Angle", "TOE", "°")},
            {"loadType": "空载", **_index("外倾角", "Camber Angle", "CAM", "°")},
            {"loadType": "空载", **_index("主销内倾角", "Kingpin Inclination", "KPI", "°")},
            {"loadType": "空载", **_index("主销后倾角", "Caster Angle", "CAS", "°")},
            {"loadType": "半载", **_index("前束角", "Toe Angle", "TOE", "°")},
            {"loadType": "半载", **_index("外倾角", "Camber Angle", "CAM", "°")},
            {"loadType": "满载", **_index("前束角", "Toe Angle", "TOE", "°")},
            {"loadType": "满载", **_index("外倾角", "Camber Angle", "CAM", "°")},
        ],
        labels={"空载": "空载", "半载": "半载", "满载": "满载"},
    )
    modules["suspensionTravel"] = _build_module(
        "suspensionTravel",
        [
            _index("前悬压缩行程", "Front Compression Travel", "FCT", "mm"),
            _index("前悬复原行程", "Front Rebound Travel", "FRT", "mm"),
            _index("后悬压缩行程", "Rear Compression Travel", "RCT", "mm"),
            _index("后悬复原行程", "Rear Rebound Travel", "RRT", "mm"),
        ],
    )
    modules["unsprungMass"] = _build_module(
        "unsprungMass",
        [
            _index("前悬簧下质量", "Front Unsprung Mass", "FUM", "kg"),
            _index("后悬簧下质量", "Rear Unsprung Mass", "RUM", "kg"),
        ],
    )
    modules["structureImage"] = _build_module(
        "structureImage",
        [
            {"category": "前悬架", "scheme": f_scheme, "imageType": "结构示意图", "name": "前悬架结构示意图"},
            {"category": "前悬架", "scheme": f_scheme, "imageType": "衬套示意图", "name": "前悬架衬套示意图"},
            {"category": "后悬架", "scheme": r_scheme, "imageType": "结构示意图", "name": "后悬架结构示意图"},
            {"category": "后悬架", "scheme": r_scheme, "imageType": "衬套示意图", "name": "后悬架衬套示意图"},
        ],
    )

    front_hp = [
        ("HP_F_01", "下摆臂前点", "Lower Arm Front Point", "LAF"),
        ("HP_F_02", "下摆臂后点", "Lower Arm Rear Point", "LAR"),
        ("HP_F_03", "下摆臂与转向节连接位置", "Lower Arm Knuckle Joint", "LAK"),
        ("HP_F_04", "减振器上点", "Damper Upper Point", "DUP"),
        ("HP_F_05", "减振器总成下安装点", "Damper Lower Point", "DLP"),
        ("HP_F_06", "转向横拉杆与齿条连接位置", "Tie Rod Inner Point", "TRIP"),
        ("HP_F_07", "转向横拉杆与转向节连接点", "Tie Rod Outer Point", "TROP"),
        ("HP_F_08", "轮心", "Wheel Center", "WC"),
        ("HP_F_09", "弹簧上安装点", "Spring Upper Seat", "SUS"),
        ("HP_F_10", "弹簧下安装点", "Spring Lower Seat", "SLS"),
    ]
    rear_hp = [
        ("HP_R_01", "减振器总成上安装点", "Damper Upper Mount", "DUM"),
        ("HP_R_02", "下后控制臂内点", "Lower Rear Control Arm Inner", "LRCIN"),
        ("HP_R_03", "下后控制臂外点", "Lower Rear Control Arm Outer", "LRCOUT"),
        ("HP_R_04", "前束臂内点", "Toe Link Inner", "TLIN"),
        ("HP_R_05", "前束臂外点", "Toe Link Outer", "TLOUT"),
        ("HP_R_06", "牵引臂内点", "Trailing Arm Inner", "TAIN"),
        ("HP_R_07", "牵引臂外点", "Trailing Arm Outer", "TAOUT"),
        ("HP_R_08", "导向臂内点", "Guide Arm Inner", "GAIN"),
        ("HP_R_09", "导向臂外点", "Guide Arm Outer", "GAOUT"),
        ("HP_R_10", "上后控制臂内点", "Upper Rear Control Arm Inner", "URCIN"),
        ("HP_R_11", "上后控制臂外点", "Upper Rear Control Arm Outer", "URCOUT"),
        ("HP_R_12", "副车架前安装点", "Subframe Front Mount", "SFM"),
        ("HP_R_13", "副车架后安装点", "Subframe Rear Mount", "SRM"),
        ("HP_R_14", "轮心", "Wheel Center", "WC"),
    ]
    modules["hardpoint"] = _build_module(
        "hardpoint",
        [
            {"category": "前悬架", "suspensionScheme": f_scheme, "code": c, "name": n, "nameEn": en, "abbr": ab}
            for c, n, en, ab in front_hp
        ]
        + [
            {"category": "后悬架", "suspensionScheme": r_scheme, "code": c, "name": n, "nameEn": en, "abbr": ab}
            for c, n, en, ab in rear_hp
        ],
    )
    modules["hardpointEvolution"] = _build_module(
        "hardpointEvolution",
        [
            {"category": "前悬架", "suspensionScheme": f_scheme, "scheme": "高车轮距A", "trackWidth": "1580", "hardpoint": "下摆臂前点"},
            # 接口真实数据里出现过完全相同的两行：用 row_index 做唯一键才不会冲突
            {"category": "前悬架", "suspensionScheme": f_scheme, "scheme": "高车轮距A", "trackWidth": "1580", "hardpoint": "下摆臂前点"},
            {"category": "前悬架", "suspensionScheme": f_scheme, "scheme": "低车轮距", "trackWidth": "1540", "hardpoint": "下摆臂前点"},
            {"category": "后悬架", "suspensionScheme": r_scheme, "scheme": "高车轮距B", "trackWidth": "1640", "hardpoint": "前束臂内点"},
        ],
    )

    bushings = [
        ("BU_F_01", "前悬架", f_scheme, "下摆臂前衬套", "Lower Arm Front Bushing", "LAFB", "供应商A", False, True, 60, "舒适", "设计限位", 3),
        ("BU_F_02", "前悬架", f_scheme, "下摆臂后衬套", "Lower Arm Rear Bushing", "LARB", "供应商A", True, False, 75, "操控", "设计限位", 4),
        ("BU_F_03", "前悬架", f_scheme, "副车架前衬套", "Subframe Front Bushing", "SFB", "供应商B", False, False, 55, "舒适", "设计限位", 2),
        ("BU_R_01", "后悬架", r_scheme, "牵引臂内衬套", "Trailing Arm Inner Bushing", "TAIB", "供应商A", False, True, 65, "舒适", "设计限位", 3),
        ("BU_R_02", "后悬架", r_scheme, "上后控制臂内衬套", "Upper Rear Arm Inner Bushing", "URAIB", "供应商B", False, False, 50, "操控", "设计限位", 2),
        ("BU_R_03", "后悬架", r_scheme, "副车架前衬套", "Subframe Front Bushing", "SFB", "供应商B", False, False, 58, "舒适", "设计限位", 2),
    ]
    modules["bushing"] = _build_module(
        "bushing",
        [
            {
                "category": cat, "suspensionScheme": sch, "code": code, "name": name, "nameEn": en, "abbr": ab,
                "supplier": sup, "hydraulic": hyd, "bearing": brg, "linearLength": ll,
                "comfort": comfort, "designLimit": dl, "legendCount": lc,
            }
            for code, cat, sch, name, en, ab, sup, hyd, brg, ll, comfort, dl, lc in bushings
        ],
        columns=BUSHING_COLUMNS,
    )
    stiff_rows = []
    for code, _, _, name, *_ in bushings:
        stiff_rows.append({"bushingCode": code, "bushingName": name, "label": "静刚度", "directionNote": "X/Y/Z/TX/TY/TZ"})
        stiff_rows.append({"bushingCode": code, "bushingName": name, "label": "动刚度", "directionNote": "X/Y/Z/TX/TY/TZ"})
    modules["bushingStiffness"] = _build_module(
        "bushingStiffness", stiff_rows, columns=BUSHING_STIFFNESS_COLUMNS,
        labels={"静刚度": "静刚度", "动刚度": "动刚度"},
    )

    param_rows = []
    for code, _, _, name, *_ in bushings:
        for ptype, idx_name, en, ab, unit in [
            ("限位", "限位行程", "Bump Stop Travel", "BST", "mm"),
            ("预载", "预载力", "Preload Force", "PLF", "N"),
            ("线性段", "线性段起点", "Linear Range Start", "LRS", "mm"),
            ("线性段", "线性段终点", "Linear Range End", "LRE", "mm"),
        ]:
            param_rows.append(
                {"bushingCode": code, "bushingName": name, "paramType": ptype, "indexName": idx_name,
                 "englishName": en, "englishAbbr": ab, "unit": unit}
            )
    modules["bushingParam"] = _build_module("bushingParam", param_rows, columns=BUSHING_PARAM_COLUMNS)

    hyd_rows = []
    for code, _, _, name, *_ in bushings:
        if code == "BU_F_02":
            for amp, f1, f2 in [("0.1", "5", "20"), ("0.5", "10", "30"), ("1.0", "15", "40")]:
                hyd_rows.append({"bushingCode": code, "bushingName": name, "amplitude": amp, "frequency": f1, "frequency2": f2})
    modules["bushingHydraulic"] = _build_module("bushingHydraulic", hyd_rows, columns=BUSHING_HYDRAULIC_COLUMNS)

    modules["ballJointTorque"] = _build_module(
        "ballJointTorque",
        [
            {"category": "前悬架", "scheme": f_scheme, "part": "前横向稳定杆拉杆", "unit": "N·m", "supplier": "供应商A"},
            {"category": "前悬架", "scheme": f_scheme, "part": "转向横拉杆外球头总成", "unit": "N·m", "supplier": "供应商A"},
            {"category": "前悬架", "scheme": f_scheme, "part": "下摆臂外球头总成", "unit": "N·m", "supplier": "供应商B"},
            {"category": "后悬架", "scheme": r_scheme, "part": "后横向稳定杆拉杆", "unit": "N·m", "supplier": "供应商A"},
            {"category": "后悬架", "scheme": r_scheme, "part": "后悬连杆外球头总成（后轮转向）", "unit": "N·m", "supplier": "供应商B"},
        ],
    )
    modules["structuralStiffness"] = _build_module(
        "structuralStiffness",
        [
            {"category": "前悬架", "scheme": f_scheme, "structureName": "前副车架", "unit": "N/mm", "direction": "XYZ"},
            {"category": "前悬架", "scheme": f_scheme, "structureName": "下摆臂", "unit": "N/mm", "direction": "XYZ"},
            {"category": "后悬架", "scheme": r_scheme, "structureName": "后副车架", "unit": "N/mm", "direction": "XYZ"},
            {"category": "后悬架", "scheme": r_scheme, "structureName": "上后控制臂", "unit": "N/mm", "direction": "XYZ"},
        ],
    )
    modules["subframeMountStiffness"] = _build_module(
        "subframeMountStiffness",
        [
            {"category": "前悬架", "suspensionScheme": f_scheme, "mountType": "下摆臂前安装点",
             **_index("下摆臂前安装点静刚度", "Lower Arm Front Mount", "LAFM", "N/mm")},
            {"category": "前悬架", "suspensionScheme": f_scheme, "mountType": "下摆臂后安装点",
             **_index("下摆臂后安装点静刚度", "Lower Arm Rear Mount", "LARM", "N/mm")},
            {"category": "前悬架", "suspensionScheme": f_scheme, "mountType": "转向器安装点",
             **_index("转向器安装点静刚度", "Steering Gear Mount", "SGM", "N/mm")},
            {"category": "后悬架", "suspensionScheme": r_scheme, "mountType": "上后控制臂安装点",
             **_index("上后控制臂安装点静刚度", "Upper Rear Arm Mount", "URAM", "N/mm")},
            {"category": "后悬架", "suspensionScheme": r_scheme, "mountType": "牵引臂安装点",
             **_index("牵引臂安装点静刚度", "Trailing Arm Mount", "TAM", "N/mm")},
            {"category": "后悬架", "suspensionScheme": r_scheme, "mountType": "前束臂安装点",
             **_index("前束臂安装点静刚度", "Toe Link Mount", "TLM", "N/mm")},
        ],
    )

    pt_mounts = [
        ("PT_F_01", "前动力总成", "电驱A", "左前悬置", "Left Front Mount", "LFM", True, False, 70, "操控", "设计限位", 3),
        ("PT_F_02", "前动力总成", "电驱A", "右前悬置", "Right Front Mount", "RFM", True, False, 70, "操控", "设计限位", 3),
        ("PT_F_03", "前动力总成", "电驱A", "后悬置", "Rear Mount", "RM", False, False, 60, "舒适", "设计限位", 2),
        ("PT_R_01", "后动力总成", "电驱B", "左前悬置", "Left Front Mount", "LFM", False, True, 55, "舒适", "设计限位", 2),
        ("PT_R_02", "后动力总成", "电驱B", "右前悬置", "Right Front Mount", "RFM", False, True, 55, "舒适", "设计限位", 2),
    ]
    modules["ptMountHardpoint"] = _build_module(
        "ptMountHardpoint",
        [
            {"category": cat, "ptName": pt, "code": f"HP_{code}", "name": name, "nameEn": en, "abbr": ab}
            for code, cat, pt, name, en, ab, *_ in pt_mounts
        ],
    )
    modules["ptMountInfo"] = _build_module(
        "ptMountInfo",
        [
            {
                "category": cat, "ptName": pt, "code": code, "name": name, "nameEn": en, "abbr": ab,
                "hydraulic": hyd, "bearing": brg, "linearLength": ll, "comfort": comfort,
                "designLimit": dl, "legendCount": lc,
            }
            for code, cat, pt, name, en, ab, hyd, brg, ll, comfort, dl, lc in pt_mounts
        ],
    )
    modules["ptMountStiffness"] = _build_module(
        "ptMountStiffness",
        [
            {"ptName": pt, "mountName": name, "label": label, "directionNote": "X/Y/Z"}
            for _, _, pt, name, *_ in pt_mounts
            for label in ("静刚度", "动刚度")
        ],
        labels={"静刚度": "静刚度", "动刚度": "动刚度"},
    )
    modules["ptMountParam"] = _build_module(
        "ptMountParam",
        [
            {"ptName": pt, "mountName": name, "paramType": ptype, "indexName": idx_name,
             "englishName": en, "englishAbbr": ab, "unit": unit}
            for _, _, pt, name, *_ in pt_mounts[:3]
            for ptype, idx_name, en, ab, unit in [
                ("限位", "限位行程", "Bump Stop Travel", "BST", "mm"),
                ("预载", "预载力", "Preload Force", "PLF", "N"),
                ("线性段", "线性段起点", "Linear Range Start", "LRS", "mm"),
                ("液压参数", "损失角", "Loss Angle", "LA", "°"),
            ]
        ],
    )
    modules["ptMountHydraulic"] = _build_module(
        "ptMountHydraulic",
        [
            {"ptName": pt, "mountName": name, "amplitude": amp, "frequency": f1, "frequency2": f2}
            for pt, name in (("前动力总成", "左前悬置"), ("前动力总成", "右前悬置"))
            for amp, f1, f2 in [("0.1", "5", "20"), ("0.5", "10", "30"), ("1.0", "15", "40")]
        ],
    )

    modules["spring"] = _build_module(
        "spring",
        [
            {"springType": "空簧", "metric": "单腔刚度（沿减振器轴线）", "unit": "N/mm"},
            {"springType": "空簧", "metric": "双腔刚度（沿减振器轴线）", "unit": "N/mm"},
            {"springType": "螺簧", "metric": "螺旋弹簧刚度（沿减振器轴线）", "unit": "N/mm"},
            {"springType": "螺簧", "metric": "自由长度", "unit": "mm"},
        ],
    )
    modules["stabilizer"] = _build_module(
        "stabilizer",
        [
            {"optionType": "普通稳定杆", "metric": "稳定杆直径", "unit": "mm"},
            {"optionType": "普通稳定杆", "metric": "稳定杆线刚度（带衬套）", "unit": "N/mm"},
            {"optionType": "普通稳定杆", "metric": "衬套径向刚度（X/Y）", "unit": "N/mm"},
            {"optionType": "普通稳定杆", "metric": "衬套轴向扭转刚度（Tz）", "unit": "N·m/°"},
        ],
    )
    modules["bumpStop"] = _build_module(
        "bumpStop",
        [
            {"block": block, "gradientName": gname, "metric": metric}
            for block in ("front", "rear")
            for gname, metric in [
                ("自由长度", "自由长度"), ("缓冲体间隙", "缓冲体间隙"), ("点位1", "前点"),
                ("点位2", "中点"), ("点位3", "截止点"),
            ]
        ],
        labels={"front": "前缓冲体", "rear": "后缓冲体"},
    )
    speeds = ["0.052", "0.131", "0.262", "0.393", "0.524", "1.048", "1.5", "2.0", "3.0"]
    modules["damperCell"] = _build_module(
        "damperCell",
        [
            {"damperType": dtype, "block": block, "rowKey": rk, "columnKey": spd}
            for dtype in ("普通减振器", "云辇C")
            for block in ("front", "rear")
            for rk in ("复原", "压缩")
            for spd in speeds
        ],
        labels={"front": "前减振器", "rear": "后减振器"},
    )
    modules["damperRow"] = _build_module(
        "damperRow",
        [
            {"damperType": dtype, "block": block, "rowKey": rk, "metric": "阻尼力", "sub": rk, "speedFixed": True}
            for dtype in ("普通减振器", "云辇C")
            for block in ("front", "rear")
            for rk in ("复原", "压缩")
        ],
        labels={"front": "前减振器", "rear": "后减振器"},
    )
    modules["tire"] = _build_module(
        "tire",
        [
            {"position": "前轮", "name": "245/45 R19", "rimDiameter": 19, "tireWidth": 245, "aspectRatio": 45, "speedLoadIndex": "98W"},
            {"position": "后轮", "name": "275/40 R19", "rimDiameter": 19, "tireWidth": 275, "aspectRatio": 40, "speedLoadIndex": "101W"},
        ],
    )
    modules["steeringColumn"] = _build_module(
        "steeringColumn", [{"columnName": "C-EPS"}, {"columnName": "DP-EPS"}]
    )
    modules["steeringTarget"] = _build_module(
        "steeringTarget", [{"rowIndex": i} for i in range(1, 9)]
    )
    modules["rearSteeringTarget"] = _build_module(
        "rearSteeringTarget", [{"sortOrder": i} for i in range(1, 5)]
    )

    tabs = {
        "suspension": [
            {
                "key": f"suspension|前悬架|{f_scheme}",
                "label": f"前悬架 · {f_scheme}",
                "category": "前悬架",
                "scheme": f_scheme,
                "blocks": [
                    {"blockKey": "structureImage", "blockName": "结构示意图"},
                    {"blockKey": "hardpoint", "blockName": "基础硬点"},
                    {"blockKey": "bushing", "blockName": "衬套目标"},
                    {"blockKey": "ballJointTorque", "blockName": "球头工作力矩"},
                    {"blockKey": "structuralStiffness", "blockName": "结构件刚度"},
                    {"blockKey": "subframeMountStiffness", "blockName": "副车架安装点刚度"},
                ],
            },
            {
                "key": f"suspension|后悬架|{r_scheme}",
                "label": f"后悬架 · {r_scheme}",
                "category": "后悬架",
                "scheme": r_scheme,
                "blocks": [
                    {"blockKey": "structureImage", "blockName": "结构示意图"},
                    {"blockKey": "hardpoint", "blockName": "基础硬点"},
                    {"blockKey": "bushing", "blockName": "衬套目标"},
                    {"blockKey": "ballJointTorque", "blockName": "球头工作力矩"},
                    {"blockKey": "structuralStiffness", "blockName": "结构件刚度"},
                    {"blockKey": "subframeMountStiffness", "blockName": "副车架安装点刚度"},
                ],
            },
        ],
        "powertrain": [
            {
                "key": f"powertrain|前动力总成|电驱A",
                "label": "前动力总成 · 电驱A",
                "category": "前动力总成",
                "scheme": "电驱A",
                "blocks": [
                    {"blockKey": "structureImage", "blockName": "结构示意图"},
                    {"blockKey": "ptMountHardpoint", "blockName": "悬置硬点"},
                    {"blockKey": "ptMountInfo", "blockName": "悬置目标"},
                ],
            },
            {
                "key": "powertrain|后动力总成|电驱B",
                "label": "后动力总成 · 电驱B",
                "category": "后动力总成",
                "scheme": "电驱B",
                "blocks": [
                    {"blockKey": "structureImage", "blockName": "结构示意图"},
                    {"blockKey": "ptMountHardpoint", "blockName": "悬置硬点"},
                    {"blockKey": "ptMountInfo", "blockName": "悬置目标"},
                ],
            },
        ],
    }

    return {
        "platformId": 1,
        "platformName": "示例平台A",
        "platformType": "纯电平台",
        "hasHighLow": True,
        "tabs": tabs,
        "modules": modules,
    }


def build_platform_b() -> dict:
    f_scheme = "双叉臂"
    r_scheme = "五连杆"
    modules: dict[str, dict] = {}
    modules["suspension"] = _build_module(
        "suspension",
        [
            _suspension("前悬架", "双叉臂", f_scheme, "1600"),
            _suspension("后悬架", "多连杆", r_scheme, "1640"),
        ],
    )
    modules["powertrain"] = _build_module(
        "powertrain", [_pt("前动力总成", "混动总成C", "插电混动", "四点式")]
    )
    modules["damper"] = _build_module(
        "damper", [{"damperType": "普通减振器"}, {"damperType": "云辇P"}]
    )
    modules["kc"] = _build_module(
        "kc",
        [
            {"section": "K", "condition": "平行跳动", **_index("前束变化", "Toe Change", "TOE", "°", isDefaultCondition=True)},
            {"section": "K", "condition": "平行跳动", **_index("外倾变化", "Camber Change", "CAM", "°", isDefaultCondition=True)},
            {"section": "K", "condition": "平行跳动", **_index("轮心处悬架刚度", "Wheel Center Rate", "WCR", "N/mm", isDefaultCondition=True)},
            {"section": "K", "condition": "侧倾运动", **_index("侧倾转向", "Roll Steer", "RST", "°", isDefaultCondition=False)},
            {"section": "C", "condition": "侧向力加载（同向）", **_index("侧向力转向", "Lateral Force Steer", "LFS", "°", isDefaultCondition=True)},
            {"section": "C", "condition": "轮心侧向柔度", "englishName": "Lateral Compliance", "englishAbbr": "LC", "unit": "mm/kN", "isDefaultCondition": True},
        ],
        columns={"front": [f"前悬架|{f_scheme}"], "rear": [f"后悬架|{r_scheme}"]},
        labels={"K": "K特性", "C": "C特性"},
    )
    modules["bushing"] = _build_module(
        "bushing",
        [
            {
                "category": "前悬架", "suspensionScheme": f_scheme, "code": "BU2_F_01", "name": "下摆臂前衬套",
                "nameEn": "Lower Arm Front Bushing", "abbr": "LAFB", "supplier": "供应商C",
                "hydraulic": False, "bearing": True, "linearLength": 62, "comfort": "舒适",
                "designLimit": "设计限位", "legendCount": 3,
            },
            {
                "category": "后悬架", "suspensionScheme": r_scheme, "code": "BU2_R_01", "name": "后副车架前衬套",
                "nameEn": "Rear Subframe Front Bushing", "abbr": "RSFB", "supplier": "供应商C",
                "hydraulic": True, "bearing": False, "linearLength": 80, "comfort": "操控",
                "designLimit": "设计限位", "legendCount": 4,
            },
        ],
        columns=BUSHING_COLUMNS,
    )
    b2_codes = [("BU2_F_01", "下摆臂前衬套"), ("BU2_R_01", "后副车架前衬套")]
    modules["bushingStiffness"] = _build_module(
        "bushingStiffness",
        [
            {"bushingCode": code, "bushingName": name, "label": label, "directionNote": "X/Y/Z/TX/TY/TZ"}
            for code, name in b2_codes
            for label in ("静刚度", "动刚度")
        ],
        columns=BUSHING_STIFFNESS_COLUMNS,
        labels={"静刚度": "静刚度", "动刚度": "动刚度"},
    )
    modules["bushingParam"] = _build_module(
        "bushingParam",
        [
            {"bushingCode": code, "bushingName": name, "paramType": ptype, "indexName": idx_name,
             "englishName": en, "englishAbbr": ab, "unit": unit}
            for code, name in b2_codes
            for ptype, idx_name, en, ab, unit in [
                ("限位", "限位行程", "Bump Stop Travel", "BST", "mm"),
                ("预载", "预载力", "Preload Force", "PLF", "N"),
                ("线性段", "线性段起点", "Linear Range Start", "LRS", "mm"),
                ("线性段", "线性段终点", "Linear Range End", "LRE", "mm"),
            ]
        ],
        columns=BUSHING_PARAM_COLUMNS,
    )
    modules["bushingHydraulic"] = _build_module(
        "bushingHydraulic",
        [
            {"bushingCode": "BU2_R_01", "bushingName": "后副车架前衬套", "amplitude": amp, "frequency": f1, "frequency2": f2}
            for amp, f1, f2 in [("0.1", "5", "20"), ("0.5", "10", "30"), ("1.0", "15", "40")]
        ],
        columns=BUSHING_HYDRAULIC_COLUMNS,
    )
    modules["tire"] = _build_module(
        "tire",
        [
            {"position": "前轮", "name": "235/50 R19", "rimDiameter": 19, "tireWidth": 235, "aspectRatio": 50, "speedLoadIndex": "99V"},
            {"position": "后轮", "name": "255/45 R19", "rimDiameter": 19, "tireWidth": 255, "aspectRatio": 45, "speedLoadIndex": "100V"},
        ],
    )
    modules["steeringColumn"] = _build_module("steeringColumn", [{"columnName": "C-EPS"}])
    # 固定 35 个模块，无数据的模块也占位（rowCount=0）
    for key in MODULE_NAMES:
        if key not in modules:
            modules[key] = _build_module(key, [])

    tabs = {
        "suspension": [
            {
                "key": f"suspension|前悬架|{f_scheme}", "label": f"前悬架 · {f_scheme}",
                "category": "前悬架", "scheme": f_scheme,
                "blocks": [
                    {"blockKey": "structureImage", "blockName": "结构示意图"},
                    {"blockKey": "hardpoint", "blockName": "基础硬点"},
                    {"blockKey": "bushing", "blockName": "衬套目标"},
                    {"blockKey": "ballJointTorque", "blockName": "球头工作力矩"},
                    {"blockKey": "structuralStiffness", "blockName": "结构件刚度"},
                    {"blockKey": "subframeMountStiffness", "blockName": "副车架安装点刚度"},
                ],
            },
            {
                "key": f"suspension|后悬架|{r_scheme}", "label": f"后悬架 · {r_scheme}",
                "category": "后悬架", "scheme": r_scheme,
                "blocks": [
                    {"blockKey": "structureImage", "blockName": "结构示意图"},
                    {"blockKey": "hardpoint", "blockName": "基础硬点"},
                    {"blockKey": "bushing", "blockName": "衬套目标"},
                    {"blockKey": "ballJointTorque", "blockName": "球头工作力矩"},
                    {"blockKey": "structuralStiffness", "blockName": "结构件刚度"},
                    {"blockKey": "subframeMountStiffness", "blockName": "副车架安装点刚度"},
                ],
            },
        ],
        "powertrain": [
            {
                "key": "powertrain|前动力总成|混动总成C", "label": "前动力总成 · 混动总成C",
                "category": "前动力总成", "scheme": "混动总成C",
                "blocks": [
                    {"blockKey": "structureImage", "blockName": "结构示意图"},
                    {"blockKey": "ptMountHardpoint", "blockName": "悬置硬点"},
                    {"blockKey": "ptMountInfo", "blockName": "悬置目标"},
                ],
            }
        ],
    }
    return {
        "platformId": 2,
        "platformName": "示例平台B",
        "platformType": "混动平台",
        "hasHighLow": False,
        "tabs": tabs,
        "modules": modules,
    }


def _sections_summary(module: dict) -> list[dict]:
    return [{"key": s["key"], "label": s["label"], "rowCount": s["rowCount"]} for s in module["sections"]]


def build_fixture() -> dict:
    a = build_platform_a()
    b = build_platform_b()
    details = {}
    for p in (a, b):
        # 文档要求模块的 sections 带 rows；这里保持与接口示例一致
        details[str(p["platformId"])] = p
    platform_list = [
        {
            "platformId": a["platformId"],
            "platformName": a["platformName"],
            "platformType": a["platformType"],
            "hasHighLow": a["hasHighLow"],
            "suspensionRowCount": a["modules"]["suspension"]["rowCount"],
            "powertrainRowCount": a["modules"]["powertrain"]["rowCount"],
            "suspensionSchemes": ["前悬架 · 单球头麦弗逊", "后悬架 · 上单下双球头双横臂"],
            "powertrainSchemes": ["前动力总成 · 电驱A", "后动力总成 · 电驱B"],
        },
        {
            "platformId": b["platformId"],
            "platformName": b["platformName"],
            "platformType": b["platformType"],
            "hasHighLow": b["hasHighLow"],
            "suspensionRowCount": b["modules"]["suspension"]["rowCount"],
            "powertrainRowCount": b["modules"]["powertrain"]["rowCount"],
            "suspensionSchemes": ["前悬架 · 双叉臂", "后悬架 · 五连杆"],
            "powertrainSchemes": ["前动力总成 · 混动总成C"],
        },
    ]
    return {
        "code": 200,
        "data": {
            "schemaVersion": "2.0",
            "generatedAt": "2026-12-14 16:10:48",
            "platformCount": len(platform_list),
            "platformList": platform_list,
            "platformDetails": details,
        },
    }


if __name__ == "__main__":
    data = build_fixture()
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written {OUT} ({OUT.stat().st_size} bytes)")
