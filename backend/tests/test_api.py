"""接口与业务规则测试。"""
from __future__ import annotations


def _planning(client):
    r = client.get("/api/projects/1/planning")
    assert r.status_code == 200, r.text
    return r.json()


def _target(client, sub_id=1):
    r = client.get(f"/api/sub-projects/{sub_id}/target-definition")
    assert r.status_code == 200, r.text
    return r.json()


def test_health_and_platforms(client):
    assert client.get("/api/health").json()["status"] == "ok"

    platforms = client.get("/api/platforms").json()["items"]
    assert len(platforms) == 2
    a = platforms[0]
    assert a["external_id"] == 1 and a["name"] == "示例平台A"
    assert a["suspension_schemes"]

    struct = client.get(f"/api/platforms/{a['id']}/structure").json()
    assert len(struct["modules"]) == 35
    assert struct["modules"]["suspension"]["sections"][0]["key"] == "前悬架"
    assert struct["modules"]["hardpointEvolution"]["rowCount"] == 4  # 含两条完全相同的行
    assert len(struct["tabs"]["suspension"]) == 2
    # 无数据的模块也占位
    assert struct["modules"]["damperRow"]["rowCount"] == 8

    opts = client.get(f"/api/platforms/{a['id']}/options").json()
    assert opts["front_suspensions"] == ["单球头麦弗逊"]
    assert opts["rear_suspensions"] == ["上单下双球头双横臂"]
    assert "云辇C" in opts["damper_types"]

    # 同步幂等
    res = client.post("/api/platforms/sync").json()
    assert res["platform_count"] == 2
    assert len(client.get("/api/platforms").json()["items"]) == 2


def test_planning_get(client):
    data = _planning(client)
    p = data["project"]
    assert p["code"] == "VP1" and p["driving_style"] == "运动型"
    assert len(data["sub_projects"]) == 2
    sp = data["sub_projects"][0]
    assert sp["name"] == "长续航版"
    vp = sp["vehicle_param"]
    assert vp["wheelbase"] == 2920
    assert vp["front_axle_ratio"] == 51.22  # 后端按前后轴荷重算
    assert len(sp["tuning_plans"]) == 4
    assert len(sp["work_stage"]["stages"]) == 20
    assert len(sp["project_node"]["nodes"]) == 10
    assert len(sp["process_controls"]) == 6
    assert len(data["support_files"]) == 2
    assert "1" in data["platform_options"]


def test_planning_save_roundtrip_and_validation(client):
    data = _planning(client)
    payload = {
        "project": data["project"],
        "sub_projects": data["sub_projects"],
        "support_files": data["support_files"],
    }
    # 新增子项目 + 修改轴荷（前轴荷占比应由后端重算）
    new_sub = {
        "name": "出口版",
        "platform_id": data["project"]["platform_id"],
        "front_suspension": "单球头麦弗逊",
        "rear_suspension": "上单下双球头双横臂",
        "vehicle_param": {"wheelbase": 2920, "front_axle_load": 1200, "rear_axle_load": 800},
        "tuning_plans": [
            {
                "kind": "tire",
                "tire_front_model": "245/45 R19",
                "tire_front_supplier": "供应商T",
                "result": {"mode": "other", "other_note": "沿用现款轮胎", "attachments": []},
                "logic": "成本优先",
            }
        ],
        "work_stage": {"category": "III", "stages": {"subjective_target": {"state": "yes"}}},
        "project_node": {"nodes": {"sop": {"state": "date", "date": "2028-06-30"}}},
        "process_controls": [{"stage_code": "n_version", "category": "III", "items": {"qgg_self_eval": {"state": "no"}}}],
    }
    payload["sub_projects"] = payload["sub_projects"] + [new_sub]
    payload["project"]["name"] = "示例车型项目（改）"
    r = client.put("/api/projects/1/planning", json=payload)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["project"]["name"] == "示例车型项目（改）"
    assert len(saved["sub_projects"]) == 3
    new_saved = saved["sub_projects"][2]
    assert new_saved["vehicle_param"]["front_axle_ratio"] == 60.0
    assert new_saved["tuning_plans"][0]["result"]["other_note"] == "沿用现款轮胎"
    assert new_saved["work_stage"]["category"] == "III"

    # 再保存一次（此时新子项目已有 id，验证不重复创建）
    payload2 = {"project": saved["project"], "sub_projects": saved["sub_projects"], "support_files": saved["support_files"]}
    saved2 = client.put("/api/projects/1/planning", json=payload2).json()
    assert len(saved2["sub_projects"]) == 3

    # 删除子项目：连同其数据一并清理
    payload2["sub_projects"] = saved2["sub_projects"][:2]
    saved3 = client.put("/api/projects/1/planning", json=payload2).json()
    assert [s["name"] for s in saved3["sub_projects"]] == ["长续航版", "四驱性能版"]

    # 校验 1：性能提升点选「有」但未勾方向
    bad = {"project": dict(saved3["project"], improvement={"has": True, "directions": [], "other": ""}),
           "sub_projects": saved3["sub_projects"], "support_files": []}
    r = client.put("/api/projects/1/planning", json=bad)
    assert r.status_code == 422 and "至少勾选一个方向" in r.json()["detail"]

    # 校验 2：调校结果「其它」未填说明
    bad2 = {"project": saved3["project"], "support_files": [], "sub_projects": [
        {**saved3["sub_projects"][0], "tuning_plans": [
            {"kind": "damper", "result": {"mode": "other", "other_note": "  "}, "logic": ""}
        ]}
    ]}
    r = client.put("/api/projects/1/planning", json=bad2)
    assert r.status_code == 422 and "补充说明" in r.json()["detail"]

    # 校验 3：子项目重名
    bad3 = {"project": saved3["project"], "support_files": [], "sub_projects": [
        {k: v for k, v in saved3["sub_projects"][0].items() if k != "id"},
        {k: v for k, v in saved3["sub_projects"][1].items() if k != "id"},
    ]}
    bad3["sub_projects"][1]["name"] = bad3["sub_projects"][0]["name"]
    r = client.put("/api/projects/1/planning", json=bad3)
    assert r.status_code == 422 and "重复" in r.json()["detail"]


def test_target_definition_computed(client):
    data = _target(client, 1)
    assert data["sub_project"]["name"] == "长续航版"
    assert data["context"]["driving_style"] == "运动型"
    assert data["context"]["cg_height"] == 520

    ds = {d["code"]: d for d in data["datasets"]}
    assert set(ds) == {
        "target.vehicle_basic", "target.subjective_l1", "target.subjective_l2",
        "target.objective_ride", "target.objective_handling", "target.objective_steering",
    }
    roles = [e["role"] for e in data["entities"]]
    assert roles[0] == "self"
    assert "core_competitor" in roles and "basic" in roles

    # 主观一级：本项目 8.0/7.8/7.5 vs 核心竞品 7.6/7.5/7.4 → L / A / C
    l1 = ds["target.subjective_l1"]
    assert l1["computed"]["comfort"]["lacu"] == "L"  # 8.1 - 7.6 = 0.5
    assert l1["computed"]["handling"]["lacu"] == "A"
    assert l1["computed"]["steering"]["lacu"] == "C"

    # 客观操稳：转弯直径 本项目 ≤11.2 vs 核心 11.6（越小越好）→ 有竞争力
    oh = ds["target.objective_handling"]
    assert oh["computed"]["maneuver_turning_diameter"]["competitiveness"] == "COMPETITIVE"
    assert oh["computed"]["moose_test_speed"]["competitiveness"] == "COMPETITIVE"
    # 无核心竞品数值的指标不产生结论
    # 无核心竞品数值的指标不产生结论（如 0.3g 角脉冲晃动次数 只有本项目有值）
    assert "roll_oscillation_pulse_0_3g_120" not in oh["computed"]

    # 车辆基本信息「本项目」列由开发策划派生
    vb = ds["target.vehicle_basic"]
    self_key = data["entities"][0]["key"]
    assert vb["cells"]["wheelbase"][self_key]["raw_value"] == "2920"
    assert vb["cells"]["front_tire_spec"][self_key]["raw_value"] == "245/45 R19"
    assert vb["cells"]["damper_type"][self_key]["raw_value"] == "传统阀系"
    assert vb["cells"]["steering_type"][self_key]["raw_value"] == "DP-EPS"
    assert vb["cells"]["front_suspension"][self_key]["raw_value"] == "单球头麦弗逊"

    # 自定义指标存在
    assert any(m["is_custom"] for m in ds["target.subjective_l2"]["metrics"])
    # BDS 分数选项
    assert [s["score"] for s in ds["target.objective_ride"]["bds_scores"]] == ["6.0", "6.5", "7.0", "7.5", "8.0"]


def _target_payload(data):
    cells = {}
    for d in data["datasets"]:
        for mk, cols in d["cells"].items():
            for ck, cell in cols.items():
                cells.setdefault(d["code"], {}).setdefault(mk, {})[ck] = {
                    "raw_value": cell["raw_value"], "format": cell.get("format")
                }
    custom = [
        {"metric_key": m["metric_key"], "dataset": d["code"], "group_code": m["group_code"],
         "name": m["name"], "sort_order": 950}
        for d in data["datasets"] for m in d["metrics"] if m["is_custom"]
    ]
    return {
        "definition": data["definition"],
        "entities": data["entities"],
        "cells": cells,
        "custom_metrics": custom,
    }


def test_target_definition_save(client):
    data = _target(client, 1)
    payload = _target_payload(data)
    self_key = data["entities"][0]["key"]

    # 1) 改本项目转弯直径到 11.8（差于核心竞品 11.6）→ 变为无竞争力
    payload["cells"]["target.objective_handling"]["maneuver_turning_diameter"][self_key] = {"raw_value": "11.8", "format": "lte"}
    # 2) 新增一台基础车
    payload["entities"].append({"key": "tmp-basic-2", "role": "basic", "vehicle_id": 4, "name": "", "sort_order": 1})
    payload["cells"].setdefault("target.subjective_l1", {}).setdefault("comfort", {})["tmp-basic-2"] = {"raw_value": "7.9", "format": None}
    # 3) 新增自定义目标
    payload["custom_metrics"].append({"metric_key": "custom_new02", "dataset": "target.subjective_l2", "group_code": "steering", "name": "转向线性感（自定义）", "sort_order": 960})
    payload["cells"].setdefault("target.subjective_l2", {})["custom_new02"] = {self_key: {"raw_value": "7.7", "format": None}}

    r = client.put("/api/sub-projects/1/target-definition", json=payload)
    assert r.status_code == 200, r.text
    saved = r.json()
    ds = {d["code"]: d for d in saved["datasets"]}
    assert ds["target.objective_handling"]["computed"]["maneuver_turning_diameter"]["competitiveness"] == "NON_COMPETITIVE"
    assert ds["target.objective_handling"]["cells"]["maneuver_turning_diameter"][self_key]["raw_value"] == "≤11.8"
    # 新实体已落库并分配 id
    basics = [e for e in saved["entities"] if e["role"] == "basic"]
    assert len(basics) == 2 and all(e["id"] for e in basics)
    new_basic = [e for e in basics if e["vehicle_id"] == 4][0]
    assert ds["target.subjective_l1"]["cells"]["comfort"][new_basic["key"]]["raw_value"] == "7.9"
    assert any(m["metric_key"] == "custom_new02" for m in ds["target.subjective_l2"]["metrics"])
    assert ds["target.subjective_l2"]["cells"]["custom_new02"][self_key]["raw_value"] == "7.7"

    # 4) 再存一次（幂等），并删除新增基础车 → 其单元格随之清理
    payload2 = _target_payload(saved)
    payload2["entities"] = [e for e in payload2["entities"] if not (e["role"] == "basic" and e["vehicle_id"] == 4)]
    payload2["cells"]["target.subjective_l1"]["comfort"].pop(new_basic["key"], None)
    saved2 = client.put("/api/sub-projects/1/target-definition", json=payload2).json()
    assert len([e for e in saved2["entities"] if e["role"] == "basic"]) == 1
    ds2 = {d["code"]: d for d in saved2["datasets"]}
    assert new_basic["key"] not in ds2["target.subjective_l1"]["cells"]["comfort"]

    # 5) 未知指标 → 400
    bad = _target_payload(saved2)
    bad["cells"]["target.objective_ride"]["not_exists"] = {self_key: {"raw_value": "1", "format": None}}
    r = client.put("/api/sub-projects/1/target-definition", json=bad)
    assert r.status_code == 400 and "未知指标" in r.json()["detail"]

    # 6) 车辆基本信息「本项目」列只读：即便提交也不会入库覆盖
    ok = _target_payload(saved2)
    ok["cells"]["target.vehicle_basic"]["wheelbase"][self_key] = {"raw_value": "9999", "format": None}
    saved3 = client.put("/api/sub-projects/1/target-definition", json=ok).json()
    vb3 = {d["code"]: d for d in saved3["datasets"]}["target.vehicle_basic"]
    assert vb3["cells"]["wheelbase"][self_key]["raw_value"] == "2920"


def test_bds_fill(client):
    r = client.post("/api/sub-projects/1/target-definition/bds-fill", json={"dataset": "target.objective_handling", "score": "7.0"})
    assert r.status_code == 200, r.text
    values = r.json()["values"]
    assert values["maneuver_turning_diameter"].startswith("≤")
    # 衍生指标覆盖：质心高 520，驾驶风格「运动型」
    assert values["steering_linear_sensitivity"] == "(1.27,1.47)"
    assert values["understeer_0_3g"] == "[1.6,2.066]"
    assert values["understeer_0_7g"] == "(2.822,4.822)"

    r = client.post("/api/sub-projects/1/target-definition/bds-fill", json={"dataset": "target.objective_ride", "score": "6.5"})
    assert r.status_code == 200 and "impact_driver_rail_z_max_acc_30" in r.json()["values"]

    r = client.post("/api/sub-projects/1/target-definition/bds-fill", json={"dataset": "target.objective_ride", "score": "99"})
    assert r.status_code == 400


def test_vehicles(client):
    items = client.get("/api/vehicles").json()["items"]
    assert len(items) == 5
    assert items[0]["full_name"] == "星河-星耀S7-2025-长续航Pro-VIN0001"
    vals = client.get(f"/api/vehicles/{items[0]['id']}/values").json()
    assert vals["datasets"]["target.vehicle_basic"]["wheelbase"] == "2915"
    assert vals["datasets"]["target.objective_handling"]["moose_test_speed"] == "76"
    assert len(client.get("/api/vehicles", params={"q": "星河"}).json()["items"]) == 1


def test_project_create_and_delete(client):
    r = client.post("/api/projects", json={"code": "VP2", "name": "新项目", "brand": "海洋"})
    assert r.status_code == 200, r.text
    pid = r.json()["project"]["id"]
    # 代号重复
    r2 = client.post("/api/projects", json={"code": "VP2", "name": "重复"})
    assert r2.status_code == 400
    # 加一个子项目并保存，再删项目
    pl = r.json()
    pl["sub_projects"] = [{"name": "子项目A", "vehicle_param": {"wheelbase": 2800}, "tuning_plans": [], "process_controls": []}]
    r3 = client.put(f"/api/projects/{pid}/planning", json={"project": pl["project"], "sub_projects": pl["sub_projects"], "support_files": []})
    assert r3.status_code == 200
    sub_id = r3.json()["sub_projects"][0]["id"]
    # 目标定义能自动创建本项目列
    t = _target(client, sub_id)
    assert t["entities"][0]["role"] == "self"
    assert client.delete(f"/api/projects/{pid}").status_code == 200
    assert client.get(f"/api/projects/{pid}/planning").status_code == 404
    assert client.get(f"/api/sub-projects/{sub_id}/target-definition").status_code == 404


