from app.engine import signals
from .helpers import ev

NOW = 1_750_000_000


def test_switch_rate_counts_only_recent_tab_focus():
    events = [
        ev(NOW - 60, "tab_focus"),
        ev(NOW - 120, "tab_focus"),
        ev(NOW - 130, "tab_blur"),
        ev(NOW - 400, "tab_focus"),  # outside 5m window
    ]
    assert signals.switch_rate(events, NOW) == 2 / 5


def test_short_dwell_ratio_needs_enough_data():
    events = [ev(NOW - 10, "tab_blur", duration_ms=3000)] * 2
    assert signals.short_dwell_ratio(events, NOW) == 0.0


def test_short_dwell_ratio():
    events = [
        ev(NOW - 10, "tab_blur", duration_ms=3_000),
        ev(NOW - 20, "tab_blur", duration_ms=5_000),
        ev(NOW - 30, "tab_blur", duration_ms=120_000),
        ev(NOW - 40, "tab_blur", duration_ms=8_000),
    ]
    assert signals.short_dwell_ratio(events, NOW) == 0.75


def test_novelty_ratio():
    events = [
        ev(NOW, url="https://known.com/a"),
        ev(NOW, url="https://fresh.io/b"),
    ]
    assert signals.novelty_ratio(events, {"known.com"}) == 0.5
    assert signals.novelty_ratio([], {"known.com"}) == 0.0


def test_trigger_pressure_decays_with_time():
    scores = {"host::reddit.com": 0.9}
    fresh = [ev(NOW - 60, url="https://reddit.com/r/all")]
    stale = [ev(NOW - 1700, url="https://reddit.com/r/all")]
    p_fresh = signals.trigger_pressure(fresh, scores, NOW, hour=12)
    p_stale = signals.trigger_pressure(stale, scores, NOW, hour=12)
    assert p_fresh > p_stale > 0


def test_trigger_pressure_includes_risky_hour():
    scores = {"hour::23": 0.8}
    assert signals.trigger_pressure([], scores, NOW, hour=23) > 0
    assert signals.trigger_pressure([], scores, NOW, hour=10) == 0


def test_watch_chain_depth_resets_on_detour():
    events = [
        ev(NOW - 500, "navigation", url="https://www.youtube.com/watch?v=a"),
        ev(NOW - 400, "navigation", url="https://www.youtube.com/watch?v=b"),
        ev(NOW - 300, "navigation", url="https://www.youtube.com/results?search_query=x"),
        ev(NOW - 200, "navigation", url="https://www.youtube.com/watch?v=c"),
    ]
    assert signals.watch_chain_depth(events) == 1


def test_watch_chain_depth_dedupes_same_video():
    events = [
        ev(NOW - 300, "navigation", url="https://www.youtube.com/watch?v=a"),
        ev(NOW - 250, "youtube_watch", url="https://www.youtube.com/watch?v=a", payload={"video_id": "a"}),
        ev(NOW - 200, "navigation", url="https://www.youtube.com/watch?v=b"),
    ]
    # navigation to a, content-script confirm of a (same URL→same id), then b
    assert signals.watch_chain_depth(events) == 2


def test_negative_affect_recent_and_stale():
    bad = {"ts": NOW - 600, "mood": -2, "tags": ["lonely", "tired"]}
    stale = {"ts": NOW - 4 * 3600, "mood": -2, "tags": []}
    assert signals.negative_affect(bad, NOW) == 1.0  # 1.0 base + 0.3 tags, clamped
    assert signals.negative_affect(stale, NOW) == 0.0
    assert signals.negative_affect(None, NOW) == 0.0


def test_late_night_factor_peaks_after_midnight():
    assert signals.late_night_factor(2) > signals.late_night_factor(23) > signals.late_night_factor(15)
