"""接口与业务流测试（v2）：页面回归 + 版本线/审批/引用/权限/乐观锁/通知/审计。"""
from __future__ import annotations

ADMIN = {"X-User-Id": "admin"}
EDITOR = {"X-User-Id": "editor"}
APPROVER = {"X-User-Id": "approver"}
VIEWER = {"X-User-Id": "viewer"}


# ---------------------------------------------------------------- helpers
def _platforms(client):
    r = client.get("/api/platforms")
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _platform_by_ext(client, ext: int):
    return next(p for p in _platforms(client) if p["external_id"] == ext)


def _project(client):
    r = client.get("/api/projects")
    assert r.status_code == 200, r.text
    return r.json()["items"][0]


def _planning(client, pid=None, headers=None):
    pid = pid or _project(client)["id"]
    r = client.get(f"/api/projects/{pid}/planning", headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


def _sub(client, name="长续航版"):
    return next(s for s in _planning(client)["sub_projects"] if s["name"] == name)


def _target(client, sub_id, headers=None, revision_id=None):
    params = {"revision_id": revision_id} if revision_id else {}
    r = client.get(f"/api/sub-projects/{sub_id}/target-definition", params=params, headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


def _revisions(client, scope_type, scope_id, headers=None):
    r = client.get(
        "/api/revisions",
        params={"scope_type": scope_type, "scope_id": scope_id},
        headers=headers or {},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _users(client):
    return {u["employee_no"]: u for u in client.get("/api/users").json()["items"]}


def _target_payload(data):
    cells = {}
    for d in data["datasets"]:
        for mk, cols in d["cells"].items():
            for ck, cell in cols.items():
                cells.setdefault(d["code"], {}).setdefault(mk, {})[ck] = {
                    "raw_value": cell["raw_value"],
                    "format": cell.get("format"),
                }
    custom = [
        {
            "metric_key": m["metric_key"],
            "dataset": d["code"],
            "group_code": m["group_code"],
            "name": m["name"],
            "sort_order": 950,
        }
        for d in data["datasets"]
        for m in d["metrics"]
        if m["is_custom"]
    ]
    return {
        "definition": data["definition"],
        "entities": data["entities"],
        "cells": cells,
        "custom_metrics": custom,
    }


# ---------------------------------------------------------------- 基础与结构
def test_health_and_platforms(client):
    assert client.get("/api/health").json()["status"] == "ok"

    platforms = _platforms(client)
    assert len(platforms) == 2
    a = platforms[0]
    assert a["external_id"] == 1 and a["name"] == "示例平台A"
    assert a["suspension_schemes"]

    struct = client.get(f"/api/platforms/{a['id']}/structure").json()
    assert len(struct["modules"]) == 35
    assert struct["modules"]["suspension"]["sections"][0]["key"] == "前悬架"
    assert struct["modules"]["hardpointEvolution"]["rowCount"] == 4  # 含两条完全相同的行
    assert len(struct["tabs"]["suspension"]) == 2
    assert struct["modules"]["damperRow"]["rowCount"] == 8

    opts = client.get(f"/api/platforms/{a['id']}/options").json()
    assert opts["front_suspensions"] == ["单球头麦弗逊"]
    assert opts["rear_suspensions"] == ["上单下双球头双横臂"]
    assert "云辇C" in opts["damper_types"]

    res = client.post("/api/platforms/sync").json()
    assert res["platform_count"] == 2
    assert len(_platforms(client)) == 2


def test_users_and_meta(client):
    users = _users(client)
    assert set(users) == {"admin", "editor", "approver", "viewer"}
    assert users["admin"]["is_admin"] is True
    meta = client.get("/api/meta").json()
    assert len(meta["target"]["datasets"]) == 6
    assert [m["module_key"] for m in meta["system_modules"]] == [
        "kc",
        "bushing",
        "bushingStiffness",
        "bushingParam",
        "bushingHydraulic",
    ]
    assert "development_planning" in meta["page_recipes"]


# ---------------------------------------------------------------- 开发策划
def test_planning_get(client):
    data = _planning(client)
    p = data["project"]
    assert p["code"] == "VP1" and p["driving_style"] == "运动型"
    assert data["rev_no"] == 2 and data["status"] == "draft"
    assert len(data["sub_projects"]) == 2
    sp = data["sub_projects"][0]
    assert sp["name"] == "长续航版"
    vp = sp["vehicle_param"]
    assert vp["wheelbase"] == 2920
    assert vp["front_axle_ratio"] == 51.22  # 后端按前后轴荷重算
    assert len(sp["tuning_plans"]) == 4
    assert sp["tuning_plans"][0]["kind"] == "damper"
    assert len(sp["work_stage"]["stages"]) == 20
    assert len(sp["project_node"]["nodes"]) == 10
    assert len(sp["process_controls"]) == 6
    assert len(data["support_files"]) == 2
    assert len(data["platform_options"]) == 2


def test_planning_save_roundtrip_and_validation(client):
    data = _planning(client)
    payload = {
        "project": data["project"],
        "sub_projects": data["sub_projects"],
        "support_files": data["support_files"],
    }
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
    r = client.put(f"/api/projects/{data['project']['id']}/planning", json=payload)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["project"]["name"] == "示例车型项目（改）"
    assert len(saved["sub_projects"]) == 3
    new_saved = saved["sub_projects"][2]
    new_sub_id = new_saved["id"]
    assert new_saved["vehicle_param"]["front_axle_ratio"] == 60.0
    assert new_saved["tuning_plans"][0]["result"]["other_note"] == "沿用现款轮胎"
    assert new_saved["work_stage"]["category"] == "III"
    assert new_saved["project_node"]["nodes"]["sop"]["date"] == "2028-06-30"
    assert new_saved["process_controls"][0]["items"]["qgg_self_eval"]["state"] == "no"

    # 新子项目版本线已可读取（空草稿）
    revs = _revisions(client, "sub_project", new_sub_id)
    assert revs["current"]["rev_no"] == 1 and revs["current"]["status"] == "draft"

    # 再保存一次（此时新子项目已有 id，验证不重复创建）
    payload2 = {"project": saved["project"], "sub_projects": saved["sub_projects"], "support_files": saved["support_files"]}
    saved2 = client.put(f"/api/projects/{data['project']['id']}/planning", json=payload2).json()
    assert len(saved2["sub_projects"]) == 3

    # 删除子项目：连同其值层与版本线一并清理
    payload2["sub_projects"] = saved2["sub_projects"][:2]
    saved3 = client.put(f"/api/projects/{data['project']['id']}/planning", json=payload2).json()
    assert [s["name"] for s in saved3["sub_projects"]] == ["长续航版", "四驱性能版"]
    assert client.get(f"/api/sub-projects/{new_sub_id}/target-definition").status_code == 404
    assert client.get("/api/revisions", params={"scope_type": "sub_project", "scope_id": new_sub_id}).status_code == 404

    # 校验 1：性能提升点选「有」但未勾方向
    bad = {
        "project": dict(saved3["project"], improvement={"has": True, "directions": [], "other": ""}),
        "sub_projects": saved3["sub_projects"],
        "support_files": [],
    }
    r = client.put(f"/api/projects/{data['project']['id']}/planning", json=bad)
    assert r.status_code == 422 and "至少勾选一个方向" in r.json()["detail"]

    # 校验 2：调校结果「其它」未填说明
    bad2 = {
        "project": saved3["project"],
        "support_files": [],
        "sub_projects": [
            {
                **saved3["sub_projects"][0],
                "tuning_plans": [{"kind": "damper", "result": {"mode": "other", "other_note": "  "}, "logic": ""}],
            }
        ],
    }
    r = client.put(f"/api/projects/{data['project']['id']}/planning", json=bad2)
    assert r.status_code == 422 and "补充说明" in r.json()["detail"]

    # 校验 3：子项目重名
    bad3 = {
        "project": saved3["project"],
        "support_files": [],
        "sub_projects": [
            {k: v for k, v in saved3["sub_projects"][0].items() if k != "id"},
            {k: v for k, v in saved3["sub_projects"][1].items() if k != "id"},
        ],
    }
    bad3["sub_projects"][1]["name"] = bad3["sub_projects"][0]["name"]
    r = client.put(f"/api/projects/{data['project']['id']}/planning", json=bad3)
    assert r.status_code == 422 and "重复" in r.json()["detail"]

    # 校验 4：未知子项目 id
    bad4 = {
        "project": saved3["project"],
        "support_files": [],
        "sub_projects": [{**saved3["sub_projects"][0], "id": "not-exists"}],
    }
    r = client.put(f"/api/projects/{data['project']['id']}/planning", json=bad4)
    assert r.status_code == 400 and "子项目不存在" in r.json()["detail"]


# ---------------------------------------------------------------- 目标定义
def test_target_definition_computed(client):
    sp = _sub(client, "长续航版")
    data = _target(client, sp["id"])
    assert data["sub_project"]["name"] == "长续航版"
    assert data["context"]["driving_style"] == "运动型"
    assert data["context"]["cg_height"] == 520
    assert data["rev_no"] == 2 and data["status"] == "draft"

    ds = {d["code"]: d for d in data["datasets"]}
    assert set(ds) == {
        "target.vehicle_basic",
        "target.subjective_l1",
        "target.subjective_l2",
        "target.objective_ride",
        "target.objective_handling",
        "target.objective_steering",
    }
    roles = [e["role"] for e in data["entities"]]
    assert roles[0] == "self"
    assert "core_competitor" in roles and "basic" in roles

    # 主观一级：本项目 8.1/7.8/7.5 vs 核心竞品 7.6/7.5/7.4 → L / A / C
    l1 = ds["target.subjective_l1"]
    assert l1["computed"]["comfort"]["lacu"] == "L"
    assert l1["computed"]["handling"]["lacu"] == "A"
    assert l1["computed"]["steering"]["lacu"] == "C"

    # 客观操稳：转弯直径 本项目 ≤11.2 vs 核心 11.6（越小越好）→ 有竞争力
    oh = ds["target.objective_handling"]
    assert oh["computed"]["maneuver_turning_diameter"]["competitiveness"] == "COMPETITIVE"
    assert oh["computed"]["moose_test_speed"]["competitiveness"] == "COMPETITIVE"
    assert "roll_oscillation_pulse_0_3g_120" not in oh["computed"]

    # 车辆基本信息「本项目」列由被引用的开发策划派生
    vb = ds["target.vehicle_basic"]
    self_key = data["entities"][0]["key"]
    assert vb["cells"]["wheelbase"][self_key]["raw_value"] == "2920"
    assert vb["cells"]["front_tire_spec"][self_key]["raw_value"] == "245/45 R19"
    assert vb["cells"]["damper_type"][self_key]["raw_value"] == "传统阀系"
    assert vb["cells"]["steering_type"][self_key]["raw_value"] == "DP-EPS"
    assert vb["cells"]["front_suspension"][self_key]["raw_value"] == "单球头麦弗逊"

    # 自定义指标存在；BDS 分数选项
    assert any(m["is_custom"] for m in ds["target.subjective_l2"]["metrics"])
    assert [s["score"] for s in ds["target.objective_ride"]["bds_scores"]] == ["6.0", "6.5", "7.0", "7.5", "8.0"]

    # 引用状态：草稿 follow_latest，已解析到开发策划已发布版 V1，未变化
    refs = data["refs"]
    assert len(refs) == 1
    assert refs[0]["ref_scope_type"] == "project" and refs[0]["mode"] == "follow_latest"
    assert refs[0]["resolved_rev_no"] == 1
    assert refs[0]["upstream_changed"] is False


def test_target_definition_save(client):
    sp = _sub(client, "长续航版")
    data = _target(client, sp["id"])
    payload = _target_payload(data)
    self_key = data["entities"][0]["key"]
    vehicles = client.get("/api/vehicles").json()["items"]
    v4 = vehicles[3]

    # 1) 改本项目转弯直径到 11.8（差于核心竞品 11.6）→ 变为无竞争力
    payload["cells"]["target.objective_handling"]["maneuver_turning_diameter"][self_key] = {
        "raw_value": "11.8",
        "format": "lte",
    }
    # 2) 新增一台基础车
    payload["entities"].append({"key": "tmp-basic-2", "role": "basic", "vehicle_id": v4["id"], "name": "", "sort_order": 1})
    payload["cells"].setdefault("target.subjective_l1", {}).setdefault("comfort", {})["tmp-basic-2"] = {
        "raw_value": "7.9",
        "format": None,
    }
    # 3) 新增自定义目标
    payload["custom_metrics"].append(
        {
            "metric_key": "custom_new02",
            "dataset": "target.subjective_l2",
            "group_code": "steering",
            "name": "转向线性感（自定义）",
            "sort_order": 960,
        }
    )
    payload["cells"].setdefault("target.subjective_l2", {})["custom_new02"] = {
        self_key: {"raw_value": "7.7", "format": None}
    }

    r = client.put(f"/api/sub-projects/{sp['id']}/target-definition", json=payload)
    assert r.status_code == 200, r.text
    saved = r.json()
    ds = {d["code"]: d for d in saved["datasets"]}
    assert ds["target.objective_handling"]["computed"]["maneuver_turning_diameter"]["competitiveness"] == "NON_COMPETITIVE"
    assert ds["target.objective_handling"]["cells"]["maneuver_turning_diameter"][self_key]["raw_value"] == "≤11.8"
    basics = [e for e in saved["entities"] if e["role"] == "basic"]
    assert len(basics) == 2 and all(e["id"] for e in basics)
    new_basic = next(e for e in basics if e["vehicle_id"] == v4["id"])
    assert ds["target.subjective_l1"]["cells"]["comfort"][new_basic["key"]]["raw_value"] == "7.9"
    assert any(m["metric_key"] == "custom_new02" for m in ds["target.subjective_l2"]["metrics"])
    assert ds["target.subjective_l2"]["cells"]["custom_new02"][self_key]["raw_value"] == "7.7"

    # 4) 再存一次（幂等），并删除新增基础车 → 其单元格随之清理
    payload2 = _target_payload(saved)
    payload2["entities"] = [e for e in payload2["entities"] if not (e["role"] == "basic" and e["vehicle_id"] == v4["id"])]
    payload2["cells"]["target.subjective_l1"]["comfort"].pop(new_basic["key"], None)
    saved2 = client.put(f"/api/sub-projects/{sp['id']}/target-definition", json=payload2).json()
    assert len([e for e in saved2["entities"] if e["role"] == "basic"]) == 1
    ds2 = {d["code"]: d for d in saved2["datasets"]}
    assert new_basic["key"] not in ds2["target.subjective_l1"]["cells"]["comfort"]

    # 5) 未知指标 → 400
    bad = _target_payload(saved2)
    bad["cells"]["target.objective_ride"]["not_exists"] = {self_key: {"raw_value": "1", "format": None}}
    r = client.put(f"/api/sub-projects/{sp['id']}/target-definition", json=bad)
    assert r.status_code == 400 and "未知指标" in r.json()["detail"]

    # 6) 车辆基本信息「本项目」列只读：即便提交也不会入库覆盖
    ok = _target_payload(saved2)
    ok["cells"]["target.vehicle_basic"]["wheelbase"][self_key] = {"raw_value": "9999", "format": None}
    saved3 = client.put(f"/api/sub-projects/{sp['id']}/target-definition", json=ok).json()
    vb3 = {d["code"]: d for d in saved3["datasets"]}["target.vehicle_basic"]
    assert vb3["cells"]["wheelbase"][self_key]["raw_value"] == "2920"


def test_bds_fill(client):
    sp = _sub(client, "长续航版")
    r = client.post(
        f"/api/sub-projects/{sp['id']}/target-definition/bds-fill",
        json={"dataset": "target.objective_handling", "score": "7.0"},
    )
    assert r.status_code == 200, r.text
    values = r.json()["values"]
    assert values["maneuver_turning_diameter"].startswith("≤")
    # 衍生指标：质心高 520、驾驶风格「运动型」来自被引用的开发策划 revision
    assert values["steering_linear_sensitivity"] == "(1.27,1.47)"
    assert values["understeer_0_3g"] == "[1.6,2.066]"
    assert values["understeer_0_7g"] == "(2.822,4.822)"

    r = client.post(
        f"/api/sub-projects/{sp['id']}/target-definition/bds-fill",
        json={"dataset": "target.objective_ride", "score": "6.5"},
    )
    assert r.status_code == 200 and "impact_driver_rail_z_max_acc_30" in r.json()["values"]

    r = client.post(
        f"/api/sub-projects/{sp['id']}/target-definition/bds-fill",
        json={"dataset": "target.objective_ride", "score": "99"},
    )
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
    r = client.post("/api/projects", json={"code": "VP2", "name": "新项目", "brand": "海洋"}, headers=EDITOR)
    assert r.status_code == 200, r.text
    created = r.json()
    pid = created["project"]["id"]
    assert created["project"]["brand"] == "海洋"
    assert created["rev_no"] == 1 and created["status"] == "draft"
    r2 = client.post("/api/projects", json={"code": "VP2", "name": "重复"}, headers=EDITOR)
    assert r2.status_code == 400
    pl = created
    pl["sub_projects"] = [
        {"name": "子项目A", "vehicle_param": {"wheelbase": 2800}, "tuning_plans": [], "process_controls": []}
    ]
    r3 = client.put(
        f"/api/projects/{pid}/planning",
        json={"project": pl["project"], "sub_projects": pl["sub_projects"], "support_files": []},
        headers=EDITOR,
    )
    assert r3.status_code == 200, r3.text
    sub_id = r3.json()["sub_projects"][0]["id"]
    t = _target(client, sub_id)
    assert t["entities"][0]["role"] == "self"
    assert client.delete(f"/api/projects/{pid}").status_code == 200
    assert client.get(f"/api/projects/{pid}/planning").status_code == 404
    assert client.get(f"/api/sub-projects/{sub_id}/target-definition").status_code == 404


# ---------------------------------------------------------------- 平台开发
def test_platform_basic(client):
    pa = _platform_by_ext(client, 1)
    pb = _platform_by_ext(client, 2)

    basic = client.get(f"/api/platforms/{pa['id']}/basic").json()
    assert basic["platform"]["name"] == "示例平台A"
    assert basic["basic"]["team"]["platform_director"] == "陈总监"
    assert len(basic["basic"]["nodes"]) == 4
    assert basic["basic"]["inputs"]["platform_scheme"]
    assert basic["basic"]["inputs"]["core_competitors"]
    assert basic["basic"]["inputs"]["input_files"][0]["file_no"] == "PF-001"
    assert basic["status"] == "draft" and basic["rev_no"] == 2
    assert len(basic["vehicles"]) == 5

    # 草稿保存（不提交）
    payload = {
        "team": {**basic["basic"]["team"], "platform_director": "新总监"},
        "nodes": basic["basic"]["nodes"],
        "inputs": basic["basic"]["inputs"],
    }
    r = client.put(f"/api/platforms/{pa['id']}/basic/draft", json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["basic"]["team"]["platform_director"] == "新总监"
    assert r.json()["status"] == "draft"

    # 平台 B：空草稿 V1；保存 = 写草稿 + 提交审批
    empty = client.get(f"/api/platforms/{pb['id']}/basic").json()
    assert empty["status"] == "draft" and empty["rev_no"] == 1
    assert empty["basic"]["team"]["platform_director"] is None
    payload_b = {
        "team": {"platform_director": "B总监"},
        "nodes": [{"name": "平台立项", "plan_date": "2026-01-31"}],
        "inputs": {"platform_scheme": "平台B方案"},
    }
    r = client.put(f"/api/platforms/{pb['id']}/basic", json=payload_b)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["status"] == "pending_review"
    revs = _revisions(client, "platform", pb["id"])
    assert revs["current"]["status"] == "pending_review"
    assert revs["current_approval"]["status"] == "pending"
    # 待审批不可再写
    r = client.put(f"/api/platforms/{pb['id']}/basic/draft", json=payload_b)
    assert r.status_code == 409
    # 撤销提交 → 回到草稿
    r = client.post(f"/api/revisions/{revs['current']['id']}/cancel")
    assert r.status_code == 200, r.text
    assert r.json()["revision"]["status"] == "draft"
    assert r.json()["approval"]["status"] == "cancelled"


def test_platform_target(client):
    pa = _platform_by_ext(client, 1)
    data = client.get(f"/api/platforms/{pa['id']}/target").json()
    assert data["platform"]["name"] == "示例平台A"
    assert data["status"] == "draft" and data["rev_no"] == 2
    roles = [e["role"] for e in data["entities"]]
    assert roles == ["self", "basic", "core_competitor", "market_competitor", "other_competitor"]
    ds = {d["code"]: d for d in data["datasets"]}
    self_key = data["entities"][0]["key"]
    assert ds["target.vehicle_basic"]["cells"]["front_suspension"][self_key]["raw_value"] == "单球头麦弗逊"
    assert ds["target.vehicle_basic"]["computed"]["cg_height"]["compare"]["self"] == 528
    assert ds["target.objective_handling"]["computed"]["maneuver_turning_diameter"]["competitiveness"] == "COMPETITIVE"
    assert any(m["metric_key"] == "custom_platform01" for m in ds["target.subjective_l2"]["metrics"])
    assert data["context"]["driving_style"].startswith("前单球头麦弗逊")

    # 修改本平台主观一级舒适性并保存
    payload = _target_payload(data)
    payload["cells"]["target.subjective_l1"]["comfort"][self_key] = {"raw_value": "8.2", "format": None}
    r = client.put(f"/api/platforms/{pa['id']}/target", json=payload)
    assert r.status_code == 200, r.text
    saved = r.json()
    ds2 = {d["code"]: d for d in saved["datasets"]}
    assert ds2["target.subjective_l1"]["cells"]["comfort"][self_key]["raw_value"] == "8.2"
    assert ds2["target.subjective_l1"]["computed"]["comfort"]["lacu"] == "A"  # 8.2 vs 核心竞品 7.9

    # 未知数据集
    bad = _target_payload(saved)
    bad["cells"]["target.not_exists"] = {"x": {self_key: {"raw_value": "1", "format": None}}}
    r = client.put(f"/api/platforms/{pa['id']}/target", json=bad)
    assert r.status_code == 400 and "未知数据集" in r.json()["detail"]


def test_system_target_kc_and_bushing(client):
    pa = _platform_by_ext(client, 1)
    data = client.get(f"/api/platforms/{pa['id']}/system-target").json()
    assert data["platform"]["name"] == "示例平台A"
    assert data["status"] == "draft"
    mods = {m["module_key"]: m for m in data["modules"]}
    assert list(mods) == ["kc", "bushing", "bushingStiffness", "bushingParam", "bushingHydraulic"]

    kc = mods["kc"]
    assert len(kc["target_columns"]) == 2
    assert kc["target_columns"][0]["key"].startswith("front::")
    kc_sections = {s["key"]: s for s in kc["sections"]}
    assert set(kc_sections) == {"K", "C"}
    toe = next(r for r in kc_sections["K"]["rows"] if r["raw"]["englishAbbr"] == "TOE")
    front_col = kc["target_columns"][0]["key"]
    rear_col = kc["target_columns"][1]["key"]
    assert toe["cells"][front_col] == "0.12"
    assert toe["cells"][rear_col] == "0.15"

    bushing = mods["bushing"]
    first_row = bushing["sections"][0]["rows"][0]
    assert first_row["cells"]["target_status"] in ("舒适型衬套", "操控型衬套")
    assert first_row["cells"]["confirm"] in ("达成", "未确认")

    stiff = mods["bushingStiffness"]
    srow = stiff["sections"][0]["rows"][0]
    assert int(srow["cells"]["X"]) >= 1100
    assert srow["cells"]["confirm"] == "达成"

    # 保存：只改 kc 的 TOE 前悬架目标值，其它模块保持
    r = client.put(
        f"/api/platforms/{pa['id']}/system-target",
        json={"cells": {"system.kc": {toe["row_key"]: {front_col: "0.20"}}}},
    )
    assert r.status_code == 200, r.text
    saved = {m["module_key"]: m for m in r.json()["modules"]}
    toe2 = next(
        r for s in saved["kc"]["sections"] for r in s["rows"] if r["row_key"] == toe["row_key"]
    )
    assert toe2["cells"][front_col] == "0.20"
    assert toe2["cells"][rear_col] == ""  # 该数据集整组替换，未提交列清空
    # 其它模块（衬套刚度）未被触碰
    assert saved["bushingStiffness"]["sections"][0]["rows"][0]["cells"]["X"] == srow["cells"]["X"]

    # 校验：未知数据集 / 未知行 / 未知列 → 400
    r = client.put(f"/api/platforms/{pa['id']}/system-target", json={"cells": {"system.unknown": {}}})
    assert r.status_code == 400 and "未知数据集" in r.json()["detail"]
    r = client.put(
        f"/api/platforms/{pa['id']}/system-target",
        json={"cells": {"system.kc": {"no-such-row": {front_col: "1"}}}},
    )
    assert r.status_code == 400 and "未知结构行" in r.json()["detail"]
    r = client.put(
        f"/api/platforms/{pa['id']}/system-target",
        json={"cells": {"system.kc": {toe["row_key"]: {"no-such-col": "1"}}}},
    )
    assert r.status_code == 400 and "未知目标列" in r.json()["detail"]


# ---------------------------------------------------------------- 版本 / 审批流
def test_approval_flow(client):
    pb = _platform_by_ext(client, 2)
    users = _users(client)
    # 指派 approver 为平台 B 审批人
    r = client.post(
        "/api/members",
        json={
            "scope_type": "platform",
            "scope_id": pb["id"],
            "user_id": users["approver"]["id"],
            "role": "approver",
        },
    )
    assert r.status_code == 200, r.text
    approver_member_id = r.json()["id"]

    revs = _revisions(client, "platform", pb["id"])
    draft_id = revs["current"]["id"]
    assert revs["current"]["rev_no"] == 1 and revs["current"]["status"] == "draft"

    # 草稿写入平台目标（含一个单元格，供克隆验证）
    payload = {
        "definition": {"market_position": "A", "principles": None, "data_sources": {}, "attachments": [], "notes": ""},
        "entities": [{"key": "self", "role": "self", "vehicle_id": None, "name": "本平台", "sort_order": 0}],
        "cells": {"target.subjective_l1": {"comfort": {"self": {"raw_value": "7.8", "format": None}}}},
        "custom_metrics": [],
    }
    r = client.put(f"/api/platforms/{pb['id']}/target", json=payload)
    assert r.status_code == 200, r.text

    # 提交审批（V1 无需原因）
    r = client.post(f"/api/revisions/{draft_id}/submit", json={"submit_comment": "首发提交"}, headers=ADMIN)
    assert r.status_code == 200, r.text
    sub = r.json()
    assert sub["revision"]["status"] == "pending_review"
    approval_id = sub["approval"]["id"]
    assert sub["approval"]["status"] == "pending"

    # 待审批不可写 → 409
    r = client.put(f"/api/platforms/{pb['id']}/target", json=payload)
    assert r.status_code == 409
    # 待审批不可再次提交 → 409
    r = client.post(f"/api/revisions/{draft_id}/submit", json={}, headers=ADMIN)
    assert r.status_code == 409

    # 审批通知已入 outbox（给 approver 的邮件）
    notes = client.get("/api/notifications", params={"status": "pending"}).json()["items"]
    assert any(n["biz_key"] == f"approval:{approval_id}:submitted" and n["recipient_email"] == "approver@vd.local" for n in notes)

    # 禁止自审：提交人（admin）不能审批自己提交的版本
    r = client.post(f"/api/approvals/{approval_id}/approve", json={"comment": "自审"}, headers=ADMIN)
    assert r.status_code == 403 and "禁止自审" in r.json()["detail"]

    # 非审批人（viewer）不可审批
    r = client.post(f"/api/approvals/{approval_id}/approve", json={}, headers=VIEWER)
    assert r.status_code == 403

    # 审批人列表：approver 能看到待审批且 can_decide=True
    mine = client.get("/api/approvals", params={"status": "pending", "mine": True}, headers=APPROVER).json()["items"]
    item = next(a for a in mine if a["id"] == approval_id)
    assert item["can_decide"] is True and item["rev_no"] == 1 and item["submitted_by_name"] == "管理员"

    # 审批通过 → 发布 V1 + 自动开新草稿 V2（克隆上一版）
    r = client.post(f"/api/approvals/{approval_id}/approve", json={"comment": "同意发布"}, headers=APPROVER)
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["revision"]["status"] == "published"
    assert res["approval"]["status"] == "approved"
    assert res["new_draft"]["rev_no"] == 2 and res["new_draft"]["status"] == "draft"
    assert res["new_draft"]["based_on_revision_id"] == draft_id
    v1_id, v2_id = draft_id, res["new_draft"]["id"]

    # 新草稿克隆了上一版值层
    data2 = client.get(f"/api/platforms/{pb['id']}/target").json()
    assert data2["revision_id"] == v2_id and data2["rev_no"] == 2 and data2["status"] == "draft"
    ds2 = {d["code"]: d for d in data2["datasets"]}
    assert ds2["target.subjective_l1"]["cells"]["comfort"]["self"]["raw_value"] == "7.8"

    revs2 = _revisions(client, "platform", pb["id"])
    assert revs2["current"]["id"] == v2_id
    assert revs2["effective_revision_id"] == v1_id and revs2["effective_rev_no"] == 1
    assert len(revs2["published"]) == 1 and revs2["published"][0]["is_effective"] is True
    assert [i["rev_no"] for i in revs2["items"]] == [2, 1]
    assert revs2["last_approval"] is None  # 新草稿 V2 尚未提交过审批
    v1_detail = client.get(f"/api/revisions/{v1_id}").json()
    assert v1_detail["approvals"][0]["status"] == "approved"
    assert v1_detail["approvals"][0]["decision_comment"] == "同意发布"
    assert v1_detail["pending_approval"] is None

    # V2 提交审批：原因必填（400）
    r = client.post(f"/api/revisions/{v2_id}/submit", json={"reason": "  "}, headers=ADMIN)
    assert r.status_code == 400 and "升版原因" in r.json()["detail"]

    # V2 填写原因提交 → 待审批；驳回 → 回到草稿
    r = client.post(f"/api/revisions/{v2_id}/submit", json={"reason": "调整平台目标"}, headers=ADMIN)
    assert r.status_code == 200, r.text
    ap2 = r.json()["approval"]["id"]
    assert r.json()["revision"]["reason"] == "调整平台目标"
    r = client.post(f"/api/approvals/{ap2}/reject", json={"comment": "再确认一下"}, headers=APPROVER)
    assert r.status_code == 200, r.text
    assert r.json()["revision"]["status"] == "draft"
    assert r.json()["approval"]["status"] == "rejected"
    revs3 = _revisions(client, "platform", pb["id"])
    assert revs3["current"]["status"] == "draft"
    assert revs3["last_approval"]["status"] == "rejected"
    assert revs3["last_approval"]["decision_comment"] == "再确认一下"
    # 驳回通知给提交人
    sent_pending = client.get("/api/notifications").json()["items"]
    assert any(n["biz_key"] == f"approval:{ap2}:rejected" and n["recipient_email"] == "admin@vd.local" for n in sent_pending)

    # 再次提交后撤销 → 回到草稿
    r = client.post(f"/api/revisions/{v2_id}/submit", json={"reason": "调整平台目标"}, headers=ADMIN)
    assert r.status_code == 200
    r = client.post(f"/api/revisions/{v2_id}/cancel", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["revision"]["status"] == "draft"
    assert r.json()["approval"]["status"] == "cancelled"
    # 已处理的审批不可重复审批 → 409
    r = client.post(f"/api/approvals/{ap2}/reject", json={}, headers=APPROVER)
    assert r.status_code == 409

    # 审计留痕
    events = client.get("/api/revisions", params={"scope_type": "platform", "scope_id": pb["id"]}).json()
    assert events["current"]["rev_no"] == 2
    audit = client.get("/api/audit", params={"target_type": "revision", "target_id": v2_id}).json()["items"]
    kinds = {e["event_type"] for e in audit}
    assert {"draft_created", "submitted", "rejected", "cancelled"} <= kinds

    # 清理：移除审批人指派（保持后续测试环境干净）
    assert client.delete(f"/api/members/{approver_member_id}").status_code == 200


# ---------------------------------------------------------------- 权限
def test_permissions(client):
    pa = _platform_by_ext(client, 1)
    pb = _platform_by_ext(client, 2)
    users = _users(client)
    project = _project(client)
    planning = _planning(client)

    # 只读用户（非成员）可查看
    assert client.get(f"/api/projects/{project['id']}/planning", headers=VIEWER).status_code == 200

    # 非成员不可保存 → 403
    payload = {
        "project": planning["project"],
        "sub_projects": planning["sub_projects"],
        "support_files": planning["support_files"],
    }
    r = client.put(f"/api/projects/{project['id']}/planning", json=payload, headers=VIEWER)
    assert r.status_code == 403
    # 域级 editor 才能写开发策划：editor 是项目 scope 的 editor → 200
    r = client.put(f"/api/projects/{project['id']}/planning", json=payload, headers=EDITOR)
    assert r.status_code == 200, r.text
    # approver 只有审批角色，不可编辑 → 403
    r = client.put(f"/api/projects/{project['id']}/planning", json=payload, headers=APPROVER)
    assert r.status_code == 403

    # 平台 A：按逻辑域指派 viewer 为 platform.basic 的 editor
    basic = client.get(f"/api/platforms/{pa['id']}/basic").json()
    basic_payload = {
        "team": basic["basic"]["team"],
        "nodes": basic["basic"]["nodes"],
        "inputs": basic["basic"]["inputs"],
    }
    r = client.put(f"/api/platforms/{pa['id']}/basic/draft", json=basic_payload, headers=VIEWER)
    assert r.status_code == 403
    r = client.post(
        "/api/members",
        json={
            "scope_type": "platform",
            "scope_id": pa["id"],
            "user_id": users["viewer"]["id"],
            "role": "editor",
            "domain_key": "platform.basic",
        },
    )
    assert r.status_code == 200, r.text
    member_id = r.json()["id"]
    # 域内可写
    r = client.put(f"/api/platforms/{pa['id']}/basic/draft", json=basic_payload, headers=VIEWER)
    assert r.status_code == 200, r.text
    # 其它逻辑域不可写
    target = client.get(f"/api/platforms/{pa['id']}/target").json()
    r = client.put(f"/api/platforms/{pa['id']}/target", json=_target_payload(target), headers=VIEWER)
    assert r.status_code == 403
    r = client.put(f"/api/platforms/{pa['id']}/system-target", json={"cells": {}}, headers=VIEWER)
    assert r.status_code == 403
    # 无权指派成员（非 owner/admin）→ 403
    r = client.post(
        "/api/members",
        json={
            "scope_type": "platform",
            "scope_id": pa["id"],
            "user_id": users["editor"]["id"],
            "role": "editor",
        },
        headers=EDITOR,
    )
    assert r.status_code == 403
    # 移除指派后恢复 403
    assert client.delete(f"/api/members/{member_id}").status_code == 200
    r = client.put(f"/api/platforms/{pa['id']}/basic/draft", json=basic_payload, headers=VIEWER)
    assert r.status_code == 403

    # 平台 B 目标：非成员 403
    target_b = client.get(f"/api/platforms/{pb['id']}/target").json()
    r = client.put(f"/api/platforms/{pb['id']}/target", json=_target_payload(target_b), headers=EDITOR)
    assert r.status_code == 403


# ---------------------------------------------------------------- 历史恢复 / 引用
def test_restore_history(client):
    sp = _sub(client, "长续航版")
    revs = _revisions(client, "sub_project", sp["id"])
    draft_id = revs["current"]["id"]
    pub_v1 = revs["published"][0]
    assert pub_v1["rev_no"] == 1 and revs["current"]["rev_no"] == 2

    # 改草稿里的本项目主观一级舒适性
    data = _target(client, sp["id"])
    self_key = data["entities"][0]["key"]
    payload = _target_payload(data)
    payload["cells"]["target.subjective_l1"]["comfort"][self_key] = {"raw_value": "9.9", "format": None}
    r = client.put(f"/api/sub-projects/{sp['id']}/target-definition", json=payload)
    assert r.status_code == 200
    assert _target(client, sp["id"])["datasets"][1]["cells"]["comfort"][self_key]["raw_value"] == "9.9"

    # 恢复到历史版 V1（不产生新版本号，历史版不动）
    r = client.post(
        f"/api/revisions/{draft_id}/restore",
        json={"from_revision_id": pub_v1["id"], "refs_mode": "follow_latest"},
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["revision"]["rev_no"] == 2 and res["revision"]["status"] == "draft"
    assert res["from_revision"]["id"] == pub_v1["id"]
    restored = _target(client, sp["id"])
    ds = {d["code"]: d for d in restored["datasets"]}
    assert ds["target.subjective_l1"]["cells"]["comfort"][self_key]["raw_value"] == "8.1"
    assert ds["target.objective_handling"]["cells"]["maneuver_turning_diameter"][self_key]["raw_value"] == "≤11.2"
    # 自定义指标值恢复
    assert ds["target.subjective_l2"]["cells"]["custom_demo01"][self_key]["raw_value"] == "7.9"
    # 历史版只读预览：按 revision_id 读取 V1，内容仍是 V1
    v1_data = _target(client, sp["id"], revision_id=pub_v1["id"])
    assert v1_data["status"] == "published" and v1_data["rev_no"] == 1
    # 不能把草稿恢复到自身
    r = client.post(f"/api/revisions/{draft_id}/restore", json={"from_revision_id": draft_id}, headers=ADMIN)
    assert r.status_code == 400


def test_refs_follow_latest_and_pinned(client):
    project = _project(client)
    pid = project["id"]
    sp = _sub(client, "长续航版")
    sp_draft = _revisions(client, "sub_project", sp["id"])
    sp_pub = sp_draft["published"][0]
    sp_draft_id = sp_draft["current"]["id"]
    assert sp_draft["current"]["refs"][0]["resolved_rev_no"] == 1
    assert sp_draft["current"]["refs"][0]["upstream_changed"] is False

    # 已发布历史版的引用在提交时冻结为 pinned
    pub_detail = client.get(f"/api/revisions/{sp_pub['id']}").json()
    pref = pub_detail["refs"][0]
    assert pref["mode"] == "pinned" and pref["ref_revision_id"] == pref["resolved_revision_id"]
    project_v1_id = pref["ref_revision_id"]

    # 开发策划升版发布 V2：editor 保存 → 提交（原因必填）→ approver 通过
    planning = _planning(client, pid)
    payload = {
        "project": {**planning["project"], "name": "示例车型项目 V2"},
        "sub_projects": planning["sub_projects"],
        "support_files": planning["support_files"],
    }
    r = client.put(f"/api/projects/{pid}/planning", json=payload, headers=EDITOR)
    assert r.status_code == 200, r.text
    p_rev_id = r.json()["revision_id"]
    r = client.post(f"/api/revisions/{p_rev_id}/submit", json={"reason": "项目更名"}, headers=EDITOR)
    assert r.status_code == 200, r.text
    p_ap = r.json()["approval"]["id"]
    r = client.post(f"/api/approvals/{p_ap}/approve", json={"comment": "通过"}, headers=APPROVER)
    assert r.status_code == 200, r.text
    project_v2_id = r.json()["revision"]["id"]
    assert r.json()["revision"]["rev_no"] == 2 and r.json()["new_draft"]["rev_no"] == 3
    assert project_v2_id != project_v1_id

    # 子项目草稿 follow_latest：解析到 V2，但 last_seen 仍是 V1 → 上游变化提示
    data = _target(client, sp["id"])
    ref = data["refs"][0]
    assert ref["mode"] == "follow_latest"
    assert ref["resolved_revision_id"] == project_v2_id and ref["resolved_rev_no"] == 2
    assert ref["last_seen_revision_id"] == project_v1_id
    assert ref["upstream_changed"] is True
    # 读取本身不写库
    assert _target(client, sp["id"])["refs"][0]["upstream_changed"] is True

    # 确认上游变化 → last_seen 更新
    r = client.post(f"/api/revisions/{sp_draft_id}/refs/project/{pid}/confirm", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["last_seen_revision_id"] == project_v2_id and r.json()["upstream_changed"] is False
    assert _target(client, sp["id"])["refs"][0]["upstream_changed"] is False

    # 钉住到已发布历史版 V1
    r = client.put(
        f"/api/revisions/{sp_draft_id}/refs/project/{pid}",
        json={"mode": "pinned", "ref_revision_id": project_v1_id},
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "pinned" and r.json()["resolved_revision_id"] == project_v1_id
    assert r.json()["upstream_changed"] is False
    # pinned 必须指向已发布版本
    project_revs = _revisions(client, "project", pid)
    project_draft_id = project_revs["current"]["id"]
    r = client.put(
        f"/api/revisions/{sp_draft_id}/refs/project/{pid}",
        json={"mode": "pinned", "ref_revision_id": project_draft_id},
        headers=ADMIN,
    )
    assert r.status_code == 400 and "已发布" in r.json()["detail"]
    # pinned 的 revision 必须属于被引用 scope
    r = client.put(
        f"/api/revisions/{sp_draft_id}/refs/project/{pid}",
        json={"mode": "pinned", "ref_revision_id": sp_pub["id"]},
        headers=ADMIN,
    )
    assert r.status_code == 400
    # 切回 follow_latest
    r = client.put(
        f"/api/revisions/{sp_draft_id}/refs/project/{pid}",
        json={"mode": "follow_latest"},
        headers=ADMIN,
    )
    assert r.status_code == 200 and r.json()["resolved_revision_id"] == project_v2_id
    # 待审批 / 已发布版本不可改引用模式
    r = client.put(
        f"/api/revisions/{sp_pub['id']}/refs/project/{pid}",
        json={"mode": "follow_latest"},
        headers=ADMIN,
    )
    assert r.status_code == 409

    # 开发策划当前草稿是 V3（克隆 V2）
    assert project_revs["current"]["rev_no"] == 3
    assert _planning(client, pid)["project"]["name"] == "示例车型项目 V2"


# ---------------------------------------------------------------- 提醒 / 通知 / 审计
def test_reminders_and_notifications_api(client):
    project = _project(client)
    # 非管理员不可建全局规则
    r = client.post(
        "/api/reminders",
        json={"remind_type": "node_due", "advance_days": [1], "recipients": {"roles": ["owner"]}},
        headers=EDITOR,
    )
    assert r.status_code == 403
    # 管理员建全局规则
    r = client.post(
        "/api/reminders",
        json={"remind_type": "node_due", "advance_days": [3, 1], "recipients": {"roles": ["owner", "editor"]}},
    )
    assert r.status_code == 200, r.text
    rule = r.json()
    assert rule["enabled"] is True
    # 项目级审批待办规则（admin 是项目 owner）
    r = client.post(
        "/api/reminders",
        json={
            "scope_type": "project",
            "scope_id": project["id"],
            "remind_type": "approval_pending",
            "advance_days": [0],
            "recipients": {"roles": ["approver"]},
        },
    )
    assert r.status_code == 200, r.text
    rule2 = r.json()
    # 修改规则
    r = client.put(f"/api/reminders/{rule2['id']}", json={"enabled": False})
    assert r.status_code == 200 and r.json()["enabled"] is False
    assert client.delete(f"/api/reminders/{rule2['id']}").status_code == 200

    items = client.get("/api/reminders").json()["items"]
    assert any(x["id"] == rule["id"] for x in items)
    assert not any(x["id"] == rule2["id"] for x in items)

    # 扫描 + 发送 worker（未配置 SMTP → dry-run）
    r = client.post("/api/reminders/scan")
    assert r.status_code == 200, r.text
    assert r.json()["rules_scanned"] >= 1
    r = client.post("/api/notifications/run-worker")
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["dry_run"] is True and res["sent"] >= 1
    sent = client.get("/api/notifications", params={"status": "sent"}).json()["items"]
    assert sent and all(n["sent_at"] for n in sent)


# ---------------------------------------------------------------- 纯规则单测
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
    assert judge_competitiveness("lower", ["≤3.5"], ["3.5"]) == "COMPETITIVE"
    assert judge_competitiveness("lower", [""], ["3.5"]) is None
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
