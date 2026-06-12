"""Read-side endpoints: timeline replay, state, triggers, daily stats.

The timeline merges every stream (raw events, state changes, interventions,
lapses, reflections) into one chronological view — transparency means the
user can always see exactly what Sentinel saw and what it concluded.
"""
import time

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..engine.signals import host_of
from ..models import Event, Intervention, Lapse, Reflection, Snapshot, TriggerProfile

router = APIRouter(prefix="/api", tags=["insight"])


@router.get("/timeline")
def timeline(hours: int = 24, limit: int = 300, db: Session = Depends(get_db)):
    now = int(time.time())
    since = now - hours * 3600
    items: list[dict] = []

    events = (
        db.execute(select(Event).where(Event.ts > since).order_by(desc(Event.ts)).limit(limit))
        .scalars()
        .all()
    )
    for e in events:
        items.append(
            {
                "kind": "event",
                "ts": e.ts,
                "event_id": e.event_id,
                "event_type": e.event_type,
                "url": e.url,
                "host": host_of(e.url),
                "title": e.title,
                "duration_ms": e.duration_ms,
                "session_id": e.session_id,
            }
        )

    snaps = (
        db.execute(select(Snapshot).where(Snapshot.ts > since).order_by(Snapshot.ts))
        .scalars()
        .all()
    )
    prev_state = None
    for s in snaps:
        if s.state != prev_state:
            items.append(
                {
                    "kind": "state_change",
                    "ts": s.ts,
                    "state": s.state,
                    "risk": s.risk,
                    "trajectory": s.trajectory,
                    "rule": (s.evidence or {}).get("rule", ""),
                }
            )
        prev_state = s.state

    for iv in (
        db.execute(select(Intervention).where(Intervention.created_at > since))
        .scalars()
        .all()
    ):
        items.append(
            {
                "kind": "intervention",
                "ts": iv.created_at,
                "id": iv.id,
                "intervention_kind": iv.kind,
                "tier": iv.tier,
                "message": iv.message,
                "status": iv.status,
            }
        )

    for lp in db.execute(select(Lapse).where(Lapse.ts > since)).scalars().all():
        items.append({"kind": "lapse", "ts": lp.ts, "id": lp.id, "note": lp.note})

    for r in (
        db.execute(select(Reflection).where(Reflection.ts > since)).scalars().all()
    ):
        items.append(
            {
                "kind": "reflection",
                "ts": r.ts,
                "id": r.id,
                "reflection_kind": r.kind,
                "mood": r.mood,
                "tags": r.tags,
                "body": r.body[:280],
            }
        )

    items.sort(key=lambda i: i["ts"], reverse=True)
    return items[:limit]


@router.get("/state/current")
def current_state(db: Session = Depends(get_db)):
    s = db.execute(select(Snapshot).order_by(desc(Snapshot.ts)).limit(1)).scalar_one_or_none()
    if s is None:
        return {
            "ts": None,
            "state": "no_data",
            "confidence": 0,
            "risk": 0,
            "momentum": 0,
            "trajectory": "steady",
            "evidence": {},
        }
    return {
        "ts": s.ts,
        "state": s.state,
        "confidence": s.confidence,
        "risk": s.risk,
        "momentum": s.momentum,
        "acceleration": s.acceleration,
        "trajectory": s.trajectory,
        "evidence": s.evidence,
    }


@router.get("/state/series")
def state_series(hours: int = 12, db: Session = Depends(get_db)):
    now = int(time.time())
    snaps = (
        db.execute(
            select(Snapshot).where(Snapshot.ts > now - hours * 3600).order_by(Snapshot.ts)
        )
        .scalars()
        .all()
    )
    return [
        {"ts": s.ts, "risk": s.risk, "momentum": s.momentum, "state": s.state}
        for s in snaps
    ]


@router.get("/triggers")
def trigger_profiles(db: Session = Depends(get_db)):
    rows = (
        db.execute(select(TriggerProfile).order_by(desc(TriggerProfile.score)).limit(60))
        .scalars()
        .all()
    )
    return [
        {
            "key": r.key,
            "score": r.score,
            "sample_size": r.sample_size,
            "updated_at": r.updated_at,
            "meta": r.meta,
        }
        for r in rows
    ]


@router.get("/stats/today")
def stats_today(db: Session = Depends(get_db)):
    now = int(time.time())
    day_start = now - (now % 86400)

    events_today = (
        db.execute(select(Event).where(Event.ts >= day_start)).scalars().all()
    )
    host_ms: dict[str, int] = {}
    active_ms = 0
    for e in events_today:
        # tab_blur carries the dwell it just closed; dwell_tick covers long
        # single-tab stays (videos) that emit no blur for a while.
        if e.event_type in ("tab_blur", "dwell_tick") and 0 < e.duration_ms < 3600_000:
            active_ms += e.duration_ms
            h = host_of(e.url)
            if h:
                host_ms[h] = host_ms.get(h, 0) + e.duration_ms

    ivs = (
        db.execute(select(Intervention).where(Intervention.created_at >= day_start))
        .scalars()
        .all()
    )
    checkins = db.execute(
        select(Reflection).where(Reflection.ts >= day_start, Reflection.kind == "checkin")
    ).scalars().all()

    last_lapse = db.execute(select(Lapse).order_by(desc(Lapse.ts)).limit(1)).scalar_one_or_none()
    days_steady = round((now - last_lapse.ts) / 86400, 1) if last_lapse else None

    top_hosts = sorted(host_ms.items(), key=lambda kv: kv[1], reverse=True)[:8]
    return {
        "active_minutes": round(active_ms / 60000),
        "top_hosts": [{"host": h, "minutes": round(ms / 60000)} for h, ms in top_hosts],
        "interventions": {
            "shown": len(ivs),
            "accepted": sum(1 for i in ivs if i.status == "accepted"),
            "dismissed": sum(1 for i in ivs if i.status == "dismissed"),
        },
        "checkins_today": len(checkins),
        "days_steady": days_steady,
    }
