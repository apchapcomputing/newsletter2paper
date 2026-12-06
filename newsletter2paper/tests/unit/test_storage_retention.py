"""Generated PDFs are deleted once their 30-day signed links have expired."""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from services import retention
from services.storage_service import StorageService, _object_time

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def obj(name, age_days, with_created_at=True):
    created = NOW - timedelta(days=age_days)
    entry = {"name": name, "id": f"id-{name}"}
    if with_created_at:
        entry["created_at"] = created.isoformat().replace("+00:00", "Z")
    return entry


def service_with(pages):
    """pages: list of lists returned by successive bucket.list() calls."""
    svc = StorageService.__new__(StorageService)
    svc.supabase = MagicMock()
    bucket = svc.supabase.storage.from_.return_value
    bucket.list.side_effect = list(pages)
    return svc, bucket


def test_only_files_older_than_the_cutoff_are_removed():
    svc, bucket = service_with([[obj("old.pdf", 31), obj("edge.pdf", 29), obj("new.pdf", 1)]])

    result = svc.delete_older_than(30, now=NOW)

    assert result["expired"] == ["old.pdf"] and result["deleted"] == 1
    bucket.remove.assert_called_once_with(["old.pdf"])


def test_dry_run_lists_but_removes_nothing():
    svc, bucket = service_with([[obj("old.pdf", 90)]])

    result = svc.delete_older_than(30, dry_run=True, now=NOW)

    assert result["expired"] == ["old.pdf"] and result["deleted"] == 0 and result["dry_run"] is True
    bucket.remove.assert_not_called()


def test_folder_placeholders_and_undatable_objects_are_left_alone():
    folder = {"name": "archive", "id": None}
    undatable = {"name": "mystery.pdf", "id": "x"}
    svc, bucket = service_with([[folder, undatable, obj("old.pdf", 60)]])

    result = svc.delete_older_than(30, now=NOW)

    assert result["expired"] == ["old.pdf"]


def test_age_falls_back_to_the_timestamp_in_the_file_name():
    old = {"name": "20260101_090000_issue.pdf", "id": "x"}
    assert _object_time(old) == datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
    svc, bucket = service_with([[old]])

    assert svc.delete_older_than(30, now=NOW)["expired"] == ["20260101_090000_issue.pdf"]


def test_every_page_is_read_and_removals_are_batched():
    first = [obj(f"a{i}.pdf", 40) for i in range(100)]
    second = [obj(f"b{i}.pdf", 40) for i in range(5)]
    svc, bucket = service_with([first, second])

    result = svc.delete_older_than(30, now=NOW)

    assert result["deleted"] == 105
    assert [len(c.args[0]) for c in bucket.remove.call_args_list] == [100, 5]
    assert [c.args[1]["offset"] for c in bucket.list.call_args_list] == [0, 100]


def test_a_retention_below_one_day_is_refused():
    svc, bucket = service_with([[obj("old.pdf", 90)]])

    with pytest.raises(ValueError):
        svc.delete_older_than(0, now=NOW)
    bucket.remove.assert_not_called()


def test_a_failed_batch_is_logged_with_progress_and_raised():
    first = [obj(f"a{i}.pdf", 40) for i in range(100)]
    second = [obj("b.pdf", 40)]
    svc, bucket = service_with([first, second])
    bucket.remove.side_effect = [None, RuntimeError("storage down")]

    with pytest.raises(RuntimeError):
        svc.delete_older_than(30, now=NOW)
    assert bucket.remove.call_count == 2


class TestRetentionDays:
    def test_default_is_thirty(self, monkeypatch):
        monkeypatch.delenv("PDF_RETENTION_DAYS", raising=False)
        assert retention.retention_days() == 30

    @pytest.mark.parametrize("raw, expected", [("14", 14), ("90", 90), ("0", 0), ("-5", 0), ("30d", 30), ("  ", 30)])
    def test_parsing_is_forgiving(self, monkeypatch, raw, expected):
        monkeypatch.setenv("PDF_RETENTION_DAYS", raw)
        assert retention.retention_days() == expected

    def test_below_the_link_lifetime_warns(self, monkeypatch, caplog):
        monkeypatch.setenv("PDF_RETENTION_DAYS", "7")
        with caplog.at_level("WARNING"):
            assert retention.retention_days() == 7
        assert "stop working early" in caplog.text


class TestPurgeJob:
    def test_uses_the_configured_retention(self, monkeypatch):
        monkeypatch.setenv("PDF_RETENTION_DAYS", "14")
        storage = MagicMock()
        monkeypatch.setattr("services.storage_service.StorageService", lambda: storage)

        retention.purge_expired_pdfs()

        storage.delete_older_than.assert_called_once_with(14)

    def test_never_raises_and_reports_the_failure(self, monkeypatch):
        reported = []
        storage = MagicMock()
        storage.delete_older_than.side_effect = RuntimeError("storage down")
        monkeypatch.setattr("services.storage_service.StorageService", lambda: storage)
        monkeypatch.setattr(retention.analytics, "capture_exception", lambda e, *a, **k: reported.append(e))

        retention.purge_expired_pdfs()  # logged, not raised

        assert len(reported) == 1

    def test_does_nothing_when_switched_off(self, monkeypatch):
        monkeypatch.setenv("PDF_RETENTION_DAYS", "0")
        storage = MagicMock()
        monkeypatch.setattr("services.storage_service.StorageService", lambda: storage)

        retention.purge_expired_pdfs()

        storage.delete_older_than.assert_not_called()


class TestStart:
    def test_schedules_one_daily_job_in_utc_and_returns_the_scheduler(self, monkeypatch):
        monkeypatch.delenv("PDF_RETENTION_DAYS", raising=False)
        scheduler = retention.start()
        try:
            (job,) = scheduler.get_jobs()
            assert job.id == "purge_expired_pdfs"
            assert str(job.trigger.timezone) == "UTC"
            fields = {f.name: str(f) for f in job.trigger.fields}
            assert (fields["hour"], fields["minute"]) == ("3", "30")
        finally:
            scheduler.shutdown(wait=False)

    def test_returns_none_when_switched_off(self, monkeypatch):
        monkeypatch.setenv("PDF_RETENTION_DAYS", "0")
        assert retention.start() is None
