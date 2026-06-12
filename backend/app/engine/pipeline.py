"""Pipeline orchestration: ingest a batch of raw events, then run one
analysis pass over the time windows ending at the batch's latest timestamp.

All decisions use event time, never wall-clock time, so replays and
simulations behave identically to live traffic.
"""
from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    AppSetting,
    BehavioralSession,
    Event,
    Intervention,
    Lapse,
    PlaybookRule,
    Reflection,
    Snapshot,
)
from ..schemas import EventIn
from . import classifier, interventions, signals, trajectory, triggers
from .sessions import attach_session


def process_batch(db: Session, batch: list[EventIn]) -> dict:
    accepted = 0
    duplicate = 0
    latest_ts = 0
    session = None

    for item in sorted(batch, key=lambda e: e.ts):
        exists = db.execute(
            select(Event.id).where(Event.event_id == item.event_id)
        ).scalar_one_or_none()
        if exists is not None:
            duplicate += 1
            continue
        session = attach_session(db, item.device_id, item.ts)
        db.add(
            Event(
                event_id=item.event_id,
                schema_version=item.schema_version,
                ts=item.ts,
                device_id=item.device_id,
                session_id=session.id,
                event_type=item.event_type,
                url=item.url,
                title=item.title,
                duration_ms=item.duration_ms,
                payload=item.payload,
            )
        )
        accepted += 1
        latest_ts = max(latest_ts, item.ts)

    result: dict = {"accepted": accepted, "duplicate": duplicate}
    if accepted:
        # Session runs with autoflush=False: flush so the analysis SELECTs
        # can see the events we just added (otherwise every analysis pass
        # lags one batch behind reality).
        db.flush()
        snapshot, plan = run_analysis(db, now=latest_ts, session=session)
        result["snapshot"] = _snapshot_dict(snapshot)
        result["intervention_created"] = plan is not None
    db.commit()
    return result


def run_analysis(
    db: Session, now: int, session: BehavioralSession | None = None
) -> tuple[Snapshot, interventions.Plan | None]:
    if session is None:
        session = db.execute(
            select(BehavioralSession).order_by(desc(BehavioralSession.started_at)).limit(1)
        ).scalar_one_or_none()

    window_s = settings.analysis_window_hours * 3600
    window_events = (
        db.execute(
            select(Event).where(Event.ts > now - window_s, Event.ts <= now).order_by(Event.ts)
        )
        .scalars()
        .all()
    )
    session_events = (
        [e for e in window_events if session and e.session_id == session.id]
        if session
        else window_events
    )

    known_hosts = _known_hosts(db, now)
    trigger_scores = triggers.get_scores(db)
    latest_checkin = _latest_checkin(db)
    minutes_since_lapse = _minutes_since_lapse(db, now)
    minutes_since_break = _minutes_since_break(session, session_events, now)

    prev = db.execute(
        select(Snapshot).order_by(desc(Snapshot.ts)).limit(1)
    ).scalar_one_or_none()
    prev_risk = prev.risk if prev else 0.0
    prev_state = prev.state if prev else "focused"

    sig = signals.compute_signals(
        window_events=window_events,
        session_events=session_events,
        known_hosts=known_hosts,
        trigger_scores=trigger_scores,
        latest_checkin=latest_checkin,
        session_started_at=session.started_at if session else now,
        minutes_since_break=minutes_since_break,
        now=now,
    )
    assessment = classifier.classify(
        sig,
        minutes_since_lapse=minutes_since_lapse,
        prev_state=prev_state,
        prev_risk=prev_risk,
    )

    history = [
        (s.ts, s.risk)
        for s in db.execute(
            select(Snapshot).where(Snapshot.ts > now - window_s, Snapshot.ts <= now)
        )
        .scalars()
        .all()
    ]
    traj = trajectory.assess(
        history, assessment.risk, now, minutes_since_lapse=minutes_since_lapse
    )

    snapshot = Snapshot(
        ts=now,
        session_id=session.id if session else None,
        state=assessment.state,
        confidence=assessment.confidence,
        risk=assessment.risk,
        momentum=traj.momentum,
        acceleration=traj.acceleration,
        trajectory=traj.label,
        evidence=assessment.evidence(sig),
    )
    db.add(snapshot)

    plan = _maybe_intervene(db, assessment, traj, sig, session, now, prev_risk)
    return snapshot, plan


# ---------------------------------------------------------------------------
# Context loaders
# ---------------------------------------------------------------------------

def _known_hosts(db: Session, now: int) -> set[str]:
    horizon = now - settings.known_host_days * 86400
    rows = (
        db.execute(
            select(Event.url)
            .where(Event.ts > horizon, Event.ts <= now - 1800, Event.url != "")
            .order_by(desc(Event.ts))
            .limit(5000)
        )
        .scalars()
        .all()
    )
    return {signals.host_of(u) for u in rows} - {""}


