"""Database models.

Design rules:

* `events` is the immutable raw record. The engine NEVER writes derived data
  into it — analysis output lives in its own tables so the raw stream stays
  replayable and recomputable.
* Every analysis row carries an `evidence` JSON blob naming the exact signals
  and rules that produced it. Explainability is a feature, not a debug aid.
"""
from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Event(Base):
    """Raw observed event — immutable once stored."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    schema_version: Mapped[str] = mapped_column(String(16), default="2.0")
    ts: Mapped[int] = mapped_column(Integer, index=True)  # unix seconds
    device_id: Mapped[str] = mapped_column(String(64), index=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sessions.id"), index=True, nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(48), index=True)
    url: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class BehavioralSession(Base):
    """A contiguous stretch of activity, bounded by idle gaps."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(String(64), index=True)
    started_at: Mapped[int] = mapped_column(Integer, index=True)
    last_event_at: Mapped[int] = mapped_column(Integer, default=0)
    ended_at: Mapped[int] = mapped_column(Integer, nullable=True)
    event_count: Mapped[int] = mapped_column(Integer, default=0)


class Snapshot(Base):
    """One analysis pass: behavioral state + trajectory, with evidence."""

    __tablename__ = "snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[int] = mapped_column(Integer, index=True)
    session_id: Mapped[int] = mapped_column(Integer, index=True, nullable=True)
    state: Mapped[str] = mapped_column(String(32), index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    risk: Mapped[float] = mapped_column(Float, default=0.0)
    momentum: Mapped[float] = mapped_column(Float, default=0.0)
    acceleration: Mapped[float] = mapped_column(Float, default=0.0)
    trajectory: Mapped[str] = mapped_column(String(32), default="steady")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)


class Intervention(Base):
    __tablename__ = "interventions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[int] = mapped_column(Integer, index=True)
    session_id: Mapped[int] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = mapped_column(String(32))  # awareness_ping, reflective_question, urge_surf, playbook_action, recovery_support
    tier: Mapped[int] = mapped_column(Integer, default=1)
    message: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    # pending -> delivered -> accepted | dismissed   (pending = not yet shown)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    responded_at: Mapped[int] = mapped_column(Integer, nullable=True)
    playbook_rule_id: Mapped[int] = mapped_column(Integer, nullable=True)


class Annotation(Base):
    """User-attached meaning on a timeline event. Primary training signal."""

    __tablename__ = "annotations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[int] = mapped_column(Integer, index=True)
    event_id: Mapped[str] = mapped_column(String(80), index=True)
    # trigger | escalation | turning_point | accidental | safe
    label: Mapped[str] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(Text, default="")


class Reflection(Base):
    """Check-ins, journal entries, and stored debriefs.

    (v1 called these "confessions" — renamed: confession framing imports
    shame, and shame measurably predicts relapse. See docs/PSYCHOLOGY.md.)
    """

    __tablename__ = "reflections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="journal")  # journal | checkin | debrief
    mood: Mapped[int] = mapped_column(Integer, nullable=True)  # -2 .. +2
    tags: Mapped[list] = mapped_column(JSON, default=list)  # e.g. HALT: hungry/angry/lonely/tired
    body: Mapped[str] = mapped_column(Text, default="")


class Lapse(Base):
    """A user-declared setback. Owns a behavioral-chain replay window."""

    __tablename__ = "lapses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[int] = mapped_column(Integer, index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    chain_start_ts: Mapped[int] = mapped_column(Integer, default=0)
    debrief: Mapped[str] = mapped_column(Text, default="")


class TriggerProfile(Base):
    """Learned personal risk weight for a context key.

    Keys are namespaced: `host::www.reddit.com`, `hour::23`.
    Scores are EWMA-updated from annotations, lapse chains, and
    intervention outcomes — personal evidence, not generic morality.
    """

    __tablename__ = "trigger_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    sample_size: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[int] = mapped_column(Integer, default=0)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)


class PlaybookRule(Base):
    """An implementation intention ("if-then plan") written by the user
    while calm, delivered by the intervention engine while drifting."""

    __tablename__ = "playbook_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(120))
    when_text: Mapped[str] = mapped_column(Text, default="")   # "If I'm on YouTube past 11pm…"
    then_text: Mapped[str] = mapped_column(Text, default="")   # "…then I stand up and drink a glass of water."
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    times_used: Mapped[int] = mapped_column(Integer, default=0)


class AppSetting(Base):
    """Tiny key/value store for runtime user settings (e.g. snooze_until)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
