from app.engine import triggers
from app.models import Event, TriggerProfile

NOW = 1_750_000_000


def make_event(db, url, ts=NOW, event_id="e1"):
    e = Event(event_id=event_id, ts=ts, device_id="d", event_type="tab_focus", url=url)
    db.add(e)
    db.flush()
    return e


def score(db, key):
    row = db.query(TriggerProfile).filter_by(key=key).one_or_none()
    return row.score if row else None


def test_annotation_creates_discounted_first_score(db):
    e = make_event(db, "https://www.reddit.com/r/all")
    triggers.learn_from_annotation(db, e, "trigger", NOW)
    db.flush()
    assert score(db, "host::reddit.com") == round(0.9 * 0.6, 3)


def test_repeated_annotations_converge_upward(db):
    e = make_event(db, "https://www.reddit.com/r/all")
    for _ in range(6):
        triggers.learn_from_annotation(db, e, "trigger", NOW)
    db.flush()
    assert score(db, "host::reddit.com") > 0.7


def test_safe_label_pulls_score_down(db):
    e = make_event(db, "https://news.ycombinator.com")
    triggers.learn_from_annotation(db, e, "trigger", NOW)
    for _ in range(4):
        triggers.learn_from_annotation(db, e, "safe", NOW)
    db.flush()
    assert score(db, "host::news.ycombinator.com") < 0.3


def test_lapse_chain_weights_proximity(db):
    early = make_event(db, "https://www.youtube.com/watch?v=x", ts=NOW - 5000, event_id="e_far")
    late = make_event(db, "https://imagegen.example.com/create", ts=NOW - 120, event_id="e_near")
    triggers.learn_from_lapse(db, [early, late], lapse_ts=NOW)
    db.flush()
    assert score(db, "host::imagegen.example.com") > score(db, "host::youtube.com")


def test_lapse_learns_risky_hour(db):
    triggers.learn_from_lapse(db, [], lapse_ts=NOW)
    db.flush()
    from app.engine.signals import local_hour

    assert score(db, f"hour::{local_hour(NOW)}") is not None


def test_intervention_outcome_low_tiers_ignored(db):
    triggers.learn_from_intervention_outcome(db, ["reddit.com"], accepted=True, tier=1, now=NOW)
    db.flush()
    assert score(db, "host::reddit.com") is None
