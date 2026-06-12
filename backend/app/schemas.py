"""Pydantic request/response schemas for the HTTP API."""
from pydantic import BaseModel, Field


class EventIn(BaseModel):
    event_id: str
    schema_version: str = "2.0"
    ts: int
    device_id: str = "desktop_01"
    event_type: str
    url: str = ""
    title: str = ""
    duration_ms: int = 0
    payload: dict = Field(default_factory=dict)


class EventBatchIn(BaseModel):
    events: list[EventIn]


class AnnotationIn(BaseModel):
    event_id: str
    label: str = "trigger"  # trigger | escalation | turning_point | accidental | safe
    note: str = ""


class ReflectionIn(BaseModel):
    kind: str = "journal"  # journal | checkin
    mood: int | None = None  # -2 .. +2
    tags: list[str] = Field(default_factory=list)
    body: str = ""


class LapseIn(BaseModel):
    note: str = ""
    ts: int | None = None  # default: now


class PlaybookRuleIn(BaseModel):
    name: str
    when_text: str = ""
    then_text: str = ""
    enabled: bool = True


class PlaybookRulePatch(BaseModel):
    name: str | None = None
    when_text: str | None = None
    then_text: str | None = None
    enabled: bool | None = None


class InterventionResponseIn(BaseModel):
    action: str  # delivered | accepted | dismissed


class SnoozeIn(BaseModel):
    minutes: int = 60


class ChatMessage(BaseModel):
    role: str  # user | assistant
    content: str


class CompanionChatIn(BaseModel):
    messages: list[ChatMessage]
    include_context: bool = True
