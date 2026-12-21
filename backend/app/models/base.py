"""模型基类、主键与时间工具。

约定（见 docs/数据库设计说明-v2.md §9）：
- 主键统一 UUIDv7 字符串（时间有序，便于索引）；
- 库里时间一律存 UTC naive（SQLite 不存时区），出 API 层用 iso() 转带 Z 的 ISO 串；
- JSON 列 SQLite 为 TEXT-JSON，PostgreSQL 自动切 JSONB；
- 约束统一命名约定，配合 Alembic 迁移。
"""
from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase

# SQLite 存 TEXT，PostgreSQL 自动切 JSONB
JSONType = JSON().with_variant(JSONB(), "postgresql")

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utcnow() -> datetime:
    """当前 UTC 时间（naive，库内统一口径）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt: datetime | None) -> str | None:
    """库内 naive UTC → API 层带 Z 的 ISO 字符串。"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.isoformat(timespec="seconds") + "Z"
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def uuid7() -> str:
    """RFC 9562 UUIDv7：48 位毫秒时间戳 + 版本 + 随机。"""
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    value = ((ms & ((1 << 48) - 1)) << 80)
    value |= 0x7 << 76
    value |= ((rand >> 62) & 0xFFF) << 64
    value |= 0x2 << 62
    value |= rand & ((1 << 62) - 1)
    return str(uuid.UUID(int=value))


def new_id() -> str:
    return uuid7()


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def now_col():
    """DateTime(timezone=True) 列类型（SQLite 上存 naive UTC）。"""
    return DateTime(timezone=True)
