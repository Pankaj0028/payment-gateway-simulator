"""Daily settlement worker: `python -m app.scheduler` (runs as its own container)."""
import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.blocking import BlockingScheduler

from app.database import SessionLocal
from app.logging_config import configure_logging
from app.settlement import run_settlement

log = logging.getLogger("scheduler")


def settle_yesterday() -> None:
    day = datetime.now(timezone.utc).date() - timedelta(days=1)
    with SessionLocal() as db:
        rows = run_settlement(db, day)
    log.info("settlement for %s complete: %d merchant/currency rows", day, len(rows))


if __name__ == "__main__":
    configure_logging()
    sched = BlockingScheduler(timezone="UTC")
    sched.add_job(settle_yesterday, "cron", hour=0, minute=5)
    log.info("scheduler started; settlement runs daily at 00:05 UTC")
    sched.start()
