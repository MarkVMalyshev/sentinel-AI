from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .config import settings
from .migrations import run_migrations
from .models import (
    BehavioralState,
    Confession,
    DerivedFeature,
    Intervention,
    RawEvent,
    TrajectoryUpdate,
    TriggerProfile,
    UserAnnotation,
)
from .schemas import ConfessionIn, RawEventIn, ReflectionPromptIn, UserAnnotationIn
from .services.classifier import classify_state
from .services.features import featureize
from .services.interventions import maybe_create_intervention
from .services.openrouter import reflective_chat
from .services.sessionization import attach_session
from .services.trajectory import compute_trajectory
from .services.trigger_learning import learn_from_annotation, learn_from_confession_text
from .schemas import ReplayAnnotationIn

app = FastAPI(title="Sentinel MVP", version="0.1.0")
templates = Jinja2Templates(directory="app/templates")
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    run_migrations(engine)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/events/ingest")
def ingest_event(event: RawEventIn, db: Session = Depends(get_db)):
    exists = db.execute(select(RawEvent).where(RawEvent.event_id == event.event_id)).scalar_one_or_none()
    if exists:
        return {"status": "duplicate", "event_id": event.event_id}

    event_payload = dict(event.payload or {})
    session_id, started_new_session = attach_session(db, event.timestamp)
    event_payload["session_id"] = session_id
    raw = RawEvent(**{**event.model_dump(), "payload": event_payload})
    db.add(raw)

    recent_events = db.execute(
        select(RawEvent).where(RawEvent.timestamp >= event.timestamp - 900).order_by(desc(RawEvent.timestamp))
    ).scalars().all()
    recent_hosts = {e.url.split("/")[2] for e in recent_events if e.url.startswith("http")}
    recent_host_switches = max(0, len(recent_hosts) - 1)

    feature_payload = featureize(event.model_dump(), recent_host_switches=recent_host_switches)
    feature = DerivedFeature(
        event_id=event.event_id,
        timestamp=event.timestamp,
        **feature_payload,
    )
    db.add(feature)

    session_minutes = int(sum(max(0, e.duration_ms) for e in recent_events) / 60000)
    hour = datetime.fromtimestamp(event.timestamp, tz=timezone.utc).hour
    state = classify_state({**feature_payload, "session_minutes": session_minutes, "hour": hour})
    state_row = BehavioralState(timestamp=event.timestamp, **state)
    db.add(state_row)

    prev_state = db.execute(
        select(BehavioralState).order_by(desc(BehavioralState.timestamp)).offset(1).limit(1)
    ).scalar_one_or_none()
    prev_risk = prev_state.trajectory_risk if prev_state else 0.0
    trajectory = compute_trajectory(state, prev_risk)
    trajectory_row = TrajectoryUpdate(timestamp=event.timestamp, **trajectory)
    db.add(trajectory_row)

    last_intervention = db.execute(
        select(Intervention).order_by(desc(Intervention.timestamp)).limit(1)
    ).scalar_one_or_none()
    intervention = maybe_create_intervention(state, last_intervention.timestamp if last_intervention else 0)
    if intervention:
        db.add(Intervention(**intervention))

    # Canonical derived events for replay/debug inspectability.
    db.add(
        RawEvent(
            event_id=f"evt_state_{event.event_id}",
            schema_version=event.schema_version,
            timestamp=event.timestamp,
            device_id=event.device_id,
            event_type="behavioral_state_change",
            app=event.app,
            url=event.url,
            tab_title=event.tab_title,
            duration_ms=0,
            payload={**state, "source_event_id": event.event_id, "session_id": session_id},
        )
    )
    db.add(
        RawEvent(
            event_id=f"evt_traj_{event.event_id}",
            schema_version=event.schema_version,
            timestamp=event.timestamp,
            device_id=event.device_id,
            event_type="trajectory_update",
            app=event.app,
            url=event.url,
            tab_title=event.tab_title,
            duration_ms=0,
            payload={**trajectory, "source_event_id": event.event_id, "session_id": session_id},
        )
    )
    if started_new_session:
        db.add(
            RawEvent(
                event_id=f"evt_idle_{event.event_id}",
                schema_version=event.schema_version,
                timestamp=event.timestamp,
                device_id=event.device_id,
                event_type="idle_break",
                app=event.app,
                url=event.url,
                tab_title=event.tab_title,
                duration_ms=0,
                payload={"session_id": session_id},
            )
        )
    if intervention:
        db.add(
            RawEvent(
                event_id=f"evt_iv_{event.event_id}",
                schema_version=event.schema_version,
                timestamp=intervention["timestamp"],
                device_id=event.device_id,
                event_type="intervention_triggered",
                app=event.app,
                url=event.url,
                tab_title=event.tab_title,
                duration_ms=0,
                payload={
                    "session_id": session_id,
                    "intervention_type": intervention["intervention_type"],
                    "message": intervention["message"],
                },
            )
        )

    db.commit()
    return {
        "status": "ok",
        "event_id": event.event_id,
        "state": state,
        "trajectory": trajectory,
        "intervention_created": bool(intervention),
        "session_id": session_id,
    }


