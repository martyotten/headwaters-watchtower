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
