# Sentinel

**A local-first behavioral trajectory awareness system.**
Sentinel watches browsing patterns (locally, transparently), detects
compulsive drift *before* it peaks, and intervenes the way a trusted friend
would — by noticing out loud, asking good questions, and handing you back
your own plans. First domain: compulsive pornography use; the architecture
generalizes to doomscrolling, binge loops, and other compulsion patterns.

Sentinel is **not** a blocker, parental control, or surveillance tool. The
user voluntarily delegates observation to regain awareness. Every conclusion
the system draws is explainable and visible on the dashboard.

> Design rationale: [docs/DESIGN.md](docs/DESIGN.md) ·
> Evidence base & what changed from v1: [docs/PSYCHOLOGY.md](docs/PSYCHOLOGY.md)

---

## How it works (60 seconds)

1. A Chrome extension streams raw events (tab focus, navigations, scroll
   bursts, YouTube watch chains, idle breaks) to a local FastAPI backend.
2. A deterministic engine converts time *windows* of events into named
   signals → a behavioral **state** (focused → drifting → novelty_seeking →
   dopamine_seeking → compulsive, plus tired/recovering/stabilized) → a
   **trajectory** (escalating, ritualized, cooling…). No LLM in this loop;
   every output carries its evidence.
3. When vulnerability and receptivity line up, the **intervention engine**
   speaks — gently, concretely, and within a strict budget (default 6/day,
   backs off when dismissed). At higher tiers it delivers your own
   **playbook** plans ("If I'm on YouTube past 11pm → stand up, water").
4. **You teach it**: annotate timeline moments, log honest setbacks (which
   rebuilds the behavioral chain for replay), do 10-second mood check-ins.
   The trigger map is learned from *your* history, never a generic list.
5. An optional **companion** (OpenRouter) helps you reflect and runs
   post-setback debriefs. It sees only what your dashboard shows and has no
   authority over the engine.

## Quick start (Windows PowerShell)

### 1. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # then paste your OpenRouter key into .env (optional)
uvicorn app.main:app --port 8765
```

Dashboard: http://127.0.0.1:8765/ · API docs: http://127.0.0.1:8765/docs

The OpenRouter key only powers the companion chat/debriefs — observation,
states, trajectories, interventions, and learning all run fully offline.

### 2. Extension

1. Open `chrome://extensions`, enable **Developer mode**
2. **Load unpacked** → select the `extension/` folder
3. Browse normally. The popup shows current state, a mood check-in, snooze,
   and a setback button.

### 3. See it work without browsing for an hour

With the backend running:

```powershell
cd backend
.venv\Scripts\python scripts\simulate.py spiral
```

The `spiral` scenario teaches the trigger map with two simulated rough
nights, then replays an escalating evening — you'll watch risk climb, the
state shift, and an intervention fire that references the learned territory.
Also available: `calm`, `recovery`. (Scenarios share the DB; for a clean demo
stop the backend and delete `backend/sentinel.db` between runs.)

### Tests

```powershell
cd backend
.venv\Scripts\python -m pytest     # 56 tests: signals, classifier, trajectory,
                                   # interventions, trigger learning, sessions, API
```

## The dashboard

| View | What it's for |
|---|---|
| **Now** | Current state + why (named risk factors), 12h risk sparkline, today's stats, recent nudges, snooze. |
| **Timeline** | Full replay — raw events, state changes, interventions, reflections, setbacks, merged chronologically. Annotate any event (`trigger` / `escalation` / `turning_point` / `accidental` / `safe`) to teach the engine. |
| **Triggers** | Your learned trigger map with scores and sample sizes. |
| **Playbook** | If-then plans written while calm, delivered when drifting. |
| **Reflect** | Mood check-ins (HALT) — the lapse predictor telemetry can't see — and a journal. |
| **Setbacks** | Log a setback → behavioral chain replay → mark turning points → optional companion debrief. Data, not verdicts. |
| **Companion** | Reflective chat. Sees exactly what you see, nothing more. |

## Privacy & trust

- Everything stays on your machine (`backend/sentinel.db`); `.env` and the DB
  are gitignored.
- The backend binds `127.0.0.1` and runs with CORS closed — web pages can't
  script it; only the extension (via `host_permissions`) and the same-origin
  dashboard can.
- The only network egress is the OpenRouter call, only when *you* invoke the
  companion, and the context it receives is printed in
  [`app/llm.py`](backend/app/llm.py) — read it.
- Every intervention shows its evidence. If you can't tell why Sentinel said
  something, that's a bug.

## Repository layout

```
backend/
  app/
    engine/        signals · classifier · trajectory · interventions · triggers · sessions · pipeline
    api/           ingest · insight · interact · companion
    ui/            no-build dashboard (html/css/js)
    llm.py         OpenRouter companion (voice, never judgment)
    models.py      SQLite schema — raw events kept pure, evidence everywhere
  tests/           56 unit + API tests
  scripts/         scenario simulator
extension/         MV3 observer (alarm-driven, storage-backed — survives SW suspension)
docs/              DESIGN.md · PSYCHOLOGY.md
```
