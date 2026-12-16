from wt.records import RecordsReport, report_from_row


def test_report_from_row_maps_view_columns():
    row = {
        "records_total": 12,
        "records_bytes": 3400,
        "records_without_owner": 2,
        "records_without_retention": None,  # NULL from SQL counts as 0
        "retention_overdue": 1,
        "retention_due_30d": 3,
        "records_on_legal_hold": 1,
        "records_added_24h": 4,
        "something_new": 99,  # extra view columns are ignored
    }
    report = report_from_row(row)
    assert report == RecordsReport(12, 3400, 2, 0, 1, 3, 1, 4)


def test_empty_row_is_all_zero():
    assert report_from_row({}) == RecordsReport()


def test_metrics_are_floats_only():
    metrics = report_from_row({"records_total": 5}).as_metrics()
    assert metrics["records_total"] == 5.0
    assert all(isinstance(v, float) for v in metrics.values())
