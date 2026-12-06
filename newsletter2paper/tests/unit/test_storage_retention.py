"""Generated PDFs are deleted once their 30-day signed links have expired."""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from services import scheduler as scheduler_module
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


def test_the_scheduler_job_uses_the_configured_retention_and_never_raises(monkeypatch):
    s = scheduler_module.SchedulerService.__new__(scheduler_module.SchedulerService)
    s.pdf_service = MagicMock()
    monkeypatch.setattr(scheduler_module, "PDF_RETENTION_DAYS", 14)

    s._job_purge_expired_pdfs()
    s.pdf_service.storage_service.delete_older_than.assert_called_once_with(14)

    s.pdf_service.storage_service.delete_older_than.side_effect = RuntimeError("storage down")
    s._job_purge_expired_pdfs()  # logged, not raised
