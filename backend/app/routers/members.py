# -*- coding: utf-8 -*-
"""守护成员档案 CRUD。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_roles
from ..models import Member, User
from ..rbac import can_view_member, visible_member_ids
from ..schemas import MemberIn
from ..serializers import member_to_dict

router = APIRouter(prefix="/api/members", tags=["members"])


@router.get("")
def list_members(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids = visible_member_ids(user, db)
    members = [m for m in db.query(Member).all() if m.id in ids]
    return {"members": [member_to_dict(m) for m in members]}


@router.get("/{mid}")
def get_member(mid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not can_view_member(user, mid, db):
        raise HTTPException(403, "无权查看该成员")
    m = db.query(Member).get(mid)
    if not m:
        raise HTTPException(404, "成员不存在")
    return member_to_dict(m)


@router.post("")
def create_member(body: MemberIn, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    if body.id and db.query(Member).get(body.id):
        raise HTTPException(400, "成员 ID 已存在")
    m = Member(
        id=body.id or _gen_id(),
        name=body.name, role_type=body.role_type, age=body.age, sex=body.sex,
        avatar=body.avatar or body.name[:1], phone=body.phone, home=body.home,
        pos=body.pos, baseline=body.baseline, permissions=body.permissions,
        contacts=body.contacts, safe_zone=body.safe_zone,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return member_to_dict(m)


@router.patch("/{mid}")
def update_member(mid: str, body: MemberIn, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    m = db.query(Member).get(mid)
    if not m:
        raise HTTPException(404, "成员不存在")
    for k in ("name", "role_type", "age", "sex", "phone", "home", "pos",
              "baseline", "permissions", "contacts", "safe_zone"):
        v = getattr(body, k, None)
        if v is not None:
            setattr(m, k, v)
    if body.avatar:
        m.avatar = body.avatar
    db.commit()
    db.refresh(m)
    return member_to_dict(m)


@router.delete("/{mid}")
def delete_member(mid: str, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    m = db.query(Member).get(mid)
    if not m:
        raise HTTPException(404, "成员不存在")
    db.delete(m)
    db.commit()
    return {"ok": True}


def _gen_id():
    import uuid
    return "m" + uuid.uuid4().hex[:6]
