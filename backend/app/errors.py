"""业务异常：统一映射为 HTTP 状态码 + 结构化响应体。

- AppError → status_code / code / detail / extra
- StaleVersionError → 409 + code=STALE_VERSION + conflicts 明细（乐观锁）
"""
from __future__ import annotations


class AppError(Exception):
    status_code = 400
    code = "BAD_REQUEST"

    def __init__(self, detail: str, *, code: str | None = None, **extra):
        super().__init__(detail)
        self.detail = detail
        if code:
            self.code = code
        self.extra = extra

    def to_dict(self) -> dict:
        return {"detail": self.detail, "code": self.code, **self.extra}


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class ValidationError(AppError):
    status_code = 400
    code = "VALIDATION_ERROR"


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"


class StaleVersionError(AppError):
    """乐观锁冲突：整批回滚，返回全部冲突项。"""

    status_code = 409
    code = "STALE_VERSION"

    def __init__(self, conflicts: list[dict], detail: str = "数据已被他人修改，请刷新后重试"):
        super().__init__(detail, conflicts=conflicts)
