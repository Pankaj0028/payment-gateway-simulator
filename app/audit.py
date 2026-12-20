from sqlalchemy.orm import Session

from app.models import AuditLog, Merchant

SENSITIVE_KEYS = {"card_number", "cvv", "password", "api_key", "token", "card_token", "authorization"}


def sanitize(details: dict | None) -> dict | None:
    if not details:
        return details
    return {k: v for k, v in details.items() if k.lower() not in SENSITIVE_KEYS}


def record(db: Session, *, actor: Merchant | None, action: str, resource_type: str | None = None,
           resource_id: str | None = None, ip: str | None = None, details: dict | None = None,
           actor_id=None, commit: bool = False) -> AuditLog:
    """Adds an audit row to the current transaction (so it commits atomically with the action)."""
    entry = AuditLog(
        actor_id=actor.id if actor else actor_id,
        actor_role=actor.role if actor else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip,
        details=sanitize(details),
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry
