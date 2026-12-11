"""One scheduler owns both regular decisions and bounded neural wake-ups."""
import pytest

from src.services.p0_8_plus_live_pipeline import _run_neural_scheduler


class Finished(BaseException):
    pass


def test_neural_wakeup_is_btc_only_and_does_not_starve_regular_symbols():
    clock = [0.]
    calls, events = [], iter((5., 6., 61., 65., 121.))
    def tick(*, symbols):
        calls.append((clock[0], symbols))
    def wait(timeout):
        try:
            event = next(events)
        except StopIteration:
            raise Finished()
        clock[0] = event
        return True
    with pytest.raises(Finished):
        _run_neural_scheduler(("BTCUSDT", "ETHUSDT"), 60, run_tick=tick,
                              monotonic=lambda: clock[0], sleep=lambda n: None, wait_fn=wait)
    assert calls == [(0., ("BTCUSDT", "ETHUSDT")), (5., ("BTCUSDT",)), (6., ("BTCUSDT",)),
                     (61., ("BTCUSDT", "ETHUSDT")), (65., ("BTCUSDT",)),
                     (121., ("BTCUSDT", "ETHUSDT"))]


def test_repeated_notifications_are_bounded_and_slow_ticks_do_not_catch_up():
    clock, calls, waits = [0.], [], [0]
    def tick(*, symbols):
        calls.append((clock[0], symbols))
        if len(calls) == 1:
            clock[0] += 130
    def wait(timeout):
        waits[0] += 1
        if waits[0] > 8:
            raise Finished()
        return True
    with pytest.raises(Finished):
        _run_neural_scheduler(("BTCUSDT", "ETHUSDT"), 60, run_tick=tick,
                              monotonic=lambda: clock[0],
                              sleep=lambda seconds: clock.__setitem__(0, clock[0]+seconds),
                              wait_fn=wait)
    assert calls[0] == (0., ("BTCUSDT", "ETHUSDT"))
    assert all(symbols == ("BTCUSDT",) for _, symbols in calls[1:])
    assert all(b[0] - a[0] >= 1 for a, b in zip(calls[1:], calls[2:]))
    assert len(calls) < waits[0]


def test_btc_allowlist_and_no_notification_fallback():
    clock, calls, waits = [0.], [], [0]
    def wait(timeout):
        waits[0] += 1
        if waits[0] > 3:
            raise Finished()
        clock[0] += timeout
        return True
    with pytest.raises(Finished):
        _run_neural_scheduler(("ETHUSDT",), 60, run_tick=lambda **kw: calls.append(kw),
                              monotonic=lambda: clock[0], sleep=lambda n: None, wait_fn=wait)
    assert len(calls) == 4 and all(row["symbols"] == ("ETHUSDT",) for row in calls)
