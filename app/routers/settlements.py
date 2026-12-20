from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_merchant, require_role
from app.models import ROLE_ADMIN, Merchant, Settlement
from app.schemas import SettlementOut
from app.settlement import run_settlement

router = APIRouter(prefix="/settlements", tags=["settlements"])


@router.get("", response_model=list[SettlementOut])
def list_settlements(limit: int = Query(50, ge=1, le=200),
                     merchant: Merchant = Depends(get_current_merchant), db: Session = Depends(get_db)):
    stmt = select(Settlement).order_by(Settlement.settlement_date.desc()).limit(limit)
    if merchant.role != ROLE_ADMIN:
        stmt = stmt.where(Settlement.merchant_id == merchant.id)
    return db.scalars(stmt).all()


@router.post("/run", response_model=list[SettlementOut], tags=["admin"])
def run_now(request: Request, day: date | None = Query(None, description="UTC date; defaults to yesterday"),
            admin: Merchant = Depends(require_role(ROLE_ADMIN)), db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).date()
    day = day or today - timedelta(days=1)
    if day > today:
        raise HTTPException(status_code=400, detail="Cannot settle a future date")
    return run_settlement(db, day, actor=admin, ip=request.client.host if request.client else None)
