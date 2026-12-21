"""通用页面装配与批量写（页面配方引擎）。

与 chc 的页面引擎同一思路，但完全落在 chc1 的数据约定上：
- 行 = structure_row（体系指标目录 / 平台结构行 / 本地自定义指标）；
- 单元格 = metric_value（row_id × field_key='value' × dim_key），带 version 乐观锁；
- 表单 = form_value（逻辑域 form_key，字段 key 原样，如 platform.basic 下的 team.* / inputs.*）；
- 车型列 = vehicle_source（dim_key='vehicle:<vehicle_source.id>'，克隆升版时重映射）；
- 写接口只认草稿 + 编辑权限，冲突整批回滚（409 STALE_VERSION + conflicts）。

页面配方在 views.py（代码常量），页面重排 / 拆分只改配方，数据零迁移。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import (
    ENTITY_ROLE_RANK,
    LAYOUT_DOCS,
    LAYOUT_FIELD_BY_DIM,
    LAYOUT_FORM,
    LAYOUT_METRIC_BY_DIM,
    LAYOUT_PLACEHOLDER,
    LAYOUT_SOURCES,
    ROLE_LABELS,
)
from ..domains import (
    SCOPE_PLATFORM,
    SCOPE_PROJECT,
    SCOPE_SUB_PROJECT,
    SYSTEM_MODULE_BY_KEY,
    TARGET_DATASETS,
)
from ..errors import ConflictError, NotFoundError, ValidationError
from ..models import (
    Platform,
    Revision,
    StructureModule,
    StructureRow,
    SubProject,
    VehicleRef,
    iso,
)
from ..schemas.page import (
    CellOut,
    ColumnOut,
    FieldOut,
    NoteIn,
    PageView,
    PanelOut,
    RowOut,
    SourceIn,
)
from ..views import form_key_for, get_view
from . import (
    audit_service,
    member_service,
    platform_target_service,
    ref_service,
    revision_service,
    structure_service,
    system_target_service,
    target_service,
    value_service,
)


# ================================================================ 版本选择
def resolve_revision(
    db: Session,
    scope_type: str,
    scope_id: str,
    selector: str | None,
    actor=None,
    *,
    create: bool = True,
) -> Revision:
    """revision 选择器：current / draft（当前工作版）/ latest（最新已发布，无则回退当前）/ <版本 id>。"""
    revision_service.validate_scope(db, scope_type, scope_id)
    sel = (selector or "current").strip()
    if sel in ("", "current", "draft"):
        rev = revision_service.current_revision(
            db, scope_type, scope_id, actor.id if actor else None, create=create, commit=True
        )
        if rev is None:
            raise NotFoundError("当前版本不存在")
        return rev
    if sel == "latest":
        rev = revision_service.latest_published(db, scope_type, scope_id)
        if rev is not None:
            return rev
        rev = revision_service.current_revision(
            db, scope_type, scope_id, actor.id if actor else None, create=create, commit=True
        )
        if rev is None:
            raise NotFoundError("当前版本不存在")
        return rev
    rev = revision_service.get_revision(db, sel)
    if rev.scope_type != scope_type or rev.scope_id != scope_id:
        raise ValidationError("版本不属于该主体")
    return rev


def _revision_out(rev: Revision) -> dict:
    return {**rev.serialize(), "is_editable": rev.status == "draft"}


# ================================================================ 读辅助
def _cell_out(mv) -> CellOut:
    return CellOut(
        value_form=mv.value_form,
        num_min=float(mv.num_min) if mv.num_min is not None else None,
        num_max=float(mv.num_max) if mv.num_max is not None else None,
        text_value=mv.text_value,
        version=mv.version,
        updated_by=mv.updated_by,
        updated_at=iso(mv.updated_at),
    )


def _load_sources(db: Session, revision_id: str) -> list[dict]:
    rows = value_service.get_vehicle_sources(db, revision_id)
    rows.sort(key=lambda vs: (ENTITY_ROLE_RANK.get(vs.role, 99), vs.seq, vs.id))
    vids = [r.vehicle_id for r in rows if r.vehicle_id]
    vehicles = {v.id: v for v in db.scalars(select(VehicleRef).where(VehicleRef.id.in_(vids)))} if vids else {}
    out = []
    for row in rows:
        vehicle = vehicles.get(row.vehicle_id) if row.vehicle_id else None
        out.append(
            {
                "source_id": row.id,
                "role": row.role,
                "seq": row.seq,
                "vehicle_id": row.vehicle_id,
                "label": vehicle.full_name if vehicle else (row.vehicle_id or f"车辆{row.seq}"),
                "full_name": vehicle.full_name if vehicle else None,
                "attachment_id": row.attachment_id,
            }
        )
    return out


def _sources_payload(sources: list[dict]) -> dict:
    grouped: dict[str, list[dict]] = {}
    for src in sources:
        grouped.setdefault(src["role"], []).append(src)
    for items in grouped.values():
        items.sort(key=lambda s: s["seq"])
    return grouped


def _load_form_values(db: Session, revision_id: str) -> dict[tuple[str, str, str], str | None]:
    from ..models import FormValue

    rows = db.scalars(select(FormValue).where(FormValue.revision_id == revision_id))
    return {(r.form_key, r.sub_key, r.field_key): r.value_text for r in rows}


def _load_notes(db: Session, revision_id: str, page_key: str) -> list[dict]:
    from ..models import Note

    prefix = f"{page_key}."
    rows = db.scalars(
        select(Note)
        .where(Note.revision_id == revision_id, Note.note_key.like(f"{prefix}%"))
        .order_by(Note.note_key, Note.row_key)
    )
    return [
        {
            "id": n.id,
            "note_type": n.note_key[len(prefix):],
            "panel_key": None,
            "row_id": n.row_key or None,
            "content": n.content,
            "attachment_id": n.attachment_id,
            "version": n.version,
        }
        for n in rows
    ]


def _form_panel_out(
    panel: dict,
    form_values: dict[tuple[str, str, str], str | None],
    defaults: dict[str, str] | None = None,
) -> PanelOut:
    section = panel.get("section_key") or ""
    form_key = panel.get("form_key") or ""
    values: dict[str, str | None] = {}
    for field in panel["form_fields"]:
        stored = form_values.get((form_key, "", field["field_key"]))
        if stored in (None, "") and defaults:
            stored = defaults.get(field["field_key"])
        values[field["field_key"]] = stored
    return PanelOut(
        key=panel["key"],
        label=panel["label"],
        layout=LAYOUT_FORM,
        editable=True,
        meta={"section_key": section, "form_key": form_key, "fields": panel["form_fields"], "values": values},
        hint=panel.get("hint"),
    )


def _sim_defaults(db: Session, platform_id: str, section_key: str) -> dict[str, str] | None:
    """仿真方案由平台结构派生兜底（未手填时展示，不落库）。"""
    schemes = structure_service.structure_schemes(db, platform_id)
    susp = schemes.get("suspension_schemes") or []
    pt = schemes.get("powertrain_schemes") or []
    bits = []
    if susp:
        bits.append("悬架方案：" + "、".join(susp))
    if pt:
        bits.append("动力总成方案：" + "、".join(pt))
    if not bits:
        return None
    basis = "；".join(bits)
    if "kc" in section_key:
        text = f"依据 {basis}，生成 K&C 工况仿真方案；目标值从平台目标自动引入。"
    elif "modal" in section_key:
        text = f"依据 {basis}，生成整车模态仿真方案；结果按标准格式导入。"
    else:
        text = f"依据 {basis}，生成{section_key}仿真方案；具体车型按平台方案勾选。"
    return {"scheme": text}


# ================================================================ 目标矩阵面板
def _target_columns(self_name: str, self_role: str, vs_rows: list[tuple]) -> list[ColumnOut]:
    columns = [
        ColumnOut(dim_key="self", label=self_name, role=self_role, sort_no=0, readonly=False)
    ]
    for vs, vehicle in vs_rows:
        columns.append(
            ColumnOut(
                dim_key=f"vehicle:{vs.id}",
                label=vehicle.full_name if vehicle else (vs.vehicle_id or f"车辆{vs.seq}"),
                role=vs.role,
                sort_no=int(ENTITY_ROLE_RANK.get(vs.role, 9) * 100) + vs.seq,
                readonly=False,
                source_id=vs.id,
            )
        )
    columns.sort(key=lambda c: c.sort_no)
    return columns


def _target_panels(
    db: Session,
    rev: Revision,
    owner_key: str,
    self_name: str,
    self_role: str,
    panel_specs: list[dict],
    computed_by_ds: dict[str, dict],
) -> list[PanelOut]:
    rows_by_ds = target_service._rows_by_dataset(db, owner_key)
    vs_rows = target_service._vehicle_sources(db, rev.id)
    columns = _target_columns(self_name, self_role, vs_rows)
    row_ids = [r.id for rows in rows_by_ds.values() for r in rows]
    mvs = value_service.get_metric_values(db, rev.id, row_ids=row_ids) if row_ids else []
    mv_map = {(m.row_id, m.dim_key): m for m in mvs if m.field_key == "value"}

    panels: list[PanelOut] = []
    for spec in panel_specs:
        ds = spec.get("dataset")
        if not ds:
            continue
        ds_meta = next((d for d in TARGET_DATASETS if d["code"] == ds), {"title": spec["label"], "kind": "objective"})
        computed = computed_by_ds.get(ds) or {}
        row_outs: list[RowOut] = []
        for row in rows_by_ds.get(ds, []):
            attrs = row.attrs or {}
            values: dict[str, CellOut] = {}
            for col in columns:
                mv = mv_map.get((row.id, col.dim_key))
                if mv is not None:
                    values[f"value|{col.dim_key}"] = _cell_out(mv)
            entry = computed.get(row.row_key) or {}
            verdict = entry.get("lacu") or entry.get("competitiveness")
            basis = None
            if "lacu" in entry:
                basis = {"kind": "lacu", "code": entry["lacu"]}
            elif "competitiveness" in entry:
                basis = {"kind": "competitiveness", "code": entry["competitiveness"]}
            elif "compare" in entry:
                basis = {"kind": "compare", **entry["compare"]}
            row_outs.append(
                RowOut(
                    row_id=row.id,
                    row_key=row.row_key,
                    name=attrs.get("name") or row.row_key,
                    section_key=attrs.get("group_name") or "",
                    unit=attrs.get("unit"),
                    direction=attrs.get("direction") or "higher",
                    sort_no=row.sort_no,
                    attrs={k: v for k, v in attrs.items() if k != "meta"},
                    values=values,
                    verdict=verdict,
                    verdict_basis=basis,
                )
            )
        panels.append(
            PanelOut(
                key=spec["key"],
                label=spec["label"],
                layout=LAYOUT_METRIC_BY_DIM,
                module_key=ds,
                editable=True,
                columns=columns,
                fields=[FieldOut(field_key="value", label="目标值", sort_no=0)],
                rows=row_outs,
                meta={"dataset": ds, "kind": ds_meta["kind"], "value_field": "value"},
                hint=spec.get("hint"),
            )
        )
    return panels


# ================================================================ 系统&零部件面板
def _system_panel(db: Session, panel: dict, platform_id: str, rev: Revision) -> PanelOut:
    module_key = panel["module_key"]
    spec = SYSTEM_MODULE_BY_KEY.get(module_key) or {"info_fields": [], "module_key": module_key}
    srows = list(
        db.scalars(
            select(StructureRow)
            .where(
                StructureRow.owner_key == platform_id,
                StructureRow.module_key == module_key,
                StructureRow.is_active.is_(True),
            )
            .order_by(StructureRow.sort_no, StructureRow.id)
        )
    )
    mod = db.scalar(
        select(StructureModule).where(
            StructureModule.owner_key == platform_id, StructureModule.module_key == module_key
        )
    )
    parsed = system_target_service._parse_columns(mod.columns if mod else None)
    columns = [
        ColumnOut(
            dim_key=str(c["key"]),
            label=str(c.get("label") or c["key"]),
            sort_no=idx,
            readonly=False,
        )
        for idx, c in enumerate(parsed)
    ]
    row_ids = [r.id for r in srows]
    mvs = value_service.get_metric_values(db, rev.id, row_ids=row_ids) if row_ids else []
    mv_map = {(m.row_id, m.dim_key): m for m in mvs if m.field_key == "value"}

    rows_out: list[RowOut] = []
    for sr in srows:
        attrs = sr.attrs or {}
        values: dict[str, CellOut] = {}
        for col in columns:
            mv = mv_map.get((sr.id, col.dim_key))
            if mv is not None:
                values[f"value|{col.dim_key}"] = _cell_out(mv)
        name = attrs.get("name") or attrs.get("indexName") or attrs.get("bushingName") or sr.row_key
        rows_out.append(
            RowOut(
                row_id=sr.id,
                row_key=sr.row_key,
                name=str(name),
                section_key=sr.section_key or "",
                unit=attrs.get("unit"),
                direction="higher",
                sort_no=sr.sort_no,
                attrs={k: v for k, v in attrs.items() if k != "meta"},
                values=values,
            )
        )

    meta = {
        "info_fields": [{"key": k, "label": lb} for k, lb in spec.get("info_fields", [])],
        "columns_meta": parsed,
        "value_field": "value",
        "module_key": module_key,
    }
    return PanelOut(
        key=panel["key"],
        label=panel["label"],
        layout=LAYOUT_FIELD_BY_DIM,
        module_key=module_key,
        editable=True,
        columns=columns,
        fields=[FieldOut(field_key="value", label="目标值", value_type="text", sort_no=0)],
        rows=rows_out,
        meta=meta,
        hint=panel.get("hint"),
    )


# ================================================================ 体系文件面板
def _docs_panel(db: Session, panel: dict, platform: Platform) -> PanelOut:
    published = revision_service.latest_published(db, SCOPE_PLATFORM, platform.id)
    items = []
    for item in panel.get("doc_items") or []:
        items.append(
            {
                "code": item["code"],
                "label": item["label"],
                "source_page": item.get("source_page"),
                "status": "ready" if published else "missing",
                "version": f"V{published.rev_no}" if published else None,
                "generated_at": iso(published.published_at) if published and published.published_at else None,
            }
        )
    return PanelOut(
        key=panel["key"],
        label=panel["label"],
        layout=LAYOUT_DOCS,
        editable=False,
        meta={"items": items, "version": f"V{published.rev_no}" if published else None},
        hint=panel.get("hint"),
    )


# ================================================================ 平台页装配
def build_platform_page(
    db: Session,
    platform_id: str,
    page_key: str,
    revision: str | None = None,
    actor=None,
) -> PageView:
    platform = db.get(Platform, platform_id)
    if platform is None:
        raise NotFoundError("平台不存在")
    view = get_view(page_key)
    if view["scope"] != SCOPE_PLATFORM:
        raise ValidationError(f"页面 {page_key} 不属于平台开发")
    rev = resolve_revision(db, SCOPE_PLATFORM, platform_id, revision, actor)

    sources = _load_sources(db, rev.id)
    form_values = _load_form_values(db, rev.id)

    computed_by_ds: dict[str, dict] = {}
    if view["page_key"] == "platform-target":
        matrix = platform_target_service.get_platform_target(db, platform_id, revision_id=rev.id)
        computed_by_ds = {d["code"]: d.get("computed") or {} for d in matrix.get("datasets") or []}

    panels: list[PanelOut] = []
    for panel in view["panels"]:
        layout = panel["layout"]
        if layout == LAYOUT_FORM:
            defaults = None
            if view["page_key"] in ("platform-sim-basic", "platform-sim-ext"):
                defaults = _sim_defaults(db, platform_id, panel.get("section_key") or panel["key"])
            panels.append(_form_panel_out(panel, form_values, defaults))
        elif layout == LAYOUT_SOURCES:
            panels.append(
                PanelOut(
                    key=panel["key"],
                    label=panel["label"],
                    layout=layout,
                    editable=True,
                    columns=[
                        ColumnOut(dim_key=f"vehicle:{s['source_id']}", label=s["label"] or ROLE_LABELS.get(s["role"], s["role"]), role=s["role"], sort_no=idx, source_id=s["source_id"])
                        for idx, s in enumerate(sources)
                    ],
                    meta={"roles": panel.get("roles") or []},
                    hint=panel.get("hint"),
                )
            )
        elif layout == LAYOUT_METRIC_BY_DIM:
            panels.extend(
                _target_panels(
                    db,
                    rev,
                    platform_id,
                    "本平台",
                    "platform",
                    [panel],
                    computed_by_ds,
                )
            )
        elif layout == LAYOUT_FIELD_BY_DIM:
            panels.append(_system_panel(db, panel, platform_id, rev))
        elif layout == LAYOUT_DOCS:
            panels.append(_docs_panel(db, panel, platform))
        else:
            panels.append(
                PanelOut(
                    key=panel["key"],
                    label=panel["label"],
                    layout=layout or LAYOUT_PLACEHOLDER,
                    editable=False,
                    hint=panel.get("hint"),
                )
            )

    return PageView(
        page_key=view["page_key"],
        title=view["title"],
        revision=_revision_out(rev),
        platform={
            "id": platform.id,
            "code": platform.code,
            "name": platform.name,
            "platform_type": platform.platform_type,
            "has_high_low": platform.has_high_low,
            "suspension_schemes": structure_service.structure_schemes(db, platform.id)["suspension_schemes"],
            "powertrain_schemes": structure_service.structure_schemes(db, platform.id)["powertrain_schemes"],
        },
        sources=_sources_payload(sources),
        panels=panels,
        notes=_load_notes(db, rev.id, view["page_key"]),
        vehicles=[v.serialize() for v in db.scalars(select(VehicleRef).order_by(VehicleRef.vin, VehicleRef.id))],
    )


# ================================================================ 子项目页装配
def _ref_pin(db: Session, sub: SubProject, refs: list[dict]) -> dict | None:
    pref = next((r for r in refs if r.get("ref_scope_type") == SCOPE_PROJECT), None)
    if pref is None:
        return None
    latest = revision_service.latest_published(db, SCOPE_PROJECT, sub.project_id)
    pinned = pref.get("mode") == "pinned"
    resolved_rev_no = pref.get("resolved_rev_no")
    return {
        "ref_scope_type": SCOPE_PROJECT,
        "ref_scope_id": sub.project_id,
        "revision_id": pref.get("resolved_revision_id"),
        "rev_no": resolved_rev_no,
        "pinned": pinned,
        "stale": bool(pref.get("upstream_changed")),
        "latest_revision_id": latest.id if latest else None,
        "latest_rev_no": latest.rev_no if latest else None,
        "has_newer": bool(pinned and latest is not None and resolved_rev_no is not None and latest.rev_no > resolved_rev_no),
    }


def build_sub_project_page(
    db: Session,
    sub_project_id: str,
    page_key: str,
    revision: str | None = None,
    actor=None,
) -> PageView:
    sub = db.get(SubProject, sub_project_id)
    if sub is None:
        raise NotFoundError("子项目不存在")
    view = get_view(page_key)
    if view["scope"] != SCOPE_SUB_PROJECT:
        raise ValidationError(f"页面 {page_key} 不属于子项目")
    rev = resolve_revision(db, SCOPE_SUB_PROJECT, sub_project_id, revision, actor)

    sources = _load_sources(db, rev.id)
    form_values = _load_form_values(db, rev.id)
    matrix = target_service.get_target_definition(db, sub_project_id, revision_id=rev.id)
    computed_by_ds = {d["code"]: d.get("computed") or {} for d in matrix.get("datasets") or []}
    refs = matrix.get("refs") or []

    panels: list[PanelOut] = []
    for panel in view["panels"]:
        layout = panel["layout"]
        if layout == LAYOUT_FORM:
            panels.append(_form_panel_out(panel, form_values))
        elif layout == LAYOUT_METRIC_BY_DIM:
            panels.extend(_target_panels(db, rev, sub.id, "本项目", "self", [panel], computed_by_ds))
        elif layout == LAYOUT_SOURCES:
            panels.append(
                PanelOut(
                    key=panel["key"],
                    label=panel["label"],
                    layout=layout,
                    editable=True,
                    columns=[
                        ColumnOut(dim_key=f"vehicle:{s['source_id']}", label=s["label"], role=s["role"], sort_no=idx, source_id=s["source_id"])
                        for idx, s in enumerate(sources)
                    ],
                    hint=panel.get("hint"),
                )
            )
        else:
            panels.append(
                PanelOut(key=panel["key"], label=panel["label"], layout=layout, editable=False, hint=panel.get("hint"))
            )

    return PageView(
        page_key=view["page_key"],
        title=view["title"],
        revision=_revision_out(rev),
        ref_pin=_ref_pin(db, sub, refs),
        sub_project={
            **(matrix.get("sub_project") or {}),
            "id": sub.id,
            "name": sub.name,
            "project_id": sub.project_id,
            "platform_id": sub.platform_id,
        },
        sources=_sources_payload(sources),
        project_derived=matrix.get("context") or {},
        panels=panels,
        notes=_load_notes(db, rev.id, view["page_key"]),
        vehicles=[v.serialize() for v in db.scalars(select(VehicleRef).order_by(VehicleRef.vin, VehicleRef.id))],
    )


# ================================================================ 写辅助
def _require_draft_for_page(db: Session, rev: Revision, page_key: str, actor) -> None:
    if rev.status != "draft":
        raise ConflictError("当前版本已提交审批或已发布，不可编辑")
    view = get_view(page_key)
    domains = view.get("domains") or []
    domain_key = domains[0] if domains else ""
    member_service.require_edit(db, actor, rev.scope_type, rev.scope_id, domain_key)


def _audit(db: Session, rev: Revision, action: str, actor, payload: dict | None = None) -> None:
    audit_service.log(
        db,
        "revision",
        rev.id,
        action,
        actor_id=actor.id if actor else None,
        payload=payload or {},
    )


# ================================================================ 写接口
def write_cells(db: Session, rev: Revision, page_key: str, items: list, actor) -> int:
    """批量 upsert 指标单元格（单 savepoint，版本冲突整批回滚 → 409 STALE_VERSION）。"""
    _require_draft_for_page(db, rev, page_key, actor)
    if not items:
        return 0
    row_ids = {it.row_id for it in items}
    valid = set(db.scalars(select(StructureRow.id).where(StructureRow.id.in_(row_ids))))
    missing = row_ids - valid
    if missing:
        raise ValidationError(f"结构行不存在：{sorted(missing)[:3]}")
    payload = []
    for it in items:
        d = it.model_dump() if hasattr(it, "model_dump") else dict(it)
        d.setdefault("field_key", "value")
        d.setdefault("dim_key", "self")
        payload.append(d)
    try:
        value_service.upsert_metric_values(db, rev.id, payload, actor_id=actor.id if actor else None, force=False)
        _audit(db, rev, "page_cells_written", actor, {"page_key": page_key, "count": len(payload)})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return len(payload)


def write_form(db: Session, rev: Revision, page_key: str, items: list, actor) -> int:
    """表单值批量 upsert：入参 (section_key, field_key)，按配方翻译成逻辑域 form_key。"""
    _require_draft_for_page(db, rev, page_key, actor)
    if not items:
        return 0
    grouped: dict[str, list[dict]] = {}
    for item in items:
        d = item.model_dump() if hasattr(item, "model_dump") else dict(item)
        form_key = form_key_for(page_key, d.get("section_key") or "")
        entry = {"field_key": d["field_key"], "value_text": d.get("value_text")}
        if d.get("version") is not None:
            entry["version"] = d["version"]
        grouped.setdefault(form_key, []).append(entry)
    try:
        written = 0
        for form_key, rows in grouped.items():
            value_service.upsert_form_values(
                db, rev.id, form_key, "", rows, actor_id=actor.id if actor else None, force=False
            )
            written += len(rows)
        _audit(db, rev, "page_form_written", actor, {"page_key": page_key, "count": written})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return written


def write_sources(db: Session, rev: Revision, page_key: str, sources: list[SourceIn], actor) -> None:
    _require_draft_for_page(db, rev, page_key, actor)
    entities = []
    for src in sources:
        entities.append(
            {
                "key": src.key or "",
                "role": src.role,
                "vehicle_id": src.vehicle_id,
                "attachment_id": src.attachment_id,
            }
        )
    try:
        value_service.replace_vehicle_sources(
            db, rev.id, entities, actor_id=actor.id if actor else None
        )
        _audit(db, rev, "page_sources_written", actor, {"page_key": page_key, "count": len(entities)})
        db.commit()
    except Exception:
        db.rollback()
        raise


def add_note(db: Session, rev: Revision, page_key: str, payload: NoteIn, actor) -> dict:
    _require_draft_for_page(db, rev, page_key, actor)
    note_key = f"{page_key}.{payload.note_type or 'summary'}"
    try:
        note = value_service.upsert_note(
            db,
            rev.id,
            note_key,
            payload.content,
            payload.row_id or "",
            actor_id=actor.id if actor else None,
            attachment_id=payload.attachment_id,
        )
        _audit(db, rev, "page_note_written", actor, {"page_key": page_key, "note_key": note_key})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"note_id": note.id, "note_key": note.note_key, "row_id": note.row_key}


def pin_reference(db: Session, rev: Revision, page_key: str, ref_revision_id: str | None, actor) -> dict:
    """子项目页引用开发策划：传版本 id 钉住（只能已发布），传 None 跟随最新已发布。"""
    _require_draft_for_page(db, rev, page_key, actor)
    if rev.scope_type != SCOPE_SUB_PROJECT:
        raise ValidationError("只有子项目版本线支持引用开发策划")
    sub = db.get(SubProject, rev.scope_id)
    if sub is None:
        raise NotFoundError("子项目不存在")
    mode = "pinned" if ref_revision_id else "follow_latest"
    return ref_service.set_ref_mode(
        db, rev.id, SCOPE_PROJECT, sub.project_id, mode, ref_revision_id, actor
    )


def apply_bds(db: Session, rev: Revision, page_key: str, dataset: str, score: str, actor) -> dict:
    """BDS 预设值写入当前草稿：只写 target.objective_* 的 self 列。"""
    _require_draft_for_page(db, rev, page_key, actor)
    if rev.scope_type != SCOPE_SUB_PROJECT:
        raise ValidationError("BDS 自动填充只适用于目标定义（子项目）")
    result = target_service.bds_fill(db, rev.scope_id, dataset, score, revision_id=rev.id)
    rows_by_ds = target_service._rows_by_dataset(db, rev.scope_id)
    rows = rows_by_ds.get(dataset) or []
    row_map = {r.row_key: r for r in rows}
    items = []
    for metric_key, raw in (result.get("values") or {}).items():
        row = row_map.get(metric_key)
        if row is None or raw in (None, ""):
            continue
        items.append(
            {
                "row_id": row.id,
                "field_key": "value",
                "dim_key": "self",
                "value_form": None,
                "text_value": str(raw),
            }
        )
    try:
        if items:
            value_service.upsert_metric_values(
                db, rev.id, items, actor_id=actor.id if actor else None, force=True
            )
        _audit(db, rev, "page_bds_filled", actor, {"page_key": page_key, "dataset": dataset, "score": score, "updated": len(items)})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"dataset": dataset, "score": score, "updated": len(items), "values": result.get("values") or {}}


def project_derived(db: Session, sub: SubProject, ref_revision_id: str | None) -> dict:
    """兼容保留：读取引用开发策划派生字段。"""
    if not ref_revision_id:
        return {}
    pref = db.get(Revision, ref_revision_id)
    if pref is None:
        return {}
    sources, context = target_service._referenced_sources(db, pref, sub)
    return {**context, "sources": sources}
