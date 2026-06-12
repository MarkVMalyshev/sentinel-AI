"""Shared test helpers."""
from types import SimpleNamespace


def ev(ts, event_type="tab_focus", url="", duration_ms=0, payload=None, title=""):
    return SimpleNamespace(
        ts=ts,
        event_type=event_type,
        url=url,
        title=title,
        duration_ms=duration_ms,
        payload=payload or {},
    )