@app.get("/timeline")
def timeline(limit: int = 200, db: Session = Depends(get_db)):
    rows = db.execute(select(RawEvent).order_by(desc(RawEvent.timestamp)).limit(limit)).scalars().all()
    items = []
    for r in rows:
        items.append(
            {
                "event_id": r.event_id,
                "timestamp": r.timestamp,
                "event_type": r.event_type,
                "url": r.url,
                "tab_title": r.tab_title,
                "duration_ms": r.duration_ms,
                "payload": r.payload,
            }
        )
    return items


@app.get("/states/latest")
def latest_state(db: Session = Depends(get_db)):
    state = db.execute(select(BehavioralState).order_by(desc(BehavioralState.timestamp)).limit(1)).scalar_one_or_none()
    if not state:
        return {"state": "focused", "confidence": 0.0, "trajectory_risk": 0.0, "momentum_score": 0.0}
    return {
        "id": state.id,
        "timestamp": state.timestamp,
        "state": state.state,
        "confidence": state.confidence,
        "trajectory_risk": state.trajectory_risk,
        "momentum_score": state.momentum_score,
        "recommended_action": state.recommended_action,
        "evidence": state.evidence,
    }


@app.get("/interventions/latest")
def latest_intervention(db: Session = Depends(get_db)):
    row = db.execute(select(Intervention).order_by(desc(Intervention.timestamp)).limit(1)).scalar_one_or_none()
    if not row:
        return {"available": False}
    return {
        "available": True,
        "id": row.id,
        "timestamp": row.timestamp,
        "intervention_type": row.intervention_type,
        "message": row.message,
        "state_context": row.state_context,
        "accepted": row.accepted,
    }


@app.get("/interventions/pending")
def pending_interventions(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Intervention).where(Intervention.accepted.is_(False)).order_by(desc(Intervention.timestamp)).limit(10)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "timestamp": r.timestamp,
            "intervention_type": r.intervention_type,
            "message": r.message,
            "accepted": r.accepted,
        }
        for r in rows
    ]


@app.post("/interventions/{intervention_id}/accept")
def accept_intervention(intervention_id: int, db: Session = Depends(get_db)):
    row = db.get(Intervention, intervention_id)
    if not row:
        raise HTTPException(status_code=404, detail="Intervention not found")
    row.accepted = True
    db.add(
        RawEvent(
            event_id=f"evt_accept_{intervention_id}_{int(datetime.now(tz=timezone.utc).timestamp())}",
            schema_version="0.1.0",
            timestamp=int(datetime.now(tz=timezone.utc).timestamp()),
            device_id=settings.device_id,
            event_type="intervention_accepted",
            app="chrome",
            url="",
            tab_title="",
            duration_ms=0,
            payload={"intervention_id": intervention_id},
        )
    )
    db.commit()
    return {"status": "accepted", "id": intervention_id}


@app.post("/annotations")
def create_annotation(body: UserAnnotationIn, db: Session = Depends(get_db)):
    ts = int(datetime.now(tz=timezone.utc).timestamp())
    row = UserAnnotation(timestamp=ts, **body.model_dump())
    db.add(row)
    learn_from_annotation(db, body.related_events, body.category)
    db.commit()
    return {"status": "ok", "id": row.id}


@app.post("/confessions")
def create_confession(body: ConfessionIn, db: Session = Depends(get_db)):
    ts = int(datetime.now(tz=timezone.utc).timestamp())
    row = Confession(timestamp=ts, body=body.body, tags=body.tags)
    db.add(row)
    learn_from_confession_text(db, body.body, body.tags)
    db.commit()
    return {"status": "ok", "id": row.id}


@app.post("/replay/annotate")
def replay_annotate(body: ReplayAnnotationIn, db: Session = Depends(get_db)):
    ts = int(datetime.now(tz=timezone.utc).timestamp())
    row = UserAnnotation(
        timestamp=ts,
        event_type="user_annotation",
        related_events=[body.event_id],
        annotation=body.annotation,
        category=body.category,
    )
    db.add(row)
    learn_from_annotation(db, [body.event_id], body.category)
    db.commit()
    return {"status": "ok", "id": row.id}


@app.get("/trigger-profiles")
def list_trigger_profiles(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.execute(select(TriggerProfile).order_by(desc(TriggerProfile.score)).limit(limit)).scalars().all()
    return [
        {
            "key": r.key,
            "score": r.score,
            "sample_size": r.sample_size,
            "metadata": r.profile_metadata,
        }
        for r in rows
    ]


@app.post("/reflect")
async def reflect(body: ReflectionPromptIn):
    text = await reflective_chat(body.prompt, body.context)
    return {"response": text}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})
