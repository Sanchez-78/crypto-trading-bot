"""Completed 1m views use fetch-time evidence, never aging a cached partial bar.

All candles, clocks and fetch results are injected fixtures. No REST, database,
runtime state, trading thresholds or strategy outcomes are used by this suite.
"""
from copy import deepcopy
from unittest.mock import Mock

import pytest

from src.services.candle_cache_v1 import CandleCache


BASE_S = 1_800_000_000  # Exact minute boundary, also representative epoch magnitude.
BASE_MS = BASE_S * 1000
SYMBOL = "ETHUSDT"


def bar(offset_minutes, *, volume=100.0, close=100.0):
    return {"open_time": BASE_MS + offset_minutes * 60_000,
            "open": 100.0, "high": 101.0, "low": 99.0,
            "close": close, "volume": volume}


def make_cache(rows, *, now=BASE_S + 30, refresh=600, interval="1m", maximum=260):
    clock = [now]
    fetch = Mock(return_value=rows)
    cache = CandleCache(fetch_fn=fetch, now_fn=lambda: clock[0],
                        refresh_seconds=refresh, interval=interval, max_candles=maximum)
    return cache, clock, fetch


def test_completed_view_excludes_partial_and_future_bars_without_mutating_full_bar_features():
    rows = [bar(-2, volume=30, close=98), bar(-1, volume=120, close=101),
            bar(0, volume=2, close=100.01), bar(1, volume=999, close=500)]
    original = deepcopy(rows)
    cache, _, fetch = make_cache(rows)
    result = cache.get_candles(SYMBOL, completed_only=True)
    assert result == original[:2]
    assert rows == original
    fetch.assert_called_once_with(SYMBOL, "1m")
    # A caller's list edits must not alter the cache or the legacy view.
    result.clear()
    assert cache.get_candles(SYMBOL, completed_only=True) == original[:2]
    assert cache.get_candles(SYMBOL) == original
    assert fetch.call_count == 1


@pytest.mark.parametrize("offset,expected", [(59.999, 1), (60.0, 2), (60.001, 2)])
def test_close_boundary_uses_open_time_plus_full_minute(offset, expected):
    rows = [bar(-1), bar(0), bar(1)]
    cache, _, _ = make_cache(rows, now=BASE_S + offset)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:expected]


def test_final_rest_bar_is_retained_when_already_complete_at_fetch_start():
    rows = [bar(-3), bar(-2), bar(-1)]
    cache, _, fetch = make_cache(rows, now=BASE_S + 1)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows
    fetch.assert_called_once()


def test_wall_clock_rollover_does_not_promote_previously_cached_partial():
    old_complete, partial = bar(-1), bar(0, volume=2, close=100.01)
    cache, clock, fetch = make_cache([old_complete, partial])
    assert cache.get_candles(SYMBOL, completed_only=True) == [old_complete]
    clock[0] = BASE_S + 61
    assert cache.get_candles(SYMBOL, completed_only=True) == [old_complete]
    assert cache.get_candles(SYMBOL)[-1] == partial
    assert fetch.call_count == 1

    finalized = bar(0, volume=180, close=100.8)
    fetch.return_value = [old_complete, finalized, bar(1, volume=3)]
    assert cache.get_candles(SYMBOL, completed_only=True, force_refresh=True) == [old_complete, finalized]
    assert fetch.call_count == 2


def test_fetch_crossing_minute_boundary_cannot_make_its_partial_bar_final():
    clock = [BASE_S + 59]
    rows = [bar(-1), bar(0, volume=2)]

    def slow_fetch(symbol, interval):
        assert (symbol, interval) == (SYMBOL, "1m")
        clock[0] = BASE_S + 65  # Response arrives after its sampled last bar closed.
        return rows

    fetch = Mock(side_effect=slow_fetch)
    cache = CandleCache(fetch_fn=fetch, now_fn=lambda: clock[0], refresh_seconds=600)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert cache.last_success_age_s(SYMBOL) == 6
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    fetch.assert_called_once()


