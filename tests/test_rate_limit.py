from rate_limit import RateLimiter


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make():
    clock = FakeClock()
    return RateLimiter(limit=3, window=60, clock=clock), clock


def test_fourth_photo_in_window_is_rejected_with_wait_seconds():
    rl, clock = make()
    for _ in range(3):
        assert rl.try_acquire("A") == (True, 0)
        clock.now += 10
    # 第一張在 1000，現在 1030，要等到 1060
    assert rl.try_acquire("A") == (False, 30)


def test_five_photos_in_one_message_first_three_pass():
    rl, _ = make()
    results = [rl.try_acquire("A")[0] for _ in range(5)]
    assert results == [True, True, True, False, False]


def test_rejected_photo_does_not_use_up_quota():
    rl, clock = make()
    for _ in range(3):
        rl.try_acquire("A")
    rl.try_acquire("A")  # 被拒
    clock.now += 60
    assert [rl.try_acquire("A")[0] for _ in range(4)] == [True, True, True, False]


def test_sliding_window_frees_slot_after_60_seconds():
    rl, clock = make()
    rl.try_acquire("A")
    clock.now += 30
    rl.try_acquire("A")
    rl.try_acquire("A")
    assert rl.try_acquire("A")[0] is False
    clock.now += 30  # 第一張剛好滿 60 秒
    assert rl.try_acquire("A")[0] is True
    assert rl.try_acquire("A")[0] is False


def test_wait_seconds_rounds_up():
    rl, clock = make()
    for _ in range(3):
        rl.try_acquire("A")
    clock.now += 0.5
    assert rl.try_acquire("A") == (False, 60)


def test_users_are_independent():
    rl, _ = make()
    for _ in range(3):
        rl.try_acquire("A")
    assert rl.try_acquire("A")[0] is False
    assert rl.try_acquire("B") == (True, 0)
