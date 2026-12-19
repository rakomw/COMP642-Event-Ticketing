import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import AUTH_SECRET


def _derive(password: str, salt: str) -> str:
    return hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64 * 1024**2
    ).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    return f"{salt}:{_derive(password, salt)}"


def verify_password(password: str, password_hash: str) -> bool:
    salt, expected = password_hash.split(":")
    return hmac.compare_digest(_derive(password, salt), expected)


def issue_token(user_id: int) -> str:
    expiry = datetime.now(timezone.utc) + timedelta(hours=2)
    return jwt.encode({"sub": str(user_id), "exp": expiry}, AUTH_SECRET, algorithm="HS256")


def token_user_id(token: str) -> int:
    claims = jwt.decode(token, AUTH_SECRET, algorithms=["HS256"], options={"require": ["sub", "exp"]})
    return int(claims["sub"])