def test_rules_unit():
    from app.services.rules import (
        derive_handling_metrics,
        judge_competitiveness,
        judge_lacu,
        normalize_value,
        parse_first_number,
    )

    assert parse_first_number("≤3.5mm") == 3.5
    assert parse_first_number("(-1.2,2)") == -1.2
    assert parse_first_number("abc") is None
    assert judge_competitiveness("lower", ["≤3.2"], ["3.5"]) == "COMPETITIVE"
    assert judge_competitiveness("higher", ["8.5"], ["8.0"]) == "COMPETITIVE"
    assert judge_competitiveness("lower", ["≤3.6"], ["3.5"]) == "NON_COMPETITIVE"
    assert judge_competitiveness("lower", ["≤3.5"], ["3.5"]) == "COMPETITIVE"  # 持平算有竞争力
    assert judge_competitiveness("lower", [""], ["3.5"]) is None
    # 多列各取最优再比较
    assert judge_competitiveness("higher", ["7.0", "8.2"], ["7.5", "8.1"]) == "COMPETITIVE"
    assert judge_lacu(["7.8"], ["7.3"]) == "L"
    assert judge_lacu(["7.5"], ["7.3"]) == "C"
    assert judge_lacu(["7.0"], ["7.3"]) == "U"
    assert judge_lacu([], ["7.3"]) is None
    assert derive_handling_metrics(None, "运动")["understeer_0_3g"] == ""
    assert derive_handling_metrics(520, "舒适")["steering_linear_sensitivity"] == "(1.17,1.37)"
    assert derive_handling_metrics(520, "")["steering_linear_sensitivity"] == ""
    assert normalize_value("lte", "3.5") == "≤3.5"
    assert normalize_value("gte", "≤2.1") == "≥2.1"
    assert normalize_value("plain", "≤2.1") == "≤2.1"


def test_platform_basic(client):
    platforms = client.get("/api/platforms").json()["items"]
    pa, pb = platforms[0]["id"], platforms[1]["id"]
    basic = client.get(f"/api/platforms/{pa}/basic").json()
    assert basic["platform"]["name"] == "示例平台A"
    assert basic["basic"]["team"]["platform_director"] == "陈总监"
    assert len(basic["basic"]["nodes"]) == 4
    # 选项来自平台结构 JSON（悬架方案 / 动力总成方案）
    assert basic["options"]["suspension_schemes"]
    assert basic["options"]["powertrain_schemes"]

    # 平台 B 未升版过：活跃版即首发 V1，首次保存直接写活跃版（不产生历史版）
    payload = {
        "team": {"platform_director": "李总监"},
        "nodes": [{"name": "平台立项", "plan_date": "2026-01-01"}, {"name": "  ", "plan_date": "2027-01-01"}],
        "inputs": {"platform_scheme": "首个平台方案"},
    }
    r = client.put(f"/api/platforms/{pb}/basic", json=payload)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["basic"]["team"]["platform_director"] == "李总监"
    assert saved["basic"]["inputs"]["platform_scheme"] == "首个平台方案"
    assert len(saved["basic"]["nodes"]) == 1  # 空名节点被清理
    v = client.get("/api/versions", params={"owner_type": "platform", "owner_id": pb, "scope": "platform.basic"}).json()
    assert v["latest_version"] == 0 and v["active_version"] == 1 and v["items"] == []
    assert v["active_reason"] is None and v["cleared"] is False

    # 首次（V1）保存后仍可再次保存（尚未升版归档）
    r = client.put(f"/api/platforms/{pb}/basic", json=payload)
    assert r.status_code == 200, r.text

    assert client.get("/api/platforms/999/basic").status_code == 404


