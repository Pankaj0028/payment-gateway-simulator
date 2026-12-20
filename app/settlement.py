from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import audit
from app.models import DECLINED, Merchant, Payment, Refund, Settlement


def run_settlement(db: Session, day: date, actor: Merchant | None = None, ip: str | None = None) -> list[Settlement]:
    """Totals, per merchant and currency, the payments approved on `day` (UTC) and the refunds issued that day.
    Re-running a day replaces its rows, so the job is idempotent."""
    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)

    pay_rows = db.execute(
        select(Payment.merchant_id, Payment.currency, func.count(Payment.id), func.sum(Payment.amount))
        .where(Payment.status != DECLINED, Payment.created_at >= start, Payment.created_at < end)
        .group_by(Payment.merchant_id, Payment.currency)
    ).all()
    ref_rows = db.execute(
        select(Payment.merchant_id, Payment.currency, func.sum(Refund.amount))
        .select_from(Refund).join(Payment, Refund.payment_id == Payment.id)
        .where(Refund.created_at >= start, Refund.created_at < end)
        .group_by(Payment.merchant_id, Payment.currency)
    ).all()

    totals: dict[tuple, dict] = {}
    for merchant_id, currency, count, gross in pay_rows:
        totals[(merchant_id, currency)] = {"count": count, "gross": int(gross or 0), "refund": 0}
    for merchant_id, currency, refunded in ref_rows:
        entry = totals.setdefault((merchant_id, currency), {"count": 0, "gross": 0, "refund": 0})
        entry["refund"] = int(refunded or 0)

    db.execute(delete(Settlement).where(Settlement.settlement_date == day))
    results = []
    for (merchant_id, currency), t in totals.items():
        row = Settlement(merchant_id=merchant_id, currency=currency, settlement_date=day,
                         payment_count=t["count"], gross_amount=t["gross"],
                         refund_amount=t["refund"], net_amount=t["gross"] - t["refund"])
        db.add(row)
        results.append(row)
    audit.record(db, actor=actor, action="settlement.run", resource_type="settlement",
                 resource_id=day.isoformat(), ip=ip, details={"rows": len(results)})
    db.commit()
    return results
