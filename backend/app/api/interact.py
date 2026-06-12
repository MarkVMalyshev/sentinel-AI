"""Write-side user interaction: intervention responses, annotations,
reflections/check-ins, lapse declaration + replay, playbook CRUD, snooze."""
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..engine import triggers
from ..engine.pipeline import run_analysis, set_snooze
from ..engine.signals import host_of
from ..models import Annotation, Event, Intervention, Lapse, PlaybookRule, Reflection
from ..schemas import (
    AnnotationIn,
    InterventionResponseIn,
    LapseIn,
    PlaybookRuleIn,
    PlaybookRulePatch,
    ReflectionIn,
    SnoozeIn,
)

router = APIRouter(prefix="/api", tags=["interact"])


# --- Interventions -----------------------------------------------------------

@router.get("/interventions/pending")
def pending_interventions(db: Session = Depends(get_db)):
    rows = (
        db.execute(
            select(Intervention)
            .where(Intervention.status == "pending")
            .order_by(desc(Intervention.created_at))
            .limit(5)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": r.id,
            "created_at": r.created_at,
            "kind": r.kind,
            "tier": r.tier,
            "message": r.message,
            "evidence": r.evidence,
        }
        for r in rows
    ]


@router.get("/interventions/recent")
def recent_interventions(hours: int = 48, db: Session = Depends(get_db)):
    now = int(time.time())
    rows = (
        db.execute(
            select(Intervention)
            .where(Intervention.created_at > now - hours * 3600)
            .order_by(desc(Intervention.created_at))
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": r.id,
            "created_at": r.created_at,
            "kind": r.kind,
            "tier": r.tier,
            "message": r.message,
            "status": r.status,
            "evidence": r.evidence,
        }
        for r in rows
    ]


@router.post("/interventions/{intervention_id}/respond")
def respond_intervention(
    intervention_id: int, body: InterventionResponseIn, db: Session = Depends(get_db)
):
    row = db.get(Intervention, intervention_id)
    if row is None:
        raise HTTPException(404, "Intervention not found")
    now = int(time.time())

    if body.action == "delivered":
        if row.status == "pending":
            row.status = "delivered"
    elif body.action in ("accepted", "dismissed"):
        row.status = body.action
        row.responded_at = now
        # Outcome feeds trigger learning: an accepted high-tier intervention
        # confirms the surrounding context was genuinely risky territory.
        window = (
            db.execute(
                select(Event).where(Event.ts > row.created_at - 1800, Event.ts <= row.created_at)
            )
            .scalars()
            .all()
        )
        hosts = [host_of(e.url) for e in window]
        triggers.learn_from_intervention_outcome(
            db, hosts, accepted=(body.action == "accepted"), tier=row.tier, now=now
        )
    else:
        raise HTTPException(422, "action must be delivered | accepted | dismissed")

    db.commit()
    return {"status": row.status, "id": row.id}


@router.post("/interventions/snooze")
def snooze(body: SnoozeIn, db: Session = Depends(get_db)):
    until = int(time.time()) + max(1, body.minutes) * 60
    set_snooze(db, until)
    db.commit()
    return {"snoozed_until": until}


# --- Annotations -------------------------------------------------------------

@router.post("/annotations")
def annotate(body: AnnotationIn, db: Session = Depends(get_db)):
    now = int(time.time())
    event = db.execute(
        select(Event).where(Event.event_id == body.event_id)
    ).scalar_one_or_none()
    if event is None:
        raise HTTPException(404, f"No event with event_id {body.event_id}")
    row = Annotation(ts=now, event_id=body.event_id, label=body.label, note=body.note)
    db.add(row)
    triggers.learn_from_annotation(db, event, body.label, now)
    db.commit()
    return {"id": row.id, "status": "ok"}


# --- Reflections / check-ins -------------------------------------------------

@router.post("/reflections")
def create_reflection(body: ReflectionIn, db: Session = Depends(get_db)):
    now = int(time.time())
    row = Reflection(ts=now, kind=body.kind, mood=body.mood, tags=body.tags, body=body.body)
    db.add(row)
    if body.kind == "checkin":
        # Mood is a first-class signal; re-read the situation immediately.
        run_analysis(db, now=now)
    db.commit()
    return {"id": row.id, "status": "ok"}


