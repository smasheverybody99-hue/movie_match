"""The per-minute window itself (app/services/rate_limit.py): no database, an explicit clock."""

from app.services import rate_limit


def test_the_limit_admits_exactly_that_many_a_minute() -> None:
    assert [rate_limit.take("w", "u", 3, now=t) for t in (0.0, 1.0, 2.0)] == [None, None, None]
    assert rate_limit.take("w", "u", 3, now=3.0) == 57  # the first hit leaves at 60 s


def test_the_window_slides() -> None:
    for t in (0.0, 30.0):
        rate_limit.take("w", "u", 2, now=t)
    assert rate_limit.take("w", "u", 2, now=59.0) == 1
    assert rate_limit.take("w", "u", 2, now=60.5) is None  # the 0 s hit has left
    assert rate_limit.take("w", "u", 2, now=61.0) == 29


def test_a_refused_request_is_not_counted() -> None:
    rate_limit.take("w", "u", 1, now=0.0)
    for t in (10.0, 20.0, 30.0):
        assert rate_limit.take("w", "u", 1, now=t) is not None
    assert rate_limit.take("w", "u", 1, now=60.1) is None


def test_keys_and_buckets_are_separate() -> None:
    rate_limit.take("w", "a", 1, now=0.0)
    assert rate_limit.take("w", "b", 1, now=0.0) is None
    assert rate_limit.take("auth", "a", 1, now=0.0) is None


def test_record_and_retry_after_split_the_check_from_the_count() -> None:
    assert rate_limit.retry_after("auth", "ip", 1, now=0.0) is None
    rate_limit.record("auth", "ip", now=0.0)
    assert rate_limit.retry_after("auth", "ip", 1, now=1.0) == 59
    assert rate_limit.retry_after("auth", "ip", 1, now=60.0) is None
