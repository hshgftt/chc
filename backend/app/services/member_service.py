"""scope 成员与权限：指派编辑 / 审批人 / 只读（scope_member）。

权限模型（设计文档 §4.2）：
| 动作 | 允许的角色 |
| 查看 | 所有登录用户（默认只读）或 viewer |
| 保存草稿 / 改引用模式 | admin、scope 内 owner / editor（domain_key='' 或匹配当前逻辑域） |
| 提交审批 / 撤销提交 | admin、scope 内 owner / editor |
| 审批通过 / 驳回 | admin、scope 内 approver（且非提交人） |
| 指派编辑 / 管理成员 | admin、scope 内 owner |
| 维护提醒规则 | admin、scope 内 owner |
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domains import SCOPE_SUB_PROJECT, SCOPE_TYPES
from ..errors import ForbiddenError, NotFoundError, ValidationError
from ..models import Platform, Project, ScopeMember, SubProject, UserAccount, new_id, utcnow
from . import audit_service

ROLE_OWNER = "owner"
ROLE_EDITOR = "editor"
ROLE_APPROVER = "approver"
ROLE_VIEWER = "viewer"
ROLES = (ROLE_OWNER, ROLE_EDITOR, ROLE_APPROVER, ROLE_VIEWER)

SCOPE_MODELS = {"platform": Platform, "project": Project, "sub_project": SubProject}


def validate_scope_type(scope_type: str) -> None:
    if scope_type not in SCOPE_TYPES:
        raise ValidationError(f"未知 scope_type：{scope_type}")


def scope_exists(db: Session, scope_type: str, scope_id: str) -> bool:
    model = SCOPE_MODELS.get(scope_type)
    if model is None:
        return False
    return db.get(model, scope_id) is not None


def require_scope_exists(db: Session, scope_type: str, scope_id: str) -> None:
    validate_scope_type(scope_type)
    if not scope_exists(db, scope_type, scope_id):
        raise NotFoundError("主体不存在")


def member_roles(db: Session, user: UserAccount | None, scope_type: str, scope_id: str, domain_key: str = "") -> set[str]:
    """用户在该 scope 的角色集合：domain_key='' 的记录对所有逻辑域生效，另加匹配当前 domain_key 的记录。"""
    if user is None:
        return set()
    rows = db.scalars(
        select(ScopeMember).where(
            ScopeMember.scope_type == scope_type,
            ScopeMember.scope_id == scope_id,
            ScopeMember.user_id == user.id,
        )
    )
    return {r.role for r in rows if r.domain_key in ("", domain_key)}


def is_admin(user: UserAccount | None) -> bool:
    return bool(user is not None and user.is_admin)


def can_edit(db: Session, user, scope_type: str, scope_id: str, domain_key: str = "") -> bool:
    return is_admin(user) or bool(member_roles(db, user, scope_type, scope_id, domain_key) & {ROLE_OWNER, ROLE_EDITOR})


def require_edit(db: Session, user, scope_type: str, scope_id: str, domain_key: str = "") -> None:
    if not can_edit(db, user, scope_type, scope_id, domain_key):
        raise ForbiddenError("无权限：需要该 scope 的编辑权限（editor / owner）或管理员")


def require_submit(db: Session, user, scope_type: str, scope_id: str, domain_key: str = "") -> None:
    if not can_edit(db, user, scope_type, scope_id, domain_key):
        raise ForbiddenError("无权限：需要该 scope 的编辑权限（editor / owner）或管理员才能提交审批")


def require_approve(db: Session, user, scope_type: str, scope_id: str, domain_key: str = "") -> None:
    if is_admin(user):
        return
    if ROLE_APPROVER not in member_roles(db, user, scope_type, scope_id, domain_key):
        raise ForbiddenError("无权限：需要该 scope 的审批人（approver）角色或管理员")


def require_manage(db: Session, user, scope_type: str, scope_id: str) -> None:
    if is_admin(user):
        return
    if ROLE_OWNER not in member_roles(db, user, scope_type, scope_id):
        raise ForbiddenError("无权限：需要该 scope 的 owner 或管理员")


def scope_approvers(db: Session, scope_type: str, scope_id: str) -> list[UserAccount]:
    """该 scope 的审批人（不限定 domain_key）。"""
    rows = list(
        db.scalars(
            select(ScopeMember).where(
                ScopeMember.scope_type == scope_type,
                ScopeMember.scope_id == scope_id,
                ScopeMember.role == ROLE_APPROVER,
            )
        )
    )
    users: dict[str, UserAccount] = {}
    for r in rows:
        u = db.get(UserAccount, r.user_id)
        if u is not None and u.status == "active":
            users[u.id] = u
    return list(users.values())


def list_admins(db: Session) -> list[UserAccount]:
    return list(db.scalars(select(UserAccount).where(UserAccount.is_admin.is_(True), UserAccount.status == "active")))


def assign(
    db: Session,
    actor: UserAccount | None,
    scope_type: str,
    scope_id: str,
    user_id: str,
    role: str,
    domain_key: str = "",
) -> ScopeMember:
    """指派 / 调整成员角色（一人一域一个角色，已存在则改角色）。"""
    require_scope_exists(db, scope_type, scope_id)
    require_manage(db, actor, scope_type, scope_id)
    if role not in ROLES:
        raise ValidationError(f"未知角色：{role}")
    user = db.get(UserAccount, user_id)
    if user is None:
        raise NotFoundError("用户不存在")
    domain_key = (domain_key or "").strip()
    row = db.scalar(
        select(ScopeMember).where(
            ScopeMember.scope_type == scope_type,
            ScopeMember.scope_id == scope_id,
            ScopeMember.domain_key == domain_key,
            ScopeMember.user_id == user_id,
        )
    )
    if row is None:
        row = ScopeMember(
            id=new_id(),
            scope_type=scope_type,
            scope_id=scope_id,
            domain_key=domain_key,
            user_id=user_id,
            role=role,
            created_by=actor.id if actor else None,
            created_at=utcnow(),
        )
        db.add(row)
    else:
        row.role = role
    audit_service.log(
        db,
        "member",
        row.id,
        "member_assigned",
        actor_id=actor.id if actor else None,
        payload={"scope_type": scope_type, "scope_id": scope_id, "domain_key": domain_key, "user_id": user_id, "role": role},
    )
    db.commit()
    return row


def remove(db: Session, actor: UserAccount | None, member_id: str) -> None:
    row = db.get(ScopeMember, member_id)
    if row is None:
        raise NotFoundError("成员记录不存在")
    require_manage(db, actor, row.scope_type, row.scope_id)
    audit_service.log(
        db,
        "member",
        row.id,
        "member_removed",
        actor_id=actor.id if actor else None,
        payload={"scope_type": row.scope_type, "scope_id": row.scope_id, "domain_key": row.domain_key, "user_id": row.user_id, "role": row.role},
    )
    db.delete(row)
    db.commit()


def list_members(db: Session, scope_type: str, scope_id: str) -> list[dict]:
    validate_scope_type(scope_type)
    rows = list(
        db.scalars(
            select(ScopeMember)
            .where(ScopeMember.scope_type == scope_type, ScopeMember.scope_id == scope_id)
            .order_by(ScopeMember.domain_key, ScopeMember.role)
        )
    )
    out = []
    for r in rows:
        u = db.get(UserAccount, r.user_id)
        out.append(
            {
                "id": r.id,
                "scope_type": r.scope_type,
                "scope_id": r.scope_id,
                "domain_key": r.domain_key,
                "user_id": r.user_id,
                "user_name": u.name if u else None,
                "employee_no": u.employee_no if u else None,
                "email": u.email if u else None,
                "role": r.role,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )
    return out


def list_users(db: Session) -> list[dict]:
    return [u.serialize() for u in db.scalars(select(UserAccount).order_by(UserAccount.employee_no))]
