"""Sessionization: group events into contiguous behavioral sessions.

A session ends after `session_gap_minutes` of silence. Sessions are scoped
per device so two machines can't corrupt each other's boundaries.
"""
from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import BehavioralSession


def attach_session(db: Session, device_id: str, ts: int) -> BehavioralSession:
    gap_s = settings.session_gap_minutes * 60
    current = db.execute(
        select(BehavioralSession)
        .where(BehavioralSession.device_id == device_id)
        .order_by(desc(BehavioralSession.started_at))
        .limit(1)
    ).scalar_one_or_none()

    if current is not None and current.ended_at is None and ts - current.last_event_at <= gap_s:
        current.last_event_at = max(current.last_event_at, ts)
        current.event_count += 1
        return current

    if current is not None and current.ended_at is None:
        current.ended_at = current.last_event_at

    fresh = BehavioralSession(
        device_id=device_id, started_at=ts, last_event_at=ts, event_count=1
    )
    db.add(fresh)
    db.flush()  # need fresh.id for the event row
    return fresh
