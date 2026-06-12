from app.engine.sessions import attach_session

NOW = 1_750_000_000


def test_events_within_gap_share_a_session(db):
    s1 = attach_session(db, "dev1", NOW)
    s2 = attach_session(db, "dev1", NOW + 600)
    assert s1.id == s2.id
    assert s2.event_count == 2


def test_long_gap_starts_new_session(db):
    s1 = attach_session(db, "dev1", NOW)
    s2 = attach_session(db, "dev1", NOW + 31 * 60)
    assert s1.id != s2.id
    assert s1.ended_at == NOW


def test_devices_do_not_share_sessions(db):
    s1 = attach_session(db, "dev1", NOW)
    s2 = attach_session(db, "dev2", NOW + 10)
    assert s1.id != s2.id
