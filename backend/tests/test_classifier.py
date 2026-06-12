from app.engine.classifier import classify
from app.engine.signals import Signals


def calm() -> Signals:
    return Signals(
        session_minutes=25, switch_rate_5m=0.4, scroll_bursts_15m=0,
        short_dwell_ratio_15m=0.1, novelty_ratio_30m=0.1, trigger_pressure_30m=0.0,
        watch_chain_depth=0, late_night_factor=0.0, minutes_since_break=25,
        negative_affect=0.0, hour=14, event_count_2h=40,
    )


def test_calm_session_is_focused():
    a = classify(calm())
    assert a.state == "focused"
    assert a.risk < 0.2
    assert a.rule == "low_composite_risk"


def test_heavy_signals_are_compulsive():
    s = calm()
    s.trigger_pressure_30m = 0.9
    s.switch_rate_5m = 5.0
    s.short_dwell_ratio_15m = 0.8
    s.scroll_bursts_15m = 4
    s.late_night_factor = 0.9
    s.hour = 1
    s.negative_affect = 0.8
    a = classify(s, prev_risk=0.7)
    assert a.state == "compulsive"
    assert a.risk >= 0.65


def test_deep_watch_chain_is_dopamine_seeking():
    s = calm()
    s.watch_chain_depth = 9
    a = classify(s)
    assert a.state == "dopamine_seeking"
    assert a.rule == "deep_recommendation_chain"


def test_novelty_scanning():
    s = calm()
    s.novelty_ratio_30m = 0.8
    s.switch_rate_5m = 2.5
    s.short_dwell_ratio_15m = 0.5
    s.trigger_pressure_30m = 0.4
    a = classify(s)
    assert a.state in ("novelty_seeking", "dopamine_seeking")


def test_late_long_session_is_tired():
    s = calm()
    s.late_night_factor = 0.9
    s.hour = 1
    s.session_minutes = 130
    a = classify(s)
    assert a.state == "tired"


def test_post_lapse_low_risk_is_recovering():
    a = classify(calm(), minutes_since_lapse=60)
    assert a.state == "recovering"


def test_post_lapse_active_spiral_is_named_not_hidden():
    s = calm()
    s.trigger_pressure_30m = 0.9
    s.switch_rate_5m = 5.0
    s.short_dwell_ratio_15m = 0.8
    s.scroll_bursts_15m = 5
    s.negative_affect = 1.0
    a = classify(s, minutes_since_lapse=60, prev_risk=0.7)
    assert a.state != "recovering"


def test_evidence_is_explainable():
    a = classify(calm())
    s = calm()
    evidence = a.evidence(s)
    assert "rule" in evidence
    assert "risk_contributions" in evidence
    assert set(evidence["signals"].keys()) >= {"switch_rate_5m", "trigger_pressure_30m"}
    assert abs(sum(a.contributions.values()) - a.risk) < 0.01 or a.risk == 1.0


def test_risk_bounded():
    s = Signals(
        session_minutes=500, switch_rate_5m=50, scroll_bursts_15m=50,
        short_dwell_ratio_15m=1.0, novelty_ratio_30m=1.0, trigger_pressure_30m=1.0,
        watch_chain_depth=50, late_night_factor=0.9, minutes_since_break=900,
        negative_affect=1.0, hour=2, event_count_2h=500,
    )
    a = classify(s)
    assert 0.0 <= a.risk <= 1.0
    assert 0.0 <= a.confidence <= 1.0
