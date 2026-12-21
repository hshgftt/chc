"""API 公共依赖：当前用户（X-User-Id 请求头 → user_account.employee_no / id）。"""
from __future__ import annotations

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..errors import ForbiddenError
from ..models import UserAccount


def get_current_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> UserAccount:
    key = (x_user_id or config.DEFAULT_USER_EMPLOYEE_NO or "admin").strip()
    user = db.get(UserAccount, key)
    if user is None:
        user = db.scalar(select(UserAccount).where(UserAccount.employee_no == key))
    if user is None:
        raise ForbiddenError(f"用户不存在：{key}")
    return user
