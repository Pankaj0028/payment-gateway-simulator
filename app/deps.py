import uuid

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Merchant
from app.security import decode_access_token, hash_api_key

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_current_merchant(token: str | None = Depends(oauth2_scheme),
                         api_key: str | None = Depends(api_key_header),
                         db: Session = Depends(get_db)) -> Merchant:
    merchant = None
    if api_key:
        merchant = db.scalar(select(Merchant).where(Merchant.api_key_hash == hash_api_key(api_key)))
    elif token:
        try:
            claims = decode_access_token(token)
            merchant = db.get(Merchant, uuid.UUID(claims["sub"]))
        except (jwt.PyJWTError, KeyError, ValueError):
            merchant = None
    if merchant is None or not merchant.is_active:
        raise HTTPException(status_code=401, detail="Invalid or missing credentials",
                            headers={"WWW-Authenticate": "Bearer"})
    return merchant


def require_role(role: str):
    """Role is read from the database, not trusted from the JWT, so demotions take effect at once."""
    def checker(merchant: Merchant = Depends(get_current_merchant)) -> Merchant:
        if merchant.role != role:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return merchant
    return checker
