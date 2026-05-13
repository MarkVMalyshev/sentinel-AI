from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import RawEvent, TriggerProfile
from app.services.trigger_learning import learn_from_annotation, learn_from_confession_text


def make_db():
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()


def test_learn_from_annotation_creates_host_profile():
    db = make_db()
    db.add(
        RawEvent(
            event_id="evt_1",
            schema_version="0.1.0",
            timestamp=100,
            device_id="desktop_01",
            event_type="tab_focus",
            app="chrome",
            url="https://www.reddit.com/r/test",
            tab_title="x",
            duration_ms=0,
            payload={},
        )
    )
    db.commit()

    learn_from_annotation(db, ["evt_1"], "self_identified_trigger")
    db.commit()

    row = db.query(TriggerProfile).filter(TriggerProfile.key == "host::www.reddit.com").one_or_none()
    assert row is not None
    assert row.score > 0


def test_learn_from_confession_heuristics():
    db = make_db()
    learn_from_confession_text(db, "YouTube and reddit loop tonight", ["relapse"])
    db.commit()
    keys = {x.key for x in db.query(TriggerProfile).all()}
    assert "host::www.youtube.com" in keys
    assert "host::www.reddit.com" in keys
