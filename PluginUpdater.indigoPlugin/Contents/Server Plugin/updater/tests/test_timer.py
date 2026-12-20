import json
from datetime import UTC, datetime, timedelta

import pytest

from updater.timer import check_due, interval_hours, last_checked_at

NOW = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("value", "hours"),
    [
        ("1", 1),
        ("24", 24),
        ("168", 168),
        (6, 6),
        ("", 24),
        (None, 24),
        ("0", 24),
        ("-5", 24),
        ("daily", 24),
    ],
)
def test_interval_hours(value, hours):
    """The interval comes from the preferences menu; anything unusable means daily"""
    assert interval_hours(value) == hours


def test_due_without_a_previous_check():
    """A plugin that has never checked checks at once"""
    assert check_due(None, 24, NOW)


@pytest.mark.parametrize(
    ("age_hours", "due"), [(1, False), (23.9, False), (24, True), (30, True)]
)
def test_due_after_the_interval(age_hours, due):
    """A check is due once the interval has passed since the last one"""
    assert check_due(NOW - timedelta(hours=age_hours), 24, NOW) is due


def test_due_when_last_check_is_in_the_future():
    """After the clock is set back, the timer checks rather than waiting for the old time to come round"""
    assert check_due(NOW + timedelta(days=30), 24, NOW)


def test_last_checked_at_reads_saved_check(tmp_path):
    """The last check time comes from the saved check, so a restart doesn't force a new check"""
    path = tmp_path / "last-check.json"
    path.write_text(
        json.dumps({"checked_at": "2026-12-20T20:09:30+00:00", "plugins": []})
    )

    assert last_checked_at(str(path)) == datetime(2026, 12, 20, 20, 9, 30, tzinfo=UTC)


def test_last_checked_at_without_timezone_is_utc(tmp_path):
    """A time saved without a timezone is read as UTC, the zone checks are saved in"""
    path = tmp_path / "last-check.json"
    path.write_text(json.dumps({"checked_at": "2026-12-20T20:09:30"}))

    assert last_checked_at(str(path)).tzinfo == UTC


@pytest.mark.parametrize(
    "content",
    ["not json", "[]", "{}", '{"checked_at": null}', '{"checked_at": "yesterday"}'],
)
def test_unusable_saved_check_means_never_checked(tmp_path, content):
    """A damaged saved check counts as no check, so the timer checks rather than stopping"""
    path = tmp_path / "last-check.json"
    path.write_text(content)

    assert last_checked_at(str(path)) is None


def test_missing_saved_check_means_never_checked(tmp_path):
    """On a first install there's no saved check"""
    assert last_checked_at(str(tmp_path / "missing.json")) is None
