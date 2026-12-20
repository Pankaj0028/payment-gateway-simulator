import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import settings


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


DUMMY_HASH = hash_password("dummy-password-for-timing")  # equalises login timing for unknown emails


def create_access_token(merchant_id: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": merchant_id,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(claims, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])


def hash_api_key(key: str) -> str:
    # API keys are long random strings, so a fast unsalted hash is fine (unlike passwords).
    return hashlib.sha256(key.encode()).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Returns (plaintext key shown once, its hash, display prefix)."""
    key = "sk_test_" + secrets.token_urlsafe(32)
    return key, hash_api_key(key), key[:12]
