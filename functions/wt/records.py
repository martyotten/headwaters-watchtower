"""Records-management metrics from Blob storage.

Assumed layout (change `scan` if Headwaters records live elsewhere):
- One or more containers hold the records.
- Each record blob may carry metadata `retain_until` (YYYY-MM-DD) and `owner`.
- Backups land under RECORDS_BACKUP_PREFIX (default `backups/`) in any of those containers.

Only counts leave this module; no file names or owners are sent to telemetry or to Claude.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta


@dataclass
class BlobInfo:
    name: str
    size: int
    last_modified: datetime
    metadata: dict[str, str]


@dataclass
class RecordsReport:
    records_total: int = 0
    records_bytes: int = 0
    records_without_owner: int = 0
    records_without_retention: int = 0
    retention_overdue: int = 0
    retention_due_30d: int = 0
    newest_backup_age_hours: float = -1.0  # -1 means no backup found

    def as_metrics(self) -> dict[str, float]:
        return {k: float(v) for k, v in asdict(self).items()}


def _retain_until(meta: dict[str, str]) -> date | None:
    raw = {k.lower(): v for k, v in meta.items()}.get("retain_until")
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def scan(
    blobs: list[BlobInfo], now: datetime | None = None, backup_prefix: str = "backups/"
) -> RecordsReport:
    now = now or datetime.now(UTC)
    today = now.date()
    report = RecordsReport()
    newest_backup: datetime | None = None
    for blob in blobs:
        if backup_prefix and blob.name.startswith(backup_prefix):
            if newest_backup is None or blob.last_modified > newest_backup:
                newest_backup = blob.last_modified
            continue
        report.records_total += 1
        report.records_bytes += blob.size
        meta = {k.lower(): v for k, v in blob.metadata.items()}
        if not meta.get("owner"):
            report.records_without_owner += 1
        until = _retain_until(meta)
        if until is None:
            report.records_without_retention += 1
        elif until < today:
            report.retention_overdue += 1
        elif until <= today + timedelta(days=30):
            report.retention_due_30d += 1
    if newest_backup is not None:
        report.newest_backup_age_hours = round((now - newest_backup).total_seconds() / 3600, 1)
    return report


def list_blobs(account_url: str, containers: list[str]) -> list[BlobInfo]:
    """List blobs with metadata using the Function's managed identity (Storage Blob Data Reader)."""
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import BlobServiceClient

    service = BlobServiceClient(account_url, credential=DefaultAzureCredential())
    out: list[BlobInfo] = []
    for name in containers:
        for b in service.get_container_client(name).list_blobs(include=["metadata"]):
            out.append(BlobInfo(f"{b.name}", b.size or 0, b.last_modified, dict(b.metadata or {})))
    return out
