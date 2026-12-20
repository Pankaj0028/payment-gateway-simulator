import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role
from app.models import ROLE_ADMIN, AuditLog, Merchant
from app.schemas import AuditLogOut

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/audit-logs", response_model=list[AuditLogOut])
def audit_logs(action: str | None = None, actor_id: uuid.UUID | None = None,
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
               _: Merchant = Depends(require_role(ROLE_ADMIN)), db: Session = Depends(get_db)):
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    return db.scalars(stmt).all()
