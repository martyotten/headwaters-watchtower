"""Records-management metrics from the Headwaters records database (Azure SQL).

Watchtower reads one view, `dbo.records_health` (see sql/schema.sql), which returns counts only.
Its database user can read that view and nothing else, so no titles, owners or links ever reach
telemetry or Claude.

The database is serverless and free-tier: every connection wakes it, and it stays up for an hour.
So the scan runs once a day, which keeps it well inside the monthly free allowance.
"""

from __future__ import annotations

import logging
import struct
import time
from dataclasses import asdict, dataclass

log = logging.getLogger("watchtower")

HEALTH_QUERY = "SELECT * FROM dbo.records_health"
SQL_COPT_SS_ACCESS_TOKEN = 1256  # pyodbc attribute for an Entra access token


@dataclass
class RecordsReport:
    records_total: int = 0
    records_bytes: int = 0
    records_without_owner: int = 0
    records_without_retention: int = 0
    retention_overdue: int = 0
    retention_due_30d: int = 0
    records_on_legal_hold: int = 0
    records_added_24h: int = 0

    def as_metrics(self) -> dict[str, float]:
        return {k: float(v) for k, v in asdict(self).items()}


def report_from_row(row: dict) -> RecordsReport:
    """Build a report from the view's single row. Unknown columns are ignored; NULLs count as 0."""
    fields = RecordsReport.__dataclass_fields__
    return RecordsReport(**{k: int(row.get(k) or 0) for k in fields})


def _token_struct() -> bytes:
    from azure.identity import DefaultAzureCredential

    token = DefaultAzureCredential().get_token("https://database.windows.net/.default").token
    raw = token.encode("utf-16-le")
    return struct.pack(f"<I{len(raw)}s", len(raw), raw)


def fetch_health(server: str, database: str, attempts: int = 3) -> RecordsReport:
    """Query the view with the Function's managed identity. Retries while a paused database resumes."""
    import pyodbc

    conn_str = (
        "Driver={ODBC Driver 18 for SQL Server};"
        f"Server=tcp:{server},1433;Database={database};"
        "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60"
    )
    for attempt in range(1, attempts + 1):
        try:
            with pyodbc.connect(conn_str, attrs_before={SQL_COPT_SS_ACCESS_TOKEN: _token_struct()}) as conn:
                cursor = conn.cursor()
                cursor.execute(HEALTH_QUERY)
                columns = [c[0] for c in cursor.description]
                row = cursor.fetchone()
                return report_from_row(dict(zip(columns, row, strict=False)) if row else {})
        except pyodbc.Error:
            if attempt == attempts:
                raise
            log.warning("records database not ready (attempt %s), retrying in 30 s", attempt)
            time.sleep(30)
    raise RuntimeError("unreachable")
