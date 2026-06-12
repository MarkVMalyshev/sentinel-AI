"""Windowed signal extraction.

Converts a stretch of raw events into a small set of named, explainable
signals. Everything here is a pure function over plain event-like objects
(anything with .ts, .event_type, .url, .duration_ms, .payload), so the
whole layer is unit-testable without a database and recomputable later
against stored raw events.

The engine reasons over time windows — never isolated events.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import datetime
from urllib.parse import parse_qs, urlparse

SHORT_DWELL_MS = 20_000  # a focus shorter than this reads as "scanning"


def host_of(url: str) -> str:
    if not url or not url.startswith("http"):
        return ""
    return urlparse(url).netloc.lower().removeprefix("www.")


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


@dataclass
class Signals:
    """One named, bounded number per behavioral dimension."""

    session_minutes: float = 0.0
    switch_rate_5m: float = 0.0        # tab-focus changes per minute
    scroll_bursts_15m: int = 0
    short_dwell_ratio_15m: float = 0.0  # share of dwells under 20s
    novelty_ratio_30m: float = 0.0      # hosts never seen in the last 14 days
    trigger_pressure_30m: float = 0.0   # learned personal trigger exposure
    watch_chain_depth: int = 0          # consecutive YouTube watches w/o detour
    late_night_factor: float = 0.0
    minutes_since_break: float = 0.0
    negative_affect: float = 0.0        # from the latest mood check-in
    hour: int = 12
    event_count_2h: int = 0

    def as_dict(self) -> dict:
        d = asdict(self)
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()}


def local_hour(ts: int) -> int:
    # Local-first system: the server clock IS the user's clock.
    return datetime.fromtimestamp(ts).hour


def late_night_factor(hour: int) -> float:
    """Vulnerability curve peaking in the small hours.

    Fatigue-driven loss of executive control is one of the most reliable
    lapse conditions (the "T" in HALT)."""
    table = {22: 0.3, 23: 0.5, 0: 0.7, 1: 0.9, 2: 0.9, 3: 0.9, 4: 0.7, 5: 0.4}
    return table.get(hour, 0.0)


def switch_rate(events: list, now: int, window_s: int = 300) -> float:
    focuses = [e for e in events if e.event_type == "tab_focus" and e.ts > now - window_s]
    return len(focuses) / (window_s / 60.0)


def scroll_bursts(events: list, now: int, window_s: int = 900) -> int:
    return sum(1 for e in events if e.event_type == "scrolling_burst" and e.ts > now - window_s)


def short_dwell_ratio(events: list, now: int, window_s: int = 900) -> float:
    dwells = [
        e.duration_ms
        for e in events
        if e.event_type == "tab_blur" and e.ts > now - window_s and e.duration_ms > 0
    ]
    if len(dwells) < 3:  # not enough data to call it a pattern
        return 0.0
    return sum(1 for d in dwells if d < SHORT_DWELL_MS) / len(dwells)


def novelty_ratio(recent_events: list, known_hosts: set[str]) -> float:
    hosts = {host_of(e.url) for e in recent_events if host_of(e.url)}
    if not hosts:
        return 0.0
    unseen = {h for h in hosts if h not in known_hosts}
    return len(unseen) / len(hosts)


def trigger_pressure(
    recent_events: list, trigger_scores: dict[str, float], now: int, hour: int
) -> float:
    """Recency-weighted exposure to this user's learned triggers.

    A high-scoring host visited 2 minutes ago presses harder than the same
    host 25 minutes ago. The user's historically risky hours add a smaller
    constant pressure.
    """
    pressure = 0.0
    for e in recent_events:
        h = host_of(e.url)
        if not h:
            continue
        score = trigger_scores.get(f"host::{h}", 0.0)
        if score <= 0:
            continue
        recency = math.exp(-(now - e.ts) / 1200.0)  # ~20 min decay
        pressure = max(pressure, score * recency)
    hour_score = trigger_scores.get(f"hour::{hour}", 0.0)
    return _clamp(pressure + 0.4 * hour_score)


def _video_key(url: str, payload: dict | None) -> str:
    """Stable identity for a watched video, whether the event came from the
    navigation listener (URL only) or the content script (payload id)."""
    if payload and payload.get("video_id"):
        return str(payload["video_id"])
    parsed = urlparse(url)
    if "/shorts/" in parsed.path:
        parts = parsed.path.split("/")
        return parts[2] if len(parts) > 2 else url
    qs = parse_qs(parsed.query)
    return qs.get("v", [url])[0]


def watch_chain_depth(events: list) -> int:
    """Length of the trailing chain of consecutive YouTube watch navigations.

    A long unbroken watch->watch chain means the recommendation engine is
    steering the session, not the user. Any navigation that isn't a watch
    page (a search, another site) breaks the chain.
    """
    depth = 0
    last_video = None
    for e in sorted(events, key=lambda e: e.ts):
        if e.event_type not in ("navigation", "youtube_watch"):
            continue
        h = host_of(e.url)
        is_watch = h.endswith("youtube.com") and ("/watch" in e.url or "/shorts/" in e.url)
        if is_watch:
            video = _video_key(e.url, e.payload)
            if video != last_video:
                depth += 1
                last_video = video
        elif e.event_type == "navigation":
            depth = 0
            last_video = None
    return depth


def negative_affect(latest_checkin: dict | None, now: int) -> float:
    """Map the latest mood check-in (within 3h) to 0..1 negative affect.

    Negative emotional states are the single largest precipitant of lapses
    in Marlatt's relapse taxonomy — browsing telemetry alone can't see them,
    which is why Sentinel asks.
    """
    if not latest_checkin:
        return 0.0
    if now - latest_checkin.get("ts", 0) > 3 * 3600:
        return 0.0
    mood = latest_checkin.get("mood") or 0
    tags = latest_checkin.get("tags") or []
    base = max(0, -mood) / 2.0  # -2 -> 1.0, -1 -> 0.5
    halt = 0.15 * sum(1 for t in tags if t in ("hungry", "angry", "lonely", "tired", "stressed", "bored"))
    return _clamp(base + halt)


def compute_signals(
    window_events: list,
    session_events: list,
    known_hosts: set[str],
    trigger_scores: dict[str, float],
    latest_checkin: dict | None,
    session_started_at: int,
    minutes_since_break: float,
    now: int,
) -> Signals:
    hour = local_hour(now)
    recent_30m = [e for e in window_events if e.ts > now - 1800]
    return Signals(
        session_minutes=round(max(0, now - session_started_at) / 60.0, 1),
        switch_rate_5m=round(switch_rate(window_events, now), 2),
        scroll_bursts_15m=scroll_bursts(window_events, now),
        short_dwell_ratio_15m=round(short_dwell_ratio(window_events, now), 3),
        novelty_ratio_30m=round(novelty_ratio(recent_30m, known_hosts), 3),
        trigger_pressure_30m=round(trigger_pressure(recent_30m, trigger_scores, now, hour), 3),
        watch_chain_depth=watch_chain_depth(session_events),
        late_night_factor=late_night_factor(hour),
        minutes_since_break=round(minutes_since_break, 1),
        negative_affect=round(negative_affect(latest_checkin, now), 3),
        hour=hour,
        event_count_2h=len(window_events),
    )
