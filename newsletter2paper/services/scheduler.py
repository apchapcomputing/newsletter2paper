import os
import logging
import asyncio
import threading
from datetime import datetime, timezone, timedelta
from typing import List, Optional

try:
    from apscheduler.schedulers.background import BackgroundScheduler
except Exception:
    BackgroundScheduler = None
from sqlalchemy import create_engine, text
from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse

from services.go_pdf_service import GoPDFService
from services.database_service import DatabaseService
from services.email_service import PERMANENT, TRANSIENT, SendResult
from services import analytics_service as analytics
from services.scheduling import (  # noqa: F401
    MAX_BACKOFF, ONE_SHOT_FREQUENCIES, first_slot, next_slot_after_delivery, period_key, retry_deadline, retry_delay,
)
from services.delivery_store import CADENCE_COLUMNS, CLOSED_STATUSES, Claim, ClaimLost, DeliveryStore, SendNowCooldown  # noqa: F401

logger = logging.getLogger(__name__)

LOCK_TIMEOUT_MINUTES = int(os.environ.get('SCHEDULER_LOCK_TIMEOUT_MINUTES', '15'))
MAX_RUN_ATTEMPTS = int(os.environ.get('SCHEDULER_MAX_ATTEMPTS', '5'))
# Minimum gap between a send-now and the issue's previous claim (locked_at is never cleared,
# so it doubles as "last run started"); caps PDF/email load per issue.
SEND_NOW_COOLDOWN_MINUTES = int(os.environ.get('SEND_NOW_COOLDOWN_MINUTES', '10'))
# Worst-case run = RSS fetch (sequential, 30s timeout per feed) + PDF render timeout + email.
# The lock timeout must exceed it, or a slow run is reclaimed while still working (fencing then
# stops the slower worker, but the edition is generated twice).
RSS_BUDGET_SECONDS = int(os.environ.get('SCHEDULER_RSS_BUDGET_SECONDS', '300'))
EMAIL_BUDGET_SECONDS = 60
# On shutdown, how long to wait for the run in progress before giving up on it. Docker's
# stop_grace_period must be longer. A run cut off here is safe: its delivery is recorded and the
# stale lock is reclaimed (sends reuse their Resend idempotency key).
# Days a generated PDF stays in storage (its signed link lasts as long); 0 turns the daily cleanup off.
PDF_RETENTION_DAYS = int(os.environ.get('PDF_RETENTION_DAYS', '30'))
SHUTDOWN_GRACE_SECONDS = int(os.environ.get('SCHEDULER_SHUTDOWN_GRACE_SECONDS', '100'))
# Newest articles taken from each publication per edition. Older ones in the window are left out
# for good: editions are newest-first, so carrying the surplus into the next window would mean
# re-sending the articles already delivered.
MAX_ARTICLES_PER_PUBLICATION = int(os.environ.get('SCHEDULER_MAX_ARTICLES_PER_PUBLICATION', '5'))
# Delivery emails link to {PUBLIC_API_URL}/d/{delivery_id}, which records the open and redirects
# to the PDF. Unset: the email links to the PDF directly.
PUBLIC_API_URL = os.environ.get('PUBLIC_API_URL', '').rstrip('/')
# error prefixes safe to report; the rest of an error message may contain the recipient address.
ERROR_CATEGORIES = ('email', 'config', 'pdf', 'unexpected error')


def unsubscribe_url(issue: dict) -> Optional[str]:
    """One-click unsubscribe link for the issue's emails; None when the API's public URL is unknown
    (a link to localhost would be useless to a recipient)."""
    token = issue.get('unsubscribe_token')
    return f"{PUBLIC_API_URL}/u/{token}" if PUBLIC_API_URL and token else None


def check_lock_timeout(lock_timeout_minutes: int, render_timeout_seconds: int) -> None:
    worst_case = RSS_BUDGET_SECONDS + render_timeout_seconds + EMAIL_BUDGET_SECONDS
    if lock_timeout_minutes * 60 <= worst_case:
        raise RuntimeError(
            f"SCHEDULER_LOCK_TIMEOUT_MINUTES={lock_timeout_minutes} must exceed the worst-case run "
            f"({worst_case}s = RSS {RSS_BUDGET_SECONDS}s + render {render_timeout_seconds}s + email {EMAIL_BUDGET_SECONDS}s)"
        )


