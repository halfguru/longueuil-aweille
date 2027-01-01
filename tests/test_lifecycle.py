from longueuil_aweille.lifecycle import (
    WaitAction,
    plan_wait_action,
    standby_sleep_seconds,
)


def test_standby_sleep_seconds_more_than_five_minutes():
    assert standby_sleep_seconds(400.0) == 100.0


def test_standby_sleep_seconds_exactly_five_minutes_launches_now():
    assert standby_sleep_seconds(300.0) is None


def test_standby_sleep_seconds_within_five_minutes_launches_now():
    assert standby_sleep_seconds(120.0) is None
    assert standby_sleep_seconds(0.0) is None
    assert standby_sleep_seconds(-5.0) is None


def test_plan_wait_action_stops_for_distant_standby():
    plan = plan_wait_action(301.0)
    assert plan.action == WaitAction.STOP_STANDBY
    assert plan.sleep_seconds == 0.0


def test_plan_wait_action_boundary_five_minutes_sleeps_on_page():
    plan = plan_wait_action(300.0)
    assert plan.action == WaitAction.SLEEP_ON_PAGE
    assert plan.sleep_seconds == 285.0


def test_plan_wait_action_sleeps_until_fifteen_seconds_before_open():
    plan = plan_wait_action(16.0)
    assert plan.action == WaitAction.SLEEP_ON_PAGE
    assert plan.sleep_seconds == 1.0


def test_plan_wait_action_boundary_fifteen_seconds_polls():
    assert plan_wait_action(15.0).action == WaitAction.POLL
    assert plan_wait_action(0.0).action == WaitAction.POLL
    assert plan_wait_action(-3.0).action == WaitAction.POLL
