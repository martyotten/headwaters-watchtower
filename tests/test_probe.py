from datetime import UTC, datetime

import requests

from wt import probe


class FakeResp:
    def __init__(self, status):
        self.status_code = status


class FakeSession:
    def __init__(self, status=None, exc=None):
        self.status, self.exc = status, exc

    def get(self, url, **kwargs):
        if self.exc:
            raise self.exc
        return FakeResp(self.status)


def test_check_ok_and_failures():
    assert probe.check("https://x.test", session=FakeSession(200)).ok
    bad = probe.check("https://x.test", session=FakeSession(503))
    assert not bad.ok and bad.message.startswith("HTTP 503")
    down = probe.check("https://x.test", session=FakeSession(exc=requests.ConnectionError()))
    assert not down.ok and down.status is None and down.message == "ConnectionError"


def test_rdap_expiry_and_domain():
    rdap = {
        "events": [
            {"eventAction": "registration", "eventDate": "2020-01-01T00:00:00Z"},
            {"eventAction": "expiration", "eventDate": "2027-03-01T00:00:00Z"},
        ]
    }
    assert probe.parse_rdap_expiry(rdap) == datetime(2027, 3, 1, tzinfo=UTC)
    assert probe.parse_rdap_expiry({}) is None
    assert probe.registrable_domain("www.Example.com.") == "example.com"
    assert probe.days_until(datetime(2027, 1, 1, tzinfo=UTC), now=datetime(2026, 12, 31, tzinfo=UTC)) == 1.0