def _parse_ts(value) -> Optional[datetime]:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace('Z', '+00:00'))


class SchedulerService:
    """Background scheduler that finds due issues, locks them and generates PDFs."""

    def __init__(self, interval_seconds: int = 60, batch_size: int = 5):
        self.interval_seconds = interval_seconds
        self.batch_size = batch_size
        # Create scheduler only if APScheduler is available in the environment.
        if BackgroundScheduler is not None:
            self.scheduler = BackgroundScheduler()
        else:
            self.scheduler = None
        self.db_url = os.environ.get('SUPABASE_DATABASE_URL')
        if not self.db_url:
            raise RuntimeError('SUPABASE_DATABASE_URL is required for scheduler')

        # Some managed Postgres connection strings (e.g. Supabase) may include
        # non-standard query params like `pgbouncer=true` which psycopg2/libpq
        # treats as an invalid connection option. Strip unsupported params here
        # so SQLAlchemy/psycopg2 can connect.
        try:
            parsed = urlparse(self.db_url)
            qs = dict(parse_qsl(parsed.query))
            if 'pgbouncer' in qs:
                qs.pop('pgbouncer', None)
                sanitized = parsed._replace(query=urlencode(qs, doseq=True))
                self.db_url = sanitized.geturl()
                logger.info('Sanitized SUPABASE_DATABASE_URL by removing unsupported query params')
        except Exception:
            # If parsing fails, leave the original URL and let create_engine raise a clear error
            logger.debug('Failed to sanitize SUPABASE_DATABASE_URL; using original value')

        # Create a SQLAlchemy engine for direct Postgres access (FOR UPDATE SKIP LOCKED)
        self.engine = create_engine(self.db_url, pool_pre_ping=True)

        self.store = DeliveryStore(self.engine)
        # Held for the length of a tick, so shutdown can wait for it; _stopping stops a tick from
        # claiming further issues once shutdown has begun.
        self._tick_lock = threading.Lock()
        self._stopping = threading.Event()

        # Reuse the Go PDF service instance
        self.pdf_service = GoPDFService(use_docker=True, shared_dir="/shared")
        check_lock_timeout(LOCK_TIMEOUT_MINUTES, self.pdf_service.default_timeout)

    def start(self) -> None:
        logger.info("Starting SchedulerService")
        # If APScheduler isn't installed, we can't start the background scheduler.
        if self.scheduler is None:
            logger.warning("APScheduler not available; scheduler won't run. Install 'apscheduler' to enable background jobs.")
            return

        # Add job to run periodically
        self.scheduler.add_job(self._job_check_and_process, 'interval', seconds=self.interval_seconds, id='scheduler_check')
        if PDF_RETENTION_DAYS > 0:
            self.scheduler.add_job(self._job_purge_expired_pdfs, 'cron', hour=3, minute=30, id='purge_expired_pdfs',
                                   coalesce=True, max_instances=1)
        self.scheduler.start()

    def shutdown(self, grace_seconds: Optional[float] = None) -> None:
        """Stop polling, let the run in progress finish (up to `grace_seconds`), then stop.

        Between issues the tick checks _stopping, so at most the current issue completes."""
        grace = SHUTDOWN_GRACE_SECONDS if grace_seconds is None else grace_seconds
        logger.info("Shutting down SchedulerService")
        self._stopping.set()
        try:
            if self.scheduler is not None and self.scheduler.running:
                self.scheduler.pause()
        except Exception:
            logger.exception("Failed to pause the scheduler")
        if self._tick_lock.acquire(timeout=grace):
            self._tick_lock.release()
        else:
            logger.warning(
                f"A scheduled run was still going after {grace}s; stopping anyway. "
                "Its delivery is recorded and the next worker resumes it once the lock expires."
            )
        try:
            if self.scheduler is not None and self.scheduler.running:
                self.scheduler.shutdown(wait=False)
        except Exception:
            logger.exception("Failed to shutdown scheduler cleanly")


    # ------------------------------------------------------------------
    # Polling
    # ------------------------------------------------------------------

    def _job_purge_expired_pdfs(self) -> None:
        """Daily: remove stored PDFs older than PDF_RETENTION_DAYS (their signed links have expired)."""
        try:
            self.pdf_service.storage_service.delete_older_than(PDF_RETENTION_DAYS)
        except Exception as e:
            logger.exception(f"PDF retention cleanup failed: {e}")
            analytics.capture_exception(e, properties={'stage': 'pdf_retention'})

    def _job_check_and_process(self) -> None:
        """Synchronous job invoked by APScheduler.

        Issues are claimed one at a time, so a claim's lock age is its own run time and never
        includes time spent waiting behind other issues in the batch.
        """
        if self._stopping.is_set() or not self._tick_lock.acquire(blocking=False):
            return
        try:
            self._tick()
        finally:
            self._tick_lock.release()

    def _tick(self) -> None:
        logger.debug("Scheduler tick: checking for due issues")
        try:
            self._initialize_unscheduled()
            for _ in range(self.batch_size):
                if self._stopping.is_set():
                    break
                claim = self.store.claim_next_due(LOCK_TIMEOUT_MINUTES)
                if claim is None:
                    break
                logger.info(f"Processing scheduled issue {claim.issue_id}")
                try:
                    asyncio.run(self._process_issue(claim))
                except Exception as e:
                    logger.exception(f"Failed processing issue {claim.issue_id}: {e}")
                    analytics.capture_exception(e, properties={'issue_id': claim.issue_id, 'stage': 'process_issue'})
                    self.release_after_error(claim, f"unexpected error: {e}")
            self._notify_pending_owners()
        except Exception as e:
            logger.exception(f"Scheduler check failed: {e}")
            analytics.capture_exception(e, properties={'stage': 'scheduler_tick'})

    def _initialize_unscheduled(self) -> None:
        """Give auto_send issues without next_run_at their first cadence boundary.

        Enabling auto_send must not send immediately; the user can use "send now" for that.
        Non-repeating frequencies ('once'/'custom') are due right away.
        """
        def first_run(issue):
            now = datetime.now(timezone.utc)
            return first_slot(issue, now) or now

        for issue_id, next_at in self.store.initialize_unscheduled(first_run):
            logger.info(f"Initialised schedule for issue {issue_id}: next_run_at={next_at}")

    def claim_for_send_now(self, issue_id: str) -> Optional[Claim]:
        """Lock one issue for a manual send. Returns the claim to pass to `send_now`, or None if it
        is already being processed. Raises SendNowCooldown if the issue was claimed (manually or
        by the poll) within SEND_NOW_COOLDOWN_MINUTES."""
        return self.store.claim_for_send_now(issue_id, LOCK_TIMEOUT_MINUTES, SEND_NOW_COOLDOWN_MINUTES)

    # ------------------------------------------------------------------
    # Processing
    # ------------------------------------------------------------------

    async def send_now(self, claim: Claim) -> dict:
        """Generate and email an issue immediately as a manual delivery, without touching its
        cadence. Call `claim_for_send_now` first."""
        return await self._process_issue(claim, force=True)

    async def _process_issue(self, claim: Claim, force: bool = False) -> dict:
        """Run one edition: open its delivery, render (or reuse) the PDF, email it, record the outcome.

        force=True is the manual "send now" path: a separate manual delivery, no retries, and the
        cadence (next_run_at, the scheduled delivery) is left alone.
        Returns {'success': bool, 'error': Optional[str]}.
        """
        try:
            return await self._run(claim, force)
        except ClaimLost:
            logger.warning(f"Issue {claim.issue_id}: claim was taken over by another worker; stopping without writing")
            return {'success': False, 'error': 'claim lost'}

    async def _run(self, claim: Claim, force: bool) -> dict:
        issue = self._load_issue(claim.issue_id)
        if not issue:
            logger.warning(f"Scheduled issue not found: {claim.issue_id}")
            return {'success': False, 'error': 'issue not found'}

        now = datetime.now(timezone.utc)
        if force:
            delivery = self.store.create_manual_delivery(claim)
        else:
            scheduled_for = _parse_ts(issue.get('next_run_at')) or now
            key = period_key(issue.get('frequency', 'weekly'), scheduled_for, issue.get('schedule_timezone'))
            delivery = self.store.open_scheduled_delivery(claim, scheduled_for, key)
            if delivery['status'] in CLOSED_STATUSES:
                logger.info(f"Issue {claim.issue_id} already handled period {key} ({delivery['status']}); skipping")
                self._advance(claim, issue, delivery, now)
                return {'success': True, 'error': None}

        # Already 'sending' means a previous run may have reached Resend: its stored idempotency
        # key is reused, so Resend drops the duplicate.
        in_flight = delivery['status'] == 'sending'
        try:
            target_email = (issue.get('target_email') or '').strip()
            if not target_email:
                # Rendering a PDF nobody receives is not a delivery.
                error = "config: no recipient email address is set"
                self._fail(claim, issue, delivery, error, now, force, error_kind=PERMANENT)
                return {'success': False, 'error': error}
            if not self.store.recipient_verified(claim.issue_id):
                # Scheduled and manual alike. The database refuses to enable auto_send for an unverified
                # address, so for a scheduled run this means the address changed or was edited behind
                # the API's back.
                error = "config: the recipient address has not been confirmed"
                self._fail(claim, issue, delivery, error, now, force, error_kind=PERMANENT)
                return {'success': False, 'error': error}

            pdf_url = delivery.get('pdf_url')
            window = None
            if pdf_url:
                logger.info(f"Issue {claim.issue_id}: reusing PDF from delivery {delivery['id']}, retrying email only")
            else:
                result = await self._generate_pdf(issue)
                if result is None:
                    logger.info(f"No articles for issue {claim.issue_id}; skipping")
                    self._skip(claim, issue, delivery, now, force)
                    return {'success': True, 'error': None}
                if not (result.get('success') and result.get('pdf_url')):
                    err = str(result.get('error') or 'unknown error')
                    self._fail(claim, issue, delivery, f"pdf: {err}", now, force)
                    return {'success': False, 'error': err}
                pdf_url = result['pdf_url']
                window = {k: result.get(k) for k in ('articles_from', 'articles_until', 'articles_count')
                          if result.get(k) is not None}

            # A stored key belongs to a send whose outcome is unknown; otherwise start a new one.
            idempotency_key = delivery.get('idempotency_key') or f"delivery-{delivery['id']}-{delivery['attempts']}"
            self.store.mark_sending(claim, delivery['id'], pdf_url, target_email, idempotency_key, window)
            in_flight = True
            sent = self._send_email(issue, target_email, self._email_link(delivery, pdf_url), idempotency_key)
            if not sent.ok:
                self._fail(claim, issue, delivery, sent.error, now, force, error_kind=sent.error_kind,
                           retry_after=sent.retry_after, keep_key=sent.outcome_unknown)
                return {'success': False, 'error': sent.error}

            self._succeed(claim, issue, delivery, pdf_url, sent.message_id, now, force)
            return {'success': True, 'error': None}
        except ClaimLost:
            raise
        except Exception as e:
            logger.exception(f"Issue {claim.issue_id}: unexpected error in delivery {delivery['id']}")
            analytics.capture_exception(e, self._owner(issue) if analytics.enabled() else None, {
                'issue_id': str(issue['id']), 'delivery_id': str(delivery['id']), 'stage': 'delivery'})
            # Once the email may have been accepted, the retry must reuse its idempotency key.
            self._fail(claim, issue, delivery, f"unexpected error: {e}", now, force, keep_key=in_flight)
            return {'success': False, 'error': str(e)}

    def _load_issue(self, issue_id: str) -> Optional[dict]:
        db = DatabaseService()
        result = db.client.table('issues').select('*').eq('id', str(issue_id)).execute()
        return result.data[0] if result.data else None

    async def _generate_pdf(self, issue: dict) -> Optional[dict]:
        """Fetch articles and render the PDF. Returns None when there are no articles."""
        issue_id = issue['id']
        until = datetime.now(timezone.utc)
        since = self.article_window_start(issue, until, self.store.last_articles_until(issue_id))

        from services.rss_service import RSSService
        rss = RSSService()
        articles_data = await rss.fetch_recent_articles_for_issue(
            issue_id, max_articles_per_publication=MAX_ARTICLES_PER_PUBLICATION, start_date=since, end_date=until
        )
        if not articles_data or articles_data.get('total_articles', 0) == 0:
            return None
        capped = sum(1 for articles in articles_data.get('articles_by_publication', {}).values()
                     if len(articles) >= MAX_ARTICLES_PER_PUBLICATION)
        if capped:
            logger.info(f"Issue {issue_id}: {capped} publication(s) hit the {MAX_ARTICLES_PER_PUBLICATION}-article "
                        "cap; older articles in the window are not included")

        all_articles = []
        for pub_list in articles_data.get('articles_by_publication', {}).values():
            all_articles.extend(pub_list)

        result = await self.pdf_service.generate_pdf_from_issue(
            issue_id=str(issue_id),
            articles=all_articles,
            issue_info=articles_data.get('issue', {}),
            layout_type=issue.get('format', 'newspaper'),
            remove_images=issue.get('remove_images', False),
            verbose=False,
        )
        # What this edition covers; recorded with the delivery so the next one starts after it.
        return {**result, 'articles_from': since, 'articles_until': until,
                'articles_count': articles_data.get('total_articles', len(all_articles))}

    @staticmethod
    def article_window_start(issue: dict, until: datetime, last_until: Optional[datetime]) -> datetime:
        """Start of the article window: where the last sent edition ended (so consecutive editions
        never overlap), but no earlier than `article_window_days` ago (so a long pause or the
        first edition does not dump the whole feed)."""
        floor = until - timedelta(days=int(issue.get('article_window_days') or 7))
        if last_until is None:
            return floor
        # Strictly after the last edition's end, so an article stamped at that instant is not sent twice.
        return max(last_until + timedelta(microseconds=1), floor)

    @staticmethod
    def _email_link(delivery: dict, pdf_url: str) -> str:
        # Must be the same on every attempt: Resend rejects a reused idempotency key whose payload differs.
        return f"{PUBLIC_API_URL}/d/{delivery['id']}" if PUBLIC_API_URL else pdf_url

    def _owner(self, issue: dict) -> Optional[str]:
        try:
            return self.store.owner_id(issue['id'])
        except Exception:
            logger.exception(f"Could not look up the owner of issue {issue.get('id')}")
            return None

    def _track(self, event: str, issue: dict, delivery: dict, **props) -> None:
        """Product event for a delivery, keyed by the issue owner. Called after the fenced write,
        so a run that lost its claim reports nothing."""
        if not analytics.enabled():
            return
        analytics.capture(event, self._owner(issue) or f"issue:{issue['id']}", {
            'issue_id': str(issue['id']), 'delivery_id': str(delivery['id']),
            'trigger': delivery.get('trigger'), 'frequency': issue.get('frequency'), **props,
        })

    def _track_failed(self, issue, delivery, error, error_kind, attempts, final: bool) -> None:
        category = next((c for c in ERROR_CATEGORIES if error.startswith(c + ':')), 'other')
        self._track('delivery_failed', issue, delivery, error_kind=error_kind, error_category=category,
                    attempts=attempts, final=final)

    def _send_email(self, issue: dict, target_email: str, pdf_url: str, idempotency_key: str) -> SendResult:
        try:
            from services.email_service import EmailService
            return EmailService().send(
                email_address=target_email,
                pdf_url=pdf_url,
                subject=f"Your scheduled PDF: {issue.get('title')}",
                issue_title=issue.get('title'),
                idempotency_key=idempotency_key,
                unsubscribe_url=unsubscribe_url(issue),
            )
        except Exception as e:
            logger.exception(f"Failed to send scheduled email for issue {issue['id']}")
            return SendResult.failed(TRANSIENT, f"email: unexpected error ({e})", outcome_unknown=True)

    # ------------------------------------------------------------------
    # State transitions (every write goes through the fenced store)
    # ------------------------------------------------------------------

    @staticmethod
    def _cadence(issue: dict) -> dict:
        """The cadence this run loaded, so the final write can tell if the owner changed it since."""
        return {col: issue.get(col) for col in CADENCE_COLUMNS if col in issue}

    @staticmethod
    def _slot(delivery: dict, now: datetime) -> datetime:
        """The slot this edition serves. A retry runs later but still serves its original slot."""
        return _parse_ts(delivery.get('scheduled_for')) or now

    def _next_slot(self, issue: dict, delivery: dict, now: datetime) -> dict:
        """Issue fields that release it to the slot after the edition just served (anchored to that
        slot, not to `now`); one-shot frequencies turn auto_send off."""
        next_at = next_slot_after_delivery(issue, self._slot(delivery, now), now)
        fields = {'schedule_status': 'idle', 'next_run_at': next_at}
        if next_at is None:
            fields['auto_send'] = False
        return fields

    def _advance(self, claim: Claim, issue: dict, delivery: dict, now: datetime) -> None:
        self.store.finish(claim, self._next_slot(issue, delivery, now), cadence=self._cadence(issue))

    def _succeed(self, claim, issue, delivery, pdf_url, message_id, now, force) -> None:
        issue_fields = {'schedule_status': claim.previous_status} if force else self._next_slot(issue, delivery, now)
        issue_fields.update(last_run_at=now, last_run_error=None)
        self.store.finish(claim, issue_fields, delivery['id'], {
            'status': 'sent', 'sent_at': now, 'pdf_url': pdf_url, 'resend_message_id': message_id,
            'error': None, 'error_kind': None, 'next_attempt_at': None,
        }, cadence=self._cadence(issue))
        self._track('delivery_sent', issue, delivery, attempts=delivery['attempts'] + 1)
        logger.info(f"Issue {claim.issue_id} delivered ({'manual' if force else 'scheduled'}, delivery {delivery['id']})")

    def _skip(self, claim, issue, delivery, now, force) -> None:
        issue_fields = {'schedule_status': claim.previous_status} if force else self._next_slot(issue, delivery, now)
        self.store.finish(claim, issue_fields, delivery['id'], {'status': 'skipped'}, cadence=self._cadence(issue))
        self._track('delivery_skipped', issue, delivery, reason='no_articles')

    def _fail(self, claim, issue, delivery, error, now, force, error_kind=TRANSIENT, retry_after=None,
              keep_key=False) -> None:
        """Record a failed attempt. Transient failures retry with backoff (no sooner than the
        provider's Retry-After) but never at or after the next slot; permanent ones (bad recipient,
        rejected message, missing config) abandon the edition at once, since retrying cannot help.

        keep_key: the send's outcome is unknown (Resend may have accepted it), so the retry keeps
        the stored idempotency key. Otherwise the key is cleared and the next attempt gets a new one.
        """
        logger.warning(f"Issue {claim.issue_id} failed ({error_kind}): {error}")
        attempts = delivery['attempts'] + 1
        cadence = self._cadence(issue)
        key_fields = {} if keep_key else {'idempotency_key': None}
        if force:
            # Manual sends are not retried.
            self.store.finish(
                claim, {'schedule_status': claim.previous_status, 'last_run_error': error},
                delivery['id'], {'status': 'failed', 'attempts': attempts, 'error': error, 'error_kind': error_kind,
                                 **key_fields},
                cadence=cadence,
            )
            self._track_failed(issue, delivery, error, error_kind, attempts, final=True)
            return
        if error_kind == PERMANENT:
            self._abandon(claim, issue, delivery, error, error_kind, attempts, now)
            return
        if attempts >= MAX_RUN_ATTEMPTS:
            self._abandon(claim, issue, delivery, f"{error} (gave up after {MAX_RUN_ATTEMPTS} attempts)",
                          error_kind, attempts, now, one_shot_retries_tomorrow=True)
            return
        retry_at = now + max(retry_delay(attempts), timedelta(seconds=retry_after or 0))
        deadline = retry_deadline(issue, self._slot(delivery, now))
        if deadline is not None and retry_at >= deadline:
            # A late edition must not collide with the next one: stop retrying and wait for it.
            self._abandon(claim, issue, delivery, f"{error} (not retried: the next edition is due first)",
                          error_kind, attempts, now)
            return
        self.store.finish(
            claim, {'schedule_status': 'failed', 'next_run_at': retry_at, 'last_run_error': error},
            delivery['id'], {'status': 'failed', 'attempts': attempts, 'error': error, 'error_kind': error_kind,
                             'next_attempt_at': retry_at, **key_fields},
            cadence=cadence,
        )
        self._track_failed(issue, delivery, error, error_kind, attempts, final=False)

    def _abandon(self, claim, issue, delivery, error, error_kind, attempts, now,
                 one_shot_retries_tomorrow=False) -> None:
        """Give up on this edition but keep the schedule alive: the issue moves to its next slot with
        the error recorded, and the owner is told once."""
        issue_fields = self._next_slot(issue, delivery, now)
        if one_shot_retries_tomorrow and issue_fields.get('auto_send') is False:
            # One-shot issue: try again tomorrow rather than silently turning it off.
            issue_fields = {'schedule_status': 'idle', 'next_run_at': now + MAX_BACKOFF}
        issue_fields['last_run_error'] = error
        self.store.finish(claim, issue_fields, delivery['id'], {
            'status': 'abandoned', 'attempts': attempts, 'error': error, 'error_kind': error_kind,
            'next_attempt_at': None,
        }, cadence=self._cadence(issue))
        self._track_failed(issue, delivery, error, error_kind, attempts, final=True)
        self._notify_owner(delivery['id'])

    # ------------------------------------------------------------------
    # Owner notification (at most once per abandoned edition)
    # ------------------------------------------------------------------

    def _notify_pending_owners(self) -> None:
        """Send notices that a crash (or a failed send) left behind, a few per tick."""
        for delivery_id in self.store.unnotified_abandoned(limit=5):
            self._notify_owner(delivery_id)

    def _notify_owner(self, delivery_id) -> None:
        """Tell the issue's owner that an edition was abandoned. Whoever flips owner_notified_at
        sends. Only a *transient* send failure clears the flag so a later tick retries (the sweep
        waits out a cooldown, and the Resend idempotency key makes a duplicate harmless). A
        permanent failure (bad owner address, missing Resend config) or an unexpected error keeps
        the flag: retrying cannot help and would repeat every tick. Never raises: a notice must
        not break a run."""
        try:
            notice = self.store.claim_owner_notice(delivery_id)
            if notice is None:
                return
        except Exception:
            logger.exception(f"Owner notice for delivery {delivery_id} could not be claimed")
            return
        try:
            result = self._send_owner_notice(notice)
        except Exception:
            logger.exception(f"Owner notice for delivery {delivery_id} failed unexpectedly; not retrying")
            return
        if result.ok:
            return
        if result.error_kind != TRANSIENT:
            logger.error(f"Owner notice for delivery {delivery_id} cannot be sent, not retrying: {result.error}")
            return
        logger.warning(f"Owner notice for delivery {delivery_id} not sent, will retry: {result.error}")
        try:
            self.store.release_owner_notice(delivery_id)
        except Exception:
            logger.exception(f"Could not release the owner-notice flag for delivery {delivery_id}")

    def _send_owner_notice(self, notice: dict) -> SendResult:
        from services.email_service import EmailService
        return EmailService().send_owner_notice(
            to=notice['owner_email'],
            issue_title=notice.get('title'),
            period=notice.get('period_key'),
            error=notice.get('error'),
            next_run_at=_parse_ts(notice.get('next_run_at')),
            timezone_name=notice.get('schedule_timezone'),
            idempotency_key=f"owner-notice-{notice['id']}",
        )

    def release_after_error(self, claim: Claim, error: str, force: bool = False) -> None:
        """Last-resort handler for errors before a delivery exists, so rows never stay 'processing'."""
        if force:
            fields = {'schedule_status': claim.previous_status, 'last_run_error': error}
        else:
            fields = {'schedule_status': 'failed', 'last_run_error': error,
                      'next_run_at': datetime.now(timezone.utc) + retry_delay(1)}
        try:
            self.store.finish(claim, fields)
        except ClaimLost:
            logger.warning(f"Issue {claim.issue_id}: claim taken over; not recording error")
        except Exception:
            logger.exception(f"Could not record failure for issue {claim.issue_id}")
