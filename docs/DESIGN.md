# Sentinel v2 — architecture

```
Chrome extension (observer)          FastAPI backend (127.0.0.1:8765)
┌──────────────────────────┐         ┌─────────────────────────────────────┐
│ tabs / webNavigation /   │  batch  │ ingest ─► events (immutable)        │
│ idle / scroll / YouTube  ├────────►│   │                                 │
│ alarms + storage.session │         │   ▼ pipeline (per batch, event-time)│
│                          │  poll   │ signals ─► classifier ─► trajectory │
│ intervention card  ◄─────┼─────────┤   │            │                    │
└──────────────────────────┘         │   ▼            ▼                    │
                                     │ snapshots   intervention engine     │
        dashboard (same origin)      │                │                    │
┌──────────────────────────┐         │ trigger learning ◄─ annotations /   │
│ Now / Timeline / Triggers│◄───────►│                     lapse chains /  │
│ Playbook / Reflect /     │         │                     iv outcomes     │
│ Setbacks / Companion     │         │ LLM (OpenRouter) — voice only       │
└──────────────────────────┘         └─────────────────────────────────────┘
```

## Layers

| Layer | Module | Job |
|---|---|---|
| Observation | `extension/` | Raw events only. No judgment in the extension. |
| Ingestion | `app/api/ingest.py` → `app/engine/pipeline.py` | Dedupe, sessionize, store, then run one analysis pass at the batch's latest event time. |
| Signals | `app/engine/signals.py` | Pure functions: window of events → ~10 named, bounded numbers. |
| Classification | `app/engine/classifier.py` | Additive risk with named contributions; ordered state rules; every output carries evidence. |
| Trajectory | `app/engine/trajectory.py` | Time-decayed momentum + acceleration over the snapshot series; labels the curve's shape. |
| Intervention | `app/engine/interventions.py` | JITAI-style decision rules: tier by state, budget, dismissal backoff, persistence check, playbook preference. |
| Learning | `app/engine/triggers.py` | EWMA trigger scores from annotations, lapse chains (proximity-weighted), intervention outcomes. |
| Relational | `app/llm.py` + `app/api/companion.py` | OpenRouter chat + lapse debriefs. The LLM never scores, decides, or rules. |
| UI | `app/ui/` | No-build dashboard: timeline replay, trigger map, playbook, reflections, setback chains, companion. |

## Design rules (enforced, not aspirational)

1. **Raw events are immutable and never mixed with derived data.** v1 wrote
   synthetic "raw" events for states/trajectories; v2 keeps `events` pure and
   gives analysis its own `snapshots` table. The timeline *merges* streams at
   read time.
2. **Event time everywhere.** The pipeline runs at the batch's latest event
   timestamp, never wall-clock. Replays and simulations are byte-identical to
   live traffic. (Only user-initiated endpoints — annotations, reflections —
   stamp wall-clock, because that's when the user acted.)
3. **Everything explains itself.** Snapshots carry the rule that fired, the
   per-factor risk contributions, and the raw signal values. Interventions
   carry the evidence that justified them. The dashboard shows all of it.
4. **The LLM is a voice, not a brain.** It can only be reached through
   `/api/companion/*`. It receives the same context the dashboard displays —
   nothing hidden — and its outputs land in `reflections`, never in engine
   tables.
5. **Windows, not events.** No state is ever inferred from a single event.
   Signal windows: 5m (switching), 15m (churn/dwells), 30m (novelty,
   trigger pressure), 2h (analysis horizon), 14d (novelty baseline).

## MV3 correctness (why the extension looks the way it does)

Chrome kills MV3 service workers after ~30s idle; module-level variables and
`setInterval` silently die. v1 had exactly this bug. v2 keeps all worker
state in `chrome.storage.session` behind a promise-queue (no read-modify-write
races), and all periodic work (flush, intervention polling, dwell heartbeat)
hangs off `chrome.alarms` (0.5-min period, the MV3 minimum).

`dwell_tick` exists because a 40-minute video emits no tab events: without a
heartbeat the backend would close the session and undercount active time.

## Security posture

- Backend binds 127.0.0.1 only.
- **No CORS middleware, deliberately.** The dashboard is same-origin; the
  extension is exempt from CORS via `host_permissions`. Leaving CORS closed
  means arbitrary web pages can't script the API from inside the browser.
- `.env` and `*.db` are gitignored; all data stays on the machine. The only
  egress is the OpenRouter call, and only when the user invokes the companion.

## Future ML seams (designed for, not built)

- `signals.py` is pure → any learned model can consume the same inputs.
- Snapshots store full evidence → supervised labels can be backfilled from
  annotations and lapse outcomes.
- `TriggerProfile.meta` and `Event.payload` are JSON → embeddings/cluster ids
  can attach without migrations.
- Intervention outcomes (`accepted`/`dismissed` + evidence) are exactly the
  reward signal an intervention-effectiveness model needs.
