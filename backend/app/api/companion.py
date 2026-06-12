"""Companion endpoints — the only place the LLM is reachable from."""
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import llm
from ..db import get_db
from ..models import Event, Lapse, Reflection
from ..schemas import CompanionChatIn
from sqlalchemy import select

router = APIRouter(prefix="/api/companion", tags=["companion"])


@router.post("/chat")
async def companion_chat(body: CompanionChatIn, db: Session = Depends(get_db)):
    messages = [{"role": m.role, "content": m.content} for m in body.messages]
    if body.include_context and messages:
        context = llm.build_context(db, now=int(time.time()))
        messages[-1] = {
            "role": "user",
            "content": f"{context}\n\n---\n\n{messages[-1]['content']}",
        }
    try:
        reply = await llm.chat(messages)
    except llm.CompanionUnavailable as exc:
        raise HTTPException(503, str(exc))
    except Exception as exc:  # network/provider errors should degrade gracefully
        raise HTTPException(502, f"Companion call failed: {exc}")
    return {"reply": reply}


@router.post("/debrief/{lapse_id}")
async def generate_debrief(lapse_id: int, db: Session = Depends(get_db)):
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
    prompt = llm.format_chain_for_debrief(chain, lapse)
    try:
        reply = await llm.chat(
            [{"role": "user", "content": prompt}], system_prompt=llm.DEBRIEF_SYSTEM_PROMPT
        )
    except llm.CompanionUnavailable as exc:
        raise HTTPException(503, str(exc))
    except Exception as exc:
        raise HTTPException(502, f"Companion call failed: {exc}")

    lapse.debrief = reply
    # Debriefs are reflections too — they show up on the timeline.
    db.add(Reflection(ts=int(time.time()), kind="debrief", body=reply))
    db.commit()
    return {"debrief": reply}
