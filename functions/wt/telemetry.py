"""Send telemetry to Application Insights.

Two paths, on purpose, so you see both:
- Availability results go straight to the ingestion endpoint as `AvailabilityData` envelopes, the same
  thing the Application Insights SDKs send. OpenTelemetry has no availability signal, so this is how
  the Function probe shows up next to the managed availability test in `availabilityResults`.
- "Latest value" metrics (records counts, certificate days left) go through OpenTelemetry with the
  Azure Monitor exporter, and land in `customMetrics`.
- Claude spend is summed over the month, so each call's cost is sent once as a `MetricData` envelope.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

import requests

log = logging.getLogger("watchtower")

PROBE_LOCATION = "watchtower-function"
_meter_ready = False


def parse_connection_string(conn: str) -> dict[str, str]:
    parts = dict(p.split("=", 1) for p in conn.split(";") if "=" in p)
    if "InstrumentationKey" not in parts:
        raise ValueError("connection string has no InstrumentationKey")
    parts.setdefault("IngestionEndpoint", "https://dc.services.visualstudio.com/")
    return parts


def _duration(ms: float) -> str:
    """Application Insights duration format: d.hh:mm:ss.fffffff, here hh:mm:ss.fff."""
    total = max(ms, 0) / 1000
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{int(hours):02d}:{int(minutes):02d}:{seconds:06.3f}"


def availability_envelope(
    ikey: str,
    test_name: str,
    success: bool,
    duration_ms: float,
    message: str = "",
    location: str = PROBE_LOCATION,
    properties: dict[str, str] | None = None,
    when: datetime | None = None,
) -> dict:
    return {
        "name": f"Microsoft.ApplicationInsights.{ikey.replace('-', '')}.Availability",
        "time": (when or datetime.now(UTC)).isoformat(),
        "iKey": ikey,
        "data": {
            "baseType": "AvailabilityData",
            "baseData": {
                "ver": 2,
                "id": str(uuid.uuid4()),
                "name": test_name,
                "duration": _duration(duration_ms),
                "success": success,
                "runLocation": location,
                "message": message[:1000],
                "properties": properties or {},
            },
        },
    }


def metric_envelope(
    ikey: str,
    name: str,
    value: float,
    properties: dict[str, str] | None = None,
    when: datetime | None = None,
) -> dict:
    """One metric value, sent once. OpenTelemetry gauges re-export their last value every minute
    for as long as the process lives, which is right for "latest value" metrics but makes a sum
    (such as Claude spend this month) count the same call many times."""
    return {
        "name": f"Microsoft.ApplicationInsights.{ikey.replace('-', '')}.Metric",
        "time": (when or datetime.now(UTC)).isoformat(),
        "iKey": ikey,
        "data": {
            "baseType": "MetricData",
            "baseData": {
                "ver": 2,
                "metrics": [{"name": name, "kind": 0, "value": value, "count": 1}],
                "properties": properties or {},
            },
        },
    }


def send_envelopes(conn: str, envelopes: list[dict], timeout: float = 10) -> None:
    parts = parse_connection_string(conn)
    url = parts["IngestionEndpoint"].rstrip("/") + "/v2/track"
    resp = requests.post(url, json=envelopes, timeout=timeout)
    resp.raise_for_status()


def record_gauges(values: dict[str, float], attributes: dict[str, str] | None = None) -> None:
    """Record each value as an OpenTelemetry gauge and flush, since a Function may exit right after."""
    global _meter_ready
    from opentelemetry import metrics

    if not _meter_ready:
        from azure.monitor.opentelemetry import configure_azure_monitor

        configure_azure_monitor()  # reads APPLICATIONINSIGHTS_CONNECTION_STRING
        _meter_ready = True
    meter = metrics.get_meter("watchtower")
    for name, value in values.items():
        meter.create_gauge(name).set(value, attributes or {})
    provider = metrics.get_meter_provider()
    if hasattr(provider, "force_flush"):
        provider.force_flush()
