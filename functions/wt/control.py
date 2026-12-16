"""The kill switch. Every Function calls `is_paused()` first and returns without doing work.

Set WATCHTOWER_PAUSED=true on the Function app (scripts/pause.sh) to stop everything without
deleting anything; scripts/pause.sh off resumes.
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger("watchtower")


def is_paused() -> bool:
    return os.environ.get("WATCHTOWER_PAUSED", "false").strip().lower() in {"1", "true", "yes", "on"}


def skip_if_paused(name: str) -> bool:
    """Log and return True when paused, so a Function can `if skip_if_paused(...): return`."""
    if is_paused():
        log.warning("%s skipped: WATCHTOWER_PAUSED is set", name)
        return True
    return False
