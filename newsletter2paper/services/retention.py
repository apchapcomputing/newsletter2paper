"""Daily deletion of generated PDFs once their signed links have expired.

Runs on its own small scheduler so it does not depend on the delivery scheduler, which needs
the database connection string and may fail to start.
"""
import logging
import os
from typing import Optional

from services import analytics_service as analytics
from services.storage_service import PDF_RETENTION_DAYS as DEFAULT_RETENTION_DAYS

try:
    from apscheduler.schedulers.background import BackgroundScheduler
except Exception:  # pragma: no cover - APScheduler is in requirements.txt
    BackgroundScheduler = None

logger = logging.getLogger(__name__)


def retention_days() -> int:
    """Days to keep a stored PDF (env PDF_RETENTION_DAYS, default 30; 0 turns cleanup off).

    A bad value falls back to the default rather than stopping the API from starting.
    """
    raw = os.environ.get('PDF_RETENTION_DAYS', '').strip()
    if not raw:
        return DEFAULT_RETENTION_DAYS
    try:
        days = int(raw)
    except ValueError:
        logger.warning(f"PDF_RETENTION_DAYS={raw!r} is not a number; using {DEFAULT_RETENTION_DAYS}")
        return DEFAULT_RETENTION_DAYS
    if 0 < days < DEFAULT_RETENTION_DAYS:
        logger.warning(f"PDF_RETENTION_DAYS={days} is below the {DEFAULT_RETENTION_DAYS}-day lifetime of "
                       "the links in emails; those links will stop working early")
    return max(days, 0)


def purge_expired_pdfs() -> None:
    """Delete stored PDFs older than the retention period. Never raises."""
    days = retention_days()
    if days <= 0:
        return
    try:
        from services.storage_service import StorageService
        StorageService().delete_older_than(days)
    except Exception as e:
        logger.exception(f"PDF retention cleanup failed: {e}")
        analytics.capture_exception(e, properties={'stage': 'pdf_retention'})


def start() -> Optional["BackgroundScheduler"]:
    """Start the daily job (03:30 UTC); returns the scheduler to stop on shutdown, or None if off."""
    if retention_days() <= 0:
        logger.info("PDF retention cleanup is off (PDF_RETENTION_DAYS=0)")
        return None
    if BackgroundScheduler is None:
        logger.warning("APScheduler not available; PDF retention cleanup won't run")
        return None
    scheduler = BackgroundScheduler(timezone='UTC')
    scheduler.add_job(purge_expired_pdfs, 'cron', hour=3, minute=30, id='purge_expired_pdfs',
                      coalesce=True, max_instances=1)
    scheduler.start()
    return scheduler
