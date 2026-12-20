import hashlib
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.database import get_db
from app.deps import get_current_merchant, require_role
from app.models import (APPROVED, DECLINED, PARTIALLY_REFUNDED, REFUNDED, ROLE_ADMIN, ROLE_MERCHANT,
                        Merchant, Payment, Refund)
from app.schemas import PaymentCreate, PaymentOut, RefundCreate, RefundOut
from app.tokenization import DECLINE_TEST_CARDS, detect_brand, mask, tokenize

router = APIRouter(prefix="/payments", tags=["payments"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _find_by_key(db: Session, merchant_id, key: str) -> Payment | None:
    return db.scalar(select(Payment).where(Payment.merchant_id == merchant_id, Payment.idempotency_key == key))


def _replay(existing: Payment, request_hash: str, response: Response) -> Payment:
    if existing.request_hash != request_hash:
        raise HTTPException(status_code=409, detail="Idempotency-Key was already used with a different request")
    response.status_code = 200
    response.headers["Idempotent-Replayed"] = "true"
    return existing


@router.post("", response_model=PaymentOut, status_code=201)
def create_payment(
    payload: PaymentCreate, request: Request, response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=64,
                                         description="Send the same key on retries to avoid double charges"),
    merchant: Merchant = Depends(require_role(ROLE_MERCHANT)),
    db: Session = Depends(get_db),
):
    pan = payload.card_number
    token = tokenize(pan)
    request_hash = hashlib.sha256(
        f"{payload.amount}|{payload.currency}|{token}|{payload.expiry_month}|{payload.expiry_year}".encode()
    ).hexdigest()

    if idempotency_key:
        existing = _find_by_key(db, merchant.id, idempotency_key)
        if existing:
            return _replay(existing, request_hash, response)

    approved = pan not in DECLINE_TEST_CARDS
    payment = Payment(
        merchant_id=merchant.id, amount=payload.amount, currency=payload.currency,
        status=APPROVED if approved else DECLINED,
        card_token=token, card_masked=mask(pan), card_brand=detect_brand(pan),
        description=payload.description, idempotency_key=idempotency_key, request_hash=request_hash,
    )
    # From here on only the token and masked number are used. CVV and PAN are never persisted.
    db.add(payment)
    try:
        db.flush()
        audit.record(db, actor=merchant, action="payment.create", resource_type="payment",
                     resource_id=str(payment.id), ip=_ip(request),
                     details={"amount": payment.amount, "currency": payment.currency,
                              "status": payment.status, "card_masked": payment.card_masked})
        db.commit()
    except IntegrityError:
        # Two identical requests raced; the unique constraint let only one through.
        db.rollback()
        existing = _find_by_key(db, merchant.id, idempotency_key) if idempotency_key else None
        if existing is None:
            raise
        return _replay(existing, request_hash, response)
    return payment


def _load_payment(db: Session, payment_id: uuid.UUID, merchant: Merchant, lock: bool = False) -> Payment:
    stmt = select(Payment).where(Payment.id == payment_id)
    if merchant.role != ROLE_ADMIN:
        stmt = stmt.where(Payment.merchant_id == merchant.id)
    if lock:
        stmt = stmt.with_for_update()  # row lock on PostgreSQL: prevents two concurrent over-refunds
    payment = db.scalar(stmt)
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return payment


@router.get("", response_model=list[PaymentOut])
def list_payments(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                  merchant: Merchant = Depends(get_current_merchant), db: Session = Depends(get_db)):
    stmt = select(Payment).order_by(Payment.created_at.desc()).limit(limit).offset(offset)
    if merchant.role != ROLE_ADMIN:
        stmt = stmt.where(Payment.merchant_id == merchant.id)
    return db.scalars(stmt).all()


@router.get("/{payment_id}", response_model=PaymentOut)
def get_payment(payment_id: uuid.UUID, merchant: Merchant = Depends(get_current_merchant),
                db: Session = Depends(get_db)):
    return _load_payment(db, payment_id, merchant)


@router.post("/{payment_id}/refund", response_model=RefundOut, status_code=201)
def refund_payment(payment_id: uuid.UUID, payload: RefundCreate, request: Request,
                   merchant: Merchant = Depends(require_role(ROLE_MERCHANT)), db: Session = Depends(get_db)):
    payment = _load_payment(db, payment_id, merchant, lock=True)
    if payment.status not in (APPROVED, PARTIALLY_REFUNDED):
        raise HTTPException(status_code=409, detail=f"Payment with status '{payment.status}' cannot be refunded")
    remaining = payment.amount - payment.refunded_amount
    amount = payload.amount if payload.amount is not None else remaining
    if amount > remaining:
        raise HTTPException(status_code=409, detail=f"Refund exceeds refundable balance ({remaining})")

    refund = Refund(payment_id=payment.id, merchant_id=merchant.id, amount=amount, reason=payload.reason)
    payment.refunded_amount += amount
    payment.status = REFUNDED if payment.refunded_amount == payment.amount else PARTIALLY_REFUNDED
    db.add_all([refund, payment])
    db.flush()
    audit.record(db, actor=merchant, action="payment.refund", resource_type="payment",
                 resource_id=str(payment.id), ip=_ip(request),
                 details={"refund_id": str(refund.id), "amount": amount, "payment_status": payment.status})
    db.commit()
    out = RefundOut.model_validate(refund)
    out.payment_status, out.payment_refunded_amount = payment.status, payment.refunded_amount
    return out
