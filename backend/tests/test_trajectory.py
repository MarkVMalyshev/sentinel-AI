from app.engine.trajectory import assess

NOW = 1_750_000_000


def series(values_with_offsets):
    return [(NOW - off, risk) for off, risk in values_with_offsets]


def test_rising_risk_escalates():
    hist = series([(5000, 0.15), (4000, 0.2), (1500, 0.45), (800, 0.55)])
    t = assess(hist, current_risk=0.7, now=NOW)
    assert t.label in ("escalating", "rising")
    assert t.acceleration > 0


def test_flat_high_risk_is_ritualized():
    hist = series([(1700, 0.58), (1200, 0.6), (700, 0.59), (300, 0.6)])
    # earlier baseline at similar level → no acceleration
    hist += series([(5000, 0.58), (4000, 0.6)])
    t = assess(hist, current_risk=0.6, now=NOW)
    assert t.label == "ritualized"


def test_declining_risk_cools():
    hist = series([(5000, 0.7), (4000, 0.65), (1500, 0.35), (700, 0.3)])
    t = assess(hist, current_risk=0.2, now=NOW)
    assert t.label == "cooling"
    assert t.acceleration < 0


def test_post_lapse_quiet_is_recovering():
    hist = series([(4000, 0.3), (1500, 0.25)])
    t = assess(hist, current_risk=0.2, now=NOW, minutes_since_lapse=90)
    assert t.label == "recovering"


def test_no_history_is_safe():
    t = assess([], current_risk=0.4, now=NOW)
    assert t.label in ("steady", "recovering")
    assert t.momentum == 0.4
