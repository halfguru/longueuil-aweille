from dataclasses import dataclass
from enum import Enum

STANDBY_LEAD_SECONDS = 300.0
POLL_LEAD_SECONDS = 15.0


class WaitAction(Enum):
    """What the polling loop should do when registration is not open yet."""

    STOP_STANDBY = "stop_standby"
    SLEEP_ON_PAGE = "sleep_on_page"
    POLL = "poll"


@dataclass(frozen=True)
class WaitPlan:
    action: WaitAction
    sleep_seconds: float = 0.0


def standby_sleep_seconds(seconds_until_open: float) -> float | None:
    """Seconds to sleep in distant standby (>5 min away), or None to launch now."""
    if seconds_until_open > STANDBY_LEAD_SECONDS:
        return seconds_until_open - STANDBY_LEAD_SECONDS
    return None


def plan_wait_action(seconds_until_open: float) -> WaitPlan:
    """Decide how the active session should wait for registration to open."""
    if seconds_until_open > STANDBY_LEAD_SECONDS:
        return WaitPlan(WaitAction.STOP_STANDBY)
    if seconds_until_open > POLL_LEAD_SECONDS:
        return WaitPlan(
            WaitAction.SLEEP_ON_PAGE,
            sleep_seconds=seconds_until_open - POLL_LEAD_SECONDS,
        )
    return WaitPlan(WaitAction.POLL)
