import pytest

from zonda.infrastructure.rate_limit import LoginLimiter, TooManyAttemptsError


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_blocks_after_max_failures_and_unblocks_later() -> None:
    clock = Clock()
    limiter = LoginLimiter(max_failures=3, window_seconds=600, clock=clock)
    for _ in range(3):
        limiter.check("email:a", "ip:1")
        limiter.failed("email:a", "ip:1")
    with pytest.raises(TooManyAttemptsError) as info:
        limiter.check("email:a", "ip:2")
    assert 590 <= info.value.retry_after <= 601
    # Otra cuenta desde la misma IP también queda frenada.
    with pytest.raises(TooManyAttemptsError):
        limiter.check("email:b", "ip:1")
    clock.now += 601
    limiter.check("email:a", "ip:1")


def test_success_clears_the_email() -> None:
    limiter = LoginLimiter(max_failures=2, window_seconds=600, clock=Clock())
    limiter.failed("email:a", "ip:1")
    limiter.succeeded("email:a")
    limiter.failed("email:a", "ip:9")
    limiter.check("email:a")