@pytest.mark.parametrize("failed_response", ["exception", "empty", "none"])
def test_unsuccessful_refresh_never_advances_completed_cutoff_or_hammers_fetch(failed_response):
    rows = [bar(-1), bar(0, volume=2)]
    cache, clock, fetch = make_cache(rows, refresh=60)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    if failed_response == "exception":
        fetch.side_effect = OSError("fixture REST unavailable")
    else:
        fetch.return_value = [] if failed_response == "empty" else None
    clock[0] = BASE_S + 91
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert cache.last_success_age_s(SYMBOL) == 61
    clock[0] += 1
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert cache.get_candles(SYMBOL, completed_only=False) == rows
    assert fetch.call_count == 2


def test_clock_rollback_limits_view_to_current_time_without_advancing_fetch_cutoff():
    rows = [bar(-1), bar(0), bar(1, volume=2)]
    cache, clock, fetch = make_cache(rows, now=BASE_S + 90)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:2]
    clock[0] = BASE_S + 30
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    clock[0] = BASE_S - 1
    assert cache.get_candles(SYMBOL, completed_only=True) == []
    clock[0] = BASE_S + 150
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:2]
    fetch.assert_called_once()


def test_successful_forced_fetch_after_clock_rollback_uses_new_conservative_cutoff():
    rows = [bar(-1), bar(0), bar(1)]
    cache, clock, fetch = make_cache(rows, now=BASE_S + 90)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:2]
    clock[0] = BASE_S + 30
    assert cache.get_candles(SYMBOL, completed_only=True, force_refresh=True) == rows[:1]
    clock[0] = BASE_S + 100
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert fetch.call_count == 2


def test_each_symbol_keeps_its_own_successful_fetch_cutoff():
    rows = [bar(-1), bar(0)]
    cache, clock, fetch = make_cache(rows)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    clock[0] = BASE_S + 90
    assert cache.get_candles("ADAUSDT", completed_only=True) == rows
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert fetch.call_count == 2


def test_legacy_first_fetch_cannot_later_promote_its_partial_into_completed_view():
    rows = [bar(-1), bar(0, volume=2)]
    cache, clock, fetch = make_cache(rows)
    assert cache.get_candles(SYMBOL) == rows
    clock[0] = BASE_S + 90
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert cache.get_candles(SYMBOL, completed_only=False) == rows
    fetch.assert_called_once()


def test_cache_bound_and_original_older_bars_are_preserved_for_both_views():
    rows = [bar(i, volume=i + 10, close=100 + i) for i in range(-5, 1)]
    cache, _, _ = make_cache(rows, maximum=4)
    assert cache.get_candles(SYMBOL) == rows[-4:]
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[-4:-1]


@pytest.mark.parametrize("interval", ["5m", "1h", "1s", "", "1M"])
def test_completed_mode_rejects_unsupported_interval_before_fetch_but_legacy_stays_usable(interval):
    rows = [bar(-1), bar(0)]
    cache, _, fetch = make_cache(rows, interval=interval)
    with pytest.raises(ValueError):
        cache.get_candles(SYMBOL, completed_only=True)
    fetch.assert_not_called()
    assert cache.get_candles(SYMBOL) == rows
    fetch.assert_called_once_with(SYMBOL, interval)


@pytest.mark.parametrize("response", [[], None, OSError("fixture unavailable")])
def test_no_successful_data_yields_empty_completed_view(response):
    cache, clock, fetch = make_cache([])
    if isinstance(response, Exception):
        fetch.side_effect = response
    else:
        fetch.return_value = response
    assert cache.get_candles(SYMBOL, completed_only=True) == []
    assert cache.last_success_age_s(SYMBOL) is None
    clock[0] += 61
    assert cache.get_candles(SYMBOL, completed_only=True) == []
    fetch.assert_called_once()


@pytest.mark.parametrize("invalid", [None, True, False, "1800000000000", float(BASE_MS),
                                      float("nan"), float("inf"), -60_000, BASE_MS + 1])
def test_invalid_open_time_rejects_whole_completed_view_without_mutating_legacy(invalid):
    rows = [bar(-1), {**bar(0), "open_time": invalid}]
    cache, _, fetch = make_cache(rows)
    assert cache.get_candles(SYMBOL) == rows
    with pytest.raises(ValueError):
        cache.get_candles(SYMBOL, completed_only=True)
    assert cache.get_candles(SYMBOL) == rows
    fetch.assert_called_once()


