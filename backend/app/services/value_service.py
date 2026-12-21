"""值层通用读写（6 张表）：form_value / form_row / metric_value / vehicle_source / note / vehicle_part_choice。

乐观锁（设计文档 §4.7）：
- 读取返回 version；
- 更新 `UPDATE ... SET version=version+1 ... WHERE id=? AND version=?`，影响 0 行 → 收集冲突；
- 批量提交在单个 savepoint 内完成，任一条冲突整批回滚，返回全部 conflicts（409 STALE_VERSION）；
- 调用方带 version 即启用校验；不带 version（或 force=True）为整页覆盖语义（仍 version+1 并记 updated_by）。
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..errors import StaleVersionError
from ..models import (
    FormRow,
    FormValue,
    MetricValue,
    Note,
    VehiclePartChoice,
    VehicleSource,
    iso,
    new_id,
    utcnow,
)

_RANGE_RE = re.compile(r"^[\(\[（]\s*(-?\d+(?:\.\d+)?)\s*[,，]\s*(-?\d+(?:\.\d+)?)\s*[\)\]）]$")
_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def to_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def parse_numeric(text: str | None) -> tuple[Decimal | None, Decimal | None]:
    """从保真文本解析可查询数值 → (num_min, num_max)。

    - 区间 `(a,b)` / `[a,b]` → (a, b)
    - 其它（plain / ≤n / ≥n / ±n / 含数字文本）→ (首个数字, 首个数字)
    - 无数值 → (None, None)
    """
    if text is None:
        return None, None
    s = str(text).strip()
    if not s:
        return None, None
    m = _RANGE_RE.match(s)
    if m:
        return to_decimal(m.group(1)), to_decimal(m.group(2))
    m = _NUM_RE.search(s)
    if m:
        n = to_decimal(m.group(0))
        return n, n
    return None, None


def _text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _conflict(obj, expected: int, key: dict, current_value) -> dict:
    return {
        "key": key,
        "id": obj.id,
        "expected_version": expected,
        "current_version": obj.version,
        "updated_by": obj.updated_by,
        "updated_at": iso(obj.updated_at),
        "current_value": current_value,
    }


# ================================================================ form_value
def get_form_values(db: Session, revision_id: str, form_key: str, sub_key: str = "") -> dict[str, FormValue]:
    rows = db.scalars(
        select(FormValue).where(
            FormValue.revision_id == revision_id,
            FormValue.form_key == form_key,
            FormValue.sub_key == sub_key,
        )
    )
    return {r.field_key: r for r in rows}


def get_form_map(db: Session, revision_id: str, form_key: str, sub_key: str = "") -> dict[str, str]:
    return {k: (v.value_text or "") for k, v in get_form_values(db, revision_id, form_key, sub_key).items()}


def get_form_maps_by_sub(db: Session, revision_id: str, form_key: str) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for r in db.scalars(select(FormValue).where(FormValue.revision_id == revision_id, FormValue.form_key == form_key)):
        out.setdefault(r.sub_key, {})[r.field_key] = r.value_text or ""
    return out


def upsert_form_values(
    db: Session,
    revision_id: str,
    form_key: str,
    sub_key: str,
    items: list[dict],
    *,
    actor_id: str | None = None,
    force: bool = False,
) -> dict[str, FormValue]:
    """批量 upsert form_value（单 savepoint，冲突整批回滚）。item: field_key / value_text / num_value / version。"""
    sub_key = sub_key or ""
    conflicts: list[dict] = []
    now = utcnow()
    with db.begin_nested():
        for it in items:
            fk = it["field_key"]
            vt = _text(it.get("value_text"))
            nv = to_decimal(it.get("num_value"))
            if nv is None and it.get("num_value") is None:
                nv = parse_numeric(vt)[0] if vt is not None and _is_plain_number(vt) else None
            ver = it.get("version")
            existing = db.scalar(
                select(FormValue)
                .where(
                    FormValue.revision_id == revision_id,
                    FormValue.form_key == form_key,
                    FormValue.sub_key == sub_key,
                    FormValue.field_key == fk,
                )
                .execution_options(populate_existing=True)
            )
            if existing is None:
                if ver not in (None, 0) and not force:
                    conflicts.append(
                        {
                            "key": {"form_key": form_key, "sub_key": sub_key, "field_key": fk},
                            "id": None,
                            "expected_version": ver,
                            "current_version": 0,
                            "updated_by": None,
                            "updated_at": None,
                            "current_value": None,
                        }
                    )
                    continue
                db.add(
                    FormValue(
                        id=new_id(),
                        revision_id=revision_id,
                        form_key=form_key,
                        sub_key=sub_key,
                        field_key=fk,
                        value_text=vt,
                        num_value=nv,
                        version=1,
                        updated_by=actor_id,
                        updated_at=now,
                    )
                )
                db.flush()
                continue
            if ver is not None and not force:
                res = db.execute(
                    update(FormValue)
                    .where(FormValue.id == existing.id, FormValue.version == ver)
                    .values(value_text=vt, num_value=nv, version=FormValue.version + 1, updated_by=actor_id, updated_at=now)
                )
                if res.rowcount == 0:
                    cur = db.scalar(
                        select(FormValue).where(FormValue.id == existing.id).execution_options(populate_existing=True)
                    )
                    conflicts.append(_conflict(cur, ver, {"form_key": form_key, "sub_key": sub_key, "field_key": fk}, cur.value_text))
                    continue
            else:
                db.execute(
                    update(FormValue)
                    .where(FormValue.id == existing.id)
                    .values(value_text=vt, num_value=nv, version=FormValue.version + 1, updated_by=actor_id, updated_at=now)
                )
        if conflicts:
            raise StaleVersionError(conflicts)
    db.expire_all()
    return get_form_values(db, revision_id, form_key, sub_key)


def _is_plain_number(text: str) -> bool:
    return bool(re.fullmatch(r"[-+]?\d+(?:\.\d+)?", text.strip()))


def delete_form_value(db: Session, item_id: str, version: int | None) -> None:
    """删除 form_value；带 version 时校验乐观锁，不匹配 → 409。"""
    with db.begin_nested():
        row = db.scalar(select(FormValue).where(FormValue.id == item_id).execution_options(populate_existing=True))
        if row is None:
            return
        if version is not None and row.version != version:
            raise StaleVersionError(
                [
                    {
                        "key": {"form_key": row.form_key, "sub_key": row.sub_key, "field_key": row.field_key},
                        "id": item_id,
                        "expected_version": version,
                        "current_version": row.version,
                        "updated_by": row.updated_by,
                        "updated_at": iso(row.updated_at),
                        "current_value": row.value_text,
                    }
                ]
            )
        db.execute(delete(FormValue).where(FormValue.id == item_id))
    db.expire_all()


# ================================================================ form_row
def get_form_rows(db: Session, revision_id: str, form_key: str, sub_key: str | None = None) -> list[FormRow]:
    stmt = select(FormRow).where(FormRow.revision_id == revision_id, FormRow.form_key == form_key)
    if sub_key is not None:
        stmt = stmt.where(FormRow.sub_key == sub_key)
    return list(db.scalars(stmt.order_by(FormRow.sub_key, FormRow.sort_no, FormRow.id)))


def upsert_form_row(
    db: Session,
    revision_id: str,
    form_key: str,
    sub_key: str,
    row_key: str,
    data: dict,
    sort_no: int = 0,
    *,
    actor_id: str | None = None,
    version: int | None = None,
    force: bool = False,
) -> FormRow:
    sub_key = sub_key or ""
    now = utcnow()
    existing = db.scalar(
        select(FormRow)
        .where(
            FormRow.revision_id == revision_id,
            FormRow.form_key == form_key,
            FormRow.sub_key == sub_key,
            FormRow.row_key == row_key,
        )
        .execution_options(populate_existing=True)
    )
    if existing is None:
        if version not in (None, 0) and not force:
            raise StaleVersionError(
                [
                    {
                        "key": {"form_key": form_key, "sub_key": sub_key, "row_key": row_key},
                        "id": None,
                        "expected_version": version,
                        "current_version": 0,
                        "updated_by": None,
                        "updated_at": None,
                        "current_value": None,
                    }
                ]
            )
        row = FormRow(
            id=new_id(),
            revision_id=revision_id,
            form_key=form_key,
            sub_key=sub_key,
            row_key=row_key,
            sort_no=sort_no,
            data=data,
            version=1,
            updated_by=actor_id,
            updated_at=now,
        )
        db.add(row)
        db.flush()
        return row
    if version is not None and not force:
        res = db.execute(
            update(FormRow)
            .where(FormRow.id == existing.id, FormRow.version == version)
            .values(data=data, sort_no=sort_no, version=FormRow.version + 1, updated_by=actor_id, updated_at=now)
        )
        if res.rowcount == 0:
            cur = db.scalar(select(FormRow).where(FormRow.id == existing.id).execution_options(populate_existing=True))
            raise StaleVersionError(
                [
                    {
                        "key": {"form_key": form_key, "sub_key": sub_key, "row_key": row_key},
                        "id": existing.id,
                        "expected_version": version,
                        "current_version": cur.version,
                        "updated_by": cur.updated_by,
                        "updated_at": iso(cur.updated_at),
                        "current_value": cur.data,
                    }
                ]
            )
    else:
        db.execute(
            update(FormRow)
            .where(FormRow.id == existing.id)
            .values(data=data, sort_no=sort_no, version=FormRow.version + 1, updated_by=actor_id, updated_at=now)
        )
    db.expire_all()
    return db.scalar(
        select(FormRow).where(
            FormRow.revision_id == revision_id,
            FormRow.form_key == form_key,
            FormRow.sub_key == sub_key,
            FormRow.row_key == row_key,
        )
    )


def replace_form_rows(
    db: Session,
    revision_id: str,
    form_key: str,
    sub_key: str,
    rows: list[tuple[str, dict]],
    *,
    actor_id: str | None = None,
) -> None:
    """整组替换（逐行表单保存：删除该域现有行后按序重建，version 从 1 开始）。"""
    sub_key = sub_key or ""
    db.execute(
        delete(FormRow).where(
            FormRow.revision_id == revision_id,
            FormRow.form_key == form_key,
            FormRow.sub_key == sub_key,
        )
    )
    now = utcnow()
    for idx, (row_key, data) in enumerate(rows):
        db.add(
            FormRow(
                id=new_id(),
                revision_id=revision_id,
                form_key=form_key,
                sub_key=sub_key,
                row_key=row_key,
                sort_no=idx,
                data=data,
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
        )
    db.flush()


def delete_form_rows(db: Session, revision_id: str, form_key: str, sub_key: str | None = None) -> None:
    stmt = delete(FormRow).where(FormRow.revision_id == revision_id, FormRow.form_key == form_key)
    if sub_key is not None:
        stmt = stmt.where(FormRow.sub_key == sub_key)
    db.execute(stmt)


# ================================================================ metric_value
def get_metric_values(
    db: Session,
    revision_id: str,
    *,
    dim_key: str | None = None,
    row_ids: list[str] | None = None,
) -> list[MetricValue]:
    stmt = select(MetricValue).where(MetricValue.revision_id == revision_id)
    if dim_key is not None:
        stmt = stmt.where(MetricValue.dim_key == dim_key)
    if row_ids is not None:
        if not row_ids:
            return []
        stmt = stmt.where(MetricValue.row_id.in_(row_ids))
    return list(db.scalars(stmt))


def upsert_metric_values(
    db: Session,
    revision_id: str,
    items: list[dict],
    *,
    actor_id: str | None = None,
    force: bool = False,
) -> list[MetricValue]:
    """批量 upsert metric_value（单 savepoint，冲突整批回滚）。

    item: row_id, field_key(default 'value'), dim_key(default 'self'), value_form, text_value,
          num_min, num_max, unit, version
    """
    conflicts: list[dict] = []
    now = utcnow()
    with db.begin_nested():
        for it in items:
            row_id = it["row_id"]
            field_key = it.get("field_key") or "value"
            dim_key = it.get("dim_key") or "self"
            tv = it.get("text_value")
            if tv is not None and not isinstance(tv, str):
                tv = _text(tv)
            nmin = to_decimal(it.get("num_min"))
            nmax = to_decimal(it.get("num_max"))
            if nmin is None and nmax is None and tv:
                nmin, nmax = parse_numeric(tv)
            ver = it.get("version")
            existing = db.scalar(
                select(MetricValue)
                .where(
                    MetricValue.revision_id == revision_id,
                    MetricValue.row_id == row_id,
                    MetricValue.field_key == field_key,
                    MetricValue.dim_key == dim_key,
                )
                .execution_options(populate_existing=True)
            )
            values = {
                "value_form": it.get("value_form"),
                "text_value": tv,
                "num_min": nmin,
                "num_max": nmax,
                "unit": it.get("unit"),
            }
            if existing is None:
                if ver not in (None, 0) and not force:
                    conflicts.append(
                        {
                            "key": {"row_id": row_id, "field_key": field_key, "dim_key": dim_key},
                            "id": None,
                            "expected_version": ver,
                            "current_version": 0,
                            "updated_by": None,
                            "updated_at": None,
                            "current_value": None,
                        }
                    )
                    continue
                db.add(
                    MetricValue(
                        id=new_id(),
                        revision_id=revision_id,
                        row_id=row_id,
                        field_key=field_key,
                        dim_key=dim_key,
                        version=1,
                        updated_by=actor_id,
                        updated_at=now,
                        **values,
                    )
                )
                db.flush()
                continue
            if ver is not None and not force:
                res = db.execute(
                    update(MetricValue)
                    .where(MetricValue.id == existing.id, MetricValue.version == ver)
                    .values(version=MetricValue.version + 1, updated_by=actor_id, updated_at=now, **values)
                )
                if res.rowcount == 0:
                    cur = db.scalar(
                        select(MetricValue).where(MetricValue.id == existing.id).execution_options(populate_existing=True)
                    )
                    conflicts.append(
                        _conflict(cur, ver, {"row_id": row_id, "field_key": field_key, "dim_key": dim_key}, cur.text_value)
                    )
                    continue
            else:
                db.execute(
                    update(MetricValue)
                    .where(MetricValue.id == existing.id)
                    .values(version=MetricValue.version + 1, updated_by=actor_id, updated_at=now, **values)
                )
        if conflicts:
            raise StaleVersionError(conflicts)
    db.expire_all()
    return get_metric_values(db, revision_id, dim_key=None)


def delete_metric_value(db: Session, item_id: str, version: int | None) -> None:
    """删除 metric_value；带 version 时校验乐观锁，不匹配 → 409。"""
    with db.begin_nested():
        row = db.scalar(select(MetricValue).where(MetricValue.id == item_id).execution_options(populate_existing=True))
        if row is None:
            return
        if version is not None and row.version != version:
            raise StaleVersionError(
                [
                    {
                        "key": {"row_id": row.row_id, "field_key": row.field_key, "dim_key": row.dim_key},
                        "id": item_id,
                        "expected_version": version,
                        "current_version": row.version,
                        "updated_by": row.updated_by,
                        "updated_at": iso(row.updated_at),
                        "current_value": row.text_value,
                    }
                ]
            )
        db.execute(delete(MetricValue).where(MetricValue.id == item_id))
    db.expire_all()


# ================================================================ note
def get_notes(db: Session, revision_id: str, note_key: str | None = None) -> list[Note]:
    stmt = select(Note).where(Note.revision_id == revision_id)
    if note_key is not None:
        stmt = stmt.where(Note.note_key == note_key)
    return list(db.scalars(stmt.order_by(Note.note_key, Note.row_key)))


def upsert_note(
    db: Session,
    revision_id: str,
    note_key: str,
    content: str | None,
    row_key: str = "",
    *,
    actor_id: str | None = None,
    attachment_id: str | None = None,
    version: int | None = None,
    force: bool = False,
) -> Note:
    row_key = row_key or ""
    now = utcnow()
    existing = db.scalar(
        select(Note)
        .where(Note.revision_id == revision_id, Note.note_key == note_key, Note.row_key == row_key)
        .execution_options(populate_existing=True)
    )
    if existing is None:
        if version not in (None, 0) and not force:
            raise StaleVersionError(
                [
                    {
                        "key": {"note_key": note_key, "row_key": row_key},
                        "id": None,
                        "expected_version": version,
                        "current_version": 0,
                        "updated_by": None,
                        "updated_at": None,
                        "current_value": None,
                    }
                ]
            )
        row = Note(
            id=new_id(),
            revision_id=revision_id,
            note_key=note_key,
            row_key=row_key,
            content=content,
            attachment_id=attachment_id,
            version=1,
            updated_by=actor_id,
            updated_at=now,
        )
        db.add(row)
        db.flush()
        return row
    if version is not None and not force:
        res = db.execute(
            update(Note)
            .where(Note.id == existing.id, Note.version == version)
            .values(content=content, attachment_id=attachment_id, version=Note.version + 1, updated_by=actor_id, updated_at=now)
        )
        if res.rowcount == 0:
            cur = db.scalar(select(Note).where(Note.id == existing.id).execution_options(populate_existing=True))
            raise StaleVersionError(
                [
                    {
                        "key": {"note_key": note_key, "row_key": row_key},
                        "id": existing.id,
                        "expected_version": version,
                        "current_version": cur.version,
                        "updated_by": cur.updated_by,
                        "updated_at": iso(cur.updated_at),
                        "current_value": cur.content,
                    }
                ]
            )
    else:
        db.execute(
            update(Note)
            .where(Note.id == existing.id)
            .values(content=content, attachment_id=attachment_id, version=Note.version + 1, updated_by=actor_id, updated_at=now)
        )
    db.expire_all()
    return db.scalar(select(Note).where(Note.revision_id == revision_id, Note.note_key == note_key, Note.row_key == row_key))


# ================================================================ vehicle_source
def get_vehicle_sources(db: Session, revision_id: str) -> list[VehicleSource]:
    return list(db.scalars(select(VehicleSource).where(VehicleSource.revision_id == revision_id)))


def replace_vehicle_sources(
    db: Session,
    revision_id: str,
    entities: list[dict],
    *,
    actor_id: str | None = None,
) -> dict[str, VehicleSource]:
    """整组替换车型列（self 列不落库）。entities: [{key, role, vehicle_id}] → 返回 key→VehicleSource 映射。

    key 形如 "e:<vehicle_source.id>" 表示已有列（保留 id，供 metric_value.dim_key='vehicle:<id>' 引用）；其它为新增。
    """
    existing = {vs.id: vs for vs in get_vehicle_sources(db, revision_id)}
    kept_ids: set[str] = set()
    desired: list[dict] = []
    for ent in entities:
        role = ent.get("role")
        if role == "self":
            continue
        key = ent.get("key") or ""
        vid = key[2:] if key.startswith("e:") else None
        reuse = vid if vid in existing and existing[vid].role == role else None
        if reuse:
            kept_ids.add(reuse)
        desired.append({"key": key, "role": role, "vehicle_id": ent.get("vehicle_id"), "reuse": reuse})

    # 1) 删除不再保留的旧列（含角色变化重建）
    for vid, vs in list(existing.items()):
        if vid not in kept_ids:
            db.delete(vs)
    db.flush()

    # 2) 保留列先挪到临时负数 seq，避免唯一键 (revision_id, role, seq) 在重排时瞬时冲突
    for idx, vid in enumerate(kept_ids):
        db.execute(update(VehicleSource).where(VehicleSource.id == vid).values(seq=-(idx + 1)))
    db.flush()

    # 3) 按目标顺序分配最终 seq / vehicle_id，新增列插入
    key_map: dict[str, VehicleSource] = {}
    seq_by_role: dict[str, int] = {}
    now = utcnow()
    for item in desired:
        role = item["role"]
        seq = seq_by_role.get(role, 0)
        seq_by_role[role] = seq + 1
        if item["reuse"]:
            vs = existing[item["reuse"]]
            db.execute(
                update(VehicleSource)
                .where(VehicleSource.id == vs.id)
                .values(seq=seq, vehicle_id=item["vehicle_id"], version=VehicleSource.version + 1, updated_by=actor_id, updated_at=now)
            )
            db.expire(vs)
        else:
            vs = VehicleSource(
                id=new_id(),
                revision_id=revision_id,
                role=role,
                seq=seq,
                vehicle_id=item["vehicle_id"],
                version=1,
                updated_by=actor_id,
                updated_at=now,
            )
            db.add(vs)
        db.flush()
        key_map[item["key"] or f"e:{vs.id}"] = vs
    db.flush()
    return key_map


# ================================================================ vehicle_part_choice
def get_part_choices(db: Session, revision_id: str, sub_project_id: str | None = None) -> list[VehiclePartChoice]:
    stmt = select(VehiclePartChoice).where(VehiclePartChoice.revision_id == revision_id)
    if sub_project_id is not None:
        stmt = stmt.where(VehiclePartChoice.sub_project_id == sub_project_id)
    return list(db.scalars(stmt.order_by(VehiclePartChoice.module_key, VehiclePartChoice.seq)))


def replace_part_choices(
    db: Session,
    revision_id: str,
    sub_project_id: str,
    module_key: str,
    row_ids: list[str],
    *,
    actor_id: str | None = None,
) -> list[VehiclePartChoice]:
    db.execute(
        delete(VehiclePartChoice).where(
            VehiclePartChoice.revision_id == revision_id,
            VehiclePartChoice.sub_project_id == sub_project_id,
            VehiclePartChoice.module_key == module_key,
        )
    )
    now = utcnow()
    out: list[VehiclePartChoice] = []
    for idx, rid in enumerate(row_ids):
        row = VehiclePartChoice(
            id=new_id(),
            revision_id=revision_id,
            sub_project_id=sub_project_id,
            module_key=module_key,
            row_id=rid,
            seq=idx,
            version=1,
            updated_by=actor_id,
            updated_at=now,
        )
        db.add(row)
        out.append(row)
    db.flush()
    return out


def iso_now() -> str:
    return iso(datetime.utcnow())