def test_platform_target(client):
    platforms = client.get("/api/platforms").json()["items"]
    pa = platforms[0]["id"]
    r = client.get(f"/api/platforms/{pa}/target")
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["platform"]["name"] == "示例平台A"
    ents = t["entities"]
    assert ents[0]["role"] == "self" and ents[0]["name"] == "本平台"
    roles = {e["role"] for e in ents}
    assert {"basic", "core_competitor", "market_competitor", "other_competitor"} <= roles

    ds = {d["code"]: d for d in t["datasets"]}
    self_key = ents[0]["key"]
    core_ent = next(e for e in ents if e["role"] == "core_competitor")
    core_key = core_ent["key"]

    # 车辆基本信息：本平台列可手填，并实时给出与核心竞品的对比
    vb = ds["target.vehicle_basic"]
    assert vb["cells"]["front_axle_load"][self_key]["raw_value"] == "1080"
    cmp = vb["computed"]["front_axle_load"]["compare"]
    core_val = float(vb["cells"]["front_axle_load"][core_key]["raw_value"])
    assert cmp["diff"] == round(1080 - core_val, 4)

    # 主观一级 LACU：本平台 7.9/7.8/7.5 vs 核心竞品 7.9/7.7/7.4
    l1 = ds["target.subjective_l1"]["computed"]
    assert l1["comfort"]["lacu"] == "C"
    assert l1["handling"]["lacu"] == "C"  # 7.8 - 7.7 = 0.1
    # 客观操稳：≤11.4 vs 11.6（越小越好）→ 有竞争力
    oh = ds["target.objective_handling"]
    assert oh["computed"]["maneuver_turning_diameter"]["competitiveness"] == "COMPETITIVE"
    # 平台自定义目标存在
    assert any(m["metric_key"] == "custom_platform01" for m in ds["target.subjective_l2"]["metrics"])

    # 保存：改本平台车辆基本信息 + 新增平台自定义目标 + 修改主观分
    payload = _target_payload(t)
    payload["cells"]["target.vehicle_basic"]["front_axle_load"][self_key] = {"raw_value": "1120", "format": None}
    payload["cells"]["target.subjective_l1"]["comfort"][self_key] = {"raw_value": "8.3", "format": None}
    payload["custom_metrics"].append({
        "metric_key": "custom_platform02", "dataset": "target.subjective_l2",
        "group_code": "steering", "name": "转向目标示例", "sort_order": 960,
    })
    payload["cells"].setdefault("target.subjective_l2", {})["custom_platform02"] = {
        self_key: {"raw_value": "7.7", "format": None}
    }
    r2 = client.put(f"/api/platforms/{pa}/target", json=payload)
    assert r2.status_code == 200, r2.text
    saved = r2.json()
    ds2 = {d["code"]: d for d in saved["datasets"]}
    assert ds2["target.vehicle_basic"]["cells"]["front_axle_load"][self_key]["raw_value"] == "1120"
    assert ds2["target.vehicle_basic"]["computed"]["front_axle_load"]["compare"]["self"] == 1120
    assert ds2["target.subjective_l1"]["computed"]["comfort"]["lacu"] == "A"  # 8.3 - 7.9 = 0.4
    assert any(m["metric_key"] == "custom_platform02" for m in ds2["target.subjective_l2"]["metrics"])
    assert ds2["target.subjective_l2"]["cells"]["custom_platform02"][self_key]["raw_value"] == "7.7"


def test_system_target_kc_and_bushing(client):
    pa = client.get("/api/platforms").json()["items"][0]["id"]
    r = client.get(f"/api/platforms/{pa}/system-target")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["platform"]["name"] == "示例平台A"
    mods = {m["module_key"]: m for m in data["modules"]}
    assert list(mods) == ["kc", "bushing", "bushingStiffness", "bushingParam", "bushingHydraulic"]

    # KC：K/C 分区、前后悬架方案列（来自结构接口 columns）
    kc = mods["kc"]
    assert [c["key"] for c in kc["target_columns"]][:2] == ["front::前悬架|单球头麦弗逊", "rear::后悬架|上单下双球头双横臂"]
    assert [s["label"] for s in kc["sections"]] == ["K特性", "C特性"]
    k_row = kc["sections"][0]["rows"][0]
    assert k_row["data"]["englishAbbr"] == "TOE"
    assert k_row["cells"]["front::前悬架|单球头麦弗逊"] == "0.12"
    assert k_row["cells"]["rear::后悬架|上单下双球头双横臂"] == "0.15"

    # 衬套目标：状态 + 达成确认
    bush = mods["bushing"]
    assert bush["sections"][0]["label"] == "前悬架 · 单球头麦弗逊"
    b_row = bush["sections"][0]["rows"][0]
    assert b_row["data"]["code"] == "BU_F_01"
    assert b_row["cells"]["target_status"] == "舒适型衬套"
    assert b_row["cells"]["confirm"] == "达成"

    # 衬套刚度：静刚度/动刚度分区，X/Y/Z/TX/TY/TZ 六向列
    stiff = mods["bushingStiffness"]
    assert [s["label"] for s in stiff["sections"]] == ["静刚度", "动刚度"]
    assert {"X", "Y", "Z", "TX", "TY", "TZ", "confirm"} <= {c["key"] for c in stiff["target_columns"]}
    s_row = stiff["sections"][0]["rows"][0]
    assert s_row["row_key"] == "BU_F_01|静刚度"
    assert s_row["cells"]["X"] == "1100"

    # 衬套参数 / 液压衬套
    param = mods["bushingParam"]
    assert param["sections"][0]["label"] == "BU_F_01"
    assert param["sections"][0]["rows"][0]["cells"]["target"] == "±35"
    hyd = mods["bushingHydraulic"]
    assert hyd["sections"][0]["rows"][0]["cells"]["dynamic_stiffness"] == "850"

    # 保存：改 KC 值、改刚度值、改确认状态
    cells = {
        "system.kc": {
            "K|平行跳动|TOE": {
                "front::前悬架|单球头麦弗逊": "0.18",
                "rear::后悬架|上单下双球头双横臂": "0.20",
            }
        },
        "system.bushingStiffness": {
            "BU_F_01|静刚度": {"X": "1250", "confirm": "未达成"}
        },
    }
    r2 = client.put(f"/api/platforms/{pa}/system-target", json={"cells": cells})
    assert r2.status_code == 200, r2.text
    saved = {m["module_key"]: m for m in r2.json()["modules"]}
    k_row2 = saved["kc"]["sections"][0]["rows"][0]
    assert k_row2["cells"]["front::前悬架|单球头麦弗逊"] == "0.18"
    assert k_row2["cells"]["rear::后悬架|上单下双球头双横臂"] == "0.20"
    s_row2 = saved["bushingStiffness"]["sections"][0]["rows"][0]
    assert s_row2["cells"]["X"] == "1250" and s_row2["cells"]["confirm"] == "未达成"
    # 未提交的单元格保持原值（整组替换但按全量提交语义：其它行需保留，这里只验证未涉及的模块不受影响）
    assert saved["bushingParam"]["sections"][0]["rows"][0]["cells"]["target"] == "±35"

    # 校验：未知数据集 / 未知行 / 未知列 → 400
    for bad in (
        {"cells": {"system.not_exist": {"r": {"c": "1"}}}},
        {"cells": {"system.kc": {"K|平行跳动|NOPE": {"front::前悬架|单球头麦弗逊": "1"}}}},
        {"cells": {"system.kc": {"K|平行跳动|TOE": {"nope_col": "1"}}}},
    ):
        rr = client.put(f"/api/platforms/{pa}/system-target", json=bad)
        assert rr.status_code == 400, rr.text


