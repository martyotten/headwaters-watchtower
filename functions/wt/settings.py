"""Runtime settings, read from app settings (environment variables).

The digest model is picked by task name, so it can move up a tier without code changes
(for example MODEL_DIGEST=claude-sonnet-5-5).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"

DEFAULT_MODELS = {
    "digest": HAIKU,  # daily "what changed and why it matters" note
}


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "", "unset") else default


def env_list(name: str) -> list[str]:
    return [v.strip() for v in (env(name) or "").split(",") if v.strip()]


@dataclass
class Settings:
    site_urls: list[str] = field(default_factory=lambda: env_list("SITE_URLS"))
    probe_timeout_s: float = field(default_factory=lambda: float(env("PROBE_TIMEOUT_S", "15")))
    app_insights_connection_string: str | None = field(
        default_factory=lambda: env("APPLICATIONINSIGHTS_CONNECTION_STRING")
    )
    workspace_id: str | None = field(default_factory=lambda: env("LOG_ANALYTICS_WORKSPACE_ID"))
    cost_scope: str | None = field(default_factory=lambda: env("COST_SCOPE"))
    records_account_url: str | None = field(default_factory=lambda: env("RECORDS_ACCOUNT_URL"))
    records_containers: list[str] = field(default_factory=lambda: env_list("RECORDS_CONTAINERS"))
    records_backup_prefix: str = field(default_factory=lambda: env("RECORDS_BACKUP_PREFIX", "backups/"))
    digest_to: str | None = field(default_factory=lambda: env("DIGEST_TO"))
    digest_from: str | None = field(default_factory=lambda: env("DIGEST_FROM"))
    acs_connection_string: str | None = field(default_factory=lambda: env("ACS_CONNECTION_STRING"))
    monthly_claude_budget_usd: float = field(
        default_factory=lambda: float(env("MONTHLY_CLAUDE_BUDGET_USD", "2"))
    )

    def model_for(self, task: str) -> str:
        return env(f"MODEL_{task.upper()}", DEFAULT_MODELS[task])  # type: ignore[return-value]


def get_settings() -> Settings:
    return Settings()