@pytest.mark.parametrize("rows", [[bar(-1), {}], [bar(-1), bar(-1)], [bar(0), bar(-1)],
                                  [bar(-1), bar(2), bar(2)]])
def test_missing_duplicate_or_unordered_timestamps_fail_closed_even_for_future_rows(rows):
    cache, _, _ = make_cache(rows)
    with pytest.raises(ValueError):
        cache.get_candles(SYMBOL, completed_only=True)


PHASE_REFRESH_FLAG = "PAPER_COMPLETED_CANDLE_PHASE_REFRESH_ENABLED"


@pytest.fixture
def minute_refresh(monkeypatch):
    monkeypatch.setenv(PHASE_REFRESH_FLAG, "true")


@pytest.mark.parametrize("phase", [0.1, 15.1, 47.1, 59.1])
def test_phase_refresh_handles_symbol_jitter_and_neural_wakes(minute_refresh, phase):
    symbols = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOTUSDT")
    clock, calls = [BASE_S + phase], []

    def fetch(symbol, interval):
        minute = int((clock[0] - BASE_S) // 60)
        calls.append((symbol, minute))
        return [bar(minute - 1), bar(minute, volume=2)]

    cache = CandleCache(fetch_fn=fetch, now_fn=lambda: clock[0])
    for minute in range(6):
        # Alternate slower/faster preceding symbols: every second tick is <60s
        # after the previous fetch, despite having a newly closed candle.
        for index, symbol in enumerate(symbols):
            jitter = (0.4 if minute % 2 == 0 else 0.1) + index * 0.03
            clock[0] = BASE_S + minute * 60 + phase + jitter
            result = cache.get_candles(symbol, completed_only=True)
            assert result[-1]["open_time"] == BASE_MS + (minute - 1) * 60_000
            assert 0 <= clock[0] * 1000 - (result[-1]["open_time"] + 60_000) <= 90_000
        # Frequent BTC notifications must neither shift its next fetch nor
        # multiply REST requests within this minute (including at phase :59).
        for fraction in (0.2, 0.5, 0.9):
            clock[0] += (BASE_S + (minute + 1) * 60 - clock[0]) * fraction
            cache.get_candles("BTCUSDT", completed_only=True)
    assert len(calls) == 6 * len(symbols)
    assert len(set(calls)) == len(calls)


@pytest.mark.parametrize("setting", [None, "false", "invalid"])
def test_phase_refresh_is_opt_in_and_default_preserves_rolling_ttl(monkeypatch, setting):
    if setting is None:
        monkeypatch.delenv(PHASE_REFRESH_FLAG, raising=False)
    else:
        monkeypatch.setenv(PHASE_REFRESH_FLAG, setting)
    cache, clock, fetch = make_cache([bar(-1), bar(0)], now=BASE_S + 47.4, refresh=60)
    assert cache.get_candles(SYMBOL, completed_only=True) == [bar(-1)]
    clock[0] = BASE_S + 107.1
    assert cache.get_candles(SYMBOL, completed_only=True) == [bar(-1)]
    fetch.assert_called_once()


def test_phase_refresh_leaves_legacy_view_ttl_unchanged(minute_refresh):
    cache, clock, fetch = make_cache([bar(-1), bar(0)], now=BASE_S + 47.4, refresh=60)
    cache.get_candles(SYMBOL)
    clock[0] = BASE_S + 107.1
    cache.get_candles(SYMBOL)
    fetch.assert_called_once()
    clock[0] = BASE_S + 107.4
    cache.get_candles(SYMBOL)
    assert fetch.call_count == 2


def test_phase_refresh_btc_wake_before_regular_tick_shares_latest_closed_bar(minute_refresh):
    clock = [BASE_S + 47.4]
    calls = []

    def fetch(*_):
        minute = int((clock[0] - BASE_S) // 60)
        calls.append(minute)
        return [bar(minute - 1), bar(minute, volume=2)]

    cache = CandleCache(fetch_fn=fetch, now_fn=lambda: clock[0])
    assert cache.get_candles("BTCUSDT", completed_only=True) == [bar(-1)]
    for minute in (1, 2, 3):
        clock[0] = BASE_S + minute * 60 + 1  # Neural wake before regular :47 tick.
        neural = cache.get_candles("BTCUSDT", completed_only=True)
        assert neural == [bar(minute - 1)]
        clock[0] = BASE_S + minute * 60 + 47.1
        assert cache.get_candles("BTCUSDT", completed_only=True) == neural
        assert len(calls) == minute + 1
    assert calls == [0, 1, 2, 3]


@pytest.mark.parametrize("refresh", [1, 60, 600])
@pytest.mark.parametrize("failure", ["exception", "empty", "none"])
def test_phase_refresh_failure_keeps_snapshot_and_backoff(minute_refresh, refresh, failure):
    rows = [bar(-1), bar(0, volume=2)]
    cache, clock, fetch = make_cache(rows, now=BASE_S + 59, refresh=refresh)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    if failure == "exception":
        fetch.side_effect = OSError("fixture unavailable")
    else:
        fetch.return_value = [] if failure == "empty" else None
    clock[0] = BASE_S + 60.25
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert fetch.call_count == 2  # New minute, regardless of the successful-fetch TTL.
    assert cache.get_candles(SYMBOL)[-1] == rows[-1]
    for offset in (60.3, 61, 119.9, 120):
        clock[0] = BASE_S + offset
        assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert fetch.call_count == 2
    assert cache.last_success_age_s(SYMBOL) == 61
    clock[0] = BASE_S + 60.25 + max(60, refresh)
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert fetch.call_count == 3
    # Recovery must use the newly fetched final bar, never the cached partial.
    fetch.side_effect = None
    finalized = bar(0, volume=180, close=100.8)
    fetch.return_value = [rows[0], finalized]
    clock[0] += max(60, refresh)
    assert cache.get_candles(SYMBOL, completed_only=True) == [rows[0], finalized]


@pytest.mark.parametrize("response", [[], None, OSError("fixture unavailable")])
def test_phase_refresh_cold_failure_across_boundary_is_throttled(minute_refresh, response):
    cache, clock, fetch = make_cache([], now=BASE_S + 59.5, refresh=60)
    if isinstance(response, Exception):
        fetch.side_effect = response
    else:
        fetch.return_value = response
    assert cache.get_candles(SYMBOL, completed_only=True) == []
    for offset in (59.9, 60, 61, 119.4):
        clock[0] = BASE_S + offset
        assert cache.get_candles(SYMBOL, completed_only=True) == []
    fetch.assert_called_once()
    clock[0] = BASE_S + 119.5
    assert cache.get_candles(SYMBOL, completed_only=True) == []
    assert fetch.call_count == 2


def test_phase_refresh_per_symbol_cutoffs_legacy_snapshot_and_clock_rollback(minute_refresh):
    rows = [bar(-1), bar(0, volume=2)]
    cache, clock, fetch = make_cache(rows, refresh=600)
    assert cache.get_candles(SYMBOL) == rows  # First fetch through the legacy view.
    clock[0] = BASE_S + 61
    finalized = bar(0, volume=180)
    fetch.side_effect = [OSError("ETH unavailable"), [rows[0], finalized]]
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert cache.get_candles("ADAUSDT", completed_only=True) == [rows[0], finalized]
    clock[0] = BASE_S + 121
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert fetch.call_count == 3
    clock[0] = BASE_S + 30
    assert cache.get_candles("ADAUSDT", completed_only=True) == rows[:1]
    assert fetch.call_count == 3


def test_phase_refresh_straddling_fetch_still_uses_request_start_cutoff(minute_refresh):
    clock = [BASE_S + 59]
    rows = [bar(-1), bar(0, volume=2)]

    def fetch(symbol, interval):
        clock[0] = BASE_S + 65
        return rows

    fetch_mock = Mock(side_effect=fetch)
    cache = CandleCache(fetch_fn=fetch_mock, now_fn=lambda: clock[0])
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    fetch_mock.side_effect = OSError("fixture unavailable")
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert cache.last_success_age_s(SYMBOL) == 6
    assert fetch_mock.call_count == 2  # One attempt in each minute, no partial promotion.
    assert cache.get_candles(SYMBOL, completed_only=True) == rows[:1]
    assert fetch_mock.call_count == 2
