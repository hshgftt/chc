"""通用页面装配引擎测试：配方页、批量 cells、乐观锁、表单 / 来源 / 备注 / 引用。"""
from __future__ import annotations

ADMIN = {"X-User-Id": "admin"}


def _platforms(client):
    return client.get("/api/platforms", headers=ADMIN).json()["items"]


def _platform_by_ext(client, ext: int):
    return next(p for p in _platforms(client) if p["external_id"] == ext)


def _project(client):
    return client.get("/api/projects", headers=ADMIN).json()["items"][0]


def _sub(client, name="长续航版"):
    pid = _project(client)["id"]
    planning = client.get(f"/api/projects/{pid}/planning", headers=ADMIN).json()
    return next(s for s in planning["sub_projects"] if s["name"] == name)


def _page(client, path, page_key, revision=None):
    params = {"revision": revision} if revision else None
    r = client.get(f"/api/{path}/pages/{page_key}", params=params, headers=ADMIN)
    assert r.status_code == 200, r.text
    return r.json()


def _panel(page, key):
    return next(p for p in page["panels"] if p["key"] == key)


def _cell_item(row, dim_key, text, version=None):
    cell = row["values"].get(f"value|{dim_key}") or {}
    return {
        "row_id": row["row_id"],
        "field_key": "value",
        "dim_key": dim_key,
        "value_form": "plain",
        "text_value": text,
        "version": cell.get("version") if version is None else version,
    }


# ---------------------------------------------------------------- 配方页
def test_platform_pages_recipes(client):
    pa = _platform_by_ext(client, 1)
    expected = [
        ("basic", "platform-basic", "基本信息"),
        ("target", "platform-target", "平台目标"),
        ("system-target", "platform-system-parts", "系统&零部件性能目标"),
        ("sim-basic", "platform-sim-basic", "基础性能仿真设计"),
        ("sim-extended", "platform-sim-ext", "拓展性能仿真设计"),
        ("virtual-tuning", "platform-virtual-tuning", "虚拟调校"),
        ("real-vehicle", "platform-real-vehicle", "实车验证"),
        ("documents", "platform-docs", "体系文件"),
    ]
    for route_key, page_key, _title in expected:
        page = _page(client, f"platforms/{pa['id']}", route_key)
        assert page["page_key"] == page_key
        assert page["title"] == _title
        assert page["platform"]["id"] == pa["id"]
        assert page["panels"]
        assert page["revision"]["status"] == "draft"

    target = _page(client, f"platforms/{pa['id']}", "platform-target")
    metric_panels = [p for p in target["panels"] if p["layout"] == "metric_by_dim"]
    assert len(metric_panels) == 6
    assert [p["module_key"] for p in metric_panels] == [
        "target.vehicle_basic",
        "target.subjective_l1",
        "target.subjective_l2",
        "target.objective_ride",
        "target.objective_handling",
        "target.objective_steering",
    ]
    subj = metric_panels[1]
    assert subj["rows"] and any("value|self" in r["values"] for r in subj["rows"])
    assert any(r["verdict"] for r in subj["rows"])
    assert {c["dim_key"] for c in subj["columns"]} >= {"self"}
    assert all(c["dim_key"].startswith("vehicle:") for c in subj["columns"] if c["dim_key"] != "self")
    assert all("version" in v for r in subj["rows"] for v in r["values"].values())

    position = _panel(target, "position")
    assert position["layout"] == "form"
    assert position["meta"]["form_key"] == "target.definition"
    assert position["meta"]["values"]["market_position"] in ("L", "A", "C", "U", None)

    system = _page(client, f"platforms/{pa['id']}", "platform-system-parts")
    kc = _panel(system, "parts_kc")
    assert kc["layout"] == "field_by_dim" and kc["rows"] and kc["columns"]
    assert kc["meta"]["info_fields"][0]["key"] == "condition"
    assert any("value|" in k for r in kc["rows"] for k in r["values"])

    sim = _page(client, f"platforms/{pa['id']}", "sim-basic")
    kc_form = _panel(sim, "kc")
    assert kc_form["meta"]["form_key"] == "platform.sim.kc"
    assert kc_form["meta"]["values"].get("scheme")  # 平台结构派生兜底

    docs = _page(client, f"platforms/{pa['id']}", "documents")
    assert docs["panels"][0]["layout"] == "docs"
    assert docs["panels"][0]["meta"]["items"]

    placeholder = _page(client, f"platforms/{pa['id']}", "virtual-tuning")
    assert placeholder["panels"][0]["layout"] == "placeholder"


