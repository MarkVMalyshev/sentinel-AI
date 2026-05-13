from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import RawEvent, TriggerProfile


def _host_from_url(url: str) -> str:
    if not url:
        return ""
    return urlparse(url).netloc.lower()


def _upsert_trigger(db: Session, key: str, delta: float, metadata: dict | None = None) -> None:
    row = db.execute(select(TriggerProfile).where(TriggerProfile.key == key)).scalar_one_or_none()
    if row is None:
        row = TriggerProfile(key=key, score=max(0.0, delta), sample_size=1, profile_metadata=metadata or {})
        db.add(row)
        return

    row.sample_size += 1
    row.score = max(0.0, min(1.0, row.score * 0.85 + delta * 0.15))
    if metadata:
        merged = dict(row.profile_metadata or {})
        merged.update(metadata)
        row.profile_metadata = merged


def learn_from_annotation(db: Session, related_event_ids: list[str], category: str) -> None:
    if not related_event_ids:
        return
    events = db.execute(select(RawEvent).where(RawEvent.event_id.in_(related_event_ids))).scalars().all()
    category_weight = {
        "self_identified_trigger": 0.9,
        "intentional_escalation": 0.85,
        "accidental": 0.2,
        "turning_point": 0.75,
        "general": 0.5,
    }.get(category, 0.5)

    for evt in events:
        host = _host_from_url(evt.url)
        if host:
            _upsert_trigger(
                db,
                key=f"host::{host}",
                delta=category_weight,
                metadata={"last_category": category, "last_event_type": evt.event_type},
            )


def learn_from_confession_text(db: Session, text: str, tags: list[str]) -> None:
    lowered = f"{text} {' '.join(tags)}".lower()
    heuristics = {
        "reddit": "host::www.reddit.com",
        "youtube": "host::www.youtube.com",
        "instagram": "host::www.instagram.com",
        "tiktok": "host::www.tiktok.com",
    }
    for token, key in heuristics.items():
        if token in lowered:
            _upsert_trigger(db, key=key, delta=0.8, metadata={"source": "confession"})
