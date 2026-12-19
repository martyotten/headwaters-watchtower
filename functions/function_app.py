"""Azure Functions entry points (Python v2 programming model).

Schedules are NCRONTAB in UTC: {second} {minute} {hour} {day} {month} {day-of-week}.
Every Function checks the kill switch first.
"""

from __future__ import annotations

import logging

import azure.functions as func

from wt import digest, probe, records, telemetry
from wt.control import skip_if_paused
from wt.settings import get_settings

app = func.FunctionApp()
log = logging.getLogger("watchtower")


@app.timer_trigger(schedule="0 */5 * * * *", arg_name="timer", run_on_startup=False)
def site_probe(timer: func.TimerRequest) -> None:
    """Every 5 minutes: GET each site URL and record an availability result."""
    if skip_if_paused("site_probe"):
        return
    s = get_settings()
    ikey = telemetry.parse_connection_string(s.app_insights_connection_string or "")["InstrumentationKey"]
    envelopes = []
    for url in s.site_urls:
        result = probe.check(url, timeout=s.probe_timeout_s)
        envelopes.append(
            telemetry.availability_envelope(
                ikey,
                f"probe {probe.host_of(url)}",
                result.ok,
                result.elapsed_ms,
                result.message,
                properties={"url": url, "status": str(result.status or "")},
            )
        )
    if envelopes:
        telemetry.send_envelopes(s.app_insights_connection_string or "", envelopes)


@app.timer_trigger(schedule="0 15 11 * * *", arg_name="timer", run_on_startup=False)
def expiry_check(timer: func.TimerRequest) -> None:
    """Daily: certificate and domain registration days left, as metrics an alert can watch."""
    if skip_if_paused("expiry_check"):
        return
    s = get_settings()
    from wt.settings import env

    for host in sorted({probe.host_of(u) for u in s.site_urls}):
        try:
            telemetry.record_gauges(
                {"ssl_days_left": probe.days_until(probe.cert_expiry(host))}, {"target": host}
            )
        except Exception:
            log.exception("certificate check failed for %s", host)
        domain = env("DOMAIN_OVERRIDE") or probe.registrable_domain(host)
        try:
            expires = probe.domain_expiry(domain)
            if expires:
                telemetry.record_gauges({"domain_days_left": probe.days_until(expires)}, {"target": domain})
        except Exception:
            log.exception("domain check failed for %s", domain)


@app.timer_trigger(schedule="0 40 12 * * *", arg_name="timer", run_on_startup=False)
def records_scan(timer: func.TimerRequest) -> None:
    """Daily, just before the digest: counts from the records database (retention, owners, growth).

    Once a day on purpose: each connection wakes the serverless database for an hour of free-tier allowance.
    """
    if skip_if_paused("records_scan"):
        return
    s = get_settings()
    if not s.records_sql_server:
        log.info("records_scan: RECORDS_SQL_SERVER not set, nothing to do")
        return
    report = records.fetch_health(s.records_sql_server, s.records_sql_database)
    telemetry.record_gauges(report.as_metrics(), {"target": "records"})


@app.timer_trigger(schedule="0 0 13 * * *", arg_name="timer", run_on_startup=False)
def daily_digest(timer: func.TimerRequest) -> None:
    """13:00 UTC (7 AM Central in winter): query the last day, ask Claude for a note, email it."""
    if skip_if_paused("daily_digest"):
        return
    s = get_settings()
    if not s.workspace_id:
        raise RuntimeError("LOG_ANALYTICS_WORKSPACE_ID is not set")
    spent = digest.claude_spend_this_month(s.workspace_id)
    if spent >= s.monthly_claude_budget_usd:
        raise digest.BudgetExceeded(
            f"Claude spend ${spent:.2f} reached the ${s.monthly_claude_budget_usd} cap"
        )

    data = digest.run_queries(s.workspace_id, digest.DIGEST_QUERIES)
    if s.cost_scope:
        try:
            data["azure_spend_month_to_date_usd"] = digest.month_to_date_spend(s.cost_scope)
        except Exception:
            log.exception("cost query failed")
    data["claude_spend_month_to_date_usd"] = round(spent, 4)

    import anthropic

    note = digest.summarize(anthropic.Anthropic(), s.model_for("digest"), data)
    try:
        conn = s.app_insights_connection_string or ""
        ikey = telemetry.parse_connection_string(conn)["InstrumentationKey"]
        cost = telemetry.metric_envelope(
            ikey, "claude_cost_usd", note.cost_usd, {"model": note.model, "task": "digest"}
        )
        telemetry.send_envelopes(conn, [cost])
    except Exception:  # losing one cost record should not stop the email
        log.exception("could not record Claude cost")
    log.info("digest: %s in, %s out, $%.4f", note.input_tokens, note.output_tokens, note.cost_usd)

    if s.acs_connection_string and s.digest_from and s.digest_to:
        headline = note.text.splitlines()[0][:120] if note.text else "Watchtower daily note"
        digest.send_email(
            s.acs_connection_string, s.digest_from, s.digest_to, f"Watchtower: {headline}", note.text
        )
    else:
        log.warning("email settings missing; digest only logged:\n%s", note.text)
