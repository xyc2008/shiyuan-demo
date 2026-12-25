import hashlib
import hmac
import secrets

from .config import get_settings


def new_access_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """对应 users.access_token_hash：服务端只存 HMAC-SHA256 摘要。"""
    return hmac.new(get_settings().secret_key.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()
