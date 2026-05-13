import random
import time

import httpx

BASE = "http://127.0.0.1:8765"


def send(event: dict):
    r = httpx.post(f"{BASE}/events/ingest", json=event, timeout=10)
    r.raise_for_status()
    return r.json()


def mk_event(i: int, ts: int, url: str, title: str, event_type: str, payload: dict | None = None):
    return {
        "event_id": f"evt_sim_{i}_{ts}",
        "schema_version": "0.1.0",
        "timestamp": ts,
        "device_id": "desktop_01",
        "event_type": event_type,
        "app": "chrome",
        "url": url,
        "tab_title": title,
        "duration_ms": random.randint(3000, 25000),
        "payload": payload or {},
    }


def scenario_escalation():
    now = int(time.time()) - 900
    events = [
        mk_event(1, now + 10, "https://www.youtube.com/watch?v=1", "Video 1", "tab_focus", {"recommendation_depth": 4}),
        mk_event(2, now + 55, "https://www.youtube.com/watch?v=2", "Video 2", "youtube_watch", {"recommendation_depth": 12}),
        mk_event(3, now + 95, "https://www.reddit.com/r/all", "Reddit", "rapid_switching", {"trigger_similarity": 0.6}),
        mk_event(4, now + 135, "https://www.youtube.com/watch?v=3", "Video 3", "youtube_watch", {"recommendation_depth": 23, "trigger_similarity": 0.8}),
        mk_event(5, now + 170, "https://www.instagram.com", "Instagram", "tab_focus", {"trigger_similarity": 0.85}),
    ]
    for e in events:
        out = send(e)
        print(e["event_type"], "->", out["state"]["state"], "risk=", out["state"]["trajectory_risk"])


if __name__ == "__main__":
    scenario_escalation()
