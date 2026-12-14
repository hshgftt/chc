"""通用数据层读写助手：matrix_cell / dataset_record 的批量读写与清理。"""
from __future__ import annotations

import uuid
from typing import Any, Iterable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import DataVersion, DatasetRecord, MatrixCell


def new_key(prefix: str = "r") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


# ---------------------------------------------------------------- dataset_record
def get_records(db: Session, owner_type: str, owner_id: int, dataset: str) -> list[DatasetRecord]:
    return list(
        db.scalars(
            select(DatasetRecord)
            .where(
                DatasetRecord.owner_type == owner_type,
                DatasetRecord.owner_id == owner_id,
                DatasetRecord.dataset == dataset,
            )
            .order_by(DatasetRecord.sort_order, DatasetRecord.id)
        )
    )


def get_records_multi(
    db: Session, owner_type: str, owner_ids: Iterable[int], datasets: Iterable[str]
) -> list[DatasetRecord]:
    ids = list(owner_ids)
    if not ids:
        return []
    return list(
        db.scalars(
            select(DatasetRecord)
            .where(
                DatasetRecord.owner_type == owner_type,
                DatasetRecord.owner_id.in_(ids),
                DatasetRecord.dataset.in_(list(datasets)),
            )
            .order_by(DatasetRecord.owner_id, DatasetRecord.dataset, DatasetRecord.sort_order, DatasetRecord.id)
        )
    )


def set_record(db: Session, owner_type: str, owner_id: int, dataset: str, record_key: str, payload: dict, sort_order: int = 0) -> DatasetRecord:
    """单条记录 upsert（单例用 record_key='main'）。"""
    rec = db.scalar(
        select(DatasetRecord).where(
            DatasetRecord.owner_type == owner_type,
            DatasetRecord.owner_id == owner_id,
            DatasetRecord.dataset == dataset,
            DatasetRecord.record_key == record_key,
        )
    )
    if rec is None:
        rec = DatasetRecord(
            owner_type=owner_type,
            owner_id=owner_id,
            dataset=dataset,
            record_key=record_key,
            payload=payload,
            sort_order=sort_order,
        )
        db.add(rec)
    else:
        rec.payload = payload
        rec.sort_order = sort_order
    return rec


def replace_records(
    db: Session, owner_type: str, owner_id: int, dataset: str, items: list[tuple[str | None, dict]]
) -> None:
    """整组替换（列表型数据集）。items = [(record_key|None, payload)]，None 自动生成 key。"""
    db.execute(
        delete(DatasetRecord).where(
            DatasetRecord.owner_type == owner_type,
            DatasetRecord.owner_id == owner_id,
            DatasetRecord.dataset == dataset,
        )
    )
    for idx, (key, payload) in enumerate(items):
        db.add(
            DatasetRecord(
                owner_type=owner_type,
                owner_id=owner_id,
                dataset=dataset,
                record_key=key or new_key(dataset.rsplit(".", 1)[-1][:3]),
                payload=payload,
                sort_order=idx,
            )
        )


# ---------------------------------------------------------------- matrix_cell
def get_cells(
    db: Session, owner_type: str, owner_id: int, datasets: Iterable[str] | None = None
) -> list[MatrixCell]:
    stmt = select(MatrixCell).where(
        MatrixCell.owner_type == owner_type, MatrixCell.owner_id == owner_id
    )
    if datasets is not None:
        stmt = stmt.where(MatrixCell.dataset.in_(list(datasets)))
    return list(db.scalars(stmt.order_by(MatrixCell.id)))


def replace_cells(
    db: Session, owner_type: str, owner_id: int, datasets: Iterable[str], cells: list[dict[str, Any]]
) -> None:
    """整组替换指定数据集的单元格。cells 每项：dataset, row_key, col_key, raw_value, metric_format。"""
    db.execute(
        delete(MatrixCell).where(
            MatrixCell.owner_type == owner_type,
            MatrixCell.owner_id == owner_id,
            MatrixCell.dataset.in_(list(datasets)),
        )
    )
    seen: set[tuple[str, str, str]] = set()
    for c in cells:
        pos = (c["dataset"], c["row_key"], c["col_key"])
        if pos in seen:
            continue
        seen.add(pos)
        db.add(
            MatrixCell(
                owner_type=owner_type,
                owner_id=owner_id,
                dataset=c["dataset"],
                row_key=c["row_key"],
                col_key=c["col_key"],
                raw_value=c.get("raw_value") or "",
                metric_format=c.get("metric_format"),
            )
        )


def delete_owner_data(db: Session, owner_type: str, owner_ids: Iterable[int]) -> None:
    """主体删除时清理多态数据层（matrix_cell / dataset_record / data_version 没有物理外键）。"""
    ids = list(owner_ids)
    if not ids:
        return
    db.execute(
        delete(MatrixCell).where(MatrixCell.owner_type == owner_type, MatrixCell.owner_id.in_(ids))
    )
    db.execute(
        delete(DatasetRecord).where(
            DatasetRecord.owner_type == owner_type, DatasetRecord.owner_id.in_(ids)
        )
    )
    db.execute(
        delete(DataVersion).where(
            DataVersion.owner_type == owner_type, DataVersion.owner_id.in_(ids)
        )
    )
