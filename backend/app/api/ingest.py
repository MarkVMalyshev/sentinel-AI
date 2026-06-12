"""Event ingestion endpoints (the extension's write path)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..engine.pipeline import process_batch
from ..schemas import EventBatchIn, EventIn

router = APIRouter(prefix="/api/events", tags=["events"])


@router.post("/batch")
def ingest_batch(body: EventBatchIn, db: Session = Depends(get_db)):
    return process_batch(db, body.events)


@router.post("")
def ingest_one(event: EventIn, db: Session = Depends(get_db)):
    return process_batch(db, [event])
