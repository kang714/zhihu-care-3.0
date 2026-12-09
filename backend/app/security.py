# -*- coding: utf-8 -*-
"""密码哈希（bcrypt）与 JWT 令牌。"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import hashlib

from .config import settings


def hash_password(plain: str) -> str:
    digest=hashlib.sha256(plain.encode('utf-8')).hexdigest().encode('ascii')
    return 's256$'+bcrypt.hashpw(digest,bcrypt.gensalt()).decode('utf-8')


def verify_password(plain: str, hashed: str) -> bool:
    try:
        if hashed.startswith('s256$'):
            digest=hashlib.sha256(plain.encode('utf-8')).hexdigest().encode('ascii')
            return bcrypt.checkpw(digest,hashed[5:].encode('utf-8'))
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(subject: str, role: str, extra: dict | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,  # 用户名或用户 id
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    """返回 payload；无效/过期抛 jwt 异常。"""
    return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
