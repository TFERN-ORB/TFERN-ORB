from datetime import datetime, timezone

from radar.clock import is_daily_slot, is_digest_slot


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_daily_winter_gmt():
    assert is_daily_slot(utc(2026, 12, 8, 18, 7))
    assert not is_daily_slot(utc(2026, 12, 8, 17, 7))


def test_daily_summer_bst():
    assert is_daily_slot(utc(2026, 7, 8, 17, 15))
    assert not is_daily_slot(utc(2026, 7, 8, 18, 15))


def test_digest_friday_only():
    assert is_digest_slot(utc(2026, 12, 11, 12, 3))      # Fri, GMT
    assert is_digest_slot(utc(2026, 7, 10, 11, 3))       # Fri, BST
    assert not is_digest_slot(utc(2026, 12, 10, 12, 3))  # Thu
