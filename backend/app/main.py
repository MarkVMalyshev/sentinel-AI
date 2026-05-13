from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import (
    BehavioralState,
    Confession,
    DerivedFeature,
    Intervention,
    RawEvent,
    TrajectoryUpdate,
    UserAnnotation,
)
from .schemas import ConfessionIn, RawEventIn, ReflectionPromptIn, UserAnnotationIn
from .services.classifier import classify_state
from .services.features import featureize
from .services.interventions import maybe_create_intervention
from .services.openrouter import reflective_chat
from .services.trajectory import compute_trajectory

app = FastAPI(title="Sentinel MVP", version="0.1.0")
templates = Jinja2Templates(directory="app/templates")
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/events/ingest")
def ingest_event(event: RawEventIn, db: Session = Depends(get_db)):
    exists = db.execute(select(RawEvent).where(RawEvent.event_id == event.event_id)).scalar_one_or_none()
    if exists:
        return {"status": "duplicate", "event_id": event.event_id}

    raw = RawEvent(**event.model_dump())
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

    db.commit()
    return {
        "status": "ok",
        "event_id": event.event_id,
        "state": state,
        "trajectory": trajectory,
        "intervention_created": bool(intervention),
    }


@app.get("/timeline")
def timeline(limit: int = 200, db: Session = Depends(get_db)):
    rows = db.execute(select(RawEvent).order_by(desc(RawEvent.timestamp)).limit(limit)).scalars().all()
    return [r.__dict__ for r in rows]


@app.get("/states/latest")
def latest_state(db: Session = Depends(get_db)):
    state = db.execute(select(BehavioralState).order_by(desc(BehavioralState.timestamp)).limit(1)).scalar_one_or_none()
    if not state:
        return {"state": "focused", "confidence": 0.0, "trajectory_risk": 0.0, "momentum_score": 0.0}
    return state.__dict__


@app.get("/interventions/latest")
def latest_intervention(db: Session = Depends(get_db)):
    row = db.execute(select(Intervention).order_by(desc(Intervention.timestamp)).limit(1)).scalar_one_or_none()
    if not row:
        return {"available": False}
    return {"available": True, **row.__dict__}


@app.post("/interventions/{intervention_id}/accept")
def accept_intervention(intervention_id: int, db: Session = Depends(get_db)):
    row = db.get(Intervention, intervention_id)
    if not row:
        raise HTTPException(status_code=404, detail="Intervention not found")
    row.accepted = True
    db.commit()
    return {"status": "accepted", "id": intervention_id}


@app.post("/annotations")
def create_annotation(body: UserAnnotationIn, db: Session = Depends(get_db)):
    ts = int(datetime.now(tz=timezone.utc).timestamp())
    row = UserAnnotation(timestamp=ts, **body.model_dump())
    db.add(row)
    db.commit()
    return {"status": "ok", "id": row.id}


@app.post("/confessions")
def create_confession(body: ConfessionIn, db: Session = Depends(get_db)):
    ts = int(datetime.now(tz=timezone.utc).timestamp())
    row = Confession(timestamp=ts, body=body.body, tags=body.tags)
    db.add(row)
    db.commit()
    return {"status": "ok", "id": row.id}


@app.post("/reflect")
async def reflect(body: ReflectionPromptIn):
    text = await reflective_chat(body.prompt, body.context)
    return {"response": text}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})