@router.get("/reflections")
def list_reflections(limit: int = 30, db: Session = Depends(get_db)):
    rows = (
        db.execute(select(Reflection).order_by(desc(Reflection.ts)).limit(limit))
        .scalars()
        .all()
    )
    return [
        {"id": r.id, "ts": r.ts, "kind": r.kind, "mood": r.mood, "tags": r.tags, "body": r.body}
        for r in rows
    ]


# --- Lapses ------------------------------------------------------------------

@router.post("/lapses")
def declare_lapse(body: LapseIn, db: Session = Depends(get_db)):
    ts = body.ts or int(time.time())
    chain_start = ts - settings.lapse_chain_minutes * 60
    row = Lapse(ts=ts, note=body.note, chain_start_ts=chain_start)
    db.add(row)
    db.flush()

    chain = (
        db.execute(
            select(Event).where(Event.ts > chain_start, Event.ts <= ts).order_by(Event.ts)
        )
        .scalars()
        .all()
    )
    triggers.learn_from_lapse(db, chain, ts)
    db.commit()
    return {"id": row.id, "chain_start_ts": chain_start, "chain_length": len(chain)}


@router.get("/lapses")
def list_lapses(limit: int = 20, db: Session = Depends(get_db)):
    rows = db.execute(select(Lapse).order_by(desc(Lapse.ts)).limit(limit)).scalars().all()
    return [
        {
            "id": r.id,
            "ts": r.ts,
            "note": r.note,
            "chain_start_ts": r.chain_start_ts,
            "has_debrief": bool(r.debrief),
        }
        for r in rows
    ]


@router.get("/lapses/{lapse_id}/chain")
def lapse_chain(lapse_id: int, db: Session = Depends(get_db)):
    lapse = db.get(Lapse, lapse_id)
    if lapse is None:
        raise HTTPException(404, "Lapse not found")
    chain = (
        db.execute(
            select(Event)
            .where(Event.ts > lapse.chain_start_ts, Event.ts <= lapse.ts)
            .order_by(Event.ts)
        )
        .scalars()
        .all()
    )
    annotations = {
        a.event_id: {"label": a.label, "note": a.note}
        for a in db.execute(
            select(Annotation).where(
                Annotation.event_id.in_([e.event_id for e in chain] or [""])
            )
        )
        .scalars()
        .all()
    }
    return {
        "lapse": {"id": lapse.id, "ts": lapse.ts, "note": lapse.note, "debrief": lapse.debrief},
        "chain": [
            {
                "ts": e.ts,
                "event_id": e.event_id,
                "event_type": e.event_type,
                "host": host_of(e.url),
                "title": e.title,
                "url": e.url,
                "annotation": annotations.get(e.event_id),
            }
            for e in chain
        ],
    }


# --- Playbook (implementation intentions) ------------------------------------

@router.get("/playbook")
def list_playbook(db: Session = Depends(get_db)):
    rows = db.execute(select(PlaybookRule).order_by(PlaybookRule.id)).scalars().all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "when_text": r.when_text,
            "then_text": r.then_text,
            "enabled": r.enabled,
            "times_used": r.times_used,
        }
        for r in rows
    ]


@router.post("/playbook")
def create_playbook_rule(body: PlaybookRuleIn, db: Session = Depends(get_db)):
    row = PlaybookRule(
        created_at=int(time.time()),
        name=body.name,
        when_text=body.when_text,
        then_text=body.then_text,
        enabled=body.enabled,
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "status": "ok"}


@router.patch("/playbook/{rule_id}")
def patch_playbook_rule(rule_id: int, body: PlaybookRulePatch, db: Session = Depends(get_db)):
    row = db.get(PlaybookRule, rule_id)
    if row is None:
        raise HTTPException(404, "Rule not found")
    for field in ("name", "when_text", "then_text", "enabled"):
        value = getattr(body, field)
        if value is not None:
            setattr(row, field, value)
    db.commit()
    return {"id": row.id, "status": "ok"}


@router.delete("/playbook/{rule_id}")
def delete_playbook_rule(rule_id: int, db: Session = Depends(get_db)):
    row = db.get(PlaybookRule, rule_id)
    if row is None:
        raise HTTPException(404, "Rule not found")
    db.delete(row)
    db.commit()
    return {"status": "deleted"}
