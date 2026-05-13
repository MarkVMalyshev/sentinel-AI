from pydantic import BaseModel, Field


class RawEventIn(BaseModel):
    event_id: str
    schema_version: str = "0.1.0"
    timestamp: int
    device_id: str
    event_type: str
    app: str = "chrome"
    url: str = ""
    tab_title: str = ""
    duration_ms: int = 0
    payload: dict = Field(default_factory=dict)


class UserAnnotationIn(BaseModel):
    related_events: list[str] = Field(default_factory=list)
    annotation: str
    category: str = "general"


class ConfessionIn(BaseModel):
    body: str
    tags: list[str] = Field(default_factory=list)


class ReflectionPromptIn(BaseModel):
    prompt: str
    context: dict = Field(default_factory=dict)


class ReplayAnnotationIn(BaseModel):
    event_id: str
    annotation: str
    category: str = "turning_point"
