from datetime import UTC, datetime, timedelta

from wt.records import BlobInfo, scan

NOW = datetime(2026, 12, 16, 12, tzinfo=UTC)


def blob(name, size=10, meta=None, age_h=1):
    return BlobInfo(name, size, NOW - timedelta(hours=age_h), meta or {})


def test_counts_retention_owner_and_backups():
    report = scan(
        [
            blob("a.pdf", 100, {"owner": "ops", "retain_until": "2026-12-01"}),  # overdue
            blob("b.pdf", 50, {"Owner": "ops", "Retain_Until": "2027-01-05"}),  # due in 30d, keys any case
            blob("c.pdf", 25, {"retain_until": "2030-01-01"}),  # no owner
            blob("d.pdf", 25, {"owner": "ops", "retain_until": "not a date"}),  # no usable retention
            blob("backups/2026-12-16.zip", 999, age_h=5),
            blob("backups/2026-12-15.zip", 999, age_h=29),
        ],
        now=NOW,
    )
    assert report.records_total == 4
    assert report.records_bytes == 200
    assert report.retention_overdue == 1
    assert report.retention_due_30d == 1
    assert report.records_without_owner == 1
    assert report.records_without_retention == 1
    assert report.newest_backup_age_hours == 5.0


def test_no_backups_reports_minus_one():
    assert scan([blob("x.pdf")], now=NOW).newest_backup_age_hours == -1.0


def test_metrics_are_floats_only():
    metrics = scan([blob("x.pdf")], now=NOW).as_metrics()
    assert all(isinstance(v, float) for v in metrics.values())
    assert "x.pdf" not in str(metrics)
