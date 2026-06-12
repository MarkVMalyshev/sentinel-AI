"""Personalized trigger learning.

Sentinel never ships a list of "bad sites". It learns THIS user's risk
topology from three personal evidence streams:

1. Annotations — the user marks timeline events as trigger / escalation /
   turning point / accidental / safe. Strongest signal; it's literally the
   user teaching the system their own causal map.
2. Lapse chains — hosts visited in the window before a declared lapse get
   score bumps weighted by proximity to the lapse (behavioral-chain
   analysis: the spiral's on-ramp matters more than its destination).
   The lapse *hour* is learned too — time of day is a trigger.
3. Intervention outcomes — a small confirmation when the user accepts a
   high-tier intervention (they agreed the moment was risky).

Scores are EWMA-updated and bounded [0, 1]; sample_size tracks how much
evidence backs each score so the UI can show confidence honestly.
"""
from __future__ import annotations

import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Event, TriggerProfile
from .signals import host_of

LABEL_TARGETS = {
    "trigger": 0.90,
    "escalation": 0.80,
    "turning_point": 0.75,
    "accidental": 0.15,
    "safe": 0.05,
}

EWMA_ALPHA = 0.30


def get_scores(db: Session) -> dict[str, float]:
    rows = db.execute(select(TriggerProfile)).scalars().all()
    return {r.key: r.score for r in rows}


def _upsert(db: Session, key: str, target: float, now: int, meta: dict | None = None) -> None:
    row = db.execute(
        select(TriggerProfile).where(TriggerProfile.key == key)
    ).scalar_one_or_none()
    if row is None:
        # First observation: move from a neutral prior, don't fully trust it.
        row = TriggerProfile(
            key=key,
            score=round(target * 0.6, 3),
            sample_size=1,
            updated_at=now,
            meta=meta or {},
        )
        db.add(row)
        # Sessions run with autoflush=False; flush now so a second _upsert for
        # the same key inside this transaction sees the row instead of
        # double-inserting.
        db.flush()
        return
    row.score = round(min(1.0, max(0.0, row.score * (1 - EWMA_ALPHA) + target * EWMA_ALPHA)), 3)
    row.sample_size += 1
    row.updated_at = now
    if meta:
        merged = dict(row.meta or {})
        merged.update(meta)
        row.meta = merged


def learn_from_annotation(db: Session, event: Event, label: str, now: int) -> None:
    target = LABEL_TARGETS.get(label)
    if target is None:
        return
    h = host_of(event.url)
    if h:
        _upsert(db, f"host::{h}", target, now, meta={"last_label": label, "source": "annotation"})


def learn_from_lapse(db: Session, chain_events: list[Event], lapse_ts: int) -> None:
    """Behavioral-chain learning: every host on the on-ramp gets a bump,
    weighted by how close to the lapse it appeared."""
    seen_best: dict[str, float] = {}
    for e in chain_events:
        h = host_of(e.url)
        if not h:
            continue
        proximity = math.exp(-(lapse_ts - e.ts) / 1800.0)  # 30-min decay
        target = 0.35 + 0.55 * proximity
        seen_best[h] = max(seen_best.get(h, 0.0), target)

    for h, target in seen_best.items():
        _upsert(db, f"host::{h}", round(target, 3), lapse_ts, meta={"source": "lapse_chain"})

    from .signals import local_hour

    _upsert(db, f"hour::{local_hour(lapse_ts)}", 0.6, lapse_ts, meta={"source": "lapse_chain"})


def learn_from_intervention_outcome(
    db: Session, hosts_in_window: list[str], accepted: bool, tier: int, now: int
) -> None:
    if tier < 3:
        return  # low tiers say little about trigger territory
    target = 0.55 if accepted else 0.35
    for h in set(hosts_in_window):
        if h:
            _upsert(db, f"host::{h}", target, now, meta={"source": "intervention_outcome"})
