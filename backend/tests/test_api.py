import time

NOW = int(time.time())


def event(i, ts, event_type="tab_focus", url="https://example.com", **kw):
    return {
        "event_id": f"evt_test_{i}",
        "ts": ts,
        "device_id": "test_device",
        "event_type": event_type,
        "url": url,
        "title": kw.get("title", ""),
        "duration_ms": kw.get("duration_ms", 0),
        "payload": kw.get("payload", {}),
    }


def test_batch_ingest_returns_snapshot_and_dedupes(client):
    batch = {
        "events": [
            event(1, NOW - 300),
            event(2, NOW - 200, "tab_blur", duration_ms=90_000),
            event(3, NOW - 100),
        ]
    }
    res = client.post("/api/events/batch", json=batch).json()
    assert res["accepted"] == 3
    assert 0.0 <= res["snapshot"]["risk"] <= 1.0
    # Regression: the analysis pass must see the batch it just ingested
    # (autoflush=False once made every analysis lag one batch behind).
    assert res["snapshot"]["evidence"]["signals"]["event_count_2h"] == 3
    assert res["snapshot"]["state"] in (
        "focused", "drifting", "tired", "novelty_seeking",
        "dopamine_seeking", "compulsive", "recovering", "stabilized",
    )

    res2 = client.post("/api/events/batch", json=batch).json()
    assert res2["accepted"] == 0
    assert res2["duplicate"] == 3


def test_state_current_reflects_analysis(client):
    client.post("/api/events/batch", json={"events": [event(10, NOW - 50)]})
    state = client.get("/api/state/current").json()
    assert state["state"] != "no_data"
    assert "risk_contributions" in state["evidence"]


def test_timeline_merges_streams(client):
    client.post("/api/events/batch", json={"events": [event(20, NOW - 60)]})
    client.post("/api/reflections", json={"kind": "checkin", "mood": -1, "tags": ["tired"]})
    items = client.get("/api/timeline?hours=24").json()
    kinds = {i["kind"] for i in items}
    assert "event" in kinds
    assert "state_change" in kinds
    assert "reflection" in kinds


def test_annotation_feeds_trigger_map(client):
    client.post(
        "/api/events/batch",
        json={"events": [event(30, NOW - 60, url="https://www.reddit.com/r/all")]},
    )
    r = client.post(
        "/api/annotations",
        json={"event_id": "evt_test_30", "label": "trigger", "note": "this started it"},
    )
    assert r.status_code == 200
    trigs = client.get("/api/triggers").json()
    assert any(t["key"] == "host::reddit.com" for t in trigs)


def test_annotation_unknown_event_404(client):
    r = client.post("/api/annotations", json={"event_id": "nope", "label": "trigger"})
    assert r.status_code == 404


def test_lapse_flow_builds_chain_and_learns(client):
    client.post(
        "/api/events/batch",
        json={
            "events": [
                event(40, NOW - 1800, url="https://www.youtube.com/watch?v=a"),
                event(41, NOW - 600, url="https://imageboard.example/x"),
            ]
        },
    )
    res = client.post("/api/lapses", json={"note": "it happened"}).json()
    assert res["chain_length"] == 2

    chain = client.get(f"/api/lapses/{res['id']}/chain").json()
    assert len(chain["chain"]) == 2
    assert chain["lapse"]["note"] == "it happened"

    trigs = client.get("/api/triggers").json()
    keys = {t["key"] for t in trigs}
    assert "host::imageboard.example" in keys
    assert any(k.startswith("hour::") for k in keys)


def test_playbook_crud(client):
    r = client.post(
        "/api/playbook",
        json={"name": "Late night", "when_text": "after 11pm", "then_text": "water + stretch"},
    ).json()
    rules = client.get("/api/playbook").json()
    assert len(rules) == 1

    client.patch(f"/api/playbook/{r['id']}", json={"enabled": False})
    assert client.get("/api/playbook").json()[0]["enabled"] is False

    client.delete(f"/api/playbook/{r['id']}")
    assert client.get("/api/playbook").json() == []


def test_snooze_endpoint(client):
    res = client.post("/api/interventions/snooze", json={"minutes": 30}).json()
    assert res["snoozed_until"] > NOW


def test_companion_unavailable_without_key(client):
    r = client.post(
        "/api/companion/chat",
        json={"messages": [{"role": "user", "content": "hey"}], "include_context": False},
    )
    assert r.status_code == 503
    assert "OPENROUTER_API_KEY" in r.json()["detail"]


def test_intervention_respond_unknown_404(client):
    r = client.post("/api/interventions/999/respond", json={"action": "accepted"})
    assert r.status_code == 404


def test_stats_today(client):
    client.post(
        "/api/events/batch",
        json={"events": [event(50, NOW - 30, "tab_blur", duration_ms=120_000)]},
    )
    stats = client.get("/api/stats/today").json()
    assert stats["active_minutes"] >= 2
