"""Synthetic checks the Function runs itself: an HTTP probe, and certificate and domain expiry."""

from __future__ import annotations

import socket
import ssl
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlparse

import requests

USER_AGENT = "HeadwatersWatchtower/0.1 (+site monitoring)"


@dataclass
class ProbeResult:
    url: str
    ok: bool
    status: int | None
    elapsed_ms: float
    error: str = ""

    @property
    def message(self) -> str:
        if self.error:
            return self.error
        return f"HTTP {self.status} in {self.elapsed_ms:.0f} ms"


def check(url: str, timeout: float = 15, session: requests.Session | None = None) -> ProbeResult:
    http = session or requests
    start = time.perf_counter()
    try:
        resp = http.get(url, timeout=timeout, allow_redirects=True, headers={"User-Agent": USER_AGENT})
    except requests.RequestException as exc:
        return ProbeResult(url, False, None, (time.perf_counter() - start) * 1000, type(exc).__name__)
    elapsed = (time.perf_counter() - start) * 1000
    return ProbeResult(url, 200 <= resp.status_code < 400, resp.status_code, elapsed)


def days_until(when: datetime, now: datetime | None = None) -> float:
    return round((when - (now or datetime.now(UTC))).total_seconds() / 86400, 1)


def cert_expiry(host: str, port: int = 443, timeout: float = 10) -> datetime:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            not_after = tls.getpeercert()["notAfter"]
    return datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), UTC)


def registrable_domain(host: str) -> str:
    """Last two labels. Good enough for .com/.org/.net; set DOMAIN_OVERRIDE for names like example.co.uk."""
    labels = host.lower().strip(".").split(".")
    return ".".join(labels[-2:])


def parse_rdap_expiry(rdap: dict) -> datetime | None:
    for event in rdap.get("events", []):
        if event.get("eventAction") == "expiration":
            return datetime.fromisoformat(event["eventDate"].replace("Z", "+00:00"))
    return None


def domain_expiry(domain: str, timeout: float = 15) -> datetime | None:
    """Look up the registration expiry through RDAP, the registries' official JSON replacement for WHOIS."""
    resp = requests.get(
        f"https://rdap.org/domain/{domain}",
        timeout=timeout,
        headers={"User-Agent": USER_AGENT, "Accept": "application/rdap+json"},
    )
    resp.raise_for_status()
    return parse_rdap_expiry(resp.json())


def host_of(url: str) -> str:
    return urlparse(url).hostname or url
