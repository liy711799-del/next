from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from .settings import settings


class AuthError(RuntimeError):
    pass


def hash_password(password: str) -> str:
    if not isinstance(password, str) or not password:
        raise ValueError("invalid_password")
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    if not password or not hashed_password:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(*, user_id: str, username: str, is_admin: bool, expires_minutes: int | None = None) -> str:
    exp_minutes = expires_minutes if expires_minutes is not None else int(settings.jwt_expire_minutes)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "username": username,
        "is_admin": bool(is_admin),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=exp_minutes)).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    return token


@dataclass(frozen=True)
class AuthClaims:
    user_id: str
    username: str
    is_admin: bool


def decode_access_token(token: str) -> AuthClaims:
    if not token:
        raise AuthError("missing_token")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except Exception as e:
        raise AuthError("invalid_token") from e
    sub = str(payload.get("sub") or "")
    username = str(payload.get("username") or "")
    is_admin = bool(payload.get("is_admin"))
    if not sub or not username:
        raise AuthError("invalid_token_payload")
    return AuthClaims(user_id=sub, username=username, is_admin=is_admin)
