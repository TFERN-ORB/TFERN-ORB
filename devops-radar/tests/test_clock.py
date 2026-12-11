from datetime import datetime, timezone

from devops_radar.clock import is_daily_slot, is_digest_slot


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_daily_winter_gmt():
    assert is_daily_slot(utc(2026, 12, 8, 7, 7))
    assert not is_daily_slot(utc(2026, 12, 8, 6, 7))


def test_daily_summer_bst():
    assert is_daily_slot(utc(2026, 7, 8, 6, 15))
    assert not is_daily_slot(utc(2026, 7, 8, 7, 15))


def test_digest_tuesday_0800_only():
    """Tom, 2026-12-11: Tuesday 08:00 London."""
    assert is_digest_slot(utc(2026, 12, 15, 8, 3))       # Tue, GMT
    assert is_digest_slot(utc(2026, 7, 14, 7, 3))        # Tue, BST
    assert not is_digest_slot(utc(2026, 7, 14, 8, 3))    # 09:00 BST
    assert not is_digest_slot(utc(2026, 12, 14, 8, 3))   # Mon
