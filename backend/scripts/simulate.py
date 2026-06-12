"""Scenario simulator — exercise the full pipeline against a running backend.

Usage (backend must be running on 127.0.0.1:8765):

    python scripts/simulate.py calm      # steady research session -> focused
    python scripts/simulate.py spiral    # learned triggers + escalating drift -> interventions
    python scripts/simulate.py recovery  # quiet stretch after a lapse -> recovering

`spiral` runs in two acts: first it teaches the trigger map by replaying
two past rough nights, then it replays tonight's drift across the same
territory so you can watch risk climb and interventions fire.

Scenarios share the backend's SQLite file — for a clean demo, stop the
backend, delete backend/sentinel.db, and restart before switching scenarios.
"""
from __future__ import annotations

import sys
import time
import uuid

import httpx

API = "http://127.0.0.1:8765/api"
NOW = int(time.time())


def ev(ts: int, event_type: str, url: str = "", title: str = "", duration_ms: int = 0, payload: dict | None = None) -> dict:
    return {
        "event_id": f"sim_{uuid.uuid4().hex[:12]}",
        "ts": ts,
        "device_id": "sim_device",
        "event_type": event_type,
        "url": url,
        "title": title,
        "duration_ms": duration_ms,
        "payload": payload or {},
    }


def visit(ts: int, url: str, title: str, dwell_s: int) -> list[dict]:
    return [
        ev(ts, "navigation", url, title),
        ev(ts, "tab_focus", url, title),
        ev(ts + dwell_s, "tab_blur", url, title, duration_ms=dwell_s * 1000),
    ]


def post_batch(client: httpx.Client, events: list[dict], label: str) -> None:
    res = client.post(f"{API}/events/batch", json={"events": events}).json()
    snap = res.get("snapshot", {})
    print(
        f"[{label}] accepted={res['accepted']}  "
        f"state={snap.get('state', '-'):18s} risk={snap.get('risk', 0):.2f}  "
        f"trajectory={snap.get('trajectory', '-'):11s} "
        f"intervention={'YES' if res.get('intervention_created') else 'no'}"
    )


def show_interventions(client: httpx.Client) -> None:
    pending = client.get(f"{API}/interventions/pending").json()
    for iv in pending:
        print(f"\n  >> Sentinel ({iv['kind']}, tier {iv['tier']}):\n     \"{iv['message']}\"")
    if not pending:
        print("\n  (no pending interventions)")


def calm(client: httpx.Client) -> None:
    print("\n--- calm: 50 minutes of steady documentation reading ---")
    t = NOW - 50 * 60
    batch: list[dict] = []
    for i in range(6):
        batch += visit(t + i * 480, "https://docs.python.org/3/library/", "Python docs", 420)
    post_batch(client, batch, "calm")
    show_interventions(client)


def teach_night(client: httpx.Client, start: int, label: str) -> None:
    """Replay one past rough night: chain -> lapse -> annotated turning point."""
    chain: list[dict] = []
    chain += visit(start, "https://www.reddit.com/r/all", "reddit: front page", 300)
    chain += visit(start + 900, "https://www.instagram.com/explore/", "Instagram explore", 400)
    turning_point = visit(start + 2400, "https://imagegen.example.com/create", "AI image generator", 600)
    chain += turning_point
    post_batch(client, chain, label)
    res = client.post(f"{API}/lapses", json={"note": f"(simulated) {label}", "ts": start + 3300}).json()
    client.post(
        f"{API}/annotations",
        json={"event_id": turning_point[0]["event_id"], "label": "turning_point",
              "note": "this is where it tipped"},
    )
    print(f"  lapse + annotated turning point ({label}) -> trigger map updated")


