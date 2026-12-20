from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.database import get_db
from app.deps import get_current_merchant
from app.models import ROLE_MERCHANT, Merchant
from app.schemas import ApiKeyOut, MerchantOut, RegisterIn, RegisterOut, TokenOut
from app.security import (DUMMY_HASH, create_access_token, generate_api_key, hash_password,
                          verify_password)

router = APIRouter(prefix="/auth", tags=["auth"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/register", response_model=RegisterOut, status_code=201)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)):
    key, key_hash, prefix = generate_api_key()
    merchant = Merchant(name=payload.name, email=payload.email, password_hash=hash_password(payload.password),
                        role=ROLE_MERCHANT, api_key_hash=key_hash, api_key_prefix=prefix)
    db.add(merchant)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")
    audit.record(db, actor=merchant, action="merchant.register", resource_type="merchant",
                 resource_id=str(merchant.id), ip=_ip(request))
    db.commit()
    return RegisterOut(merchant=MerchantOut.model_validate(merchant), api_key=key)


@router.post("/login", response_model=TokenOut)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    merchant = db.scalar(select(Merchant).where(Merchant.email == form.username.lower()))
    ok = verify_password(form.password, merchant.password_hash if merchant else DUMMY_HASH)
    if not merchant or not ok or not merchant.is_active:
        audit.record(db, actor=None, action="auth.login_failed", ip=_ip(request),
                     resource_type="merchant", resource_id=str(merchant.id) if merchant else None,
                     actor_id=merchant.id if merchant else None, commit=True)
        raise HTTPException(status_code=401, detail="Incorrect email or password",
                            headers={"WWW-Authenticate": "Bearer"})
    audit.record(db, actor=merchant, action="auth.login", ip=_ip(request), commit=True)
    return TokenOut(access_token=create_access_token(str(merchant.id), merchant.role))


@router.get("/me", response_model=MerchantOut)
def me(merchant: Merchant = Depends(get_current_merchant)):
    return merchant


@router.post("/api-key/rotate", response_model=ApiKeyOut)
def rotate_api_key(request: Request, merchant: Merchant = Depends(get_current_merchant),
                   db: Session = Depends(get_db)):
    key, key_hash, prefix = generate_api_key()
    merchant.api_key_hash, merchant.api_key_prefix = key_hash, prefix
    db.add(merchant)
    audit.record(db, actor=merchant, action="merchant.api_key_rotated", resource_type="merchant",
                 resource_id=str(merchant.id), ip=_ip(request))
    db.commit()
    return ApiKeyOut(api_key=key)