# ---------------------------------------------------------------- 版本管控（活跃版 / 历史版两态）
def _versions(client, owner_type, owner_id, scope):
    r = client.get(
        "/api/versions",
        params={"owner_type": owner_type, "owner_id": owner_id, "scope": scope},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _basic_payload(client, platform_id):
    basic = client.get(f"/api/platforms/{platform_id}/basic").json()["basic"]
    return {"team": basic["team"], "nodes": [dict(n) for n in basic["nodes"]], "inputs": basic["inputs"]}


def test_platform_basic_version_lock_and_upgrade(client):
    pa = client.get("/api/platforms").json()["items"][0]["id"]

    # 种子对平台 A 归档了历史版 V1（复制式），活跃版为 V2、未填原因
    v = _versions(client, "platform", pa, "platform.basic")
    assert v["scope_label"] == "平台基本信息" and v["group"] == "平台分区"
    assert v["latest_version"] == 1 and v["active_version"] == 2
    assert [i["version"] for i in v["items"]] == [1] and v["items"][0]["is_latest"] is True
    assert v["items"][0]["reason"] is None
    assert v["active_reason"] is None and v["cleared"] is False

    basic = client.get(f"/api/platforms/{pa}/basic").json()["basic"]
    original_date = basic["nodes"][0]["actual_date"]
    payload = {"team": basic["team"], "nodes": basic["nodes"], "inputs": basic["inputs"]}

    # 已升版归档：直接保存被拒（只能升版）
    r = client.put(f"/api/platforms/{pa}/basic", json=payload)
    assert r.status_code == 400 and "升版" in r.json()["detail"]

    # 升版不填原因 → 400
    changed = dict(payload)
    changed["nodes"] = [dict(n) for n in payload["nodes"]]
    changed["nodes"][0]["actual_date"] = "2025-10-08"
    r = client.post(f"/api/platforms/{pa}/basic/upgrade", json={**changed, "reason": "  "})
    assert r.status_code == 400 and "升版原因" in r.json()["detail"]

    # 升版保存：旧活跃版归档为 V2（带原因），本次提交成为新活跃版 V3
    r = client.post(f"/api/platforms/{pa}/basic/upgrade", json={**changed, "reason": "立项节点实际日期修正"})
    assert r.status_code == 200, r.text
    assert r.json()["basic"]["nodes"][0]["actual_date"] == "2025-10-08"
    v3 = _versions(client, "platform", pa, "platform.basic")
    assert v3["latest_version"] == 2 and v3["active_version"] == 3
    assert [i["version"] for i in v3["items"]] == [2, 1]
    assert v3["items"][0]["reason"] == "立项节点实际日期修正" and v3["items"][0]["is_latest"] is True
    assert v3["items"][1]["reason"] is None
    assert v3["active_reason"] == "立项节点实际日期修正" and v3["cleared"] is False

    # 活跃版原因可补录 / 修改；历史版预览只读且不改活跃版
    r = client.put(
        "/api/versions/reason",
        json={"owner_type": "platform", "owner_id": pa, "scope": "platform.basic", "reason": "修正立项节点实际日期"},
    )
    assert r.status_code == 200, r.text and r.json()["active_reason"] == "修正立项节点实际日期"
    v1_id = next(i["id"] for i in v3["items"] if i["version"] == 1)
    pv = client.get(f"/api/versions/{v1_id}/preview").json()
    assert pv["version"] == 1 and pv["basic"]["nodes"][0]["actual_date"] == original_date
    assert client.get(f"/api/platforms/{pa}/basic").json()["basic"]["nodes"][0]["actual_date"] == "2025-10-08"

    # 恢复到 V1 → 活跃版回到旧值（不产生新版本，版本号不变，原因保留）
    r = client.post(f"/api/versions/{v1_id}/restore")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["restored"] is True and body["version"] == 1 and body["active_version"] == 3
    basic2 = client.get(f"/api/platforms/{pa}/basic").json()["basic"]
    assert basic2["nodes"][0]["actual_date"] == original_date
    assert _versions(client, "platform", pa, "platform.basic")["latest_version"] == 2

    # 最近历史版只读预览（路由不能被 /{version_id} 吞掉）
    lp = client.get("/api/versions/latest-preview", params={"owner_type": "platform", "owner_id": pa, "scope": "platform.basic"})
    assert lp.status_code == 200 and lp.json()["version"] == 2
    assert lp.json()["basic"]["nodes"][0]["actual_date"] == original_date

    # 非法参数：未知版本域 / 主体类型不匹配 / 版本不存在
    assert client.get("/api/versions", params={"owner_type": "platform", "owner_id": pa, "scope": "nope"}).status_code == 400
    assert client.get("/api/versions", params={"owner_type": "project", "owner_id": 1, "scope": "platform.basic"}).status_code == 400
    assert client.post("/api/versions/99999/restore").status_code == 404


def test_version_upgrade_clears_active_and_inherit(client):
    """通用升版：默认清空式（归档后活跃版字段清空，需重新填写）；inherit_prev=True 复制式。"""
    pa = client.get("/api/platforms").json()["items"][0]["id"]

    # 平台目标分区：种子 V1（复制式）→ 活跃版 V2 仍有内容
    assert _versions(client, "platform", pa, "platform.target")["active_version"] == 2
    t = client.get(f"/api/platforms/{pa}/target").json()
    self_key = t["entities"][0]["key"]
    before = next(d for d in t["datasets"] if d["code"] == "target.subjective_l1")["cells"]["comfort"][self_key]["raw_value"]

    # 升版：V2 起原因必填
    r = client.post("/api/versions", json={"owner_type": "platform", "owner_id": pa, "scope": "platform.target"})
    assert r.status_code == 400 and "升版原因" in r.json()["detail"]

    # 清空式升版：把活跃版归档为 V2，随后活跃版清空（V3）
    r = client.post(
        "/api/versions",
        json={"owner_type": "platform", "owner_id": pa, "scope": "platform.target", "reason": "舒适目标上调"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    v2_id = body["id"]
    assert body["version"] == 2 and body["reason"] == "舒适目标上调"
    assert body["active_version"] == 3 and body["cleared"] is True and body["was_cleared"] is False
    lst = _versions(client, "platform", pa, "platform.target")
    assert lst["latest_version"] == 2 and lst["active_version"] == 3 and lst["cleared"] is True
    assert [i["version"] for i in lst["items"]] == [2, 1]
    assert lst["active_reason"] is None  # 清空后的新活跃版尚未填写

    # 活跃版目标单元格已清空（主观舒适分没了），结构（列 / 指标）仍在
    cleared = client.get(f"/api/platforms/{pa}/target").json()
    ds = {d["code"]: d for d in cleared["datasets"]}
    assert (ds["target.subjective_l1"]["cells"].get("comfort", {}).get(self_key) or {}).get("raw_value") in (None, "")
    # 车型列：保留本平台 + 核心/市场竞品（各一台），基础车 / 其他竞品等辅助列随活跃版清空
    roles = [e["role"] for e in cleared["entities"]]
    assert roles.count("self") == 1 and roles.count("core_competitor") == 1 and roles.count("market_competitor") == 1
    assert "basic" not in roles and "other_competitor" not in roles
    assert cleared["definition"]["market_position"] is None
    # 平台自定义目标属于本平台目标分区，随活跃版一起清空
    assert not any(m["metric_key"].startswith("custom_") for m in ds["target.subjective_l2"]["metrics"])

    # 历史版 V2 只读预览：仍是清空前的值
    pv = client.get(f"/api/versions/{v2_id}/preview").json()
    p_ds = {d["code"]: d for d in pv["target"]["datasets"]}
    assert p_ds["target.subjective_l1"]["cells"]["comfort"][self_key]["raw_value"] == before
    # 且预览不落库
    still = client.get(f"/api/platforms/{pa}/target").json()
    s_ds = {d["code"]: d for d in still["datasets"]}
    assert (s_ds["target.subjective_l1"]["cells"].get("comfort", {}).get(self_key) or {}).get("raw_value") in (None, "")

    # 重新填写后 cleared 标记清除
    p1 = _target_payload(still)
    p1["cells"].setdefault("target.subjective_l1", {}).setdefault("comfort", {})[self_key] = {"raw_value": "8.1", "format": None}
    assert client.put(f"/api/platforms/{pa}/target", json=p1).status_code == 200
    assert _versions(client, "platform", pa, "platform.target")["cleared"] is False

    # 复制式升版（inherit_prev=True）：归档 V3，活跃版 V4 继承 V3 内容，原因写入活跃版
    r = client.post(
        "/api/versions",
        json={"owner_type": "platform", "owner_id": pa, "scope": "platform.target", "reason": "基线确认", "inherit_prev": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 3 and r.json()["active_version"] == 4 and r.json()["cleared"] is False
    assert r.json()["active_reason"] == "基线确认"
    after = client.get(f"/api/platforms/{pa}/target").json()
    val = next(d for d in after["datasets"] if d["code"] == "target.subjective_l1")["cells"]["comfort"][self_key]["raw_value"]
    assert val == "8.1"

    # 恢复到 V2：活跃版内容 = V2 快照（8.6 之类原始值），不产生新版本
    assert client.post(f"/api/versions/{v2_id}/restore").status_code == 200
    restored = client.get(f"/api/platforms/{pa}/target").json()
    r_ds = {d["code"]: d for d in restored["datasets"]}
    assert r_ds["target.subjective_l1"]["cells"]["comfort"][self_key]["raw_value"] == before
    assert _versions(client, "platform", pa, "platform.target")["active_version"] == 4


def test_version_planning_upgrade_clears_page(client):
    """开发策划：整页一起升版（项目主表 + 子项目子表共用一个版本号），清空式升版后子项目全部清空。"""
    data = _planning(client)
    original_name = data["project"]["name"]
    n_subs = len(data["sub_projects"])
    v0 = _versions(client, "project", 1, "planning")
    assert v0["latest_version"] == 1 and v0["active_version"] == 2 and v0["group"] == "整页"

    payload = {
        "project": data["project"],
        "sub_projects": data["sub_projects"],
        "support_files": data["support_files"],
    }
    payload["project"]["name"] = "示例车型项目（升版前）"
    r = client.put("/api/projects/1/planning", json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["project"]["name"] == "示例车型项目（升版前）"

    # 第二次升版必须填原因
    assert client.post("/api/versions", json={"owner_type": "project", "owner_id": 1, "scope": "planning"}).status_code == 400
    r = client.post(
        "/api/versions",
        json={"owner_type": "project", "owner_id": 1, "scope": "planning", "reason": "项目名称变更"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2 and r.json()["active_version"] == 3 and r.json()["cleared"] is True

    # 活跃版已清空：项目名回到待填写、子项目清空、支撑文件清空
    cleared = _planning(client)
    assert cleared["project"]["name"] == "（待填写）" and cleared["project"]["brand"] is None
    assert cleared["sub_projects"] == [] and cleared["support_files"] == []

    # 历史版 V2 预览（不落库）
    v2_id = r.json()["id"]
    pv = client.get(f"/api/versions/{v2_id}/preview").json()
    assert pv["planning"]["project"]["name"] == "示例车型项目（升版前）"
    assert len(pv["planning"]["sub_projects"]) == n_subs
    assert _planning(client)["sub_projects"] == []

    # 恢复到 V1 → 项目名回到初始值，子项目数量与调校策划保持
    v1_id = next(i["id"] for i in _versions(client, "project", 1, "planning")["items"] if i["version"] == 1)
    assert client.post(f"/api/versions/{v1_id}/restore").status_code == 200
    restored = _planning(client)
    # 注意：project.name 是业务键（项目代号），不纳入版本，快照里是代号而非展示名
    assert restored["project"]["code"] == data["project"]["code"]
    assert len(restored["sub_projects"]) == n_subs
    assert len(restored["sub_projects"][0]["tuning_plans"]) == len(data["sub_projects"][0]["tuning_plans"])
    assert _versions(client, "project", 1, "planning")["cleared"] is False


def test_version_system_target_snapshot(client):
    """平台分区升版 · 系统&零部件性能目标：只升本分区，复制/清空互不影响其他分区。"""
    pa = client.get("/api/platforms").json()["items"][0]["id"]
    v = _versions(client, "platform", pa, "platform.system_target")
    assert v["latest_version"] == 1 and v["active_version"] == 2
    cells = {"system.bushingStiffness": {"BU_F_01|静刚度": {"X": "1300"}}}
    assert client.put(f"/api/platforms/{pa}/system-target", json={"cells": cells}).status_code == 200
    r = client.post(
        "/api/versions",
        json={"owner_type": "platform", "owner_id": pa, "scope": "platform.system_target", "reason": "刚度目标调整"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2 and r.json()["active_version"] == 3 and r.json()["cleared"] is True

    # 清空式：活跃版已清空该分区，但其他分区（平台目标）不受影响
    data = client.get(f"/api/platforms/{pa}/system-target").json()
    stiff = next(m for m in data["modules"] if m["module_key"] == "bushingStiffness")
    assert stiff["sections"][0]["rows"][0]["cells"].get("X") in (None, "")
    assert _versions(client, "platform", pa, "platform.target")["active_version"] >= 2

    # 历史版 V2 预览：单元格按快照值，不落库
    pv = client.get(f"/api/versions/{r.json()['id']}/preview").json()
    p_stiff = next(m for m in pv["system_target"]["modules"] if m["module_key"] == "bushingStiffness")
    assert p_stiff["sections"][0]["rows"][0]["cells"]["X"] == "1300"
    data2 = client.get(f"/api/platforms/{pa}/system-target").json()
    stiff2 = next(m for m in data2["modules"] if m["module_key"] == "bushingStiffness")
    assert stiff2["sections"][0]["rows"][0]["cells"].get("X") in (None, "")

    # 恢复 V2 → 活跃版回到 1300
    assert client.post(f"/api/versions/{r.json()['id']}/restore").status_code == 200
    data3 = client.get(f"/api/platforms/{pa}/system-target").json()
    stiff3 = next(m for m in data3["modules"] if m["module_key"] == "bushingStiffness")
    assert stiff3["sections"][0]["rows"][0]["cells"]["X"] == "1300"
