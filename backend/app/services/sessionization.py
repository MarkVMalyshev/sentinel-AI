from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..models import RawEvent, SessionRecord

SESSION_GAP_SECONDS = 20 * 60


def attach_session(db: Session, event_timestamp: int) -> tuple[int, bool]:
    """
    Returns (session_id, started_new_session).
    """
    session = db.execute(select(SessionRecord).order_by(desc(SessionRecord.started_at)).limit(1)).scalar_one_or_none()
    if not session:
        created = SessionRecord(started_at=event_timestamp, ended_at=0, current_state="focused")
        db.add(created)
        db.flush()
        return created.id, True

    latest_event = db.execute(select(RawEvent).order_by(desc(RawEvent.timestamp)).limit(1)).scalar_one_or_none()
    last_ts = latest_event.timestamp if latest_event else session.started_at
    gap = max(0, event_timestamp - last_ts)

    if gap > SESSION_GAP_SECONDS:
        session.ended_at = last_ts
        created = SessionRecord(started_at=event_timestamp, ended_at=0, current_state="focused")
        db.add(created)
        db.flush()
        return created.id, True

    return session.id, False
