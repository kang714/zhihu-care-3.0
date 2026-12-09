# -*- coding: utf-8 -*-
"""角色可见性：admin 全部 / family 被分配成员 / elder 本人档案。"""
from sqlalchemy.orm import Session

from .models import Member, User


def visible_member_ids(user: User, db: Session) -> set[str]:
    if user.role == "admin":
        return {m.id for m in db.query(Member).all()}
    if user.role == "family":
        return {m.id for m in user.members}
    # elder：本人档案
    return {m.id for m in db.query(Member).filter(Member.owner_id == user.id).all()}


def can_view_member(user: User, member_id: str, db: Session) -> bool:
    return member_id in visible_member_ids(user, db)
