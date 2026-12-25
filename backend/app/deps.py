from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .errors import ApiError
from .models import User, utcnow
from .security import hash_token

DEMO_TOKEN = "demo-token"


def _demo_user(db: Session) -> User:
    token_hash = hash_token(DEMO_TOKEN)
    user = db.scalar(select(User).where(User.access_token_hash == token_hash))
    if user is None:
        user = User(access_token_hash=token_hash)
        db.add(user)
        db.commit()
    return user


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()

    if token:
        user = db.scalar(select(User).where(User.access_token_hash == hash_token(token)))
        if user is None:
            raise ApiError(401, "INVALID_TOKEN", "登录信息已失效，请重新进入")
        user.last_seen_at = utcnow()
        db.commit()
        return user

    if get_settings().demo_mode:
        return _demo_user(db)

    raise ApiError(401, "TOKEN_REQUIRED", "缺少访问令牌")
