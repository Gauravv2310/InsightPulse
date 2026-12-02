"""Password hashing and signed access-token helpers."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError

from app.core.config import Settings

password_hasher = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = password_hasher.hash("not-a-real-user-password")
JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password, password_hash)
    except PwdlibError:
        return False


def create_access_token(user_id: UUID, settings: Settings) -> tuple[str, int]:
    secret = settings.jwt_secret_key
    if secret is None or len(secret.get_secret_value()) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
    lifetime = settings.access_token_expire_minutes * 60
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user_id), "iss": settings.jwt_issuer,
         "iat": now, "exp": now + timedelta(seconds=lifetime), "type": "access"},
        secret.get_secret_value(), algorithm=JWT_ALGORITHM,
    )
    return token, lifetime


def decode_access_token(token: str, settings: Settings) -> UUID:
    secret = settings.jwt_secret_key
    if secret is None or len(secret.get_secret_value()) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
    payload = jwt.decode(
        token, secret.get_secret_value(), algorithms=[JWT_ALGORITHM],
        issuer=settings.jwt_issuer, options={"require": ["sub", "iss", "iat", "exp"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Unexpected token type")
    return UUID(payload["sub"])
