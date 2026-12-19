import pytest

from wt import telemetry

CONN = "InstrumentationKey=1111-22;IngestionEndpoint=https://centralus-0.in.applicationinsights.azure.com/"


def test_parse_connection_string():
    parts = telemetry.parse_connection_string(CONN)
    assert parts["InstrumentationKey"] == "1111-22"
    with pytest.raises(ValueError):
        telemetry.parse_connection_string("IngestionEndpoint=https://x")


def test_availability_envelope_shape():
    env = telemetry.availability_envelope("1111-22", "probe example.com", False, 3723456.0, "HTTP 503")
    assert env["name"] == "Microsoft.ApplicationInsights.111122.Availability"
    base = env["data"]["baseData"]
    assert env["data"]["baseType"] == "AvailabilityData"
    assert base["duration"] == "01:02:03.456"
    assert base["success"] is False and base["runLocation"] == telemetry.PROBE_LOCATION


def test_metric_envelope_sends_one_value():
    ikey = "11111111-2222-3333-4444-555555555555"
    env = telemetry.metric_envelope(ikey, "claude_cost_usd", 0.0005, {"task": "digest"})
    assert env["data"]["baseType"] == "MetricData"
    (metric,) = env["data"]["baseData"]["metrics"]
    assert metric == {"name": "claude_cost_usd", "kind": 0, "value": 0.0005, "count": 1}
    assert env["name"].endswith("11111111222233334444555555555555.Metric")


def test_host_logs_function_requests():
    import json
    from pathlib import Path

    host = json.loads((Path(__file__).parents[1] / "functions" / "host.json").read_text())
    # Function runs reach AppRequests only if Host.Results logs at Information.
    assert host["logging"]["logLevel"]["Host.Results"] == "Information"