def test_target_definition_page_and_pin(client):
    sub = _sub(client)
    page = _page(client, f"sub-projects/{sub['id']}", "target-definition")
    assert page["sub_project"]["id"] == sub["id"]
    assert page["revision"]["status"] == "draft"
    assert [p["layout"] for p in page["panels"]][:2] == ["form", "metric_by_dim"]
    assert len([p for p in page["panels"] if p["layout"] == "metric_by_dim"]) == 6
    assert page["ref_pin"] and page["ref_pin"]["ref_scope_type"] == "project"

    pid = page["sub_project"]["project_id"]
    revs = client.get("/api/revisions", params={"scope_type": "project", "scope_id": pid}, headers=ADMIN).json()
    published = [r for r in revs["items"] if r["status"] == "published"]
    assert published
    target_id = published[0]["id"]
    r = client.put(
        f"/api/sub-projects/{sub['id']}/pages/target-definition/pin",
        json={"ref_revision_id": target_id},
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    pinned_page = _page(client, f"sub-projects/{sub['id']}", "target-definition")
    assert pinned_page["ref_pin"]["pinned"] is True
    assert pinned_page["ref_pin"]["revision_id"] == target_id

    r = client.put(
        f"/api/sub-projects/{sub['id']}/pages/target-definition/pin",
        json={"ref_revision_id": None},
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    assert _page(client, f"sub-projects/{sub['id']}", "target-definition")["ref_pin"]["pinned"] is False


# ---------------------------------------------------------------- 批量写
def test_page_cells_batch_and_optimistic_lock(client):
    pa = _platform_by_ext(client, 1)
    page = _page(client, f"platforms/{pa['id']}", "platform-target")
    rows = _panel(page, "subj_l1")["rows"]
    first, second = rows[0], rows[1]
    v1 = first["values"]["value|self"]["version"]
    v2 = second["values"]["value|self"]["version"]

    # 一批两格：版本正确 → 整批写入成功，版本各 +1
    items = [
        _cell_item(first, "self", "8.3", v1),
        _cell_item(second, "self", "7.9", v2),
    ]
    r = client.put(
        f"/api/platforms/{pa['id']}/pages/platform-target/cells", json={"items": items}, headers=ADMIN
    )
    assert r.status_code == 200, r.text
    rows2 = _panel(r.json(), "subj_l1")["rows"]
    assert rows2[0]["values"]["value|self"]["text_value"] == "8.3"
    assert rows2[0]["values"]["value|self"]["version"] == v1 + 1
    assert rows2[1]["values"]["value|self"]["version"] == v2 + 1

    # 一批两格：第二格版本过期 → 409 + conflicts，整批回滚（第一格也不变）
    page = _page(client, f"platforms/{pa['id']}", "platform-target")
    rows = _panel(page, "subj_l1")["rows"]
    good = _cell_item(rows[0], "self", "9.1", rows[0]["values"]["value|self"]["version"])
    stale = _cell_item(rows[1], "self", "9.2", 1)
    r = client.put(
        f"/api/platforms/{pa['id']}/pages/platform-target/cells",
        json={"items": [good, stale]},
        headers=ADMIN,
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "STALE_VERSION"
    assert len(r.json()["conflicts"]) == 1
    rows3 = _panel(_page(client, f"platforms/{pa['id']}", "platform-target"), "subj_l1")["rows"]
    assert rows3[0]["values"]["value|self"]["text_value"] == "8.3"

    # 不存在结构行 → 400
    r = client.put(
        f"/api/platforms/{pa['id']}/pages/platform-target/cells",
        json={"items": [{"row_id": "no-such-row", "field_key": "value", "dim_key": "self", "text_value": "1"}]},
        headers=ADMIN,
    )
    assert r.status_code == 400 and "结构行不存在" in r.json()["detail"]


def test_page_cells_reject_pending_review(client):
    pb = _platform_by_ext(client, 2)
    revs = client.get(
        "/api/revisions",
        params={"scope_type": "platform", "scope_id": pb["id"]},
        headers=ADMIN,
    ).json()
    cur = revs["current"]
    submitted = False
    if cur["status"] == "draft":
        r = client.post(
            f"/api/revisions/{cur['id']}/submit",
            json={"reason": "页面接口测试提交", "submit_comment": "验证待审批不可写"},
            headers=ADMIN,
        )
        assert r.status_code == 200, r.text
        submitted = True
    try:
        page = _page(client, f"platforms/{pb['id']}", "platform-sim-basic")
        field = _panel(page, "kc")
        r = client.put(
            f"/api/platforms/{pb['id']}/pages/platform-sim-basic/form",
            json={
                "items": [
                    {
                        "section_key": "kc",
                        "field_key": "result",
                        "value_text": "待审批不可写",
                    }
                ]
            },
            headers=ADMIN,
        )
        assert r.status_code == 409
    finally:
        if submitted:
            client.post(f"/api/revisions/{cur['id']}/cancel", headers=ADMIN)


def test_page_form_sources_notes_and_revision_selector(client):
    pa = _platform_by_ext(client, 1)
    basic = _page(client, f"platforms/{pa['id']}", "platform-basic")
    team = _panel(basic, "team")
    current = team["meta"]["values"]["team.platform_director"]
    r = client.put(
        f"/api/platforms/{pa['id']}/pages/platform-basic/form",
        json={
            "items": [
                {
                    "section_key": "team",
                    "field_key": "team.platform_director",
                    "value_text": "通用引擎总监",
                }
            ]
        },
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    assert _panel(r.json(), "team")["meta"]["values"]["team.platform_director"] == "通用引擎总监"
    # 还原，避免影响后续用例
    client.put(
        f"/api/platforms/{pa['id']}/pages/platform-basic/form",
        json={
            "items": [
                {
                    "section_key": "team",
                    "field_key": "team.platform_director",
                    "value_text": current,
                }
            ]
        },
        headers=ADMIN,
    )

    target = _page(client, f"platforms/{pa['id']}", "platform-target")
    existing = target["sources"].get("core_competitor", [])
    assert existing
    sources = [{"key": f"e:{s['source_id']}", "role": "core_competitor", "seq": s["seq"], "vehicle_id": s["vehicle_id"]} for s in existing]
    r = client.put(
        f"/api/platforms/{pa['id']}/pages/platform-target/sources", json=sources, headers=ADMIN
    )
    assert r.status_code == 200, r.text
    assert len(r.json()["sources"]["core_competitor"]) == len(sources)

    r = client.post(
        f"/api/platforms/{pa['id']}/pages/platform-target/notes",
        json={"note_type": "summary", "content": "自动保存联调备注"},
        headers=ADMIN,
    )
    assert r.status_code == 201, r.text
    notes = _page(client, f"platforms/{pa['id']}", "platform-target")["notes"]
    assert any(n["note_type"] == "summary" and n["content"] == "自动保存联调备注" for n in notes)

    revs = client.get(
        "/api/revisions",
        params={"scope_type": "platform", "scope_id": pa["id"]},
        headers=ADMIN,
    ).json()
    draft_id = revs["current"]["id"]
    published = [r for r in revs["items"] if r["status"] == "published"]
    assert published
    latest_page = _page(client, f"platforms/{pa['id']}", "platform-target", revision="latest")
    assert latest_page["revision"]["id"] == published[0]["id"]
    assert latest_page["revision"]["status"] == "published"
    draft_page = _page(client, f"platforms/{pa['id']}", "platform-target", revision="draft")
    assert draft_page["revision"]["id"] == draft_id
    by_id = _page(client, f"platforms/{pa['id']}", "platform-target", revision=published[0]["id"])
    assert by_id["revision"]["id"] == published[0]["id"]
