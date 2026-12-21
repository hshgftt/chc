"""核心机制测试：乐观锁 409、提醒扫描/outbox worker、Alembic 迁移。"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.database import SessionLocal
from app.errors import StaleVersionError
from app.models import (
    FormValue,
    MetricValue,
    Notification,
    Platform,
    Project,
    ReminderRule,
    Revision,
    UserAccount,
    new_id,
    utcnow,
)
from app.services import notification_service, value_service


def _platform_rev(db, ext_id: int = 1) -> tuple[str, str]:
    pa = db.scalar(select(Platform).where(Platform.external_platform_id == ext_id))
    rev = db.scalar(
        select(Revision).where(
            Revision.scope_type == "platform", Revision.scope_id == pa.id, Revision.status == "draft"
        )
    )
    return pa.id, rev.id


# ---------------------------------------------------------------- 乐观锁
def test_optimistic_lock_form_value_batch():
    with SessionLocal() as db:
        _, rev_id = _platform_rev(db)
        fv = value_service.get_form_values(db, rev_id, "platform.basic", "")
        target_row = fv["team.platform_director"]
        other_row = fv["team.platform_rd_manager"]
        v0 = target_row.version
        other_v0 = other_row.version

        # 第一次带 version 更新成功 → version+1
        value_service.upsert_form_values(
            db,
            rev_id,
            "platform.basic",
            "",
            [{"field_key": "team.platform_director", "value_text": "甲", "version": v0}],
            actor_id="admin",
        )
        db.commit()
        cur = value_service.get_form_values(db, rev_id, "platform.basic", "")["team.platform_director"]
        assert cur.value_text == "甲" and cur.version == v0 + 1 and cur.updated_by == "admin"

        # 同一批里：第一条用当前 version（合法），第二条用旧 version（冲突）→ 整批回滚
        with pytest.raises(StaleVersionError) as ei:
            value_service.upsert_form_values(
                db,
                rev_id,
                "platform.basic",
                "",
                [
                    {
                        "field_key": "team.platform_rd_manager",
                        "value_text": "丙",
                        "version": other_v0,
                    },
                    {"field_key": "team.platform_director", "value_text": "乙", "version": v0},
                ],
                actor_id="editor",
            )
        err = ei.value
        assert err.status_code == 409 and err.code == "STALE_VERSION"
        assert len(err.extra["conflicts"]) == 1
        c = err.extra["conflicts"][0]
        assert c["key"] == {"form_key": "platform.basic", "sub_key": "", "field_key": "team.platform_director"}
        assert c["expected_version"] == v0 and c["current_version"] == v0 + 1
        assert c["updated_by"] == "admin" and c["current_value"] == "甲"
        db.rollback()

        # 冲突项未被覆盖；同批合法项也整批回滚
        after = value_service.get_form_map(db, rev_id, "platform.basic", "")
        assert after["team.platform_director"] == "甲"
        assert after["team.platform_rd_manager"] != "丙"

        # force=True 跳过校验（整页覆盖语义），仍 version+1
        value_service.upsert_form_values(
            db,
            rev_id,
            "platform.basic",
            "",
            [{"field_key": "team.platform_director", "value_text": "乙", "version": 1}],
            actor_id="editor",
            force=True,
        )
        db.commit()
        cur2 = value_service.get_form_values(db, rev_id, "platform.basic", "")["team.platform_director"]
        assert cur2.value_text == "乙" and cur2.version == v0 + 2

        # 还原原值，避免影响后续用例
        value_service.upsert_form_values(
            db,
            rev_id,
            "platform.basic",
            "",
            [{"field_key": "team.platform_director", "value_text": "陈总监"}],
            actor_id="admin",
            force=True,
        )
        db.commit()


def test_optimistic_lock_metric_value():
    with SessionLocal() as db:
        _, rev_id = _platform_rev(db)
        mv = db.scalar(select(MetricValue).where(MetricValue.revision_id == rev_id))
        assert mv is not None
        v0 = mv.version
        value_service.upsert_metric_values(
            db,
            rev_id,
            [
                {
                    "row_id": mv.row_id,
                    "field_key": mv.field_key,
                    "dim_key": mv.dim_key,
                    "text_value": "8.8",
                    "value_form": None,
                    "version": v0,
                }
            ],
            actor_id="admin",
        )
        db.commit()
        with pytest.raises(StaleVersionError) as ei:
            value_service.upsert_metric_values(
                db,
                rev_id,
                [
                    {
                        "row_id": mv.row_id,
                        "field_key": mv.field_key,
                        "dim_key": mv.dim_key,
                        "text_value": "9.9",
                        "version": v0,
                    }
                ],
                actor_id="editor",
            )
        c = ei.value.extra["conflicts"][0]
        assert c["expected_version"] == v0 and c["current_version"] == v0 + 1
        db.rollback()
        cur = db.scalar(
            select(MetricValue).where(MetricValue.id == mv.id).execution_options(populate_existing=True)
        )
        assert cur.text_value == "8.8" and cur.version == v0 + 1
        # 还原
        value_service.upsert_metric_values(
            db,
            rev_id,
            [
                {
                    "row_id": mv.row_id,
                    "field_key": mv.field_key,
                    "dim_key": mv.dim_key,
                    "text_value": mv.text_value,
                    "value_form": mv.value_form,
                }
            ],
            actor_id="admin",
            force=True,
        )
        db.commit()


def test_http_stale_version_mapping():
    import asyncio
    import json

    from app.errors import AppError
    from app.main import _handle_app_error, app

    assert AppError in app.exception_handlers
    resp = asyncio.run(
        _handle_app_error(
            None,
            StaleVersionError(
                [{"key": {"field_key": "x"}, "expected_version": 1, "current_version": 2}]
            ),
        )
    )
    assert resp.status_code == 409
    body = json.loads(resp.body)
    assert body["code"] == "STALE_VERSION"
    assert body["conflicts"][0]["expected_version"] == 1
    assert body["detail"]


# ---------------------------------------------------------------- 提醒扫描 / outbox worker
def test_reminder_scan_idempotent_and_worker_dry_run():
    with SessionLocal() as db:
        project = db.scalar(select(Project).where(Project.code == "VP1"))
        admin = db.scalar(select(UserAccount).where(UserAccount.employee_no == "admin"))
        rule = ReminderRule(
            id=new_id(),
            scope_type="project",
            scope_id=project.id,
            remind_type="node_due",
            advance_days=[1],
            recipients={"user_ids": [admin.id]},
            enabled=True,
            created_by=admin.id,
            created_at=utcnow(),
        )
        db.add(rule)
        db.commit()
        try:
            # a_data 节点到期日 2026-06-30，提前 1 天 → 2026-06-29 命中
            now = datetime(2026, 6, 29, 8, 0, 0)
            res = notification_service.scan_reminders(db, now=now)
            assert res["created"] >= 1
            # 幂等：同一窗口重复扫描不重复入队
            res2 = notification_service.scan_reminders(db, now=now)
            assert res2["created"] == 0
            rows = list(
                db.scalars(
                    select(Notification).where(
                        Notification.biz_type == "reminder",
                        Notification.biz_key.like(f"reminder:{rule.id}:%"),
                    )
                )
            )
            assert len(rows) == 1
            n = rows[0]
            assert n.recipient_email == "admin@vd.local"
            assert n.status == "pending" and n.scheduled_at == datetime(2026, 6, 29)

            # dry-run worker（未配置 SMTP）→ sent
            out = notification_service.run_worker(db, now=now)
            assert out["dry_run"] is True and out["sent"] >= 1
            db.refresh(n)
            assert n.status == "sent" and n.sent_at is not None and n.attempts == 1
        finally:
            db.execute(Notification.__table__.delete().where(Notification.biz_key.like(f"reminder:{rule.id}:%")))
            db.delete(rule)
            db.commit()


def test_worker_retry_then_failed_and_stale_recovery():
    with SessionLocal() as db:
        n = notification_service.enqueue(
            db,
            recipient_email="retry@vd.local",
            subject="t",
            body="b",
            biz_type="reminder",
            biz_key=f"test-retry:{new_id()}",
        )
        db.commit()

        def bad_sender(_email, _subject, _body):
            raise RuntimeError("smtp down")

        for i in range(1, notification_service.MAX_ATTEMPTS + 1):
            notification_service.run_worker(db, now=utcnow(), sender=bad_sender)
            db.expire_all()
            row = db.get(Notification, n.id)
            assert row.attempts == i
            if i < notification_service.MAX_ATTEMPTS:
                assert row.status == "pending"
            else:
                assert row.status == "failed" and "smtp down" in (row.error or "")

        # 卡死的 sending（锁超时）被回收并重新发送
        n2 = notification_service.enqueue(
            db,
            recipient_email="stale@vd.local",
            subject="t2",
            body="b2",
            biz_type="reminder",
            biz_key=f"test-stale:{new_id()}",
        )
        db.commit()
        db.execute(
            update(Notification)
            .where(Notification.id == n2.id)
            .values(status="sending", locked_at=utcnow() - timedelta(seconds=600))
        )
        db.commit()
        sent: list[str] = []
        notification_service.run_worker(db, now=utcnow(), sender=lambda e, s, b: sent.append(e))
        db.expire_all()
        row2 = db.get(Notification, n2.id)
        assert row2.status == "sent" and "stale@vd.local" in sent


# ---------------------------------------------------------------- Alembic
def test_alembic_upgrade_head_creates_v2_schema(tmp_path):
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "alembic.db"
    env = {**os.environ, "VD_DATABASE_URL": f"sqlite:///{db_file.as_posix()}"}
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    con = sqlite3.connect(db_file)
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    expected = {
        "structure_module",
        "structure_row",
        "structure_field",
        "revision",
        "revision_ref",
        "metric_value",
        "form_value",
        "form_row",
        "vehicle_source",
        "note",
        "vehicle_part_choice",
        "platform",
        "project",
        "sub_project",
        "vehicle_ref",
        "user_account",
        "attachment",
        "scope_member",
        "approval",
        "reminder_rule",
        "notification",
        "audit_event",
    }
    assert expected <= tables
    assert tables - expected == {"alembic_version"}
    row = con.execute(
        "SELECT sql FROM sqlite_master WHERE type='index' AND name='uq_revision_one_draft'"
    ).fetchone()
    assert row is not None
    sql = row[0].replace('"', "'")
    assert "WHERE status IN ('draft','pending_review')" in sql
    con.close()
