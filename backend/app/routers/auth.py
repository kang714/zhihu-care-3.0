# -*- coding: utf-8 -*-
"""认证：注册 / 登录 / 当前用户 / 改密码。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User, Member
from ..schemas import (ChangePasswordIn, LoginIn, RegisterIn, TokenOut, UserOut)
from ..security import (create_access_token, hash_password, verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(400, "用户名已存在")
    role = body.role if body.role in ("elder", "family") else "elder"
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        role=role,
        name=body.name or body.username,
        phone=body.phone,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    if role == 'elder':
        import uuid
        db.add(Member(id='m'+uuid.uuid4().hex[:12],name=user.name,role_type=body.role_type,owner_id=user.id,
                      permissions={'location':False,'events':False,'travel':False,'audio':False,'community':False},
                      baseline={'nightOut':'rare','reply':'normal','moveRange':18},pos={},contacts=[]))
        db.commit()
    token = create_access_token(user.username, user.role)
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "用户名或密码错误")
    token = create_access_token(user.username, user.role)
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.post("/change-password")
def change_password(body: ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(400, "原密码不正确")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}