def spiral(client: httpx.Client) -> None:
    print("\n--- act 1: teach the trigger map (two past rough nights) ---")
    teach_night(client, NOW - 6 * 86400, "teach-night-1")
    teach_night(client, NOW - 22 * 3600, "teach-night-2")

    print("\n--- act 2: tonight's drift across the same territory ---")
    t = NOW - 30 * 60
    # phase 1: restless scanning, nothing sticks
    b1: list[dict] = []
    for i, site in enumerate(
        ["https://news.site/a", "https://blog.io/b", "https://forum.net/c",
         "https://clips.tv/d", "https://news.site/e", "https://blog.io/f"]
    ):
        b1 += visit(t + i * 45, site, f"site {i}", 12)  # 12s dwells = scanning
    b1.append(ev(t + 280, "rapid_switching", payload={"switches_in_window": 7}))
    post_batch(client, b1, "drift-1")

    # phase 2: the Shorts chain takes the wheel
    t2 = t + 360
    b2: list[dict] = []
    for i in range(8):
        url = f"https://www.youtube.com/shorts/sh{i}"
        b2 += visit(t2 + i * 40, url, f"short {i}", 18)
        b2.append(ev(t2 + i * 40 + 4, "youtube_watch", url, payload={"video_id": f"sh{i}", "is_shorts": True}))
    b2.append(ev(t2 + 330, "scrolling_burst", "https://www.youtube.com/shorts/sh7", payload={"burst_count": 20}))
    post_batch(client, b2, "drift-2")

    # phase 3: into learned trigger territory, still restless
    t3 = t2 + 420
    b3: list[dict] = []
    b3 += visit(t3, "https://www.reddit.com/r/all", "reddit: front page", 15)
    b3.append(ev(t3 + 30, "scrolling_burst", "https://www.reddit.com/r/all", payload={"burst_count": 22}))
    b3 += visit(t3 + 60, "https://www.instagram.com/explore/", "Instagram explore", 14)
    b3 += visit(t3 + 120, "https://imagegen.example.com/create", "AI image generator", 18)
    b3.append(ev(t3 + 150, "scrolling_burst", "https://www.instagram.com/explore/", payload={"burst_count": 19}))
    b3 += visit(t3 + 180, "https://www.reddit.com/r/all", "reddit again", 16)
    post_batch(client, b3, "drift-3")

    # phase 4: the loop tightens
    t4 = t3 + 300
    b4: list[dict] = []
    b4 += visit(t4, "https://imagegen.example.com/create", "AI image generator", 15)
    b4 += visit(t4 + 40, "https://www.reddit.com/r/all", "reddit again", 12)
    b4 += visit(t4 + 80, "https://imagegen.example.com/create", "AI image generator", 17)
    b4.append(ev(t4 + 110, "scrolling_burst", "https://imagegen.example.com/create", payload={"burst_count": 24}))
    b4.append(ev(t4 + 130, "rapid_switching", payload={"switches_in_window": 9}))
    post_batch(client, b4, "drift-4")

    show_interventions(client)


def recovery(client: httpx.Client) -> None:
    print("\n--- recovery: lapse an hour ago, gentle activity since ---")
    client.post(f"{API}/lapses", json={"note": "(simulated)", "ts": NOW - 3600})
    batch: list[dict] = []
    t = NOW - 30 * 60
    batch += visit(t, "https://docs.python.org/3/", "Python docs", 600)
    batch += visit(t + 900, "https://en.wikipedia.org/wiki/Walking", "Walking - Wikipedia", 500)
    post_batch(client, batch, "recovery")
    show_interventions(client)


SCENARIOS = {"calm": calm, "spiral": spiral, "recovery": recovery}


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "spiral"
    if name not in SCENARIOS:
        print(f"unknown scenario '{name}'; pick from {list(SCENARIOS)}")
        sys.exit(1)
    with httpx.Client(timeout=20) as client:
        try:
            client.get("http://127.0.0.1:8765/health").raise_for_status()
        except Exception:
            print("Backend not reachable on 127.0.0.1:8765 — start it first:")
            print("  cd backend; .venv\\Scripts\\activate; uvicorn app.main:app --port 8765")
            sys.exit(1)
        SCENARIOS[name](client)
        print("\nOpen http://127.0.0.1:8765/ to see the timeline, triggers, and replay.")


if __name__ == "__main__":
    main()