def _latest_checkin(db: Session) -> dict | None:
    row = db.execute(
        select(Reflection)
        .where(Reflection.kind == "checkin")
        .order_by(desc(Reflection.ts))
        .limit(1)
    ).scalar_one_or_none()
    if row is None:
        return None
    return {"ts": row.ts, "mood": row.mood, "tags": row.tags or []}


def _minutes_since_lapse(db: Session, now: int) -> float | None:
    row = db.execute(select(Lapse).order_by(desc(Lapse.ts)).limit(1)).scalar_one_or_none()
    if row is None or row.ts > now:
        return None
    return (now - row.ts) / 60.0


def _minutes_since_break(
    session: BehavioralSession | None, session_events: list[Event], now: int
) -> float:
    anchor = session.started_at if session else now
    for e in session_events:
        if e.event_type in ("idle_break", "focus_recovery"):
            anchor = max(anchor, e.ts)
    return (now - anchor) / 60.0


def get_snooze_until(db: Session) -> int:
    row = db.get(AppSetting, "snooze")
    return int((row.value or {}).get("until", 0)) if row else 0


def set_snooze(db: Session, until: int) -> None:
    row = db.get(AppSetting, "snooze")
    if row is None:
        db.add(AppSetting(key="snooze", value={"until": until}))
    else:
        row.value = {"until": until}


# ---------------------------------------------------------------------------
# Intervention plumbing
# ---------------------------------------------------------------------------

def _intervention_context(db: Session, now: int) -> interventions.RecentInterventionContext:
    day_start = now - (now % 86400)
    recent = (
        db.execute(
            select(Intervention)
            .where(Intervention.created_at > now - 86400)
            .order_by(desc(Intervention.created_at))
            .limit(50)
        )
        .scalars()
        .all()
    )
    delivered_today = sum(1 for r in recent if r.created_at >= day_start)
    consecutive_dismissals = 0
    for r in recent:
        if r.status == "dismissed":
            consecutive_dismissals += 1
        elif r.status in ("accepted",):
            break
        elif r.status in ("pending", "delivered"):
            continue
    return interventions.RecentInterventionContext(
        delivered_today=delivered_today,
        last_created_at=recent[0].created_at if recent else 0,
        consecutive_dismissals=consecutive_dismissals,
        last_message=recent[0].message if recent else "",
        has_pending=any(r.status == "pending" for r in recent),
    )


def _maybe_intervene(
    db: Session,
    assessment: classifier.Assessment,
    traj: trajectory.Trajectory,
    sig: signals.Signals,
    session: BehavioralSession | None,
    now: int,
    prev_risk: float,
) -> interventions.Plan | None:
    ctx = _intervention_context(db, now)

    # Gentle, budget-counted support shortly after a lapse (max one per 4h).
    if assessment.state == "recovering":
        recent_support = db.execute(
            select(Intervention.id)
            .where(
                Intervention.kind == "recovery_support",
                Intervention.created_at > now - 4 * 3600,
            )
            .limit(1)
        ).scalar_one_or_none()
        if recent_support is None and not ctx.has_pending:
            plan = interventions.Plan(
                kind="recovery_support",
                tier=1,
                message=interventions.recovery_support_message(),
                evidence={"state": "recovering", "trajectory": traj.label},
            )
            _store_plan(db, plan, session, now)
            return plan
        return None

    rules = db.execute(select(PlaybookRule)).scalars().all()
    plan = interventions.decide(
        assessment,
        traj,
        sig,
        ctx,
        rules,
        now,
        snooze_until=get_snooze_until(db),
        prev_risk=prev_risk,
        max_per_day=settings.max_interventions_per_day,
        base_gap_s=settings.intervention_base_gap_minutes * 60,
        max_gap_s=settings.intervention_max_gap_minutes * 60,
    )
    if plan is None:
        return None
    _store_plan(db, plan, session, now)
    if plan.playbook_rule_id is not None:
        rule = db.get(PlaybookRule, plan.playbook_rule_id)
        if rule:
            rule.times_used += 1
    return plan


def _store_plan(
    db: Session, plan: interventions.Plan, session: BehavioralSession | None, now: int
) -> None:
    db.add(
        Intervention(
            created_at=now,
            session_id=session.id if session else None,
            kind=plan.kind,
            tier=plan.tier,
            message=plan.message,
            evidence=plan.evidence,
            status="pending",
            playbook_rule_id=plan.playbook_rule_id,
        )
    )


def _snapshot_dict(s: Snapshot) -> dict:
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
