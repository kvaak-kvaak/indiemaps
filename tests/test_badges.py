"""Decision D7. The same cases are in Android Kartat's RecBadgeTest.kt;
Sailfish Kartat's carddetails.cpp uses the same thresholds."""
import math

from builder.badges import HIGHLY, OKAY, RECOMMENDED, badge, from_bound, wilson_lower


def b(*stars):
    return badge(list(stars))


def test_highly_needs_depth():
    assert b(100, 0, 0, 0, 0) == HIGHLY
    assert b(25, 0, 0, 0, 0) == HIGHLY
    assert b(24, 0, 0, 0, 0) == RECOMMENDED


def test_recommended_from_eleven_unanimous():
    assert b(11, 0, 0, 0, 0) == RECOMMENDED
    assert b(10, 0, 0, 0, 0) == OKAY


def test_okay_from_six_unanimous():
    assert b(6, 0, 0, 0, 0) == OKAY
    assert b(5, 0, 0, 0, 0) is None
    assert b(1, 0, 0, 0, 0) is None


def test_mixed_reviews():
    assert b(58, 13, 12, 7, 1) == OKAY
    assert b(752, 221, 132, 72, 89) == OKAY
    assert b(0, 0, 10, 0, 0) is None


def test_missing_or_empty():
    assert badge(None) is None
    assert b(0, 0, 0, 0, 0) is None
    assert b(1, 2) is None


def test_bound_from_fresh_pack():
    assert from_bound(0.90) == HIGHLY
    assert from_bound(0.8026) == RECOMMENDED
    assert from_bound(0.65) == OKAY
    assert from_bound(0.6489) is None
    assert from_bound(math.nan) is None
    assert from_bound(None) is None


def test_bound_is_below_the_raw_share():
    for pos, n in [(1, 1), (9, 10), (90, 100), (900, 1000)]:
        assert 0 < wilson_lower(pos, n) < pos / n
    assert wilson_lower(0, 0) == 0.0
